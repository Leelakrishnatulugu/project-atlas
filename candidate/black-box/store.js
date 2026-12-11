// Browser-safe handover store for the dashboard (no Node imports).
// The Node command-line tool lives in candidate/tools/store.js.
import handover from './handover.json';

export async function listEntries() {
  return {
    ok: true,
    counts: {
      verified: handover.verifiedFacts.length,
      outdatedOrFalse: handover.outdatedOrFalse.length,
      unverified: handover.unverified.length,
      nextActions: handover.nextActions.length,
    },
    verifiedFacts: handover.verifiedFacts,
    outdatedOrFalse: handover.outdatedOrFalse,
    unverified: handover.unverified,
  };
}

export async function exportHandover() {
  return { ok: true, handover };
}