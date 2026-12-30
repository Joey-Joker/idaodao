// 隔离验收：三面真实墙体只作为读取源；原批次输出不提交场景、网络或存档。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  let done = false;
  globalThis.runVillaNativeMergeBatch = known => {
    if (done || known.length < 3 || globalThis.VILLA_MERGE_PROBE_VERIFIED !== true ||
        globalThis.VILLA_CACHE_LIFECYCLE_READY !== true) return;
    done = true;
    let stage = 'functions';
    const report = {kind: 'villa_native_edit_matrix', completed: false,
      thread: Process.getCurrentThreadId(), sources: known.slice(0, 3), cases: []};
    try {
      const manager = new NativeFunction(at(0x1ab6a10), 'pointer', [])();
      const lookup = new NativeFunction(at(0x36d5290), 'uchar', ['pointer', 'uint64', 'pointer']);
      const allocator = at(0x67ed1b0).readPointer();
      const allocate = new NativeFunction(allocator.readPointer().add(8).readPointer(),
        'pointer', ['pointer', 'uint64', 'uint32']);
      const destroy = new NativeFunction(at(0x2e4caf0), 'void', ['pointer']);
      const dispatch = new NativeFunction(at(0x2e26110), 'void', ['pointer', 'pointer'], {traps: 'all'});
      const step = new NativeFunction(at(0x2e2b950), 'int', ['pointer', 'int']);
      function runCase(name, specs) {
        stage = name;
        const result = {name, step: step(manager.add(0x108), 801), inputs: [], actions: []};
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
        const stride = 0xa8, capacity = 32;
        const data = allocate(allocator, capacity * stride, 8);
        if (data.isNull()) throw Error('game action allocation failed');
        data.writeByteArray(new Uint8Array(capacity * stride));
        const vector = Memory.alloc(24);
        vector.writePointer(data);
        vector.add(8).writePointer(data);
        vector.add(16).writePointer(data.add(capacity * stride));
        try {
          for (let index = 0; index < specs.length; index++) {
            const spec = specs[index], row = data.add(index * stride), info = row.add(8);
            const rid = report.sources[spec.source];
            if (!lookup(manager.add(0x18).readPointer(), uint64(rid), info))
              throw Error('live source lookup failed: ' + rid);
            vector.add(8).writePointer(row.add(stride));
            if (info.add(8).readS32() !== 801) throw Error('live source is not ordinary wall 801');
            row.writeU64(uint64(rid));
            info.add(0x2c).writeFloat(info.add(0x2c).readFloat() + spec.dx);
            row.add(0x78).writeS32(spec.kind);
            result.inputs.push({rid, kind: spec.kind, template: info.add(8).readS32(),
              parent: info.add(0x20).readU64().toString(),
              position: [0x2c, 0x30, 0x34].map(offset => info.add(offset).readFloat()),
              quaternion: [0x3c, 0x40, 0x44, 0x48].map(offset => info.add(offset).readFloat()),
              merged: info.add(0x4c).readS32(), flags: [0x60, 0x61, 0x62, 0x63].map(offset => info.add(offset).readU8())});
          }
          send({kind: 'villa_native_edit_matrix_case_started', name, step: result.step, inputs: result.inputs});
          dispatch(controller, vector);
          const begin = vector.readPointer(), bytes = vector.add(8).readPointer().sub(begin).toInt32();
          if (bytes % stride || bytes < specs.length * stride || bytes > capacity * stride)
            throw Error('unexpected native output size: ' + bytes);
          for (let index = 0; index < bytes / stride; index++) {
            const row = begin.add(index * stride), info = row.add(8);
            result.actions.push({rid: row.readU64().toString(), kind: row.add(0x78).readS32(),
              template: info.add(8).readS32(), merged: info.add(0x4c).readS32(),
              position: [0x2c, 0x30, 0x34].map(offset => info.add(offset).readFloat()),
              relative_quaternion: [0x50, 0x54, 0x58, 0x5c].map(offset => info.add(offset).readFloat())});
          }
          result.controller_empty = [0x30, 0x58].every(offset => {
            const head = controller.add(offset);
            return head.readPointer().equals(head) && head.add(8).readPointer().equals(head) &&
              head.add(0x10).readPointer().isNull() && head.add(0x20).readU32() === 0;
          });
          if (!result.controller_empty) throw Error('original controller cleanup left nodes');
        } finally {
          destroy(vector);
          result.vector_destroyed = true;
        }
        return result;
      }
      const last = kind => [{source: 2, kind, dx: 0}];
      report.cases.push(runCase('before_cache_add_endpoint', last(0)));
      stage = 'original-cache-initialize';
      report.cache_initialization = {flag_before: at(0x71e3240).readS32(),
        size_before: manager.add(0x128).readU32()};
      new NativeFunction(at(0x36d9eb0), 'void', ['pointer'])(manager);
      report.cache_initialization.flag_after = at(0x71e3240).readS32();
      report.cache_initialization.size_after = manager.add(0x128).readU32();
      globalThis.observeVillaCacheLifecycle('after_matrix_cache_initialize');
      report.cases.push(runCase('after_cache_add_endpoint', last(0)));
      report.cases.push(runCase('modify_endpoint_detach', [{source: 2, kind: 1, dx: 100}]));
      report.cases.push(runCase('delete_endpoint', last(2)));
      report.cases.push(runCase('delete_middle', [{source: 1, kind: 2, dx: 0}]));
      report.cases.push(runCase('delete_all', [0, 1, 2].map(source => ({source, kind: 2, dx: 0}))));
      report.completed = true;
    } catch (error) {
      report.stage = stage;
      report.reason = String(error);
    }
    send(report);
  };
})();
