// 隔离验收：临时动作和空controller执行原Add批次，不提交输出到场景或网络。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  let done = false, active = false, ready = false;
  const entries = [];
  const sites = [[0x2e26110, 'dispatcher'], [0x2e22560, 'prepare'],
    [0x2e223c0, 'cache-frame'], [0x2e23970, 'add'], [0x2e22990, 'rebuild'],
    [0x2e25b00, 'output'], [0x36d9eb0, 'cache-initialize'],
    [0x2e2b9f0, 'intersection-classification'], [0x2e223a0, 'add-gate'],
    [0x2e2b950, 'step-lookup']];
  const counters = Memory.alloc((sites.length + 1) * 4);
  counters.writeByteArray(new Uint8Array((sites.length + 1) * 4));
  let counterModule = null;
  const counterSnapshot = () => Object.fromEntries(sites.map((row, index) =>
    [row[1], counters.add((index + 1) * 4).readU32()]));
  globalThis.runVillaNativeMergeBatch = known => {
    if (done || !ready || known.length === 0) return;
    done = true;
    let stage = 'guards', vector = null, destroy = null;
    const report = {kind: 'villa_native_batch_probe', completed: false,
      thread: Process.getCurrentThreadId(), input_fixture: 'two temporary Add rows copied from live 801',
      controller_fixture: 'empty scratch controller matching original 36d9550 initialization'};
    try {
      if (globalThis.VILLA_MERGE_PROBE_VERIFIED !== true)
        throw Error('original batch code guard mismatch');
      stage = 'functions';
      const manager = new NativeFunction(at(0x1ab6a10), 'pointer', [])();
      stage = 'original-cache-initialize';
      report.cache_initialization = {entry: '0x36d9eb0',
        flag_before: at(0x71e3240).readS32(), size_before: manager.add(0x128).readU32()};
      send({kind: 'villa_native_cache_probe_started', thread: report.thread,
        manager: manager.toString(), ...report.cache_initialization});
      counters.writeU32(1);
      new NativeFunction(at(0x36d9eb0), 'void', ['pointer'], {traps: 'all'})(manager);
      counters.writeU32(0);
      report.cache_initialization.flag_after = at(0x71e3240).readS32();
      report.cache_initialization.size_after = manager.add(0x128).readU32();
      report.cache_initialization.native_entries = counterSnapshot();
      if (typeof globalThis.observeVillaCacheLifecycle === 'function')
        globalThis.observeVillaCacheLifecycle('after_explicit_cache_initialize');
      stage = 'functions';
      const lookup = new NativeFunction(at(0x36d5290), 'uchar', ['pointer', 'uint64', 'pointer']);
      const allocator = at(0x67ed1b0).readPointer();
      const allocate = new NativeFunction(allocator.readPointer().add(8).readPointer(),
        'pointer', ['pointer', 'uint64', 'uint32']);
      destroy = new NativeFunction(at(0x2e4caf0), 'void', ['pointer']);
      const dispatch = new NativeFunction(at(0x2e26110), 'void', ['pointer', 'pointer'], {traps: 'all'});
      const controller = Memory.alloc(0x80);
      controller.writeByteArray(new Uint8Array(0x80));
      for (const [offset, table] of [[0, 0x56b8b70], [8, 0x56b8900],
          [0x10, 0x56b8c38], [0x20, 0x56b8b30]]) controller.add(offset).writePointer(at(table));
      controller.add(0x18).writePointer(controller);
      controller.add(0x28).writePointer(controller.add(8));
      for (const offset of [0x30, 0x58]) {
        const head = controller.add(offset);
        head.writePointer(head);
        head.add(8).writePointer(head);
      }
      const capacity = 32, stride = 0xa8;
      const data = allocate(allocator, capacity*stride, 8);
      if (data.isNull()) throw Error('game action allocation failed');
      data.writeByteArray(new Uint8Array(capacity*stride));
      vector = Memory.alloc(24);
      vector.writePointer(data);
      vector.add(8).writePointer(data);
      vector.add(16).writePointer(data.add(capacity*stride));
      stage = 'live-source-info';
      const inputs = [];
      for (let index = 0; index < 2; index++) {
        const row = data.add(index*stride), info = row.add(8);
        if (!lookup(manager.add(0x18).readPointer(), uint64(known[0]), info))
          throw Error('live 801 BasicInfo lookup failed');
        vector.add(8).writePointer(row.add(stride));
        if (info.add(8).readS32() !== 801) throw Error('source is not ordinary wall 801');
        const rid = uint64('9079256848779972608').add(index);
        row.writeU64(rid);
        info.writeU64(rid);
        info.add(0x2c).writeFloat(info.add(0x2c).readFloat() + (index+1)*100);
        info.add(0x4c).writeS32(0);
        info.add(0x60).writeU8(1);
        info.add(0x61).writeU8(1);
        row.add(0x78).writeS32(0);
        inputs.push({rid: rid.toString(), source: known[0], template: 801,
          parent: info.add(0x20).readU64().toString(),
          position: [0x2c, 0x30, 0x34].map(offset => info.add(offset).readFloat()),
          quaternion: [0x3c, 0x40, 0x44, 0x48].map(offset => info.add(offset).readFloat()),
          flags: [0x60, 0x61, 0x62, 0x63].map(offset => info.add(offset).readU8())});
      }
      report.inputs = inputs;
      stage = 'native-resource-classification';
      report.resources = {};
      for (const [name, address, type] of [['intersection', 0x2e2b9f0, 'uchar'],
          ['edge', 0x2e2bbb0, 'uchar'], ['blocking', 0x2e2ca00, 'uchar'],
          ['logical', 0x2e2bd70, 'int']]) {
        report.resources[name] = new NativeFunction(at(address), type, ['pointer', 'int'],
          {traps: 'all'})(manager, 801);
      }
      const real = new NativeFunction(at(0x2e2bf20), 'int', ['pointer', 'int', 'int'], {traps: 'all'});
      report.resources.real = [real(manager, 801, 1), real(manager, 801, 2)];
      report.resources.step = new NativeFunction(at(0x2e2b950), 'int', ['pointer', 'int'],
        {traps: 'all'})(manager.add(0x108), 801);
      stage = 'native-dispatch';
      send({kind: 'villa_native_batch_probe_started', thread: report.thread, inputs});
      active = true;
      counters.writeU32(1);
      dispatch(controller, vector);
      counters.writeU32(0);
      active = false;
      report.native_entries = counterSnapshot();
      stage = 'read-output';
      const begin = vector.readPointer(), end = vector.add(8).readPointer();
      const bytes = end.sub(begin).toInt32();
      if (bytes % stride || bytes < 2*stride || bytes > capacity*stride)
        throw Error('unexpected output action vector size ' + bytes);
      report.actions = [];
      for (let index = 0; index < bytes/stride; index++) {
        const row = begin.add(index*stride), info = row.add(8);
        report.actions.push({rid: row.readU64().toString(), kind: row.add(0x78).readS32(),
          template: info.add(8).readS32(), merged: info.add(0x4c).readS32(),
          relative_quaternion: [0x50, 0x54, 0x58, 0x5c].map(offset => info.add(offset).readFloat())});
      }
      report.controller_empty = [0x30, 0x58].every(offset => {
        const head = controller.add(offset);
        return head.readPointer().equals(head) && head.add(8).readPointer().equals(head)
          && head.add(0x10).readPointer().isNull() && head.add(0x20).readU32() === 0;
      });
      report.entries = entries;
      report.completed = true;
      stage = 'vector-cleanup';
    } catch (error) {
      report.reason = String(error);
      report.stage = stage;
      report.entries = entries;
    } finally {
      active = false;
      counters.writeU32(0);
      if (vector !== null) {
        try { destroy(vector); report.vector_destroyed = true; }
        catch (error) { report.cleanup_error = String(error); report.completed = false; }
      }
      send(report);
    }
  };
  const timer = setInterval(() => {
    if (globalThis.VILLA_MERGE_PROBE_VERIFIED === false) {
      clearInterval(timer);
      send({kind: 'villa_native_batch_probe', completed: false, stage: 'guards',
        mismatches: VILLA_MERGE_PROBE_GUARDS.filter(row =>
          hex(at(row.site), row.bytes.length/2) !== row.bytes).map(row =>
          ({site: row.site, expected: row.bytes, actual: hex(at(row.site), row.bytes.length/2)}))});
      return;
    }
    if (globalThis.VILLA_MERGE_PROBE_VERIFIED !== true) return;
    if (globalThis.VILLA_CACHE_LIFECYCLE_READY !== true) return;
    clearInterval(timer);
    // 原生回调避免把JS回调重入抑制误判为游戏内部函数没有执行。
    counterModule = new CModule('extern unsigned int probe_counters[];\n' +
      sites.map((row, index) => 'void entry_' + index + '(void *context) {' +
        'if (probe_counters[0]) probe_counters[' + (index + 1) + ']++;}').join('\n'),
      {probe_counters: counters});
    for (let index = 0; index < sites.length; index++)
      Interceptor.attach(at(sites[index][0]), {onEnter: counterModule['entry_' + index]});
    for (const [site, name] of [[0x2e22560, 'prepare'], [0x2e223c0, 'cache-frame'],
        [0x2e23970, 'add'], [0x2e22990, 'rebuild'], [0x2e25b00, 'output']]) {
      Interceptor.attach(at(site), {
        onEnter(args) {
          const error = this.lastError;
          try {
            this.selected = active;
            if (this.selected) entries.push({name, event: 'enter'});
          } finally { this.lastError = error; }
        },
        onLeave(value) {
          const error = this.lastError;
          try {
            if (this.selected) entries.push({name, event: 'return', value: value.toString()});
          } finally { this.lastError = error; }
        },
      });
    }
    ready = true;
  }, 500);
})();
