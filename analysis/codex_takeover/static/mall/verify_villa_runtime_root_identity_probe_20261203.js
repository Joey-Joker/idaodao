// 探针传输语义检查；全部Process、内存与时钟为显式Node VM夹具。
'use strict';
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const crypto = require('crypto'), path = require('path');
const sourcePath = path.join(__dirname, 'villa_runtime_root_identity_20261203.js');
const source = fs.readFileSync(sourcePath, 'utf8');
const rows = [{address: 0x2e21d20, size: 2, expected_hex: '7412'},
              {address: 0x2e21f20, size: 2, expected_hex: '488b'}];
function fixture(mode) {
  let now = 0, tick = null, cleared = false, unreadable = false;
  const events = [], memory = new Map(rows.map(row => [row.address, row.expected_hex]));
  const context = {
    Process: {getModuleByName(name) {
      assert.equal(name, 'WuXia_Client_dx12.exe');
      return {name, base: {toString: () => '0x140000000', add(offset) {
        return {readByteArray(size) {
          if (unreadable) throw Error('explicit unreadable page fixture');
          const raw = Buffer.from(memory.get(offset + 0x400000), 'hex');
          assert.equal(size, raw.length);
          return Uint8Array.from(raw).buffer;
        }};
      }}};
    }},
    VILLA_RUNTIME_ROOT_FUNCTIONS: rows, Date: {now: () => now},
    setInterval(fn, delay) {assert.equal(delay, 500); tick = fn; return 1;},
    clearInterval(id) {assert.equal(id, 1); cleared = true;},
    send(event) {events.push(JSON.parse(JSON.stringify(event)));}
  };
  vm.runInNewContext(source, context, {timeout: 1000});
  if (mode === 'wait_then_match') {
    memory.set(rows[0].address, '0000'); now = 500; tick(); assert.equal(events.length, 1);
    assert.equal(events[0].kind, 'villa_runtime_root_identity_sample');
    memory.set(rows[0].address, '7412'); now = 1000; tick();
    assert.equal(events.length, 2); assert.equal(events[1].all_historical_equal, true);
    assert.equal(events[1].kind, 'villa_runtime_root_identity');
    assert.equal(events[1].read_only, true); assert.equal(events[1].functions.length, 2);
  } else if (mode === 'mismatch_timeout') {
    memory.set(rows[0].address, 'eb12'); now = 90000; tick();
    assert.equal(events.length, 1); assert.equal(events[0].all_historical_equal, false);
    assert.equal(events[0].functions[0].observed_hex, 'eb12');
  } else {
    unreadable = true; now = 500; tick(); assert.equal(events.length, 0);
    now = 90000; tick(); assert.equal(events.length, 1);
    assert.equal(events[0].all_historical_equal, false);
    assert(events[0].error.includes('explicit unreadable'));
  }
  assert(cleared);
  return {case: mode, passed: true};
}
const cases = ['wait_then_match', 'mismatch_timeout', 'read_error_timeout'].map(fixture);
const report = {schema: 'villa-runtime-root-identity-probe-check-v1', as_of: '2026-12-03',
  source: sourcePath, source_sha256: crypto.createHash('sha256').update(source).digest('hex'),
  cases, scope: 'Node VM with Process/memory/timer fixtures only; not Frida or current-game evidence',
  actual_game_started: false, runtime_identity_observed: false};
const output = path.join(__dirname, 'villa_runtime_root_identity_probe_check_20261203.json');
fs.writeFileSync(output, JSON.stringify(report, null, 2) + String.fromCharCode(10));
assert.deepStrictEqual(JSON.parse(fs.readFileSync(output, 'utf8')), report);
console.log(JSON.stringify({report: output, cases: cases.length, passed: true}));
