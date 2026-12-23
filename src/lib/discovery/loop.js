// Interpret just this loop grammar. The editor never evaluates Python or JS.
import { prefix } from './graph.js';
export const loopExample = 'for x in xs:\n    rate = base + tax\n    out.append(x * rate)';
export const invariantQuery = prefix + `SELECT ?expression WHERE {
  ?loop d:body ?expression ; d:writes ?variable .
  FILTER NOT EXISTS { ?expression d:reads ?variable }
}`;

export function loop(source, xs, base, tax) {
  if (source.length > 512 || !Array.isArray(xs) || xs.length > 64 ||
    ![...xs, base, tax].every(x => Number.isInteger(x) && Math.abs(x) <= 10000)) {
    throw Error('Use at most 64 rows and whole numbers from −10000 to 10000.');
  }
  const match = /^for x in xs:\n    rate = (base|tax|x) (\+|\*|\/\/) (base|tax|x)\n    out\.append\(x \* rate\)$/.exec(source.trim());
  if (!match) throw Error('Keep the three lines and four-space indentation. Change the two operands and the operator in the rate assignment.');
  const [, a, op, b] = match;
  const formula = [a, op, b].join(' ');
  const graph = prefix + 'd:loop d:body d:rate ; d:writes d:x .\nd:rate d:reads d:' + a +
    ', d:' + b + ' ; d:operator "' + op + '" .';
  const invariant = a !== 'x' && b !== 'x';
  const total = op !== '//' || (b !== 'x' && ({ base, tax })[b] !== 0);
  function run(move) {
    let evaluations = 0;
    const out = [];
    function evaluate(x) {
      evaluations++;
      const variables = { x, base, tax };
      const left = variables[a], right = variables[b];
      if (op === '//' && right === 0) throw Error('ZeroDivisionError');
      return op === '+' ? left + right : op === '*' ? left * right : Math.floor(left / right);
    }
    try {
      const saved = move ? evaluate(undefined) : undefined;
      for (const x of xs) out.push(x * (move ? saved : evaluate(x)));
      return { out, evaluations, error: null };
    } catch (e) { return { out, evaluations, error: e.message }; }
  }
  const original = run(false), moved = invariant ? run(true) : null;
  return { source, graph, xs, base, tax, formula, invariant, total, original, moved,
    candidate: invariant && total ? 'rate = ' + formula + '\nfor x in xs:\n    out.append(x * rate)' : source,
    equal: moved && moved.error === original.error && JSON.stringify(moved.out) === JSON.stringify(original.out) };
}
