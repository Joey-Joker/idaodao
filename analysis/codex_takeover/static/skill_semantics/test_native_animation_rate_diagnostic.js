/* Node VM isolation only. No Frida/device/native process is contacted. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(path.join(__dirname, 'native_animation_rate_diagnostic.prepared.js'), 'utf8');
const config = JSON.parse(source.match(/const cfg = (\{[^\n]+\});/)[1]);

function sandbox(options = {}) {
  const memory = new Map(), hooks = new Map(), events = [];
  let attached = 0, detached = 0, ridReads = 0;
  function put(address, buffer) { for (let i = 0; i < buffer.length; i++) memory.set(BigInt(address) + BigInt(i), buffer[i]); }
  function bytes(address, count) {
    const result = Buffer.alloc(count);
    for (let i = 0; i < count; i++) {
      const value = memory.get(BigInt(address) + BigInt(i));
      if (value === undefined) throw new Error('Unreadable isolated byte');
      result[i] = value;
    }
    return result;
  }
  class Pointer {
    constructor(value) { this.value = BigInt(value instanceof Pointer ? value.value : value); }
    add(n) { return new Pointer(this.value + BigInt(n instanceof Pointer ? n.value : n)); }
    sub(n) { return new Pointer(this.value - BigInt(n instanceof Pointer ? n.value : n)); }
    compare(p) { return this.value < p.value ? -1 : this.value > p.value ? 1 : 0; }
    equals(p) { return this.value === p.value; }
    isNull() { return this.value === 0n; }
    toString() { return '0x' + this.value.toString(16); }
    toInt32() { return Number(BigInt.asIntN(32, this.value)); }
    readByteArray(n) { return Uint8Array.from(bytes(this.value, n)).buffer; }
    readPointer() {
      const value = bytes(this.value, 8).readBigUInt64LE();
      if (options.unstableRID && this.value === 0x81000508n && ++ridReads > 1) return new Pointer(value + 1n);
      return new Pointer(value);
    }
    readU8() { return bytes(this.value, 1).readUInt8(); }
    readU16() { return bytes(this.value, 2).readUInt16LE(); }
    readFloat() { return bytes(this.value, 4).readFloatLE(); }
    readS32() { return bytes(this.value, 4).readInt32LE(); }
    // Deliberately no write/replace/call method is available.
  }
  const P = value => new Pointer(value);
  function pointer(address, value) { const b = Buffer.alloc(8); b.writeBigUInt64LE(BigInt(value)); put(address, b); }
  function float(address, value) { const b = Buffer.alloc(4); b.writeFloatLE(value); put(address, b); }
  function integer(address, value) { const b = Buffer.alloc(4); b.writeInt32LE(value); put(address, b); }
  for (const g of config.guards) put(g.va, Buffer.from(g.bytes));
  if (options.badGuard) put(config.guards[0].va, Buffer.from([0]));
  const behavior = 0x80000000, view = 0x81000000, vtable = 0x82000000, curve = 0x83000000;
  const actualVT = options.knownClass ? 0x5656a00 : vtable;
  pointer(behavior, actualVT); pointer(actualVT + 0xb0, options.unknownGetter ? 0x401000 : 0x18de920);
  pointer(behavior + 8, 0x12345); pointer(behavior + 0x10, 0x23456);
  float(behavior + 0x1c, -.25); float(behavior + 0x30, 1.3); float(behavior + 0x34, 1); float(behavior + 0x38, 1.3);
  pointer(behavior + 0xa0, curve); pointer(behavior + 0xa8, options.badVector ? curve - 8 : curve + 16);
  integer(behavior + 0x150, 0); float(curve, .5); float(curve + 4, 2); float(curve + 8, .5); float(curve + 12, .5);
  float(view + 0x5c8, 1.25);
  if (options.knownClass) {
    pointer(behavior + 0x50, options.unknownCopy ? 0x401000 : 0x5380140);
    const signature = Buffer.alloc(2); signature.writeUInt16LE(734); put(behavior + 0x58, signature);
  }
  if (options.ownActor) {
    pointer(0x6ee5058, 0x84000000); pointer(0x84000130, view);
    pointer(view, 0x54aee18); pointer(view + 0x20, options.wrongInterface ? 0x401000 : 0x54af540);
    pointer(0x54af540 + 0xb0, 0x1ab6100);
    pointer(view + 0x508, options.wrongRID ? 0x54321 : 0x12345);
    put(view + 0xe91, Buffer.from([options.unavailable ? 1 : 0]));
  }
  if (options.originalContext) {
    const buckets = 0x85000000, node = 0x86000000, value = 0x87000000;
    const sn = options.highSN ? 0x10000000023456n : 0x23456n;
    pointer(behavior + 0x10, sn);
    pointer(view + 0x48, buckets); integer(view + 0x50, options.excessBuckets ? 65537 : 7);
    pointer(buckets + Number(sn % 7n) * 8, node);
    pointer(node, options.wrongSN ? sn + 1n : sn); pointer(node + 8, value);
    pointer(node + 0x10, options.cyclicContext ? node : 0);
    integer(value + 0x0c, 191080); integer(value + 0x10, 130);
  }
  const context = {
    Process: { arch: options.arch || 'x64',
      getModuleByName: name => { assert.equal(name, config.module); return { base: P(0x400000), size: options.size || config.module_size }; },
      findRangeByAddress: _ => ({ base: P(0x400000), size: 0x90000000, protection: 'r-x' }) },
    Interceptor: { attach: (address, callbacks) => {
      attached++;
      if (options.failAttach === attached) throw new Error('Isolated attach refusal');
      const key = address.toString(); hooks.set(key, callbacks);
      return { detach: () => { detached++; hooks.delete(key); } };
    } },
    rpc: { exports: options.ownedRpc ? { animationratestatus: () => 'existing' } : {} },
    send: value => events.push(JSON.parse(JSON.stringify(value))),
    Uint8Array, Date, Math, Number, Map, Object, Error, String
  };
  vm.runInNewContext(source, context, { timeout: 1000 });
  function call(va, method, invocation, args) { const h = hooks.get(P(va).toString()); assert.ok(h); h[method].apply(invocation, args); }
  return { P, behavior, view, memory, events, hooks, context, call, float, integer, pointer,
    counts: () => ({ attached, detached }), status: () => JSON.parse(JSON.stringify(context.rpc.exports.animationratestatus())) };
}

assert.ok(!/\b(?:NativeFunction|NativeCallback|CModule|eval)\s*\(/.test(source));
assert.ok(!/\.(?:write[A-Z]\w*|replace|protect)\s*\(/.test(source));
assert.ok(!/setInterval\s*\(|setTimeout\s*\(/.test(source));
assert.ok(!/\.context\.[a-z0-9]+\s*=|args\[\d+\]\s*=|retval\./.test(source));

{ // No sampling until the deliberate final-verification arm RPC.
  const s = sandbox(); assert.equal(s.status().installed, true); assert.equal(s.status().armed, false);
  const invocation = { threadId: 17, context: {} }, args = [s.P(s.behavior)];
  s.call(0x29fd760, 'onEnter', invocation, [args]); s.call(0x29fd760, 'onLeave', invocation, [s.P(99)]);
  assert.equal(s.events.length, 0); assert.equal(s.status().records, 0);
  s.context.rpc.exports.animationratearm();
  const before = new Map(s.memory);
  s.call(0x29fd760, 'onEnter', invocation, [args]); s.call(0x29fd760, 'onLeave', invocation, [s.P(99)]);
  assert.deepEqual(s.memory, before); assert.equal(s.events.length, 2);
  for (const record of s.events) {
    assert.equal(record.actor, null); assert.equal(record.root, null); assert.equal(record.flow, null);
    assert.equal(record.original_behavior_pointer, null); assert.equal(record.thread_id, 17);
    assert.equal(record.raw_behavior_key_10, '0x23456'); assert.equal(record.raw_keys_are_actor_or_original_definition, false);
  }
}
{ // Record post-original stored slots,not a fabricated input XMM observation.
  const s = sandbox(); s.context.rpc.exports.animationratearm();
  const invocation = { threadId: 18, context: {} }, args = [s.P(s.behavior), s.P(1)];
  const originalArgs = args.map(p => p.toString());
  s.call(0x29fdd10, 'onEnter', invocation, [args]);
  s.float(s.behavior + 0x34, 2); s.float(s.behavior + 0x38, 2.6); // Simulated original native body,not collector writes.
  const beforeLeave = new Map(s.memory);
  s.call(0x29fdd10, 'onLeave', invocation, [s.P(123)]);
  assert.deepEqual(s.memory, beforeLeave); assert.deepEqual(args.map(p => p.toString()), originalArgs);
  assert.equal(s.events[0].input_float_observed, null); assert.equal(s.events[1].slots[1], 2);
}
{ // Native call completion is observed;XMM2 argument remains explicitly unknown.
  const s = sandbox(); s.context.rpc.exports.animationratearm();
  const invocation = { threadId: 19, context: { rsi: s.P(s.behavior), rdi: s.P(s.view), r14: s.P(s.view) } };
  s.call(0x29fd8b2, 'onEnter', invocation, [[]]);
  s.call(0x29fde10, 'onEnter', invocation, [[]]);
  for (const record of s.events) {
    assert.equal(record.graph_value_observed, null); assert.equal(record.graph_receiver_actor, s.P(s.view).toString());
    assert.equal(record.graph_value_derived, Math.fround(Math.fround(1.3) * 2));
    assert.equal(record.receiver_cached_5c8, 1.25); assert.equal(record.receiver_cache_is_current_curve_graph_value, false);
  }
}
for (const options of [{ unknownGetter: true }, { badVector: true }]) {
  const s = sandbox(options); s.context.rpc.exports.animationratearm();
  s.call(0x29fd8b2, 'onEnter', { threadId: 19, context: { rsi: s.P(s.behavior), rdi: s.P(s.view) } }, [[]]);
  assert.equal(s.events[0].graph_value_derived, null);
}
for (const options of [{ badGuard: true }, { size: 123 }, { arch: 'ia32' }]) {
  const s = sandbox(options); assert.equal(s.counts().attached, 0); assert.equal(s.status().installed, false);
  assert.equal(s.context.rpc.exports.animationratearm().armed, false); assert.ok(s.status().failure);
}
{ // Partial attach failure releases only this script's two prior attachments.
  const s = sandbox({ failAttach: 3 }); assert.equal(s.status().installed, false);
  assert.equal(s.counts().detached, 2); assert.equal(s.hooks.size, 0);
}
{ // Both global and per-instance budgets apply even on very hot original methods.
  const s = sandbox(); s.context.rpc.exports.animationratearm();
  for (let i = 0; i < 1000; i++) s.call(0x29fd760, 'onEnter', { threadId: 20, context: {} }, [[s.P(s.behavior)]]);
  assert.equal(s.events.length, config.max_per_instance);
  for (let i = 1; i <= 100; i++) s.call(0x29fd760, 'onEnter', { threadId: 20, context: {} }, [[s.P(s.behavior + i * 4096)]]);
  assert.ok(s.status().instances <= config.max_instances); assert.ok(s.status().records <= config.max_records);
  s.context.rpc.exports.animationratedisarm(); const records = s.status().records;
  s.call(0x29fd760, 'onEnter', { threadId: 20, context: {} }, [[s.P(s.behavior)]]); assert.equal(s.status().records, records);
}
{ // Unexpected read/callback errors are contained and error output is capped.
  const s = sandbox(); s.context.rpc.exports.animationratearm();
  for (let i = 0; i < 50; i++) s.call(0x29fdd10, 'onEnter', { threadId: 20, context: {} }, [[s.P(s.behavior)]]);
  assert.equal(s.status().errors, config.max_errors); assert.equal(s.events.length, config.max_errors);
}
{ // Do not replace another script's already-owned diagnostic RPC name.
  const s = sandbox({ ownedRpc: true }); assert.equal(s.counts().attached, 0);
  assert.equal(s.context.rpc.exports.animationratestatus(), 'existing'); assert.equal(s.hooks.size, 0);
}
{ // Two original assignment/caller proofs permit exact own RID, never root/flow.
  const s = sandbox({ knownClass: true, ownActor: true }); s.context.rpc.exports.animationratearm();
  const before = new Map(s.memory);
  s.call(0x29fd760, 'onEnter', { threadId: 21, context: {} }, [[s.P(s.behavior)]]);
  const record = s.events[0];
  assert.equal(record.actor, '0x12345'); assert.equal(record.actor_root, s.P(s.view).toString());
  assert.equal(record.actor_identity_verified, true); assert.equal(record.runtime_class, 'CSkillAnimBehavior');
  assert.equal(record.context_sn_10, '0x23456'); assert.equal(record.context_sn_is_protocol_flow, false);
  assert.equal(record.definition_local_signature_u16, 734); assert.equal(record.definition_copy, s.P(s.behavior + 0x50).toString());
  assert.equal(record.definition_signature_is_fullskill_behavior_id, false);
  assert.equal(record.original_behavior_pointer, null); assert.equal(record.root, null); assert.equal(record.flow, null);
  assert.deepEqual(s.memory, before);
}
for (const failure of ['wrongRID', 'wrongInterface', 'unavailable', 'unstableRID']) {
  const s = sandbox({ knownClass: true, ownActor: true, [failure]: true }); s.context.rpc.exports.animationratearm();
  s.call(0x29fd760, 'onEnter', { threadId: 21, context: {} }, [[s.P(s.behavior)]]);
  assert.equal(s.events[0].actor, null, failure); assert.equal(s.events[0].actor_identity_verified, false, failure);
  assert.equal(s.events[0].root, null); assert.equal(s.events[0].flow, null);
}
{ // Actual graph receiver must match the exact own Actor, not merely its RID key.
  const s = sandbox({ knownClass: true, ownActor: true }); s.context.rpc.exports.animationratearm();
  s.float(s.view + 0x10000 + 0x5c8, 1.2);
  s.call(0x29fd8b2, 'onEnter', { threadId: 21, context: { rsi: s.P(s.behavior), rdi: s.P(s.view + 0x10000) } }, [[]]);
  assert.equal(s.events[0].actor, null); assert.equal(s.events[0].actor_identity_verified, false);
}
{ // The embedded copy is only labelled when its original data vtable matches.
  const s = sandbox({ knownClass: true, ownActor: true, unknownCopy: true }); s.context.rpc.exports.animationratearm();
  s.call(0x29fd760, 'onEnter', { threadId: 21, context: {} }, [[s.P(s.behavior)]]);
  assert.equal(s.events[0].actor_identity_verified, true); assert.equal(s.events[0].definition_local_signature_u16, null);
  assert.equal(s.events[0].definition_copy, null);
}
{ // Exact original context map relation, not low16 flow or timestamp proximity.
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true, highSN: true });
  s.context.rpc.exports.animationratearm(); const before = new Map(s.memory);
  s.call(0x29fd760, 'onEnter', { threadId: 22, context: {} }, [[s.P(s.behavior)]]);
  const record = s.events[0];
  assert.equal(record.original_behavior_id, 191080); assert.equal(record.original_behavior_level, 130);
  assert.equal(record.original_behavior_context, '0x87000000'); assert.equal(record.original_context_identity_verified, true);
  assert.equal(record.context_sn_10, '0x10000000023456'); assert.equal(record.flow, null); assert.equal(record.root, null);
  assert.equal(record.context_sn_is_protocol_flow, false); assert.deepEqual(s.memory, before);
}
for (const failure of ['wrongSN', 'cyclicContext', 'excessBuckets']) {
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true, [failure]: true,
    ...(failure === 'cyclicContext' ? { wrongSN: true } : {}) });
  s.context.rpc.exports.animationratearm();
  s.call(0x29fd760, 'onEnter', { threadId: 22, context: {} }, [[s.P(s.behavior)]]);
  assert.equal(s.events[0].actor_identity_verified, true); assert.equal(s.events[0].original_behavior_id, null);
  assert.equal(s.events[0].original_context_identity_verified, false);
}
function descriptor(s, options = {}) {
  const packet = 0x88000000, desc = 0x89000000;
  const sn = options.sn === undefined ? 0x23456n : options.sn;
  s.pointer(desc + 0x18, 0x12345); s.pointer(packet + 4, options.wrongActor ? 0x54321 : 0x12345);
  s.pointer(desc + 0xb0, sn);
  s.integer(desc + 0x88, options.skill || 19170201); s.integer(packet, options.wrongSkill ? 19120001 : options.skill || 19170201);
  s.integer(desc + 0x90, options.flow === undefined ? 73 : options.flow);
  s.integer(packet + 0x215, options.wrongFlow ? 74 : options.flow === undefined ? 73 : options.flow);
  s.integer(packet + 0x217, 0x100); s.integer(desc + 0x94, options.behavior || 191080);
  const invocation = { threadId: 23, context: {}, returnAddress: s.P(options.wrongCaller ? 0x3718c10 : 0x3718340) };
  s.call(0x3718c10, 'onEnter', invocation, [[s.P(packet), s.P(desc)]]);
  return { invocation, packet, desc, finish: () => s.call(0x3718c10, 'onLeave', invocation, [s.P(0)]) };
}
function curveSample(s) {
  s.call(0x29fd760, 'onEnter', { threadId: 24, context: {} }, [[s.P(s.behavior)]]);
  return s.events[s.events.length - 1];
}
{ // Capture original consumer tuple; join by full SN/current context with no time window.
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true, highSN: true });
  s.context.rpc.exports.animationratearm();
  const d = descriptor(s, { sn: 0x10000000023456n });
  const before = new Map(s.memory); d.finish(); assert.deepEqual(s.memory, before);
  const consumed = s.events[0]; assert.equal(consumed.kind, 'descriptor_consumed');
  assert.equal(consumed.root, 19170201); assert.equal(consumed.flow, 73);
  assert.equal(consumed.original_descriptor_association_verified, true);
  const record = curveSample(s); assert.equal(record.root, 19170201); assert.equal(record.flow, 73);
  assert.equal(record.original_behavior_id, 191080); assert.equal(record.server_paid_authority_verified, false);
  assert.equal(record.context_sn_is_protocol_flow, false); assert.notEqual(record.flow, Number(0x10000000023456n & 0xffffn));
  assert.equal(s.status().phase_bindings, 1); assert.deepEqual(s.memory, before);
}
for (const failure of ['wrongCaller', 'wrongActor', 'wrongSkill', 'wrongFlow']) {
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true }); s.context.rpc.exports.animationratearm();
  descriptor(s, { [failure]: true }).finish();
  const record = curveSample(s); assert.equal(record.root, null, failure); assert.equal(record.flow, null, failure);
  assert.equal(s.status().phase_bindings, 0);
}
{ // A consumed descriptor without actual matching context cannot bind an animation.
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true, wrongSN: true }); s.context.rpc.exports.animationratearm();
  descriptor(s).finish(); assert.equal(s.status().phase_bindings, 0);
  assert.equal(curveSample(s).root, null);
}
{ // Original input tuple changing across the real call is rejected, not repaired.
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true }); s.context.rpc.exports.animationratearm();
  const d = descriptor(s); s.integer(d.desc + 0x90, 74); s.integer(d.packet + 0x215, 74); d.finish();
  assert.equal(s.status().phase_bindings, 0); assert.equal(curveSample(s).flow, null);
}
{ // Exact key reuse with conflicting request flow is tombstoned until explicit reset.
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true }); s.context.rpc.exports.animationratearm();
  descriptor(s).finish(); assert.equal(curveSample(s).flow, 73);
  descriptor(s, { flow: 74 }).finish(); assert.equal(curveSample(s).flow, null);
  descriptor(s).finish(); assert.equal(curveSample(s).flow, null);
  s.context.rpc.exports.animationratearm(); assert.equal(s.status().phase_bindings, 0);
  descriptor(s, { flow: 74 }).finish(); assert.equal(curveSample(s).flow, 74);
}
{ // Same RID/SN with replaced context or changed actual behavior never borrows old root/flow.
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true }); s.context.rpc.exports.animationratearm();
  descriptor(s).finish(); s.pointer(0x86000008, 0x87001000); s.integer(0x8700100c, 191080); s.integer(0x87001010, 130);
  assert.equal(curveSample(s).root, null);
  s.pointer(0x86000008, 0x87000000); s.integer(0x8700000c, 191200);
  assert.equal(curveSample(s).root, null);
  descriptor(s, { behavior: 191200 }).finish(); assert.equal(curveSample(s).root, 19170201);
}
{ // Descriptor sampling has its own strict cap even when rejected before emitting.
  const s = sandbox({ knownClass: true, ownActor: true, originalContext: true }); s.context.rpc.exports.animationratearm();
  for (let n = 0; n < 100; n++) descriptor(s, { wrongCaller: true }).finish();
  assert.equal(s.status().phase_observations, config.max_instances); assert.equal(s.status().phase_bindings, 0);
  assert.equal(s.events.length, 0);
}
console.log('native animation diagnostic: 34 isolated source/guard/identity/exact-descriptor/lifecycle/read-only cases passed; no Frida or live process');
