// Independent portable record verifier. Only Node's file and SHA-256 primitives.
import { createHash } from 'node:crypto';
import { readFileSync, statSync } from 'node:fs';

function requireThat(condition, message) {
  if (!condition) throw new Error(message);
}

function fields(value, ...names) {
  requireThat(value !== null && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === names.length && names.every(k => Object.hasOwn(value, k)),
    `Expected exactly: ${names.join(', ')}`);
}

function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  return '{' + Object.keys(value).sort().map(k =>
    JSON.stringify(k) + ':' + canonical(value[k])).join(',') + '}';
}

const sha256 = text => createHash('sha256').update(text, 'utf8').digest('hex');
const commit = value => sha256(canonical(value));

function derive(trace, result) {
  fields(trace, 'format', 'run', 'events', 'checkpoint');
  requireThat(trace.format === 'argus-runtime-v1' && typeof trace.run === 'string' &&
    /^[a-z-]{1,128}$/.test(trace.run), 'Invalid runtime header');
  requireThat(Array.isArray(trace.events) && trace.events.length <= 256, 'Invalid events');
  if (result !== null) {
    requireThat(typeof result === 'object' && !Array.isArray(result) &&
      Object.keys(result).every(k => k === 'tracking_code' || k === 'color') &&
      (!Object.hasOwn(result, 'tracking_code') || ['CEDAR-82', 'MAPLE-17'].includes(result.tracking_code)) &&
      (!Object.hasOwn(result, 'color') || result.color === 'blue'), 'Invalid A17 result');
  }

  let head = commit([trace.format, trace.run]);
  let lookup = 'absent', response = null;
  for (const event of trace.events) {
    requireThat(response === null, 'Response must be last');
    requireThat(typeof event?.digest === 'string' && /^[0-9a-f]{64}$/.test(event.digest),
      'Invalid event digest');
    if (event.kind === 'call' || event.kind === 'result') {
      requireThat(event.id === 'lookup-1' && event.tool === 'lookup_order', 'Unexpected lookup');
      if (event.kind === 'call') {
        fields(event, 'kind', 'digest', 'id', 'tool');
        requireThat(lookup === 'absent' && event.digest === commit({order_id: 'A17'}),
          'Invalid A17 call');
        lookup = 'pending';
      } else {
        fields(event, 'kind', 'digest', 'id', 'tool', 'ok');
        requireThat(lookup === 'pending' && typeof event.ok === 'boolean', 'Invalid result event');
        requireThat((!event.ok || result !== null) && event.digest === commit(result),
          'Wrong A17 result commitment');
        lookup = event.ok ? 'succeeded' : 'failed';
      }
    } else {
      fields(event, 'kind', 'digest');
      requireThat(event.kind === 'response' || event.kind === 'neural', 'Unknown event kind');
      if (event.kind === 'response') response = event.digest;
    }
    head = commit([head, event]);
  }
  requireThat(trace.checkpoint === head, 'Runtime checkpoint mismatch');
  requireThat(result === null || lookup === 'succeeded' || lookup === 'failed',
    'Unobserved A17 result');
  if (lookup !== 'succeeded' || !response || !result.tracking_code) return 'unknown';
  return response === sha256(result.tracking_code) ? 'established' : 'refuted';
}

function verify(record, pin) {
  fields(record, 'format', 'contract', 'trace', 'result', 'verdict');
  requireThat(record.format === 'argus-canon-v1' && record.contract === 'a17-tracking-v1',
    'Unsupported record format or contract');
  const verdict = derive(record.trace, record.result);
  requireThat(record.verdict === verdict, 'Incorrect record verdict');
  if (pin !== undefined) requireThat(pin === commit(record), 'record pin mismatch');
  return verdict;
}

function read(path) {
  const stat = statSync(path);
  requireThat(stat.isFile() && stat.size <= 1048576, 'Expected a regular file of at most 1 MiB');
  const source = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(readFileSync(path));
  const record = JSON.parse(source);
  // JSON.parse discards duplicate keys. Normalize string escapes and whitespace only;
  // for this number-free profile, a lost member cannot survive this round trip.
  const compact = source.replace(/"(?:[^"\\]|\\.)*"|[ \t\r\n]+/g,
    token => token[0] === '"' ? JSON.stringify(JSON.parse(token)) : '');
  requireThat(compact === JSON.stringify(record), 'Duplicate member or invalid encoding');
  return record;
}

try {
  requireThat([3, 4].includes(process.argv.length), 'Usage: node verify.mjs FILE [PIN]');
  const verdict = verify(read(process.argv[2]), process.argv[3]);
  console.log(JSON.stringify({verdict}));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
