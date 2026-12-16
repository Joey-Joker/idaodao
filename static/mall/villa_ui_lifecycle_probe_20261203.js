// 仅隔离QA：在原7211处理线程调用完整EnterVilla；不直接初始化缓存。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  const started = Date.now();
  let ready = false, done = false, entered = false, lastMode = '', pending = null;
  function snapshot() {
    const mode = at(0x7199fa0), manager = at(0x7166460);
    const registry = at(0x6ee5058).readPointer();
    const furniture = registry.add(0x1d58).readPointer();
    const brush = registry.add(0x1d60).readPointer();
    if (furniture.isNull() || brush.isNull()) throw Error('original resource tables unavailable');
    return {mode: mode.toString(), in_editor: mode.add(8).readU8(),
      villa_map: mode.add(9).readU8(), initialized: at(0x71e3240).readS32(),
      cache_size: manager.add(0x128).readU32(),
      furniture_rows: furniture.add(0x80).readPointer().sub(furniture.add(0x78).readPointer()).toInt32()/0x190,
      brush_rows: brush.add(0x28).readPointer().sub(brush.add(0x20).readPointer()).toInt32()/0x30};
  }
  globalThis.runVillaNativeEditorLifecycle = known => {
    if (!ready || done || known.length === 0) return;
    done = true;
    const result = {kind: 'villa_native_editor_lifecycle', completed: false,
      thread: Process.getCurrentThreadId(), source: known[0], direct_cache_initialize_called: false,
      entry_mode: VILLA_UI_LIFECYCLE_DEFERRED ? 'ui_task' : 'full_entry'};
    let stage = 'precondition';
    try {
      result.before = snapshot();
      if (result.before.villa_map !== 1 || result.before.in_editor !== 0 ||
          result.before.initialized !== 0 || result.before.cache_size !== 0 ||
          result.before.furniture_rows < 1 || result.before.brush_rows < 1)
        throw Error('unexpected original editor/cache precondition');
      const getMode = new NativeFunction(at(0x1c2d670), 'pointer', []);
      const mode = getMode();
      if (!mode.equals(at(0x7199fa0))) throw Error('original VillaMode singleton identity differs');
      stage = 'enter-villa';
      send({...result, kind: 'villa_native_editor_entry_started'});
      if (VILLA_UI_LIFECYCLE_DEFERRED) {
        if (!at(0x5793918).add(16).readPointer().equals(at(0x3702b60)) ||
            !at(0x5793800).add(16).readPointer().equals(at(0x3702b40)))
          throw Error('original UI task invoke slots differ');
        const task = Memory.alloc(8);
        task.writePointer(at(0x5793918));
        new NativeFunction(at(0x3702b60), 'void', ['pointer'], {traps: 'all'})(task);
        result.immediate = snapshot();
        result.queued_at = Date.now();
        pending = result;
        send({...result, kind: 'villa_native_editor_task_queued'});
        return;
      }
      new NativeFunction(at(0x3683e50), 'void', ['pointer'], {traps: 'all'})(mode);
      result.after = snapshot();
      stage = 'step-query';
      result.step = new NativeFunction(at(0x2e2b950), 'int', ['pointer', 'int'])(at(0x7166568), 801);
      if (result.after.in_editor !== 1 || result.after.initialized !== 1 ||
          result.after.cache_size === 0 || result.step < 1)
        throw Error('original EnterVilla did not establish edit mode and cache');
      entered = true;
      result.completed = true;
    } catch (error) {
      result.stage = stage;
      result.reason = String(error);
    }
    send(result);
  };
  const timer = setInterval(() => {
    if (!ready) {
      if (!VILLA_UI_LIFECYCLE_GUARDS.every(row =>
          hex(at(row.site), row.bytes.length/2) === row.bytes)) {
        if (Date.now()-started > 120000) {
          clearInterval(timer);
          send({kind: 'villa_native_editor_guard_timeout'});
        }
        return;
      }
      ready = true;
      send({kind: 'villa_native_editor_probe_ready'});
    }
    if (pending) {
      const result = pending;
      try {
        const value = snapshot();
        if (value.in_editor === 1 && value.initialized === 1 && value.cache_size > 0) {
          result.after = value;
          result.observed_after_ms = Date.now()-result.queued_at;
          result.step = new NativeFunction(at(0x2e2b950), 'int', ['pointer', 'int'])(at(0x7166568), 801);
          if (result.step < 1) throw Error('original editor cache has no wall step');
          result.completed = true;
          entered = true;
          pending = null;
          send(result);
        } else if (Date.now()-result.queued_at > 3000) {
          throw Error('original deferred editor task did not enter within 3 seconds');
        }
      } catch (error) {
        pending = null;
        result.stage = 'deferred-entry';
        result.reason = String(error);
        send(result);
      }
    }
    if (!entered) return;
    try {
      if (typeof globalThis.observeVillaNativePreviewFrame === 'function')
        globalThis.observeVillaNativePreviewFrame();
      const value = snapshot(), state = JSON.stringify(value);
      if (state !== lastMode) {
        lastMode = state;
        send({kind: 'villa_native_editor_state', ...value});
      }
      if (value.in_editor === 0) {
        clearInterval(timer);
        send({kind: 'villa_native_editor_exit_observed', ...value});
        if (typeof globalThis.observeVillaNativePreviewExit === 'function')
          globalThis.observeVillaNativePreviewExit();
      }
    } catch (error) {
      clearInterval(timer);
      send({kind: 'villa_native_editor_observation_error', reason: String(error)});
    }
  }, 250);
})();
