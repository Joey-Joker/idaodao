// 隔离验收只读原实体BasicInfo；不初始化缓存或写入场景。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const started = Date.now();
  let lookup = null, sequence = 0;
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  globalThis.observeVillaMergedEntities = (mid, known) => {
    if (lookup === null || !known.length) return;
    const info = Memory.alloc(0x70);
    const rows = known.map(entity => {
      const found = lookup(at(0x7166460).add(0x18).readPointer(), uint64(entity), info) !== 0;
      if (!found) return {entity, found};
      return {entity, found, template: info.add(8).readS32(),
        parent: info.add(0x20).readU64().toString(),
        position: [0x2c, 0x30, 0x34].map(offset => info.add(offset).readFloat()),
        merged: info.add(0x4c).readS32(),
        relative_quaternion: [0x50, 0x54, 0x58, 0x5c].map(offset => info.add(offset).readFloat())};
    });
    send({kind: 'villa_merged_consumption', mid, sequence: sequence++,
      thread: Process.getCurrentThreadId(), rows});
  };
  const timer = setInterval(() => {
    if (!VILLA_MERGED_CONSUMPTION_GUARDS.every(row =>
        hex(at(row.site), row.bytes.length / 2) === row.bytes)) {
      if (Date.now() - started > 120000) {
        clearInterval(timer);
        send({kind: 'villa_merged_consumption_unavailable', reason: 'code guard timeout'});
      }
      return;
    }
    clearInterval(timer);
    lookup = new NativeFunction(at(0x36d5290), 'uchar', ['pointer', 'uint64', 'pointer']);
    send({kind: 'villa_merged_consumption_ready', guards: VILLA_MERGED_CONSUMPTION_GUARDS});
  }, 500);
})();
