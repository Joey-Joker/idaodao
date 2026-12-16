// 仅隔离验收启用：在原7211处理线程执行已定位float(float)数学槽。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va-0x400000);
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  const values = {
    roundf: [-2.5, -1.5, -0.5, -0, 0, 0.5, 1.5, 2.5, 17.25],
    sqrtf: [0, 0.25, 1, 2, 4, 10000],
    sinf: [-Math.PI, -Math.PI/2, -0.5, -0, 0, 0.5, Math.PI/2, Math.PI],
    cosf: [-Math.PI, -Math.PI/2, -0.5, -0, 0, 0.5, Math.PI/2, Math.PI],
    acosf: [-1, -0.5, -0, 0, 0.5, 1],
  };
  const buffer = new ArrayBuffer(4), view = new DataView(buffer);
  function bits(value) {
    view.setFloat32(0, value, true);
    return view.getUint32(0, true);
  }
  let done = false;
  globalThis.runVillaNativeMathSamples = () => {
    if (done) return;
    done = true;
    const rows = [];
    try {
      const guards = VILLA_MATH_CALLS.flatMap(row => row.guards);
      if (!guards.every(row => hex(at(row.site), row.bytes.length/2) === row.bytes))
        throw Error('original math callsite/thunk guard changed');
      const unique = new Map(VILLA_MATH_CALLS.map(row => [row.slot, row]));
      for (const row of unique.values()) {
        const target = at(row.slot).readPointer();
        const calculate = new NativeFunction(target, 'float', ['float']);
        const samples = values[row.expected].map(value => {
          view.setFloat32(0, value, true);
          const argument = view.getFloat32(0, true);
          const argument_bits = bits(argument);
          const returned = calculate(argument);
          return {argument, argument_bits, returned, return_bits: bits(returned)};
        });
        rows.push({slot: row.slot, expected: row.expected, target: target.toString(), samples});
      }
      send({kind: 'villa_native_math_samples', completed: true, thread: Process.getCurrentThreadId(), rows});
    } catch (error) {
      send({kind: 'villa_native_math_samples', completed: false, thread: Process.getCurrentThreadId(),
        reason: String(error), rows});
    }
  };
})();
