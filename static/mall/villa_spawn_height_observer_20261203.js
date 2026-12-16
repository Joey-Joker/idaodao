// 隔离验收：默认只读；显式QA开关仅调用一次原重取高度标志接口。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const va = p => p.compare(module.base) >= 0 && p.compare(module.base.add(module.size)) < 0
    ? p.sub(module.base).add(0x400000).toString() : p.toString();
  const hex = p => Array.from(new Uint8Array(p.readByteArray(16)),
    b => b.toString(16).padStart(2, '0')).join('');
  const guards = [
    {site: 0x1a70070, name: 'player_position_setter', bytes: '488bc4574881eca000000048c74098fe'},
    {site: 0x1a1ab90, name: 'final_position_setter', bytes: '48895c2418564883ec208b02488bda89'},
  ];
  const heightGuards = [
    {site: 0x1a8e144, name: 'height_pending_gate', bytes: '4438b7ad0500000f841a040000488b05'},
    {site: 0x1a8e363, name: 'height_provider_gate', bytes: '4438b0270200000f84fb010000448874'},
    {site: 0x1a8e4bc, name: 'height_query_result', bytes: '85db0f94c08887ad05000085db0f8482'},
  ];
  const read = fn => { try { return fn(); } catch (error) { return {error: String(error)}; } };
  const rearmGuard = {site: 0x1ab5720, bytes: '8891cd050000c3cccccccccccccccccc'};
  const vec = p => [p.readFloat(), p.add(4).readFloat(), p.add(8).readFloat()];
  const started = Date.now(), maximum = 500, calls = {}, lastCalls = new Map();
  let count = 0, installed = false, previous = '', sequence = 0, rearmed = false;
  function emit(event, data) {
    if (count >= maximum) return;
    send({kind: 'villa_spawn_height', event, elapsed_ms: Date.now()-started, sequence: ++count, ...data});
  }
  function player() {
    const world = at(0x6ee5058).readPointer();
    return world.isNull() ? ptr(0) : world.add(0x130).readPointer();
  }
  function snapshot(p) {
    if (p.isNull()) return null;
    const secondary = p.add(0x20), alternate = p.add(0x580).readPointer(), base = p.add(0x578).readPointer();
    const view = alternate.isNull() ? base : alternate;
    const physics = view.isNull() ? ptr(0) : view.add(0x100).readPointer();
    const controller = p.add(0xda0).readPointer(), provider = at(0x67ef350).readPointer();
    return {address: p.toString(), actor: p.add(0x508).readU64().toString(),
      logical_raw: vec(secondary.add(0xcb4)), physical: physics.isNull() ? null : vec(physics.add(0x9c)),
      base_view: base.toString(), alternate_view: alternate.toString(), physics: physics.toString(),
      view_vtable: view.isNull() ? null : va(view.readPointer()),
      view_setter: view.isNull() ? null : va(view.readPointer().add(0x1e0).readPointer()),
      controller: controller.toString(), controller_vtable: controller.isNull() ? null : va(controller.readPointer()),
      height_pending: p.add(0x5cd).readU8(), height_cached_position: vec(p.add(0xb24)),
      provider_flag: provider.isNull() ? null : provider.add(0x225).readU8(),
      provider_ready: provider.isNull() ? null : provider.add(0x227).readU8(),
      transport_mode: p.add(0x514).readU32(), layer: p.add(0x5dc).readU8()};
  }
  function install() {
    const rearmHeight = VILLA_SPAWN_REARM
      ? new NativeFunction(at(rearmGuard.site), 'void', ['pointer', 'uint8']) : null;
    for (const row of guards) {
      calls[row.name] = 0;
      Interceptor.attach(at(row.site), {
        onEnter(args) {
          const savedError = this.lastError;
          try {
            this.actor = args[0].sub(0x20);
            this.selected = read(() => this.actor.add(0x508).readU64().toString()) === VILLA_SPAWN_ACTOR;
            if (!this.selected) return;
            calls[row.name]++;
            this.before = read(() => snapshot(this.actor));
            this.xyz = read(() => vec(args[1]));
            this.caller = va(this.returnAddress);
            this.call = ++sequence;
            const key = JSON.stringify([this.caller, this.xyz, this.before]);
            this.emitCall = lastCalls.get(row.site) !== key;
            if (this.emitCall) {
              lastCalls.set(row.site, key);
              this.stack = read(() => Thread.backtrace(this.context, Backtracer.ACCURATE).slice(0, 14).map(va));
              emit('setter_enter', {name: row.name, call: this.call, caller: this.caller,
                xyz: this.xyz, before: this.before, stack: this.stack});
            }
          } finally { this.lastError = savedError; }
        },
        onLeave() {
          const savedError = this.lastError;
          try {
            if (!this.selected) return;
            const after = read(() => snapshot(this.actor));
            if (this.emitCall || JSON.stringify(after) !== JSON.stringify(this.before))
              emit('setter_return', {name: row.name, call: this.call, caller: this.caller, xyz: this.xyz,
                before: this.before, after});
          } finally { this.lastError = savedError; }
        },
      });
    }
    for (const row of heightGuards) {
      calls[row.name] = 0;
      Interceptor.attach(at(row.site), {
        onEnter() {
          const savedError = this.lastError;
          try {
            const p = this.context.rdi.sub(0x20);
            if (read(() => p.add(0x508).readU64().toString()) !== VILLA_SPAWN_ACTOR) return;
            calls[row.name]++;
            const data = {name: row.name, state: read(() => snapshot(p)),
              query_xyz: read(() => vec(this.context.rsp.add(0x40)))};
            if (row.name === 'height_query_result') data.query_success = this.context.rbx.toInt32();
            const key = JSON.stringify(data);
            if (lastCalls.get(row.site) !== key) {
              lastCalls.set(row.site, key);
              emit('height_branch', data);
            }
            const state = data.state;
            if (rearmHeight && !rearmed && row.name === 'height_pending_gate' &&
                p.equals(player()) && p.readPointer().equals(at(0x54aee18)) &&
                p.readPointer().add(0x1a0).readPointer().equals(at(rearmGuard.site)) &&
                state.provider_flag === 1 && state.provider_ready === 1 && state.height_pending === 0 &&
                JSON.stringify(state.physical) === '[96900,316944,0]') {
              rearmed = true;
              rearmHeight(p, 1);
              emit('native_height_rearmed', {before: state, after: read(() => snapshot(p)),
                target: '0x1ab5720', original_vtable_slot: '0x1a0'});
            }
          } finally { this.lastError = savedError; }
        },
      });
    }
    installed = true;
    emit('ready', {guards: [...guards, ...heightGuards, rearmGuard],
      actor: VILLA_SPAWN_ACTOR, maximum, rearm_probe: VILLA_SPAWN_REARM});
  }
  const timer = setInterval(() => {
    try {
      if (Date.now()-started > 150000) {
        clearInterval(timer);
        emit(installed ? 'done' : 'rejected', {reason: installed ? 'observation timeout' : 'code guard timeout', calls});
        return;
      }
      if (!installed) {
        if (![...guards, ...heightGuards, rearmGuard].every(row => hex(at(row.site)) === row.bytes)) return;
        install();
      }
      const p = player();
      if (p.isNull() || p.add(0x508).readU64().toString() !== VILLA_SPAWN_ACTOR) return;
      const state = snapshot(p), key = JSON.stringify(state);
      if (key !== previous) { previous = key; emit('player_state', {state, calls: {...calls}}); }
    } catch (error) {
      clearInterval(timer);
      emit('unavailable', {reason: String(error), calls});
    }
  }, 100);
})();
