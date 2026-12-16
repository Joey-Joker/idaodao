// 只读角色控制器身份与0xF真实虚调用目标，不调用坐标设置函数。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const va = p => p.sub(module.base).add(0x400000).toString();
  const hex = p => Array.from(new Uint8Array(p.readByteArray(16)),
    b => b.toString(16).padStart(2, '0')).join('');
  const started = Date.now();
  let installed = false, last = '', emitted = 0;
  function controller(p) {
    if (p.isNull()) return {address: '0x0'};
    const vt = p.readPointer(), target = vt.add(0x298).readPointer();
    return {address: p.toString(), vtable: va(vt), sync_target: va(target), sync_bytes: hex(target)};
  }
  function actor(p) {
    let view = p.add(0x580).readPointer();
    if (view.isNull()) view = p.add(0x578).readPointer();
    const physics = view.isNull() ? ptr(0) : view.add(0x100).readPointer();
    return {address: p.toString(), actor: p.add(0x508).readU64().toString(),
      mount_kind: p.add(0x544).readS32(), unavailable: p.add(0xe91).readU8(),
      secondary_140: p.add(0xbec).readS32(),
      controller: controller(p.add(0xda0).readPointer()),
      physical: physics.isNull() ? null : [0x9c, 0xa0, 0xa4].map(offset => physics.add(offset).readFloat())};
  }
  function emit(event, data) {
    if (emitted++ < 30) send({kind: 'villa_ground_controller', event, ...data});
  }
  const timer = setInterval(() => {
    if (Date.now() - started > 120000) { clearInterval(timer); return; }
    if (!installed) {
      if (!VILLA_GROUND_CONTROLLER_GUARDS.every(row => hex(at(row.site)) === row.bytes)) return;
      Interceptor.attach(at(0x1a34500), {
        onEnter() { this.selected = this.returnAddress.equals(at(0x1d156ca)); },
        onLeave(result) {
          if (this.selected) emit('receiver_controller_returned', {controller: controller(result)});
        },
      });
      Interceptor.attach(at(0x1d156d3), {
        onEnter() { emit('receiver_virtual_dispatch', {controller: controller(this.context.rcx),
          payload_actor: this.context.rdx.readU64().toString()}); },
      });
      Interceptor.attach(at(0x36eb0c0), {
        onEnter(args) {
          this.player = args[0].add(0x7d0).readPointer();
          emit('dynamic_sync_entered', {player: actor(this.player),
            status: args[1].add(0x12).readU8(), reason: args[1].add(0x13).readU8()});
        },
        onLeave() { emit('dynamic_sync_returned', {player: actor(this.player)}); },
      });
      Interceptor.attach(at(0x1a29db0), {
        onEnter() { this.selected = this.returnAddress.equals(at(0x36eb163)); },
        onLeave(result) {
          if (this.selected) emit('dynamic_actor_state_gate', {blocked: (result.toUInt32() & 255) !== 0});
        },
      });
      Interceptor.attach(at(0x36ec0e0), {
        onEnter() {
          const cached = at(0x67efa30).readPointer();
          emit('dynamic_main_entered', {cached: cached.toString(),
            cached_kind: cached.isNull() ? null : cached.add(0x110).readU8()});
        },
      });
      Interceptor.attach(at(0x36ec176), {
        onEnter() { emit('dynamic_cached_kind_gate', {cached_kind: (this.context.rax.toUInt32()-0x25)&255,
          blocked: (this.context.rax.toUInt32() & 255) !== 0}); },
      });
      Interceptor.attach(at(0x36ec3bb), {
        onEnter() { emit('dynamic_reason13_xyz', {xyz: [this.context.rsi.toUInt32(),
          this.context.rbp.toUInt32(), this.context.r14.toUInt32()]}); },
      });
      installed = true;
      emit('ready', {guards: VILLA_GROUND_CONTROLLER_GUARDS});
    }
    const world = at(0x6ee5058).readPointer();
    if (world.isNull()) return;
    const player = world.add(0x130).readPointer();
    if (player.isNull()) return;
    const value = actor(player), key = JSON.stringify(value);
    if (key !== last) { last = key; emit('player_state', {player: value}); }
  }, 500);
})();
