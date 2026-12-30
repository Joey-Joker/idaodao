// 隔离QA：原根缓存与一字节候选副本；仅临时缓存，不提交动作。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  const config = VILLA_NATIVE_ROOT_CACHE_CONFIG;
  let done = false;
  globalThis.runVillaNativeMergeBatch = known => {
    if (done || !known.length) return;
    done = true;
    let stage = 'guards';
    const report = {kind: 'villa_native_root_cache_probe', completed: false,
      thread: Process.getCurrentThreadId(), cases: [], benchmarks: [],
      synthetic_missing_parents: true, original_code_changed: false,
      scene_or_network_submitted: false};
    try {
      for (const row of config.guards) {
        if (hex(at(row.address), row.hex.length / 2) !== row.hex)
          throw Error('native root guard differs: ' + row.address.toString(16));
      }
      const root = config.root;
      const originalHex = hex(at(root.address), root.size);
      const copies = [];
      stage = 'clone-relocation';
      for (const candidate of [false, true]) {
        const copy = Memory.alloc(Process.pageSize, {near: at(root.address), maxDistance: 0x40000000});
        const raw = Uint8Array.from(originalHex.match(/../g), b => parseInt(b, 16));
        const view = new DataView(raw.buffer);
        for (const call of root.calls) {
          const delta = at(call.target).sub(copy.add(call.offset + 5));
          const signed = delta.toInt32();
          if (!copy.add(call.offset + 5).add(signed).equals(at(call.target)))
            throw Error('clone call outside rel32 range');
          view.setInt32(call.offset + 1, signed, true);
        }
        if (candidate) raw[root.branch_offset] = 0xeb;
        copy.writeByteArray(raw);
        if (!Memory.protect(copy, Process.pageSize, 'r-x')) throw Error('clone protection failed');
        if (hex(copy, root.size) !== Array.from(raw, b => b.toString(16).padStart(2, '0')).join(''))
          throw Error('clone readback differs');
        copies.push(copy);
      }
      const entries = [at(root.address), ...copies];
      const functions = entries.map(p => new NativeFunction(p, 'uint64', ['pointer', 'pointer']));
      const initialize = new NativeFunction(at(0x7f7370), 'void', ['pointer']);
      const clearNodes = new NativeFunction(at(0x7e68f0), 'void', ['pointer', 'pointer']);
      const manager = new NativeFunction(at(0x1ab6a10), 'pointer', [])();
      const lookup = new NativeFunction(at(0x36d5290), 'uchar', ['pointer', 'uint64', 'pointer']);
      const originalLookup = Memory.alloc(0x70);
      const input = Memory.alloc(0x70);
      if (!lookup(manager.add(0x18).readPointer(), uint64(known[0]), originalLookup))
        throw Error('live source unavailable');
      input.writeByteArray(originalLookup.readByteArray(0x70));
      input.writeU64(uint64(config.synthetic_rid));
      input.add(0x63).writeU8(0);
      for (const parent of config.parents) {
        if (parent !== '0' && lookup(manager.add(0x18).readPointer(), uint64(parent), Memory.alloc(0x70)))
          throw Error('synthetic parent unexpectedly exists in live scene');
      }
      const clean = map => {
        clearNodes(map, map.add(0x10).readPointer());
        initialize(map);
        if (!map.readPointer().equals(map) || !map.add(8).readPointer().equals(map) ||
            !map.add(0x10).readPointer().isNull() || map.add(0x20).readU32() !== 0)
          throw Error('scratch cache cleanup failed');
      };
      stage = 'native-cache-sequence';
      const names = ['original', 'relocated_original', 'recompute_candidate'];
      for (let f = 0; f < functions.length; f++) {
        const map = Memory.alloc(0x28);
        initialize(map);
        const result = {name: names[f], queries: []};
        try {
          for (const parent of config.parents) {
            input.add(0x20).writeU64(uint64(parent));
            const returned = functions[f](map, input).toString();
            result.queries.push({parent, returned, matches_input: returned === parent,
              count: map.add(0x20).readU32()});
          }
        } finally {
          clean(map);
          result.cache_cleaned = true;
        }
        report.cases.push(result);
      }
      if (JSON.stringify(report.cases[0].queries) !== JSON.stringify(report.cases[1].queries))
        throw Error('relocated original differs from current original');
      if (report.cases[0].queries.every(q => q.matches_input) ||
          !report.cases[2].queries.every(q => q.matches_input))
        throw Error('baseline/candidate did not distinguish stale root');
      stage = 'native-repeat-timing';
      const benchmark = new CModule('typedef unsigned long long U;\n' +
        'typedef U (*Root)(void *, void *);\n' +
        'U run(void *fn, void *map, void *info, unsigned int n) {' +
        'U result=0; unsigned int i; for(i=0;i<n;i++) result+=((Root)fn)(map,info); return result;}');
      const repeat = new NativeFunction(benchmark.run, 'uint64', ['pointer','pointer','pointer','uint']);
      const kernel = Process.getModuleByName('kernel32.dll');
      const counter = new NativeFunction(kernel.getExportByName('QueryPerformanceCounter'), 'int', ['pointer']);
      const frequency = new NativeFunction(kernel.getExportByName('QueryPerformanceFrequency'), 'int', ['pointer']);
      const clock = Memory.alloc(8);
      if (!frequency(clock)) throw Error('performance frequency unavailable');
      const ticks = Number(clock.readU64().toString());
      input.add(0x20).writeU64(uint64(config.parents[0]));
      for (let f = 0; f < entries.length; f++) {
        const map = Memory.alloc(0x28);
        initialize(map);
        try {
          functions[f](map, input);
          for (let trial = 0; trial < 3; trial++) {
            if (!counter(clock)) throw Error('performance counter unavailable');
            const before = clock.readS64();
            const checksum = repeat(entries[f], map, input, config.repeats).toString();
            if (!counter(clock)) throw Error('performance counter unavailable');
            const elapsed = Number(clock.readS64().sub(before).toString()) / ticks;
            report.benchmarks.push({name: names[f], trial, repeats: config.repeats,
              seconds: elapsed, checksum, cache_count: map.add(0x20).readU32()});
          }
        } finally { clean(map); }
      }
      benchmark.dispose();
      report.live_source_unchanged = lookup(manager.add(0x18).readPointer(), uint64(known[0]), input) !== 0 &&
        hex(input, 0x70) === hex(originalLookup, 0x70);
      report.original_function_unchanged = hex(at(root.address), root.size) === originalHex;
      if (!report.live_source_unchanged || !report.original_function_unchanged)
        throw Error('original source or code changed during scratch probe');
      report.clone_addresses = copies.map(p => p.toString());
      report.completed = true;
    } catch (error) {
      report.stage = stage;
      report.reason = String(error);
    }
    send(report);
  };
})();
