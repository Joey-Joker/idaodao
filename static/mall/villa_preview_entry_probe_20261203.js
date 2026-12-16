// 隔离QA：从Flash参数转换后的原事件边界选择墙体，不写预览坐标或调用融合分派器。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const va = p => p.isNull() ? null : p.sub(module.base).add(0x400000).toString();
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  let done = false, selected = false, frameSamples = 0, previewManager = null;
  function identity(p) {
    const table = p.readPointer(), col = table.sub(8).readPointer();
    return {vtable: va(table), type: module.base.add(col.add(12).readU32()).add(16).readCString()};
  }
  function state() {
    const manager = at(0x6fb5e40), current = manager.add(0xc0).readPointer();
    const held = manager.add(0xb8).readPointer();
    const value = {manager: manager.toString(), current: current.toString(), held: held.toString(),
      in_editor: at(0x7199fa8).readU8(), villa_map: at(0x7199fa9).readU8()};
    if (!current.isNull()) {
      const table = current.readPointer(), col = table.sub(8).readPointer();
      value.current_vtable = va(table);
      value.current_type = module.base.add(col.add(12).readU32()).add(16).readCString();
      value.event_slot = va(table.add(16).readPointer());
      value.state_link_at_8 = current.add(8).readPointer().toString();
      if (table.equals(at(0x57943a8))) {
        const tool = current.add(0x78).readPointer();
        value.plane = {field70: current.add(0x70).readU8(), field98: current.add(0x98).readU8(),
          tool: tool.toString()};
        if (!tool.isNull()) value.plane.tool_identity = identity(tool);
      }
    }
    if (previewManager !== null) {
      const preview = previewManager.add(0x28).readPointer();
      const control = previewManager.add(0x48).readPointer();
      const controlRange = Process.findRangeByAddress(control);
      const mappedControl = controlRange !== null && controlRange.protection.includes('r');
      value.preview = {manager: previewManager.toString(), manager_va: va(previewManager),
        manager_raw_70: hex(previewManager, 0x70),
        pointer: preview.toString(), control: control.toString(), control_mapped: mappedControl};
      if (mappedControl) value.preview.control_field4 = control.add(4).readS32();
      if (!preview.isNull() && value.preview.control_field4 === 0) {
        value.preview.first_qword = preview.readU64().toString();
        value.preview.raw_90 = hex(preview, 0x90);
        value.preview.field44 = preview.add(0x44).readS32();
        value.preview.field81 = preview.add(0x81).readU8();
      }
    }
    if (!held.isNull()) {
      value.held_tag = held.add(15).readU8();
      if (value.held_tag === 8) {
        const block = held.readPointer(), vector = block.readPointer(), begin = vector.readPointer();
        const bytes = vector.add(8).readPointer().sub(begin).toInt32();
        if (bytes < 0 || bytes % 16 || bytes > 256) throw Error('unexpected retained argument vector size');
        value.held_refcount = block.add(8).readS32();
        value.held_values = Array.from({length: bytes/16}, (_, i) =>
          ({tag: begin.add(i*16+15).readU8(), value: begin.add(i*16).readS32()}));
      }
    }
    return value;
  }
  globalThis.observeVillaNativePreviewEntry = (mid, known) => {
    if (done) {
      if (mid === 0x7212) {
        try { send({kind: 'villa_native_preview_later_state', mid, state: state()}); }
        catch (error) { send({kind: 'villa_native_preview_observation_error', reason: String(error)}); }
      }
      return;
    }
    if (mid !== 0x7213) return;
    done = true;
    const result = {kind: 'villa_native_preview_entry', completed: false,
      thread: Process.getCurrentThreadId(), source: known[0], inputs: VILLA_PREVIEW_ARGUMENTS,
      direct_merge_dispatch_called: false, preview_coordinates_written: false};
    let event = null, released = false, stage = 'code-guards';
    try {
      if (!VILLA_PREVIEW_GUARDS.every(row => hex(at(row.site), row.bytes.length/2) === row.bytes))
        throw Error('original preview entry code guards differ');
      stage = 'original-preview-manager';
      previewManager = new NativeFunction(at(0x1ab6a10), 'pointer', [])();
      result.preview_manager_getter = {returned: previewManager.toString(), returned_va: va(previewManager),
        code_74: hex(at(0x1ab6a10), 0x74)};
      stage = 'before-selection-state';
      result.before = state();
      if (result.before.in_editor !== 1 || result.before.villa_map !== 1 ||
          result.before.current === '0x0') throw Error('original edit state not ready');
      const manager = new NativeFunction(at(0x1a6a180), 'pointer', [])();
      if (!manager.equals(at(0x6fb5e40))) throw Error('PlaceOperationManager singleton differs');
      stage = 'native-arguments';
      const allocator = at(0x67ed1b0).readPointer();
      const allocate = new NativeFunction(allocator.readPointer().add(8).readPointer(),
        'pointer', ['pointer', 'uint64', 'uint32']);
      const vector = allocate(allocator, 24, 4), block = allocate(allocator, 16, 4);
      if (vector.isNull() || block.isNull()) throw Error('native argument allocation failed');
      vector.writeByteArray(new Uint8Array(24));
      block.writeByteArray(new Uint8Array(16));
      block.writePointer(vector);
      block.add(8).writeS32(1);
      event = Memory.alloc(24);
      event.writeByteArray(new Uint8Array(24));
      event.add(8).writePointer(block);
      event.add(23).writeU8(8);
      const item = Memory.alloc(16);
      const append = new NativeFunction(at(0x76ac00), 'void', ['pointer', 'pointer']);
      for (const value of VILLA_PREVIEW_ARGUMENTS) {
        item.writeByteArray(new Uint8Array(16));
        item.writeS32(value);
        item.add(15).writeU8(2);
        append(vector, item);
      }
      const key = Memory.alloc(8);
      key.writeByteArray(new Uint8Array(8));
      new NativeFunction(at(0x2749d90), 'pointer', ['pointer', 'pointer'])(key, event.add(8));
      result.original_key = {template: key.readU16(), source_type: key.add(4).readS32()};
      if (result.original_key.template !== VILLA_PREVIEW_ARGUMENTS[0] ||
          result.original_key.source_type !== VILLA_PREVIEW_ARGUMENTS[3])
        throw Error('native source argument interpretation differs');
      if (typeof globalThis.readVillaNativeSourceCount === 'function')
        result.original_source = globalThis.readVillaNativeSourceCount(key);
      const pool = new NativeFunction(at(0x714900), 'pointer', [])();
      const name = Memory.allocUtf8String('SWITCH_2_PLANE_MODEL');
      const command = new NativeFunction(at(0x714ca0), 'pointer', ['pointer', 'pointer'])(pool, name);
      event.writePointer(command);
      stage = 'original-selection-event';
      send({...result, kind: 'villa_native_preview_entry_started'});
      new NativeFunction(at(0x36611c0), 'void', ['pointer'], {traps: 'all'})(event);
      result.after = state();
      result.argument_refs_before_caller_release = block.add(8).readS32();
      stage = 'caller-argument-release';
      released = true;
      new NativeFunction(at(0x750d00), 'void', ['pointer'])(event.add(8));
      result.caller_variant_released = true;
      result.after_caller_release = state();
      result.completed = true;
      selected = true;
      if (typeof globalThis.armVillaNativePlacementInput === 'function')
        globalThis.armVillaNativePlacementInput();
    } catch (error) {
      result.stage = stage;
      result.reason = String(error);
    } finally {
      if (event !== null && !released) {
        released = true;
        new NativeFunction(at(0x750d00), 'void', ['pointer'])(event.add(8));
        result.caller_variant_released = true;
      }
    }
    send(result);
  };
  globalThis.observeVillaNativePreviewFrame = () => {
    if (typeof globalThis.observeVillaNativeInputCounters === 'function')
      globalThis.observeVillaNativeInputCounters();
    if (!selected || frameSamples >= 16) return;
    frameSamples++;
    send({kind: 'villa_native_preview_frame_state', sample: frameSamples, at_ms: Date.now(), state: state()});
  };
  globalThis.observeVillaNativePreviewExit = () => {
    if (!done) return;
    send({kind: 'villa_native_preview_exit_state',
      held: at(0x6fb5ef8).readPointer().toString(), current: at(0x6fb5f00).readPointer().toString()});
  };
})();
