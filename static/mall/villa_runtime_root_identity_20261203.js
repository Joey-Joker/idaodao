// 仅隔离QA：读取运行时函数身份，不改客户端代码或根缓存。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const hex = (pointer, count) => Array.from(new Uint8Array(pointer.readByteArray(count)),
    b => b.toString(16).padStart(2, '0')).join('');
  const started = Date.now();
  let lastError = null, sampled = false;
  const timer = setInterval(() => {
    const elapsed = Date.now() - started;
    try {
      const functions = VILLA_RUNTIME_ROOT_FUNCTIONS.map(row => {
        const observed = hex(at(row.address), row.size);
        return {address: row.address, size: row.size, observed_hex: observed,
          historical_equal: observed === row.expected_hex};
      });
      const equal = functions.every(row => row.historical_equal);
      if (!equal && elapsed < 90000) {
        if (!sampled) {
          sampled = true;
          send({kind: 'villa_runtime_root_identity_sample', read_only: true,
            module: module.name, base: module.base.toString(), elapsed_ms: elapsed,
            all_historical_equal: false, functions, last_error: lastError});
        }
        return;
      }
      clearInterval(timer);
      send({kind: 'villa_runtime_root_identity', read_only: true,
        module: module.name, base: module.base.toString(), elapsed_ms: elapsed,
        all_historical_equal: equal, functions, last_error: lastError});
    } catch (error) {
      lastError = String(error);
      if (elapsed < 90000) return;
      clearInterval(timer);
      send({kind: 'villa_runtime_root_identity', read_only: true,
        module: module.name, elapsed_ms: elapsed, all_historical_equal: false, error: lastError});
    }
  }, 500);
})();
