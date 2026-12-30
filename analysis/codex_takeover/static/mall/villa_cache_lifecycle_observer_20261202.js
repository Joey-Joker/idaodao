// 隔离验收只读缓存生命周期；不调用初始化函数或写入游戏缓存。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  const started = Date.now();
  let ready = false, emitted = 0;
  function emit(row) {
    if (emitted++ < 40) send({kind: 'villa_cache_lifecycle', ...row});
  }
  function rows(table, offset, stride, limit) {
    if (table.isNull()) return {present: false};
    const begin = table.add(offset).readPointer();
    const bytes = table.add(offset + 8).readPointer().sub(begin).toInt32();
    if (bytes < 0 || bytes % stride || bytes / stride > limit)
      throw Error('unexpected original table vector size: ' + bytes);
    return {present: true, begin, count: bytes / stride};
  }
  function snapshot(event) {
    const manager = at(0x7166460), cache = manager.add(0x108);
    const registry = at(0x6ee5058).readPointer();
    const result = {event, thread: Process.getCurrentThreadId(),
      initialized: at(0x71e3240).readS32(),
      manager: manager.toString(), cache_size: cache.add(0x20).readU32(),
      cache_root: cache.add(0x10).readPointer().toString(), registry: registry.toString()};
    if (!registry.isNull()) {
      const furniture = rows(registry.add(0x1d58).readPointer(), 0x78, 0x190, 8192);
      const brush = rows(registry.add(0x1d60).readPointer(), 0x20, 0x30, 256);
      result.furniture = {present: furniture.present, count: furniture.count};
      result.brush = {present: brush.present, count: brush.count};
      if (furniture.present) {
        for (let i = 0; i < furniture.count; i++) {
          const row = furniture.begin.add(i * 0x190);
          if (row.readS32() !== 801) continue;
          result.furniture.wall_801 = {layout: row.add(0x10).readS32(), brush: row.add(0x12c).readS32()};
          break;
        }
      }
    }
    let node = cache.add(0x10).readPointer();
    for (let i = 0; !node.isNull() && i < 64; i++) {
      const key = node.add(0x20).readS32();
      if (key === 801) {
        result.wall_801 = {key, template: node.add(0x24).readS32(),
          wall_brush: node.add(0x28).readU8(), step: node.add(0x2c).readS32()};
        break;
      }
      node = node.add(key < 801 ? 0 : 8).readPointer();
      if (i === 63 && !node.isNull()) throw Error('cache search exceeds original tree depth');
    }
    return result;
  }
  globalThis.observeVillaCacheLifecycle = event => {
    if (!ready) return;
    try { emit(snapshot(event)); }
    catch (error) { emit({event: 'observation_unavailable', at_event: event, reason: String(error)}); }
  };
  const timer = setInterval(() => {
    if (!VILLA_CACHE_LIFECYCLE_GUARDS.every(row =>
        hex(at(row.site), row.bytes.length / 2) === row.bytes)) {
      if (Date.now() - started > 120000) {
        clearInterval(timer);
        emit({event: 'code_guard_timeout'});
      }
      return;
    }
    clearInterval(timer);
    for (const [site, event] of [[0x36d9eb0, 'cache_initialize'],
        [0x2994de0, 'villa_entry_a'], [0x3683e50, 'villa_entry_b']]) {
      Interceptor.attach(at(site), {
        onEnter(args) {
          const error = this.lastError;
          try {
            this.caller = this.returnAddress.sub(module.base).add(0x400000).toString();
            emit({...snapshot(event + '_entered'), argument: args[0].toString(), caller: this.caller});
          } catch (failure) { emit({event: 'observation_unavailable', reason: String(failure)}); }
          finally { this.lastError = error; }
        },
        onLeave() {
          const error = this.lastError;
          try { emit({...snapshot(event + '_returned'), caller: this.caller}); }
          catch (failure) { emit({event: 'observation_unavailable', reason: String(failure)}); }
          finally { this.lastError = error; }
        },
      });
    }
    ready = true;
    globalThis.VILLA_CACHE_LIFECYCLE_READY = true;
    globalThis.observeVillaCacheLifecycle('ready');
  }, 500);
})();
