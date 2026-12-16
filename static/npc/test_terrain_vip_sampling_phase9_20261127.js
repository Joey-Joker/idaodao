// Real terrain_bridge.js with read-only position memory and a spy VIP observer.
// This checks JavaScript adapter boundaries, not live Frida/Winsock/game/VIP state.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '..', '..');
const bridgePath = path.join(__dirname, 'terrain_bridge.js');
const bridge = fs.readFileSync(bridgePath, 'utf8');
const receivedHook = fs.readFileSync(process.argv[2] && process.argv[2] !== '-' ? process.argv[2] : 0, 'utf8');
const hook = receivedHook.replace(/\r\n?/g, '\n');
const passed = [], failed = [];
let assertionCalls = 0;
const check = new Proxy(assert, {
  apply(target, receiver, args) { assertionCalls++; return Reflect.apply(target, receiver, args); },
  get(target, name) {
    const method = Reflect.get(target, name);
    return typeof method === 'function' ? (...args) => {
      assertionCalls++; return Reflect.apply(method, target, args);
    } : method;
  },
});
const plain = value => JSON.parse(JSON.stringify(value));
const sha = value => crypto.createHash('sha256').update(value).digest('hex');
const defaultActor = '281475032260659';
function test(name, body) {
  try { body(); passed.push(name); }
  catch (error) { failed.push({name, error: String(error), stack: String(error.stack).split('\n').slice(0, 5)}); }
}
function fixture({base = 0x400000n, actor = defaultActor, actorRoot = 0x20000n,
  observerPresent = true, installError = null} = {}) {
  const memory = new Map(), denied = new Set(), messages = [], receivers = {};
  const queryCalls = [], attached = [], endpointCalls = [], nativeCalls = [], readerCalls = [];
  const world = 0x10000n, secondary = 0x30000n, view = 0x40000n;
  const viewVt = 0x50000n, physics = 0x60000n, provider = 0x70000n;
  let now = 1000;
  const at = va => base + BigInt(va - 0x400000);
  const write = (p, bytes) => { for (let i = 0; i < bytes.length; i++) memory.set(p + BigInt(i), bytes[i]); };
  const u64 = (p, value) => { const bytes = Buffer.alloc(8); bytes.writeBigUInt64LE(BigInt(value)); write(p, bytes); };
  const float = (p, value) => { const bytes = Buffer.alloc(4); bytes.writeFloatLE(value); write(p, bytes); };
  const read = (p, size) => Buffer.from(Array.from({length: size}, (_, i) => memory.get(p + BigInt(i)) ?? 0));
  class Pointer {
    constructor(value) { this.value = BigInt(value); }
    add(n) { return new Pointer(this.value + BigInt(n)); }
    equals(other) { return this.value === other.value; }
    isNull() { return this.value === 0n; }
    toString() { return '0x' + this.value.toString(16); }
    readPointer() { return new Pointer(this.readU64()); }
    readU64() { return read(this.value, 8).readBigUInt64LE(); }
    readU32() { return read(this.value, 4).readUInt32LE(); }
    readS32() { return read(this.value, 4).readInt32LE(); }
    readU8() { return read(this.value, 1)[0]; }
    readFloat() { return read(this.value, 4).readFloatLE(); }
    readByteArray(size) { return Uint8Array.from(read(this.value, size)).buffer; }
  }
  for (const [va, hex] of [
    [0x1a8e7d0, '488bc1488b89600500004885c9750948'], [0x182d240, '488b810001000048059c000000c3cccc'],
    [0x1ab6100, '488b81e8040000c3cccccccccccccccc'], [0x1ab5e10, '8b81bc050000c3'], [0x1ab5f40, '488d81bc050000c3'],
  ]) write(at(va), Buffer.from(hex, 'hex'));
  u64(at(0x6ee5058), world); u64(world + 0x130n, actorRoot);
  u64(actorRoot, at(0x54aee18)); u64(actorRoot + 0x508n, actor);
  u64(actorRoot + 0x20n, secondary); u64(secondary + 0xe8n, at(0x1a8e7d0));
  u64(secondary + 0xb0n, at(0x1ab6100)); u64(secondary + 0xf0n, at(0x1ab5e10));
  u64(secondary + 0xf8n, at(0x1ab5f40)); u64(actorRoot + 0x578n, view);
  u64(view, viewVt); u64(viewVt + 0x1e8n, at(0x182d240)); u64(view + 0x100n, physics);
  float(physics + 0x9cn, 1000.5); float(physics + 0xa0n, 2000.5); float(physics + 0xa4n, 1000.5);
  u64(at(0x67ef350), provider);
  const spy = {installs: [], samples: [], invalidations: 0, proof: null, active: false};
  const observer = {
    install(io, receivedBase) {
      spy.installs.push({io, base: receivedBase});
      if (installError) throw Error(installError);
      spy.active = true;
      return {invalidate() { spy.invalidations++; spy.proof = null; }};
    },
    sample(io, receivedBase, receivedRoot, receivedActor) {
      const value = spy.active && spy.proof !== null
        ? {known: true, value: spy.proof, reason: 'spy fixture observed value', bytes: 12, actor: receivedActor, endpoint: null}
        : {known: false, value: null, reason: 'spy fixture observation unavailable', bytes: 0, actor: receivedActor, endpoint: null};
      spy.samples.push({io, base: receivedBase, root: receivedRoot, actor: receivedActor, returned: value});
      return value;
    },
  };
  const sandbox = {
    Process: {id: 4242, pageSize: 4096, getModuleByName(name) {
      assert.equal(name, 'WuXia_Client_dx12.exe'); return {base: new Pointer(base)};
    }}, Date: {now: () => now}, ptr: value => new Pointer(value),
    Memory: {queryProtection(pointer) { queryCalls.push(pointer.value); return denied.has(pointer.value) ? '---' : 'r--'; }},
    Interceptor: {attach(pointer, callbacks) {
      const handle = {detaches: 0, detach() { this.detaches++; }};
      attached.push({pointer, callbacks, handle}); return handle;
    }},
    NativeFunction: function(...args) { nativeCalls.push(args); throw Error('VIP bridge sampling must not call NativeFunction'); },
    send: value => messages.push(value), recv: (kind, callback) => { receivers[kind] = callback; },
    __offlineNativeEndpointProof: socket => { endpointCalls.push(socket); return null; },
  };
  for (const name of ['water', 'battle', 'disguise']) {
    const apiName = '__offlineStatus' + name[0].toUpperCase() + name.slice(1) + 'Reader';
    sandbox[apiName] = {sample(io, receivedBase, receivedRoot, receivedActor) {
      readerCalls.push({name, io, base: receivedBase, root: receivedRoot, actor: receivedActor});
      return {known: true, value: false, reason: 'non-VIP fixture', bytes: 1,
        ...(name === 'disguise' ? {encoded_byte: 0xdb} : {})};
    }};
  }
  if (observerPresent) sandbox.__offlineStatusVipObserver = observer;
  vm.createContext(sandbox); vm.runInContext(bridge, sandbox, {timeout: 1000, filename: bridgePath});
  const context = {scene: 'a'.repeat(32), actor, map_id: 10034};
  const receive = payload => receivers.npc_scene_context({payload});
  receive(context);
  return {base, actorRoot, actor, sandbox, spy, messages, memory, denied, attached, nativeCalls, queryCalls, endpointCalls, readerCalls,
    at, write, u64, context, receive, sample: () => sandbox.__offlineNpcTerrainPlacementSample(),
    seed: value => { assert.equal(typeof value, 'boolean'); spy.proof = value; },
    advance: ms => { now += ms; }, tick: () => sandbox.__offlineNpcTerrainTick()};
}

test('startup installs the spy once with exact adapter fields and ASLR base', () => {
  const f = fixture({base: 0x140000000n}); check.equal(f.spy.installs.length, 1);
  const {io, base} = f.spy.installs[0]; check.equal(base, 0x140000000n); check.equal(io.pid, 4242);
  check.deepEqual(Object.keys(io).sort(), ['attach', 'emit', 'getEndpoint', 'now', 'pid', 'read', 'readable']);
  check.equal(f.spy.invalidations, 0); f.sample(); f.sample(); check.equal(f.spy.installs.length, 1);
});
test('install read and now adapters return current byte and wall-clock data', () => {
  const f = fixture(), io = f.spy.installs[0].io, p = 0x88020n;
  f.write(p, [0xab, 0xcd, 0xef]); const before = Array.from(f.memory);
  check.deepEqual(Array.from(io.read(p, 3)), [0xab, 0xcd, 0xef]); check.equal(io.now(), 1000);
  f.advance(7); check.equal(io.now(), 1007); check.deepEqual(Array.from(f.memory), before);
});
test('install readable adapter checks every covered page and denies unreadable pages', () => {
  const f = fixture(), io = f.spy.installs[0].io;
  check.equal(io.readable(0x88fffn, 2), true); check.deepEqual(f.queryCalls, [0x88000n, 0x89000n]);
  f.denied.add(0x89000n); f.queryCalls.length = 0;
  check.equal(io.readable(0x88fffn, 2), false); check.deepEqual(f.queryCalls, [0x88000n, 0x89000n]);
});
test('install attach adapter forwards callback identity and the Frida invocation receiver', () => {
  const f = fixture(), io = f.spy.installs[0].io, seen = [], callbacks = {
    onEnter(value) { seen.push({receiver: this, value}); }, onLeave(value) { seen.push({receiver: this, value}); },
  };
  const handle = io.attach(0x140123456n, callbacks), row = f.attached[0], invocation = {lastError: 10035};
  check.equal(row.pointer.value, 0x140123456n); check.strictEqual(row.callbacks, callbacks); check.strictEqual(handle, row.handle);
  row.callbacks.onEnter.call(invocation, 'enter'); row.callbacks.onLeave.call(invocation, 'leave');
  check.strictEqual(seen[0].receiver, invocation); check.strictEqual(seen[1].receiver, invocation);
  check.equal(invocation.lastError, 10035); check.equal(f.nativeCalls.length, 0);
});
test('install getEndpoint uses the current read-only getter and preserves null', () => {
  const f = fixture(), io = f.spy.installs[0].io;
  check.equal(io.getEndpoint('0x1234'), null); check.deepEqual(f.endpointCalls, ['0x1234']);
  const proof = {pid: 4242, sequence: 2, socket: '0x1234', host: '127.0.0.1', port: 60123, server_port: 61234};
  f.sandbox.__offlineNativeEndpointProof = socket => { f.endpointCalls.push(socket); return proof; };
  check.strictEqual(io.getEndpoint('0x1234'), proof); check.deepEqual(f.endpointCalls, ['0x1234', '0x1234']);
  check.equal(proof.vip_ready, undefined); check.equal(f.nativeCalls.length, 0);
});
test('install emit adapter forwards the original event without inventing ready fields', () => {
  const f = fixture(), io = f.spy.installs[0].io, event = {kind: 'spy_observer_event', fixture: true};
  const count = f.messages.length; io.emit(event); check.equal(f.messages.length, count + 1);
  check.strictEqual(f.messages.at(-1), event); check.deepEqual(event, {kind: 'spy_observer_event', fixture: true});
});
test('sample receives exact BigInt base and root and the full unsigned 64-bit RID string', () => {
  const actor = '18446744073709551613', f = fixture({base: 0x140000000n, actorRoot: 0x230000000n, actor});
  const result = f.sample(), call = f.spy.samples[0]; check.notEqual(result, null);
  check.equal(call.base, 0x140000000n); check.equal(call.root, 0x230000000n); check.equal(call.actor, actor);
  check.equal(typeof call.base, 'bigint'); check.equal(typeof call.root, 'bigint'); check.equal(typeof call.actor, 'string');
  check.deepEqual(Object.keys(call.io).sort(), ['now', 'read', 'readable']);
  check.strictEqual(call.io, f.readerCalls.find(row => row.name === 'battle').io);
  check.strictEqual(call.io, f.readerCalls.find(row => row.name === 'disguise').io);
  check.strictEqual(result.native_status.vip, call.returned);
});
test('known false observation stays unknown and never becomes boolean false', () => {
  const f = fixture(), result = f.sample(); check.notEqual(result, null);
  check.equal(result.native_status.vip.known, false); check.equal(result.native_status.vip.value, null);
  check.equal(result.native_status.vip.reason, 'spy fixture observation unavailable');
  check.deepEqual(plain(result.position), [1000, 2000, 500, 0]);
});
test('an explicitly known false VIP value remains known false', () => {
  const f = fixture(); f.seed(false); const result = f.sample();
  check.equal(result.native_status.vip.known, true); check.equal(result.native_status.vip.value, false);
});
test('VIP is sampled freshly inside the existing water cache window', () => {
  const f = fixture(); f.seed(true); check.equal(f.sample().native_status.vip.value, true);
  f.advance(1); f.spy.proof = null; const result = f.sample();
  check.equal(result.native_status.vip.known, false); check.equal(result.native_status.vip.value, null);
  check.equal(f.spy.samples.length, 2); check.equal(f.readerCalls.filter(row => row.name === 'water').length, 1);
  check.notStrictEqual(f.spy.samples[0].io, f.spy.samples[1].io);
});
test('invalid scene contexts clear the spy proof and stop further sampling', () => {
  for (const change of [{actor: '0'}, {actor: 123}, {map_id: 0}, {scene: ''}]) {
    const f = fixture(); f.seed(true); f.sample(); const count = f.spy.samples.length;
    f.receive({...f.context, ...change}); check.equal(f.spy.invalidations, 1); check.equal(f.spy.proof, null);
    check.equal(f.sample(), null); check.equal(f.spy.samples.length, count);
    check.equal(f.messages.at(-1).kind, 'npc_scene_context_rejected');
  }
});
test('null scene context invalidates without a rejection and recovery needs new proof', () => {
  const f = fixture(); f.seed(true); f.sample(); const count = f.messages.length;
  f.receive(null); check.equal(f.spy.invalidations, 1); check.equal(f.spy.proof, null); check.equal(f.messages.length, count);
  check.equal(f.sample(), null); f.receive(f.context); const result = f.sample();
  check.equal(result.native_status.vip.known, false); check.equal(result.native_status.vip.value, null);
});
test('accepted actor changes invalidate before the next full-RID sample', () => {
  const f = fixture(), actor = '18446744073709551614'; f.seed(true); f.sample();
  f.u64(f.actorRoot + 0x508n, actor); f.receive({...f.context, actor});
  check.equal(f.spy.invalidations, 1); check.equal(f.spy.proof, null);
  const result = f.sample(); check.notEqual(result, null); check.equal(f.spy.samples.at(-1).actor, actor);
  check.equal(result.native_status.vip.known, false); check.equal(result.native_status.vip.value, null);
});
test('a raw actor RID mismatch blocks sampling until an accepted matching context invalidates proof', () => {
  const f = fixture(), actor = '281475032260660'; f.seed(true); f.sample(); const count = f.spy.samples.length;
  f.u64(f.actorRoot + 0x508n, actor); check.equal(f.sample(), null); check.equal(f.spy.samples.length, count);
  f.receive({...f.context, actor}); check.equal(f.spy.invalidations, 1); check.equal(f.spy.proof, null);
  check.equal(f.sample().native_status.vip.known, false);
});
test('same-actor scene and map changes do not invalidate a connection-scoped fixture proof', () => {
  const f = fixture(); f.seed(true); f.receive({...f.context, scene: 'b'.repeat(32), map_id: 10001});
  check.equal(f.spy.invalidations, 0); const result = f.sample();
  check.equal(result.scene, 'b'.repeat(32)); check.equal(result.map_id, 10001); check.equal(result.native_status.vip.value, true);
});
test('optional observer installation failure preserves real position and other statuses', () => {
  const f = fixture({installError: 'fixture install failure ' + 'x'.repeat(150)}), result = f.sample();
  check.notEqual(result, null); check.deepEqual(plain(result.position), [1000, 2000, 500, 0]);
  check.equal(result.native_status.water.known, true); check.equal(result.native_status.battle.known, true);
  check.equal(result.native_status.disguise.known, true); check.equal(result.native_status.vip.known, false);
  check.equal(result.native_status.vip.value, null);
  const error = f.messages.find(row => row.kind === 'npc_vip_observer_unavailable'); check.notEqual(error, undefined);
  check.equal(error.reason.length, 128); f.receive(null); check.equal(f.spy.invalidations, 0);
});
test('optional observer absence retains the existing status shape and position', () => {
  const f = fixture({observerPresent: false}), result = f.sample(); check.notEqual(result, null);
  check.deepEqual(Object.keys(result.native_status).sort(), ['battle', 'disguise', 'water']);
  check.equal(f.spy.installs.length, 0); check.equal(f.spy.samples.length, 0);
});
test('VIP adapter installation and normal placement sampling never call NativeFunction or write memory', () => {
  const f = fixture(), before = Array.from(f.memory); f.seed(true); f.sample(); f.tick();
  check.equal(f.nativeCalls.length, 0); check.deepEqual(Array.from(f.memory), before);
});
test('actual Python build_hook concatenates the observer before bridge startup exactly once', () => {
  check(hook.length > 0, 'Provide actual npc_terrain.build_hook() UTF-8 output on stdin or as a file');
  const parts = [
    'static/learning/status_water_reader.js', 'static/learning/status_battle_reader.js',
    'static/learning/status_disguise_reader.js', 'static/learning/status_vip_observer_20261127.js',
    'static/learning/youyu_follow_mode_reader.js', 'static/world_mobs/world_mob_name_bridge.js', 'static/npc/terrain_bridge.js',
  ];
  let offset = 0;
  for (const relative of parts) {
    // Match Python Path.read_text universal-newline decoding in build_hook.
    const part = fs.readFileSync(path.join(root, relative), 'utf8').replace(/\r\n?/g, '\n');
    check(hook.slice(offset, offset + part.length) === part, 'Wrong build_hook part order/content: ' + relative);
    check.equal(hook[offset + part.length], '\n'); offset += part.length + 1;
  }
  const declaration = 'g.__offlineStatusVipObserver=api;';
  check.equal(hook.split(declaration).length - 1, 1);
  check(hook.indexOf(declaration) < hook.indexOf('const vipObserver=globalThis.__offlineStatusVipObserver;'));
  check.doesNotThrow(() => new vm.Script(hook, {filename: 'actual_npc_terrain_build_hook.js'}));
});
console.log(JSON.stringify({schema: 'terrain-vip-sampling-phase9-node-vm-v1',
  received_hook_bytes: Buffer.byteLength(receivedHook), received_hook_sha256: sha(receivedHook),
  hook_normalization: 'CRLF and CR to LF, matching Python Path.read_text; received hash is separate',
  hook_bytes: Buffer.byteLength(hook), hook_sha256: sha(hook), bridge_sha256: sha(bridge),
  case_count: passed.length + failed.length, passed_count: passed.length, failed_count: failed.length,
  contract_assertion_calls: assertionCalls, assertion_count_scope: 'dynamic contract check calls; fixture assertions excluded',
  fixture_scope: 'actual terrain_bridge.js and actual Python build_hook ordering; spy VIP observer and synthetic read-only memory; no live Frida/Winsock/game/VIP observation',
  passed, failed}));
if (failed.length) process.exitCode = 1;
