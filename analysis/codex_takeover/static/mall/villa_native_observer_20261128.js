// 隔离验收原消息与实体观察；有明确数学探针时由原7211线程调用一次。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
      b => b.toString(16).padStart(2, '0')).join('');
  const guards = [
    [0x2e272a0, '40574883ec4048c7442420feffffff48895c2450'],
    [0x2e27330, '40574883ec4048c7442420feffffff48895c2450'],
    [0x2e273c0, '40574883ec4048c7442420feffffff48895c2450'],
    [0x2962c40, '488b420c488901f30f104214f30f104a18f30f10521c'],
    [0x36d5360, '40574883ec3048c7442420feffffff48895c2440'],
  ];
  const known = new Set();
  const observedTemplates = globalThis.VILLA_NATIVE_OBSERVER_TEMPLATES || [3021, 801];
  const started = Date.now();
  let emitted = 0;
  const emit = row => {
    if (emitted++ < 64) send(Object.assign({kind: 'villa_native_observed'}, row));
  };
  function snapshot(p) {
    return {parent: p.readU64().toString(),
      position: [p.add(12).readFloat(), p.add(16).readFloat(), p.add(20).readFloat()]};
  }
  function install() {
    for (const [va, mid] of [[0x2e272a0, 0x7211], [0x2e27330, 0x7212], [0x2e273c0, 0x7213]]) {
      Interceptor.attach(at(va), {
        onEnter(args) {
          const error = this.lastError;
          try { this.count = args[0].add(4).readS32(); }
          finally { this.lastError = error; }
        },
        onLeave() {
          const error = this.lastError;
          try {
            emit({event: 'handler_returned', mid, count: this.count});
            if (typeof globalThis.observeVillaCacheLifecycle === 'function')
              globalThis.observeVillaCacheLifecycle('handler_' + mid.toString(16) + '_returned');
            if (typeof globalThis.observeVillaMergedEntities === 'function')
              globalThis.observeVillaMergedEntities(mid, Array.from(known));
            if (mid === 0x7211 && typeof globalThis.runVillaNativeMathSamples === 'function')
              globalThis.runVillaNativeMathSamples();
            if (mid === 0x7211 && typeof globalThis.runVillaNativeMergeBatch === 'function')
              globalThis.runVillaNativeMergeBatch(Array.from(known));
            if (mid === 0x7211 && typeof globalThis.runVillaNativeEditorLifecycle === 'function')
              globalThis.runVillaNativeEditorLifecycle(Array.from(known));
            if (typeof globalThis.observeVillaNativePreviewEntry === 'function')
              globalThis.observeVillaNativePreviewEntry(mid, Array.from(known));
          }
          finally { this.lastError = error; }
        },
      });
    }
    Interceptor.attach(at(0x2962c40), {
      onEnter(args) {
        const error = this.lastError;
        try {
          this.selected = this.returnAddress.equals(at(0x36d6adb)) && observedTemplates.includes(args[1].add(8).readS32());
          if (this.selected) {
            this.entity = args[1].readU64().toString();
            this.target = args[0];
            known.add(this.entity);
          }
        } finally { this.lastError = error; }
      },
      onLeave() {
        const error = this.lastError;
        try {
          if (this.selected) emit(Object.assign({event: 'entity_registered', entity: this.entity}, snapshot(this.target)));
        } finally { this.lastError = error; }
      },
    });
    Interceptor.attach(at(0x36d5360), {
      onEnter(args) { this.entity = args[1].toString(10); },
      onLeave(result) {
        const error = this.lastError;
        try {
          if (known.has(this.entity)) emit(Object.assign({event: 'entity_lookup', entity: this.entity,
              found: !result.isNull()}, result.isNull() ? {} : snapshot(result.add(0x20))));
        } finally { this.lastError = error; }
      },
    });
    emit({event: 'ready', guarded_addresses: guards.map(([va]) => '0x'+va.toString(16))});
  }
  const timer = setInterval(() => {
    try {
      if (guards.every(([va, bytes]) => hex(at(va), bytes.length/2) === bytes)) {
        clearInterval(timer);
        install();
      } else if (Date.now()-started > 120000) {
        clearInterval(timer);
        emit({event: 'code_guard_unavailable', actual: guards.map(([va, bytes]) =>
          ['0x'+va.toString(16), hex(at(va), bytes.length/2)])});
      }
    } catch (error) {
      clearInterval(timer);
      emit({event: 'observer_unavailable', reason: String(error)});
    }
  }, 500);
})();
