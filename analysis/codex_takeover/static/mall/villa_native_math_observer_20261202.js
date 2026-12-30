// 隔离验收只读当前指令、IAT及导出表，不调用数学函数或修改游戏状态。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va-0x400000);
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  const started = Date.now();
  let emitted = 0;
  const emit = row => {
    if (emitted++ < 96) send({kind: 'villa_native_merge_batch', ...row});
  };
  function installMergeObserver() {
    if (!VILLA_MERGE_ENTRIES.every(row => hex(at(row.site), row.bytes.length/2) === row.bytes)) {
      emit({event: 'code_guard_rejected'});
      return;
    }
    for (const row of VILLA_MERGE_ENTRIES) {
      Interceptor.attach(at(row.site), {
        onEnter(args) {
          const error = this.lastError;
          try {
            this.name = row.name;
            const details = {event: 'entered', name: row.name};
            if (row.name === 'dispatcher') {
              const begin = args[1].readPointer(), end = args[1].add(8).readPointer();
              const size = end.sub(begin).toInt32();
              details.byte_count = size;
              if (size >= 0 && size % 0xa8 === 0 && size/0xa8 <= 64) {
                details.actions = [];
                for (let offset = 0; offset < size; offset += 0xa8) {
                  const action = begin.add(offset);
                  details.actions.push({rid: action.readU64().toString(),
                    template: action.add(0x10).readS32(),
                    kind: action.add(0x78).readS32(), flags: [action.add(0x68).readU8(), action.add(0x69).readU8()]});
                }
              }
            }
            emit(details);
          } catch (failure) {
            emit({event: 'observation_unavailable', name: row.name, reason: String(failure)});
          } finally { this.lastError = error; }
        },
        onLeave(result) {
          const error = this.lastError;
          try { emit({event: 'returned', name: this.name, result: result.toString()}); }
          finally { this.lastError = error; }
        },
      });
    }
    emit({event: 'ready', entries: VILLA_MERGE_ENTRIES});
  }
  const timer = setInterval(() => {
    try {
      const guards = VILLA_MATH_CALLS.flatMap(row => row.guards);
      if (!guards.every(row => hex(at(row.site), row.bytes.length/2) === row.bytes)) {
        if (Date.now()-started < 120000) return;
        clearInterval(timer);
        send({kind: 'villa_native_math_bindings', ready: false, reason: 'callsite code guard timeout',
          actual: guards.map(row => ({site: row.site, bytes: hex(at(row.site), row.bytes.length/2)}))});
        return;
      }
      const exports = new Map();
      const rows = VILLA_MATH_CALLS.map(row => {
        const target = at(row.slot).readPointer();
        const chain = [];
        let address = target;
        for (let index = 0; index < 8; index++) {
          const owner = Process.findModuleByAddress(address);
          let names = [];
          if (owner !== null) {
            if (!exports.has(owner.name)) exports.set(owner.name, owner.enumerateExports());
            names = exports.get(owner.name).filter(item => item.address.equals(address)).map(item => item.name);
          }
          chain.push({address: address.toString(), bytes: hex(address, 32),
            module: owner === null ? null : owner.name,
            module_path: owner === null ? null : owner.path,
            export_rva: owner === null ? null : address.sub(owner.base).toString(), names});
          if (names.includes(row.expected)) break;
          if (address.readU8() === 0xe9) {
            address = address.add(5).add(address.add(1).readS32());
          } else if (address.readU16() === 0x25ff) {
            address = address.add(6).add(address.add(2).readS32()).readPointer();
          } else {
            break;
          }
        }
        return {...row, runtime_target: target.toString(), chain,
          export_resolved: chain.some(item => item.names.includes(row.expected))};
      });
      clearInterval(timer);
      send({kind: 'villa_native_math_bindings', ready: true,
        exports_resolved: rows.every(row => row.export_resolved), rows});
      if (typeof VILLA_MERGE_PROBE_GUARDS !== 'undefined')
        globalThis.VILLA_MERGE_PROBE_VERIFIED = VILLA_MERGE_PROBE_GUARDS.every(row =>
          hex(at(row.site), row.bytes.length/2) === row.bytes);
      installMergeObserver();
    } catch (error) {
      clearInterval(timer);
      send({kind: 'villa_native_math_bindings', ready: false, reason: String(error)});
    }
  }, 500);
})();
