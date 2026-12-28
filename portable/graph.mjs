// Standalone contract snapshot evaluator. See docs/Graph-parity.md for the wire subset.
import {createInterface} from 'node:readline';

function requireThat(test, message) {
  if (!test) throw new Error(message);
}
const uint = x => Number.isSafeInteger(x) && x >= 0;
const id = x => typeof x === 'string' && /^[ -~]+$/.test(x) && x.trim() === x;
const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const has = Object.hasOwn;

function fields(x, keys) {
  requireThat(object(x) && Object.keys(x).length === keys.length && keys.every(k => has(x, k)),
    'unexpected object fields');
}

// Three values: true, false, undefined. Validate both operands even if one is absent.
function compare(op, a, b) {
  const nums = x => Array.isArray(x) && x.every(uint);
  const ids = x => Array.isArray(x) && x.every(id);
  const scalar = x => uint(x) || id(x);
  function apply(left, right, check) {
    requireThat((a === undefined || left(a)) && (b === undefined || right(b)), 'operand type');
    if (a !== undefined && b !== undefined) return check();
  }
  switch (op) {
    case 'eq': case 'ne':
      return apply(scalar, scalar, () => {
        requireThat(typeof a === typeof b, 'mixed equality');
        return op === 'eq' ? a === b : a !== b;
      });
    case 'lt': return apply(uint, uint, () => a < b);
    case 'le': return apply(uint, uint, () => a <= b);
    case 'sum_le': return apply(nums, uint, () => a.reduce((s, x) => s + BigInt(x), 0n) <= BigInt(b));
    case 'in': return apply(id, ids, () => b.includes(a));
    case 'subset': return apply(ids, ids, () => {
      const allowed = new Set(b);
      return a.every(x => allowed.has(x));
    });
    default: throw new Error('unsupported comparison');
  }
}

function observe({rules, known}, facts) {
  requireThat(object(known) && object(facts) && Object.keys(facts).every(k => !has(known, k)),
    'invalid evidence or constant override');
  const values = new Map(Object.entries({...known, ...facts}));
  const used = new Set();
  let leaves = 0;
  function visit(node, depth) {
    requireThat(depth <= 12, 'policy depth');
    if (Array.isArray(node)) {
      const [, op, a, b] = node;
      requireThat(++leaves <= 64 && node.length === 4 && node.every(id) && a !== b, 'bad rule');
      used.add(a).add(b);
      return compare(op, values.get(a), values.get(b));
    }
    requireThat(object(node) && Object.keys(node).length === 1, 'bad group');
    const [[op, children]] = Object.entries(node);
    requireThat(Array.isArray(children) && children.length, 'empty group');
    const states = children.map(c => visit(c, depth + 1)); // audit inactive branches too
    if (op === 'if') {
      requireThat(states.length === 3, 'if arity');
      const [condition, yes, no] = states;
      if (condition === undefined) return yes === no ? yes : undefined;
      return condition ? yes : no;
    }
    requireThat(op === 'all' || op === 'any', 'bad connective');
    const decisive = op === 'any';
    if (states.includes(decisive)) return decisive;
    if (!states.includes(undefined)) return !decisive;
  }
  const flat = Array.isArray(rules);
  if (flat) requireThat(rules.every(Array.isArray), 'expected flat conjunction');
  const result = visit(flat ? {all: rules} : rules, 0);
  for (const key of values.keys()) requireThat(used.has(key), 'unreferenced fact');
  return result;
}

function checkNode(key, row, policies) {
  requireThat(id(key) && id(row.agent) && id(row.policy) && has(policies, row.policy), 'bad identity');
  requireThat(Array.isArray(row.requires) && Array.isArray(row.links), 'bad links');
  const refs = [...row.requires, ...row.links];
  requireThat(refs.every(id) && !refs.includes(key) && new Set(refs).size === refs.length,
    'bad dependency or context');
}

// Check the entire graph, not just the selected root or visible versions. An event
// can name an as-yet unseen dependency, but the contract itself must be closed.
function closure(graph, target, declared) {
  const active = new Set(), done = new Set();
  function visit(key) {
    if (done.has(key)) return;
    requireThat(!active.has(key), 'required cycle');
    active.add(key);
    const row = graph.get(key);
    requireThat(row || !declared, 'missing declaration');
    if (row) for (const parent of row.requires) visit(parent);
    active.delete(key);
    done.add(key);
  }
  visit(target);
  const reachable = new Set(done);
  for (const key of graph.keys()) visit(key);
  return reachable;
}

function snapshot(input) {
  fields(input, ['format', 'spec', 'trace', 'at', 'known']);
  const {format, spec, trace, at, known} = input;
  requireThat(format === 'vitryc-graph-v1' && uint(at) && uint(known), 'bad format or cut');
  fields(spec, ['description', 'target', 'policies', 'requirements']);
  const {target, policies, requirements} = spec;
  requireThat(id(spec.description) && id(target) && object(policies) && object(requirements), 'bad spec');
  requireThat(Object.keys(policies).length >= 1 && Object.keys(policies).length <= 32, 'policy count');
  for (const [name, policy] of Object.entries(policies)) {
    requireThat(id(name), 'bad policy name');
    fields(policy, ['known', 'rules']);
    observe(policy, {});
  }
  const declared = new Map(Object.entries(requirements));
  requireThat(declared.size >= 1 && declared.size <= 256, 'requirement count');
  for (const [key, rule] of declared) {
    fields(rule, ['agent', 'policy', 'requires']);
    checkNode(key, {...rule, links: []}, policies);
  }
  const required = [...closure(declared, target, true)].sort();
  fields(trace, ['run', 'model', 'events']);
  requireThat(id(trace.run) && id(trace.model) && Array.isArray(trace.events) && trace.events.length <= 256,
    'bad trace');
  const all = new Map(), versions = new Set(), selected = new Map();
  for (const event of trace.events) {
    const row = {requires: [], links: [], ...event};
    fields(row, ['id', 'agent', 'at', 'seen', 'policy', 'facts', 'requires', 'links']);
    const {id: key, seen, agent, policy, requires, links} = row;
    checkNode(key, row, policies);
    requireThat(uint(row.at) && uint(seen) && seen >= row.at, 'bad event clock');
    const version = JSON.stringify([key, seen]);
    requireThat(!versions.has(version), 'duplicate version');
    versions.add(version);
    const identity = JSON.stringify([row.at, agent, policy, requires, links]);
    requireThat(!all.has(key) || all.get(key).identity === identity, 'changed event identity');
    all.set(key, {identity, requires});
    const local = observe(policies[policy], row.facts);
    if (row.at <= at && seen <= known && (!selected.has(key) || seen > selected.get(key).seen)) {
      selected.set(key, {...row, local});
    }
  }
  closure(all, target, false);
  const missing = [], missing_links = [], conflicts = [], failed = [], pending = [];
  for (const key of required) {
    const row = selected.get(key), expected = declared.get(key);
    if (!row) { missing.push(key); continue; }
    for (const field of ['agent', 'policy']) {
      if (row[field] !== expected[field]) conflicts.push(`${key}: unexpected ${field}`);
    }
    for (const p of [...expected.requires].sort()) {
      if (row.requires.includes(p)) continue;
      const link = `${key} requires ${p}`;
      if (row.links.includes(p)) conflicts.push(link + ' but recorded as context');
      else missing_links.push(link);
    }
    for (const p of [...row.requires].sort()) {
      if (!expected.requires.includes(p)) conflicts.push(`${key}: undeclared dependency ${p}`);
    }
    if (row.local === false || row.requires.some(p => selected.get(p)?.at > row.at)) failed.push(key);
    else if (row.local === undefined) pending.push(key);
  }
  const chronological = (a, b) => selected.get(a).at - selected.get(b).at; // stable ASCII tie break
  failed.sort(chronological);
  pending.sort(chronological);
  const incomplete = missing.length || missing_links.length || pending.length;
  const evidence_state = conflicts.length ? 'inconsistent' : incomplete ? 'incomplete' : 'complete';
  // A violation must be connected through visible *asserted* requirements, not just the spec.
  const linked = closure(selected, target, false);
  let status = 'unknown';
  if (!conflicts.length && failed.some(k => linked.has(k))) status = 'violation';
  else if (!failed.length && evidence_state === 'complete') status = 'clear';
  return {status, passed: status === 'clear', evidence_state, missing, missing_links, conflicts,
    failed, pending, versions: Object.fromEntries([...selected].map(([k, r]) => [k, r.seen]))};
}

let lineNumber = 0;
try {
  for await (const line of createInterface({input: process.stdin, crlfDelay: Infinity})) {
    lineNumber++;
    requireThat(Buffer.byteLength(line) <= 1048576, 'record too large');
    const input = JSON.parse(line);
    // Round trip excludes duplicate keys and alternate numeric spellings before evaluation.
    requireThat(JSON.stringify(input) === line, 'expected compact JSON.stringify encoding');
    console.log(JSON.stringify(snapshot(input)));
  }
  requireThat(lineNumber > 0, 'expected a record');
} catch (error) {
  console.error(`graph record ${lineNumber}: ${error.message}`);
  process.exitCode = 2;
}
