/**
 * PROJECT ATLAS — Level 1 Mission Controller
 * Generic planner: reads the world dynamically, searches for collision-free
 * routes with checkCollision, retries grasps, compensates for in-hand offset.
 */
export async function runMission(tools, context = {}) {
  const HOME = [0, 0, 0, 0, Math.PI / 2, 0];
  const env = (await tools.scanEnvironment()).data;
  const objId =
    env.objects?.find((o) => o.id === 'EM-01')?.id ?? env.objects?.[0]?.id ?? 'EM-01';
  const destPos = env.destination.position ?? env.destination.center;
  let gripYawUsed = 0;
  const notes = [];

  // ---------- small helpers ----------
  const jd = (a, b) => Math.hypot(...a.map((v, i) => v - b[i]));
  const lerp3 = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
  const dist3 = (a, b) => Math.hypot(...a.map((v, i) => v - b[i]));
  const gripYaw = (y) => {
    const q = Math.PI / 2;
    const v = y ?? 0;
    return v - Math.round(v / q) * q;
  };
  const getState = async () => (await tools.getRobotState()).data;

  async function ik(pos, yaw, seed) {
    const r = await tools.solveIK({ position: pos, yaw }, { seedJoints: seed });
    if (!r.ok) return null;
    const d = r.data;
    return d.joints ?? d.allSolutions?.[0]?.joints ?? d.allSolutions?.[0] ?? null;
  }

  async function hit(config, margin) {
    const r = await tools.checkCollision(config, { safetyMargin: margin });
    if (!r.ok) return true;
    return !!(r.data?.colliding ?? r.colliding);
  }
  const segHit = (a, b, m) => hit({ fromJoints: a, toJoints: b }, m);

  // ---------- straight-line (vertical) move check ----------
  async function linearOk(fromPos, toPos, yaw, seedJ, margin) {
    const n = Math.max(1, Math.ceil(dist3(fromPos, toPos) / 0.03));
    let prev = seedJ;
    for (let i = 1; i <= n; i++) {
      const j = await ik(lerp3(fromPos, toPos, i / n), yaw, prev);
      if (!j) return false;
      if (await segHit(prev, j, margin)) return false;
      prev = j;
    }
    return true;
  }

  async function moveLinear(toPos, yaw, margins, speed = 0.9) {
    const st = await getState();
    const fromPos = st.endEffectorPose.position;
    for (const m of margins) {
      if (await linearOk(fromPos, toPos, yaw, st.joints, m)) {
        const r = await tools.moveToPose(
          { position: toPos, yaw },
          { mode: 'linear', speedScale: speed }
        );
        return !!r.ok;
      }
    }
    return false;
  }

  // ---------- route planner (A* over a grid of safe poses) ----------
  async function planPath(fromJ, goalPos, yaw, margin) {
    const goalJ = await ik(goalPos, yaw, fromJ);
    if (!goalJ) return null;
    if (!(await segHit(fromJ, goalJ, margin))) return [goalJ];

    for (const step of [0.1, 0.05]) {
      const nodes = [fromJ, goalJ];
      const nx = Math.round((0.75 - 0.2) / step);
      const ny = Math.round(1.2 / step);
      for (const z of [0.3, 0.45, 0.6, 0.8]) {
        for (let ix = 0; ix <= nx; ix++) {
          for (let iy = 0; iy <= ny; iy++) {
            const p = [0.2 + ix * step, -0.6 + iy * step, z];
            const j = await ik(p, yaw, HOME);
            if (!j) continue;
            if (await hit(j, margin)) continue;
            nodes.push(j);
          }
        }
      }

      const open = [{ i: 0, g: 0, f: jd(nodes[0], goalJ) }];
      const best = new Map([[0, 0]]);
      const prev = new Map();
      const closed = new Set();
      let checks = 0;

      while (open.length && checks < 4000) {
        open.sort((a, b) => a.f - b.f || a.i - b.i);
        const cur = open.shift();
        if (closed.has(cur.i)) continue;
        closed.add(cur.i);
        if (cur.i === 1) {
          const out = [];
          let k = 1;
          while (k !== 0) {
            out.unshift(nodes[k]);
            k = prev.get(k);
          }
          return out;
        }
        const cand = [];
        for (let k = 0; k < nodes.length; k++) {
          if (closed.has(k)) continue;
          const d = jd(nodes[cur.i], nodes[k]);
          if (d <= 1.2 || (k === 1 && d <= 2.5)) cand.push({ k, d });
        }
        cand.sort((a, b) => a.d - b.d || a.k - b.k);
        for (const { k, d } of cand.slice(0, 10)) {
          checks++;
          if (await segHit(nodes[cur.i], nodes[k], margin)) continue;
          const g = cur.g + d;
          if (!best.has(k) || g < best.get(k)) {
            best.set(k, g);
            prev.set(k, cur.i);
            open.push({ i: k, g, f: g + jd(nodes[k], goalJ) });
          }
        }
      }
    }
    return null;
  }

  async function goTo(pos, yaw) {
    const joints = (await getState()).joints;
    for (const m of [0.03, 0.015, 0.004]) {
      const path = await planPath(joints, pos, yaw, m);
      if (path) {
        for (const j of path) {
          const r = await tools.moveJoints(j, { speedScale: 0.9 });
          if (!r.ok) return false;
        }
        return true;
      }
    }
    return false;
  }

  // ---------- pick ----------
  async function pickUp() {
    for (let attempt = 0; attempt < 6; attempt++) {
      const o = (await tools.getObjectPose(objId)).data;
      if (o.held) return true;
      const yaw = gripYaw(o.yaw);
      gripYawUsed = yaw;
      const [ox, oy, oz] = o.position;
      const hover = [ox, oy, Math.max(oz + 0.2, 0.3)];

      if (!(await goTo(hover, yaw))) {
        notes.push(`attempt ${attempt}: could not reach hover`);
        continue;
      }
      const g0 = (await tools.inspectGripper()).data;
      if (g0.state !== 'open') await tools.openGripper();

      let down = false;
      for (const zoff of [0, 0.01]) {
        if (await moveLinear([ox, oy, oz + zoff], yaw, [0.01, 0.004, 0])) {
          down = true;
          break;
        }
      }
      if (!down) {
        notes.push(`attempt ${attempt}: could not descend`);
        continue;
      }

      const c = await tools.closeGripper();
      const g = (await tools.inspectGripper()).data;
      if (c.ok && g.holdingObjectId === objId) {
        if (await moveLinear(hover, yaw, [0.01, 0.004, 0])) {
          const g2 = (await tools.inspectGripper()).data;
          if (g2.holdingObjectId === objId) return true;
        }
      }
      notes.push(`attempt ${attempt}: grasp failed (${c.code})`);
      await tools.openGripper();
      await moveLinear(hover, yaw, [0.01, 0.004, 0]);
    }
    return false;
  }

  // ---------- place ----------
  async function placeDown() {
    const yaw = gripYawUsed;
    const st = await getState();
    const tcp = st.endEffectorPose.position;
    const o = (await tools.getObjectPose(objId)).data;
    const off = tcp.map((v, i) => v - o.position[i]);
    const target = [destPos[0] + off[0], destPos[1] + off[1], destPos[2] + off[2]];
    const hover = [target[0], target[1], Math.max(target[2] + 0.2, 0.3)];

    if (!(await goTo(hover, yaw))) return false;

    let down = false;
    for (const lift of [0.004, 0.012, 0.02]) {
      if (await moveLinear([target[0], target[1], target[2] + lift], yaw, [0.01, 0.004, 0], 0.9)) {
        down = true;
        break;
      }
    }
    if (!down) return false;

    const r = await tools.openGripper();
    if (!r.ok) {
      notes.push(`release failed (${r.code})`);
      return false;
    }
    await moveLinear(hover, yaw, [0.01, 0.004, 0]);
    return true;
  }

  // ---------- mission ----------
  for (let round = 0; round < 4; round++) {
    if (!(await pickUp())) continue;
    if (await placeDown()) break;
  }

  return {
    controller: 'planner-v1',
    notes,
    scenarioId: env.scenarioId,
    seed: context.seed ?? env.seed,
    missionStatus: (await tools.getMissionStatus()).data,
  };
}

export default runMission;