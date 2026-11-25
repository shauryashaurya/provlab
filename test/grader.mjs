// Grader rules: row order and column order are free, but a column must stay one column
import { compare } from '../src/lib/lab.js';
const t = (cols, rows) => ({ cols, rows });
const ref = t(['from', 'to'], [['raw', 'clean'], ['clean', 'report']]);
const cases = [
  ['same rows', t(['a', 'b'], [['raw', 'clean'], ['clean', 'report']]), true],
  ['rows reordered', t(['a', 'b'], [['clean', 'report'], ['raw', 'clean']]), true],
  ['columns swapped consistently', t(['b', 'a'], [['clean', 'raw'], ['report', 'clean']]), true],
  ['one edge reversed', t(['a', 'b'], [['clean', 'raw'], ['clean', 'report']]), false],
  ['missing row', t(['a', 'b'], [['raw', 'clean']]), false],
  ['extra column', t(['a', 'b', 'c'], [['raw', 'clean', 'x'], ['clean', 'report', 'x']]), false],
];
let failed = 0;
for (const [name, mine, want] of cases) {
  const got = compare(mine, ref).ok;
  if (got !== want) failed++;
  console.log(`${got === want ? 'ok  ' : 'FAIL'} ${name}: graded ${got}, expected ${want}`);
}
if (failed) process.exit(1);
