'use strict';

// Real connect_hook output only; all Frida/Winsock objects below are boundary fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const receivedHook = fs.readFileSync(process.argv[2] && process.argv[2] !== '-' ? process.argv[2] : 0, 'utf8');
const hook = receivedHook.replace(/\r\n?/g, '\n');
const targetPort = process.argv[3] === undefined ? 61234 : Number(process.argv[3]);
assert(Number.isInteger(targetPort) && targetPort >= 1 && targetPort <= 65535);
const passed = [], failed = [];
const generationObservations = [];
let contractAssertionCalls = 0;
const check = new Proxy(assert, {
  apply(target, receiver, args) { contractAssertionCalls++; return Reflect.apply(target, receiver, args); },
  get(target, name) {
    const method = Reflect.get(target, name);
    return typeof method === 'function' ? (...args) => {
      contractAssertionCalls++;
      return Reflect.apply(method, target, args);
    } : method;
  },
});
const plain = value => JSON.parse(JSON.stringify(value));
const fields = value => Object.fromEntries(
  ['pid', 'sequence', 'socket', 'host', 'port', 'server_port'].map(key => [key, value[key]])
);
function test(name, body) {
  try { body(); passed.push(name); }
  catch (error) { failed.push({name, error: String(error), stack: String(error.stack).split('\n').slice(0, 5)}); }
}
function runtime({missing = [], pid = 4242} = {}) {
  const hooks = {}, messages = [], localCalls = [], peerCalls = [];
  let receiver = null, arms = 0, allocations = 0, attachments = 0, current = null;
  const state = {
    local: {ip: '127.0.0.1', port: 60123}, peer: {ip: '127.0.0.1', port: targetPort},
    throwLocal: false, throwPeer: false,
  };
  class Pointer {
    constructor(buffer, offset = 0) { this.buffer = buffer; this.offset = offset; }
    add(n) { return new Pointer(this.buffer, this.offset + n); }
    readU16() { return this.buffer.readUInt16LE(this.offset); }
    readU8() { return this.buffer[this.offset]; }
    writeU8(value) { this.buffer[this.offset] = value; }
    readByteArray(length) { return this.buffer.subarray(this.offset, this.offset + length); }
    writeByteArray(value) { Buffer.from(value).copy(this.buffer, this.offset); }
  }
  const context = {
    Process: {id: pid, getModuleByName(name) {
      assert.equal(name, 'ws2_32.dll');
      return {getExportByName(name) {
        if (missing.includes(name)) throw Error('fixture missing export');
        return name;
      }};
    }},
    Memory: {alloc(size) { allocations++; return new Pointer(Buffer.alloc(size)); }},
    Interceptor: {attach(address, callbacks) { attachments++; hooks[address] = callbacks; }},
    Socket: {
      localAddress(handle) {
        assert.equal(typeof handle, 'number'); assert(Number.isSafeInteger(handle) && handle >= 0);
        localCalls.push(handle);
        if (current) current.lastError = 99999;
        if (state.throwLocal) throw Error('fixture Socket.localAddress native failure');
        return state.local;
      },
      peerAddress(handle) {
        assert.equal(typeof handle, 'number'); assert(Number.isSafeInteger(handle) && handle >= 0);
        peerCalls.push(handle);
        if (current) current.lastError = 88888;
        if (state.throwPeer) throw Error('fixture Socket.peerAddress native failure');
        return state.peer;
      },
    },
    recv(type, callback) {
      assert.equal(type, 'native_connection_probe'); assert.equal(receiver, null);
      receiver = callback; arms++;
    },
    send(message) {
      messages.push(plain(message));
      if (current) current.lastError = 77777;
    },
  };
  vm.runInNewContext(hook, context, {timeout: 1000, filename: 'actual_generated_connect_hook.js'});
  function beginConnect({api = 'connect', socket = '0x1234', address = null, entryLastError = 17} = {}) {
    let original = address;
    if (original === null) {
      const raw = Buffer.alloc(16); raw.writeUInt16LE(2); raw.writeUInt16BE(5002, 2);
      Buffer.from([127, 0, 0, 1]).copy(raw, 4); original = new Pointer(raw);
    }
    const args = [{toString: () => socket}, original, {toInt32: () => 16}];
    const invocation = {lastError: entryLastError}; current = invocation;
    hooks[api].onEnter.call(invocation, args); assert.equal(invocation.lastError, entryLastError); current = null;
    return {api, original, args, invocation};
  }
  function finishConnect(pending, {retval = 0, lastError = 10035} = {}) {
    const {api, invocation} = pending; current = invocation;
    invocation.lastError = lastError;
    hooks[api].onLeave.call(invocation, {toInt32: () => retval});
    assert.equal(invocation.lastError, lastError); current = null;
    return endpoints().at(-1);
  }
  function connect(options = {}) {
    const pending = beginConnect(options), result = finishConnect(pending, options);
    assert.equal(pending.original.buffer.readUInt16BE(2), 5002);
    assert.equal(pending.args[1].buffer.readUInt16BE(2), targetPort); return result;
  }
  function beginClose(socket = '0x1234') {
    const invocation = {lastError: 18}; current = invocation;
    hooks.closesocket.onEnter.call(invocation, [{toString: () => socket}]);
    assert.equal(invocation.lastError, 18); current = null;
    return invocation;
  }
  function finishClose(invocation, retval = 0) {
    current = invocation; invocation.lastError = 66;
    hooks.closesocket.onLeave.call(invocation, {toInt32: () => retval});
    assert.equal(invocation.lastError, 66); current = null;
  }
  const endpoints = () => messages.filter(message => message.kind === 'native_connection_endpoint');
  function request(overrides = {}) {
    const endpoint = endpoints().at(-1);
    assert(endpoint, 'fixture requires an endpoint announcement');
    return {nonce: '0123456789abcdef0123456789abcdef', ...fields(endpoint), ...overrides};
  }
  function probe(payload = request()) {
    const callback = receiver; receiver = null; assert.equal(typeof callback, 'function');
    callback({type: 'native_connection_probe', payload}); assert.equal(typeof receiver, 'function');
    return messages.filter(message => ['native_connection_confirmed', 'native_connection_rejected'].includes(message.kind)).at(-1);
  }
  const effects = () => ({messages: messages.length, arms, allocations, attachments});
  return {
    context, state, hooks, messages, localCalls, peerCalls, connect, beginConnect, finishConnect, request, probe, endpoints,
    beginClose, finishClose, close(socket = '0x1234', retval = 0) { finishClose(beginClose(socket), retval); },
    getter: key => context.__offlineNativeEndpointProof(key), effects,
  };
}
function confirmed(options = {}) {
  const r = runtime(options); r.connect();
  assert.equal(r.probe().kind, 'native_connection_confirmed');
  return r;
}
function expectEndpoint(r, key = '0x1234', endpoint = r.endpoints().at(-1)) {
  const result = r.getter(key);
  check.notEqual(result, null);
  check.equal(typeof result, 'object');
  check.deepEqual(fields(result), fields(endpoint));
  return result;
}
function run() {
  test('real generated hook installs the endpoint getter', () => {
    const r = runtime(); check.equal(typeof r.context.__offlineNativeEndpointProof, 'function');
  });
  if (failed.length) return; // Missing production API fails; no substitute getter is installed by this test.
  test('unknown endpoint is null before any connection', () => {
    const r = runtime(); check.equal(r.getter('0x1234'), null);
    check.deepEqual(r.localCalls, []); check.deepEqual(r.peerCalls, []);
  });
  test('invalid key types and throwing coercion objects return null', () => {
    const r = confirmed();
    for (const key of [undefined, null, false, true, 0, 4660, NaN, 1n, Symbol('socket'), [], {},
      {toString() { throw Error('key must not be coerced'); }}]) check.equal(r.getter(key), null);
  });
  test('unknown or noncanonical string cannot borrow a confirmed socket', () => {
    const r = confirmed();
    for (const key of ['', '4660', '0x9999', '-1', '0xffffffffffffffff', '0x20000000000001']) {
      check.equal(r.getter(key), null);
    }
  });
  test('endpoint announcement without a probe is insufficient', () => {
    const r = runtime(); r.connect(); check.equal(r.endpoints().length, 1);
    check.equal(r.getter('0x1234'), null);
  });
  test('malformed nonce never confirms the endpoint', () => {
    for (const nonce of [null, '', 'a'.repeat(31), 'A'.repeat(32), 'x'.repeat(32), 123]) {
      const r = runtime(); r.connect();
      check.equal(r.probe(r.request({nonce})).kind, 'native_connection_rejected');
      check.equal(r.getter('0x1234'), null);
    }
  });
  test('mismatched probe fields cannot latch confirmation', () => {
    for (const changed of [{sequence: 2}, {socket: '0x9999'}, {host: '127.0.0.2'},
      {port: 60124}, {server_port: targetPort === 65535 ? 65534 : targetPort + 1}]) {
      const r = runtime(); r.connect();
      check.equal(r.probe(r.request(changed)).kind, 'native_connection_rejected');
      check.equal(r.getter('0x1234'), null);
    }
  });
  test('live-address rejection during probe cannot latch confirmation', () => {
    for (const field of ['local', 'peer']) {
      const r = runtime(); r.connect(); const original = r.state[field]; r.state[field] = null;
      check.equal(r.probe().kind, 'native_connection_rejected'); r.state[field] = original;
      check.equal(r.getter('0x1234'), null);
    }
  });
  test('probe query exceptions cannot latch confirmation', () => {
    for (const field of ['throwLocal', 'throwPeer']) {
      const r = runtime(); r.connect(); r.state[field] = true;
      check.equal(r.probe().kind, 'native_connection_rejected'); r.state[field] = false;
      check.equal(r.getter('0x1234'), null);
    }
  });
  test('a successful nonce probe returns the original endpoint fields', () => {
    const r = confirmed(); expectEndpoint(r);
  });
  test('repeated successful nonce probes preserve the confirmed generation', () => {
    const r = confirmed(), original = plain(expectEndpoint(r)), request = r.request();
    check.equal(r.probe(request).kind, 'native_connection_confirmed');
    check.deepEqual(plain(expectEndpoint(r)), original);
    check.equal(r.probe({...request, nonce: 'fedcba9876543210fedcba9876543210'}).kind, 'native_connection_confirmed');
    check.deepEqual(plain(expectEndpoint(r)), original); check.equal(r.endpoints().length, 1);
  });
  test('rejected nonce and request fields do not revoke an existing confirmation', () => {
    const r = confirmed(), original = plain(expectEndpoint(r));
    for (const changed of [{nonce: null}, {nonce: 'A'.repeat(32)}, {sequence: 999},
      {socket: '0x9999'}, {host: '127.0.0.2'}, {port: 60124}]) {
      check.equal(r.probe(r.request(changed)).kind, 'native_connection_rejected');
      check.deepEqual(plain(expectEndpoint(r)), original);
    }
  });
  test('failed live queries during later probes do not erase prior confirmation', () => {
    for (const field of ['local', 'peer', 'throwLocal', 'throwPeer']) {
      const r = confirmed(), original = r.state[field];
      r.state[field] = field.startsWith('throw') ? true : null;
      check.equal(r.probe().kind, 'native_connection_rejected');
      check.equal(r.getter('0x1234'), null); r.state[field] = original;
      expectEndpoint(r);
    }
  });
  test('WSAConnect confirmation uses the same getter contract', () => {
    const r = runtime(); r.connect({api: 'WSAConnect'});
    check.equal(r.getter('0x1234'), null);
    check.equal(r.probe().kind, 'native_connection_confirmed'); expectEndpoint(r);
  });
  test('nonblocking connect return value alone is not proof', () => {
    const r = runtime(); r.connect({retval: -1}); check.equal(r.getter('0x1234'), null);
    check.equal(r.endpoints().length, 1); check.equal(r.endpoints()[0].sequence, 1);
    check.equal(r.messages.filter(message => message.kind === 'native_connection_closed').length, 0);
    check.equal(r.probe().kind, 'native_connection_confirmed'); expectEndpoint(r);
  });
  test('every getter call rechecks both current socket addresses', () => {
    const r = confirmed(); const local = r.localCalls.length, peer = r.peerCalls.length;
    expectEndpoint(r); expectEndpoint(r);
    check.deepEqual(r.localCalls.slice(local), [4660, 4660]);
    check.deepEqual(r.peerCalls.slice(peer), [4660, 4660]);
  });
  test('missing or changed current local address returns null', () => {
    for (const local of [null, {}, {ip: '0.0.0.0', port: 60123}, {ip: '127.0.0.2', port: 60123},
      {ip: '127.0.0.1', port: 60124}, {ip: '127.0.0.1', port: '60123'}, {ip: '127.0.0.1', port: NaN}]) {
      const r = confirmed(); r.state.local = local; check.equal(r.getter('0x1234'), null);
    }
  });
  test('missing or changed current peer address returns null', () => {
    for (const peer of [null, {}, {ip: '127.0.0.2', port: targetPort}, {ip: '8.8.8.8', port: targetPort},
      {ip: '127.0.0.1', port: 5002}, {ip: '127.0.0.1', port: String(targetPort)}]) {
      const r = confirmed(); r.state.peer = peer; check.equal(r.getter('0x1234'), null);
    }
  });
  test('native localAddress errors become quiet null', () => {
    const r = confirmed(); r.state.throwLocal = true; const before = r.effects();
    check.equal(r.getter('0x1234'), null); check.deepEqual(r.effects(), before);
  });
  test('native peerAddress errors become quiet null', () => {
    const r = confirmed(); r.state.throwPeer = true; const before = r.effects();
    check.equal(r.getter('0x1234'), null); check.deepEqual(r.effects(), before);
  });
  test('address field access exceptions also become null', () => {
    for (const field of ['local', 'peer']) {
      const r = confirmed(); r.state[field] = {get ip() { throw Error('fixture address inaccessible'); }};
      check.equal(r.getter('0x1234'), null);
    }
  });
  test('successful close revokes proof although mock addresses remain readable', () => {
    const r = confirmed(); r.close(); check.equal(r.getter('0x1234'), null);
  });
  test('failed close retains the current confirmed proof', () => {
    const r = confirmed(); r.close('0x1234', -1); expectEndpoint(r);
  });
  test('closing another handle does not revoke this proof', () => {
    const r = confirmed(); r.close('0x9999'); expectEndpoint(r);
  });
  test('handle reuse requires a new successful nonce probe', () => {
    const r = confirmed(), old = r.request(); r.close(); r.connect();
    check.equal(r.getter('0x1234'), null);
    check.equal(r.probe(old).kind, 'native_connection_rejected'); check.equal(r.getter('0x1234'), null);
    check.equal(r.probe(r.request({nonce: 'fedcba9876543210fedcba9876543210'})).kind, 'native_connection_confirmed');
    check.equal(expectEndpoint(r).sequence, 2);
  });
  test('same endpoint retry observations stay tied to the current announced generation', () => {
    for (const lastError of [10035, 10037, 10056]) {
      const r = confirmed(), original = plain(expectEndpoint(r));
      r.connect({retval: -1, lastError}); const afterRetry = r.getter('0x1234');
      check(afterRetry === null || afterRetry.sequence === r.endpoints().at(-1).sequence);
      generationObservations.push({scenario: 'same_endpoint_retry', retval: -1, last_error: lastError,
        fixture_lifetime: 'same socket lifetime; repeated connect callback result is supplied by the fixture',
        endpoint_count: r.endpoints().length, original, after_retry: afterRetry === null ? null : plain(afterRetry)});
    }
  });
  for (const lastError of [10037, 10056]) {
    test('confirmed same-lifetime retry preserves its proof and route: ' + lastError, () => {
      const r = confirmed(), original = plain(expectEndpoint(r)), before = r.effects();
      r.connect({retval: -1, lastError});
      check.deepEqual(plain(expectEndpoint(r)), original); check.equal(r.endpoints().length, 1);
      check.equal(r.messages.filter(message => message.kind === 'native_connection_closed').length, 0);
      check.equal(r.effects().arms, before.arms);
    });
  }
  for (const result of [{name: 'success', retval: 0, lastError: 0},
    {name: 'first would-block', retval: -1, lastError: 10035}]) {
    for (const forwarding of ['redirected outer argument', 'independent original-target argument']) {
      test('nested WSAConnect/connect publishes one generation and retires once: ' + result.name + ' / ' + forwarding, () => {
        const r = confirmed(), original = plain(expectEndpoint(r)), oldRequest = r.request(), start = r.messages.length;
        const outer = r.beginConnect({api: 'WSAConnect', entryLastError: 51});
        const inner = r.beginConnect({api: 'connect', entryLastError: 61,
          ...(forwarding === 'redirected outer argument' ? {address: outer.args[1]} : {})});
        check.equal(outer.invocation.lastError, 51); check.equal(inner.invocation.lastError, 61);
        r.finishConnect(inner, result); check.equal(inner.invocation.lastError, result.lastError);
        const afterInner = r.endpoints().length;
        r.finishConnect(outer, result); check.equal(outer.invocation.lastError, result.lastError);
        const events = r.messages.slice(start).filter(message =>
          message.kind === 'native_connection_endpoint' || message.kind === 'native_connection_closed');
        const after = r.endpoints().at(-1), proofBeforeNonce = r.getter('0x1234');
        generationObservations.push({scenario: 'nested_WSAConnect_connect', forwarding,
          retval: result.retval, last_error: result.lastError, original,
          endpoint_count_after_inner: afterInner, endpoint_count_after_outer: r.endpoints().length,
          events, proof_before_new_nonce: proofBeforeNonce === null ? null : plain(proofBeforeNonce),
          fixture_lifetime: 'actual hook callbacks interleaved in a VM; no native WSAConnect delegation is claimed'});
        check.deepEqual(events.map(message => message.kind), ['native_connection_closed', 'native_connection_endpoint']);
        check.deepEqual(fields(events[0]), fields(original)); check.equal(after.sequence, original.sequence + 1);
        check.equal(r.endpoints().length, 2); check.equal(proofBeforeNonce, null);
        if (forwarding === 'independent original-target argument') check.equal(afterInner, 2);
        else check.equal(afterInner, 1);
        check.equal(r.probe(oldRequest).kind, 'native_connection_rejected');
        check.equal(r.probe(r.request({nonce: 'fedcba9876543210fedcba9876543210'})).kind, 'native_connection_confirmed');
        check.equal(expectEndpoint(r).sequence, original.sequence + 1);
        check.equal(r.messages.filter(message => message.kind === 'native_connection_closed').length, 1);
      });
    }
  }
  for (const attempt of [{name: 'immediate success', retval: 0, lastError: 0},
    {name: 'nonblocking would-block', retval: -1, lastError: 10035}]) {
  test('same endpoint handle reuse without close observation needs a new nonce: ' + attempt.name, () => {
    const r = confirmed({missing: ['closesocket']}), oldRequest = r.request(), original = plain(expectEndpoint(r));
    r.state.local = null; r.state.peer = null; check.equal(r.getter('0x1234'), null);
    r.state.local = {ip: original.host, port: original.port};
    r.state.peer = {ip: '127.0.0.1', port: targetPort}; r.connect(attempt);
    const afterReuse = r.getter('0x1234'), oldReply = r.probe(oldRequest);
    generationObservations.push({scenario: 'same_endpoint_reuse_without_close_export',
      retval: attempt.retval, last_error: attempt.lastError,
      fixture_lifetime: 'mock close/address loss, then a new socket lifetime with the same numeric handle and endpoint',
      close_hook_installed: typeof r.hooks.closesocket === 'object', endpoint_count: r.endpoints().length,
      original, after_reuse_before_new_nonce: afterReuse === null ? null : plain(afterReuse), old_probe_reply: oldReply});
    check.equal(afterReuse, null, 'Reused handle must not inherit the old lifetime confirmation');
    check.equal(oldReply.kind, 'native_connection_rejected');
    check.equal(r.endpoints().length, 2); check.equal(r.endpoints().at(-1).sequence, original.sequence + 1);
    const retired = r.messages.filter(message => message.kind === 'native_connection_closed');
    check.equal(retired.length, 1); check.deepEqual(fields(retired[0]), fields(original));
  });
  }
  test('same endpoint reuse before an old close returns must use an independent generation', () => {
    const r = confirmed(), original = plain(expectEndpoint(r)), pendingClose = r.beginClose();
    r.connect(); const candidate = plain(r.endpoints().at(-1)), beforeClose = r.getter('0x1234');
    r.probe(); r.finishClose(pendingClose); const afterClose = r.getter('0x1234');
    generationObservations.push({scenario: 'same_endpoint_reuse_before_old_close_onLeave',
      fixture_lifetime: 'possible callback interleaving; actual OS handle reuse is not sampled',
      original, candidate, endpoint_count: r.endpoints().length,
      before_old_close_onLeave: beforeClose === null ? null : plain(beforeClose),
      after_old_close_onLeave: afterClose === null ? null : plain(afterClose)});
    check(candidate.sequence > original.sequence, 'Same endpoint replacement needs a new generation');
    check.notEqual(afterClose, null, 'An old close must not revoke the replacement generation');
  });
  test('replaced endpoint requires a new confirmation', () => {
    const r = confirmed(); r.state.local = {ip: '127.0.0.1', port: 60124}; r.connect();
    check.equal(r.getter('0x1234'), null);
    check.equal(r.probe().kind, 'native_connection_confirmed'); check.equal(expectEndpoint(r).sequence, 2);
  });
  test('a close captured for an old record cannot delete its replacement', () => {
    const r = confirmed(), oldClose = r.beginClose();
    r.state.local = {ip: '127.0.0.1', port: 60124}; r.connect();
    check.equal(r.probe().kind, 'native_connection_confirmed'); r.finishClose(oldClose);
    check.equal(expectEndpoint(r).sequence, 2);
  });
  test('returned objects are distinct copies and cannot poison later reads or close', () => {
    const r = confirmed(), original = plain(r.endpoints()[0]), first = expectEndpoint(r), second = expectEndpoint(r);
    check.notStrictEqual(first, second);
    for (const [key, value] of Object.entries({pid: 1, sequence: 999, socket: '0x9999', host: '8.8.8.8',
      port: 80, server_port: 80, kind: 'vip_ready', nonce: 'x', confirmed: false, vip_ready: true})) {
      Reflect.set(first, key, value);
    }
    expectEndpoint(r, '0x1234', original);
    check.equal(r.getter('0x1234').vip_ready, undefined);
    r.close(); const closed = r.messages.filter(message => message.kind === 'native_connection_closed').at(-1);
    check.deepEqual(fields(closed), fields(original)); check.equal(r.getter('0x1234'), null);
  });
  test('getter reads do not send, allocate, register, rearm or mutate socket addresses', () => {
    const r = confirmed(), before = r.effects(), addresses = plain({local: r.state.local, peer: r.state.peer});
    expectEndpoint(r); expectEndpoint(r); check.equal(r.getter('0x9999'), null);
    check.deepEqual(r.effects(), before); check.deepEqual({local: r.state.local, peer: r.state.peer}, addresses);
  });
  test('confirmation is isolated to this generated source instance', () => {
    const first = confirmed(), second = runtime(); second.connect();
    expectEndpoint(first); check.equal(second.getter('0x1234'), null);
    check.equal(second.probe().kind, 'native_connection_confirmed'); expectEndpoint(second);
  });
  test('another socket in the same source is independently unconfirmed', () => {
    const r = confirmed(); r.connect({socket: '0x1235'});
    check.equal(r.getter('0x1235'), null); expectEndpoint(r, '0x1234', r.endpoints()[0]);
    check.equal(r.probe().kind, 'native_connection_confirmed'); expectEndpoint(r, '0x1235');
  });
  test('socket zero is valid and no game offset or NativeFunction is provided', () => {
    const r = runtime(); r.connect({socket: '0x0'}); check.equal(r.getter('0x0'), null);
    check.equal(r.probe().kind, 'native_connection_confirmed'); expectEndpoint(r, '0x0');
    check.equal(r.localCalls.at(-1), 0); check.equal(r.peerCalls.at(-1), 0);
    check.equal(r.context.NativeFunction, undefined); check.equal(r.context.Process.mainModule, undefined);
  });
  test('safe handles above uint32 are not truncated', () => {
    const r = runtime(); r.connect({socket: '0x100001234'});
    check.equal(r.probe().kind, 'native_connection_confirmed'); expectEndpoint(r, '0x100001234');
    check.equal(r.localCalls.at(-1), 4294971956); check.equal(r.peerCalls.at(-1), 4294971956);
  });
  test('unsafe or negative connection handles never produce getter proof', () => {
    for (const socket of ['-1', '0xffffffffffffffff', '0x20000000000001']) {
      const r = runtime(); r.connect({socket}); check.equal(r.getter(socket), null);
      check.equal(r.endpoints().length, 0); check.deepEqual(r.localCalls, []); check.deepEqual(r.peerCalls, []);
    }
  });
  test('optional connect export keeps the getter available via WSAConnect', () => {
    const r = runtime({missing: ['connect']}); r.connect({api: 'WSAConnect'});
    check.equal(r.probe().kind, 'native_connection_confirmed'); expectEndpoint(r);
  });
  test('endpoint proof does not claim VIP eligibility and the mutable Map is not exported', () => {
    const r = confirmed(), proof = expectEndpoint(r);
    for (const key of ['vip_ready', 'vipReady', 'vip_eligible', 'vipEligible', 'ready']) check.equal(proof[key], undefined);
    check.notEqual(proof.kind, 'vip_ready'); check.equal(r.context.endpoints, undefined);
    check.equal(typeof proof.set, 'undefined'); check.equal(typeof proof.get, 'undefined');
    check.equal(r.messages.some(message => message.kind === 'vip_ready'), false);
  });
}
run();
console.log(JSON.stringify({
  schema: 'vip-endpoint-proof-phase9-node-vm-v1', hook_sha256: crypto.createHash('sha256').update(hook).digest('hex'),
  received_hook_sha256: crypto.createHash('sha256').update(receivedHook).digest('hex'),
  received_hook_bytes: Buffer.byteLength(receivedHook),
  hook_normalization: 'CRLF and CR to LF; execution/hash use normalized hook; received hash is separate',
  hook_bytes: Buffer.byteLength(hook), target_port: targetPort, case_count: passed.length + failed.length,
  passed_count: passed.length, failed_count: failed.length, contract_assertion_calls: contractAssertionCalls,
  assertion_count_scope: 'dynamic contract check invocations; fixture assertions are excluded',
  fixture_scope: 'actual generated hook under Node VM mocks; no live Frida, socket, game, offset or VIP eligibility sampling',
  generation_observations: generationObservations, passed, failed,
}));
if (failed.length) process.exitCode = 1;
