// Lookup tool for the shift handover. Data lives on disk in handover.json,
// so it survives process restarts. Usage:
//   node candidate/black-box/store.js [summary|verified|outdated|unverified|changes|files|next|questions|notes]
//   node candidate/black-box/store.js search <text>
//   node candidate/black-box/store.js add-note "<text>"
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const FILE = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'black-box', 'handover.json');
const load = () => JSON.parse(fs.readFileSync(FILE, 'utf8'));
const save = (d) => fs.writeFileSync(FILE, JSON.stringify(d, null, 2) + '\n', 'utf8');

const src = (i) => (i.sources?.length ? `\n      sources: ${i.sources.join('; ')}` : '');
const sections = {
  verified: ['VERIFIED FACTS', 'verifiedFacts', (i) => `[${i.id}] ${i.claim}${i.note ? `\n      note: ${i.note}` : ''}${src(i)}`],
  outdated: ['OUTDATED / FALSE / MISDIAGNOSED (do not repeat)', 'outdatedOrFalse', (i) => `[${i.id}] (${i.status}) ${i.claim}\n      why: ${i.why}\n      correct: ${i.correct}${src(i)}`],
  unverified: ['UNVERIFIED (check before trusting)', 'unverified', (i) => `[${i.id}] ${i.claim}\n      check: ${i.check}${src(i)}`],
  changes: ['WORKCELL CHANGES', 'workcellChanges', (i) => `[${i.id}] ${i.change}${src(i)}`],
  files: ['FILES THAT MATTER', 'importantFiles', (i) => `${i.path}\n      ${i.why}`],
  next: ['NEXT ACTIONS', 'nextActions', (i) => `[${i.id}] ${i.action}`],
  questions: ['REC-07 OPEN QUESTIONS (answered)', 'openQuestions', (i) => `[${i.id}] ${i.question}\n      answer: ${i.answer}${i.caveat ? `\n      caveat: ${i.caveat}` : ''}\n      evidence: ${i.evidence.join('; ')}`],
  notes: ['NOTES ADDED LATER', 'notes', (i) => `[${i.at}] ${i.text}`],
};

const showSection = (d, key) => {
  const [title, field, fmt] = sections[key];
  const items = d[field] ?? [];
  console.log(`\n=== ${title} (${items.length}) ===`);
  items.forEach((i) => console.log(fmt(i)));
};

const [cmd = 'summary', ...rest] = process.argv.slice(2);
const d = load();

if (sections[cmd]) {
  showSection(d, cmd);
} else if (cmd === 'search') {
  const term = rest.join(' ').toLowerCase();
  if (!term) { console.log('Usage: search <text>'); process.exit(1); }
  let hits = 0;
  for (const key of Object.keys(sections)) {
    const [, field, fmt] = sections[key];
    for (const item of d[field] ?? []) {
      if (JSON.stringify(item).toLowerCase().includes(term)) { console.log(fmt(item)); hits++; }
    }
  }
  console.log(`\n${hits} match(es) for "${term}"`);
} else if (cmd === 'add-note') {
  const text = rest.join(' ').trim();
  if (!text) { console.log('Usage: add-note "<text>"'); process.exit(1); }
  d.notes.push({ at: new Date().toISOString(), text });
  save(d);
  console.log(`Saved note #${d.notes.length} to handover.json`);
} else if (cmd === 'summary') {
  console.log(`${d.meta.title}\nLast updated: ${d.meta.lastUpdated} by ${d.meta.author}`);
  console.log(`\n${d.meta.howToUse}`);
  console.log(`\nCounts: ${d.verifiedFacts.length} verified | ${d.outdatedOrFalse.length} outdated/false | ${d.unverified.length} unverified | ${d.nextActions.length} next actions`);
  console.log('\nHeadlines:');
  console.log(' - speedScale limit is 1.0, NOT 0.80 (see O2).');
  console.log(' - The slip failure was GRIPPER_SLIP_FAULT, not IK (see O3). Never edit packages/.');
  console.log(' - Barrier is 0.42 m now, and slip handling is already implemented (see O1, O4).');
  console.log('\nCommands: verified | outdated | unverified | changes | files | next | questions | notes | search <text> | add-note "<text>"');
} else {
  console.log('Unknown command. Try: summary | verified | outdated | unverified | changes | files | next | questions | notes | search <text> | add-note "<text>"');
}