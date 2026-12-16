// 隔离QA：原AlignMove返回线程上合成一次原生左键事件；不写落点/门控或直接执行融合。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const va = p => p.isNull() ? null : p.sub(module.base).add(0x400000).toString();
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  const vector3 = p => [0, 4, 8].map(o => p.add(o).readFloat());
  const frames = new Map();
  let armed = false, attempted = false, tracking = false, samples = 0, lastSample = 0;
  const counterStorage = Memory.alloc(128), capturedBytes = Memory.alloc(0x1000);
  const originalUpdateSlot = Memory.alloc(8), inputPlane = Memory.alloc(8);
  const counterPointers = Memory.alloc(16);
  const inputResults = Memory.alloc(16), inputEvent = Memory.alloc(32);
  counterStorage.writeByteArray(new Uint8Array(128));
  capturedBytes.writeByteArray(new Uint8Array(0x1000));
  let counterModule = null, inputCallbacks = null, pendingInput = null, lastCounters = '';
  globalThis.readVillaNativeSourceCount = key => {
    const guard = VILLA_INPUT_GUARDS.find(r => r.site === 0x274a0e0);
    if (!guard || hex(at(guard.site), guard.bytes.length/2) !== guard.bytes)
      throw Error('original source quantity getter guard differs');
    return {key_raw: hex(key, 8),
      count: new NativeFunction(at(0x274a0e0), 'uint16', ['pointer'])(key)};
  };
  const info = p => ({rid: p.readU64().toString(), template: p.add(8).readS32(),
    parent: p.add(0x20).readU64().toString(), position: vector3(p.add(0x2c)),
    quaternion: [0x3c, 0x40, 0x44, 0x48].map(o => p.add(o).readFloat()),
    merged: p.add(0x4c).readS32(),
    relative_quaternion: [0x50, 0x54, 0x58, 0x5c].map(o => p.add(o).readFloat()),
    flags: [0x60, 0x61, 0x62, 0x63].map(o => p.add(o).readU8())});
  function preview() {
    const context = at(0x7166460).add(0x28).readPointer();
    const control = at(0x7166460).add(0x48).readPointer();
    if (context.isNull() || control.isNull() || control.add(4).readS32() !== 0) return null;
    const count = context.add(0x20).readU32(), key = context.add(0x28).readU64();
    const buckets = context.add(0x38).readPointer(), capacity = context.add(0x40).readU32();
    const result = {context: context.toString(), count, key: key.toString(), capacity,
      blocked: context.add(0x81).readU8(), raw_90: hex(context, 0x90)};
    if (count !== 1 || !capacity || capacity > 65536) return result;
    const bucket = Number(BigInt(key.toString()) % BigInt(capacity));
    const sentinel = buckets.add(capacity*8).readPointer();
    let node = buckets.add(bucket*8).readPointer(), visited = 0;
    while (!node.isNull() && !node.equals(sentinel)) {
      if (++visited > count) throw Error('preview hash chain exceeds original count');
      if (node.readU64().compare(key) === 0) {
        result.node = node.toString();
        result.node_raw_b8 = hex(node, 0xb8);
        result.basic = info(node.add(0x10));
        return result;
      }
      node = node.add(0xb0).readPointer();
    }
    throw Error('original selected preview key not found');
  }
  function actions(vector) {
    const begin = vector.readPointer(), end = vector.add(8).readPointer();
    const size = end.sub(begin).toInt32();
    if (size < 0 || size % 0xa8 || size > 500*0xa8) throw Error('original action vector outside bounds');
    return Array.from({length: size/0xa8}, (_, i) => {
      const row = begin.add(i*0xa8);
      return {rid: row.readU64().toString(), kind: row.add(0x78).readS32(), basic: info(row.add(8))};
    });
  }
  globalThis.armVillaNativePlacementInput = () => {
    if (armed) throw Error('native input probe already armed');
    const mismatches = VILLA_INPUT_GUARDS.map(r => ({...r, actual: hex(at(r.site), r.bytes.length/2)}))
      .filter(r => r.actual !== r.bytes);
    if (mismatches.length) {
      send({kind: 'villa_native_input_error', stage: 'code-guards', mismatches});
      throw Error('original input/ray/fusion code guards differ');
    }
    // 独立子进程已复现回调内JS及C计数均被抑制；输入必须在原生跳板执行。
    inputCallbacks = {
      begin: new NativeCallback(beginUpdate, 'void', ['pointer']),
      prepare: new NativeCallback(prepareUpdate, 'int', ['pointer']),
      finish: new NativeCallback(finishInput, 'void', []),
    };
    counterModule = new CModule(`
      #include <gum/guminterceptor.h>
      extern unsigned int probe_stats[];
      extern unsigned char probe_bytes[];
      extern unsigned int current_thread(void);
      extern unsigned int get_last_error(void);
      extern void set_last_error(unsigned int value);
      extern void *original_update_slot[];
      extern void *input_plane[];
      extern unsigned char input_event[];
      extern unsigned char input_results[];
      extern void begin_update(void *tool);
      extern int prepare_update(void *tool);
      extern void finish_input(void);
      extern unsigned char original_input(void *plane, void *event);
      void update_wrapper(void *tool) {
        unsigned int error=get_last_error();
        void *plane;
        begin_update(tool);
        set_last_error(error);
        ((void (*)(void *))original_update_slot[0])(tool);
        error=get_last_error();
        if (prepare_update(tool)) {
          plane=input_plane[0];
          input_results[0]=original_input(plane,input_event);
          *(unsigned long long *)(input_results+8)=*(unsigned long long *)((unsigned char *)plane+0x88);
          *(int *)(input_event+8)=1;
          input_results[1]=original_input(plane,input_event);
          finish_input();
        }
        set_last_error(error);
      }
      extern unsigned char *auto_arg;
      extern unsigned char **fusion_vector;
      static void copy(unsigned char *d, unsigned char *s, unsigned int n) {
        unsigned int i; for (i=0;i<n;i++) d[i]=s[i];
      }
      static void snapshot(unsigned int offset, unsigned int index) {
        unsigned long long bytes=(unsigned long long)(fusion_vector[1]-fusion_vector[0]);
        probe_stats[index]=(unsigned int)bytes;
        if (bytes <= 8*0xa8 && bytes%0xa8==0) copy(probe_bytes+offset, fusion_vector[0],bytes);
      }
      void auto_enter(GumInvocationContext *ic) {
        if (!probe_stats[0]) return; probe_stats[1]++;
        probe_stats[31]=current_thread();
        auto_arg=gum_invocation_context_get_nth_argument(ic,1);
        copy(probe_bytes,auto_arg,0x38);
      }
      void auto_leave(GumInvocationContext *ic) {
        if (!probe_stats[0]) return; probe_stats[2]++;
        probe_stats[3]=(unsigned long long)gum_invocation_context_get_return_value(ic)&255;
        copy(probe_bytes+0x40,auto_arg,0x38);
      }
      void execute_enter(GumInvocationContext *ic) {
        unsigned char *manager, *control, *pending;
        if(!probe_stats[0])return; probe_stats[5]++;
        manager=gum_invocation_context_get_nth_argument(ic,0);
        control=*(unsigned char **)(manager+0x48);
        probe_stats[20]=*(unsigned int *)(control+4);
        pending=*(unsigned char **)(manager+0x68); probe_stats[21]=*(unsigned int *)(pending+0x28);
        pending=*(unsigned char **)(manager+0x70); probe_stats[22]=*(unsigned int *)(pending+0x28);
      }
      void execute_leave(GumInvocationContext *ic) {
        if(!probe_stats[0])return; probe_stats[6]++;
        probe_stats[7]=(unsigned long long)gum_invocation_context_get_return_value(ic)&255;
      }
      void fusion_enter(GumInvocationContext *ic) {
        if(!probe_stats[0])return; probe_stats[8]++;
        fusion_vector=gum_invocation_context_get_nth_argument(ic,1); snapshot(0x80,9);
      }
      void fusion_leave(GumInvocationContext *ic) {
        if(!probe_stats[0])return; probe_stats[10]++; snapshot(0x680,11);
      }
    `, {probe_stats: counterStorage, probe_bytes: capturedBytes,
      auto_arg: counterPointers, fusion_vector: counterPointers.add(8),
      current_thread: Process.getModuleByName('kernel32.dll').getExportByName('GetCurrentThreadId'),
      get_last_error: Process.getModuleByName('kernel32.dll').getExportByName('GetLastError'),
      set_last_error: Process.getModuleByName('kernel32.dll').getExportByName('SetLastError'),
      original_update_slot: originalUpdateSlot, input_plane: inputPlane,
      input_event: inputEvent, input_results: inputResults, original_input: at(0x36e4eb0),
      begin_update: inputCallbacks.begin, prepare_update: inputCallbacks.prepare,
      finish_input: inputCallbacks.finish});
    for (const [site, label] of [[0x36dbce0, 'auto'], [0x36dae10, 'execute'], [0x2e26110, 'fusion']])
      Interceptor.attach(at(site), {onEnter: counterModule[label+'_enter'], onLeave: counterModule[label+'_leave']});
    for (const [site, caller, label] of [[0x1511480, 0x36e6317, 'projection'],
        [0x36dcea0, 0x36e636e, 'ray'], [0x36d1a00, 0x36e6478, 'validation']]) {
      Interceptor.attach(at(site), {
        onEnter(args) {
          this.frame = frames.get(Process.getCurrentThreadId());
          if (!this.frame || !this.returnAddress.equals(at(caller))) { this.frame = null; return; }
          if (label === 'projection') {
            this.output = args[3];
            this.frame.pixels = [args[1].toInt32(), args[2].toInt32()];
          } else if (label === 'ray') {
            this.output = args[3];
            this.frame.ray_input = hex(args[1], 24);
          } else this.frame.validation_kind = args[1].toInt32();
        },
        onLeave(retval) {
          if (!this.frame) return;
          this.frame[label] = retval.toInt32() & 255;
          if (label === 'projection') this.frame.projected_ray = hex(this.output, 24);
          if (label === 'ray') this.frame.ray_output_40 = hex(this.output, 0x40);
        },
      });
    }
    for (const [site, label] of [[0x36dbce0, 'automatic_command'], [0x36dae10, 'command_execute'],
        [0x2e26110, 'fusion_dispatch']]) {
      Interceptor.attach(at(site), {
        onEnter(args) {
          this.selected = tracking;
          if (!this.selected) return;
          this.row = {kind: 'villa_native_input_chain', event: label, phase: 'enter',
            thread: Process.getCurrentThreadId(), caller: va(this.returnAddress)};
          if (label === 'fusion_dispatch') { this.vector = args[1]; this.row.actions = actions(this.vector); }
          send(this.row);
        },
        onLeave(retval) {
          if (!this.selected) return;
          const row = {...this.row, phase: 'leave', result_al: retval.toInt32() & 255};
          if (label === 'fusion_dispatch') row.actions = actions(this.vector);
          send(row);
        },
      });
    }
    function beginUpdate(tool) {
      if (armed && !attempted && Date.now()-lastSample >= 250) {
        lastSample = Date.now();
        frames.set(Process.getCurrentThreadId(), {kind: 'villa_native_input_preview',
          sample: ++samples, thread: Process.getCurrentThreadId()});
      }
    }
    function prepareUpdate(tool) {
        const thread = Process.getCurrentThreadId();
        const row = frames.get(thread);
        frames.delete(thread);
        if (!row || attempted) return 0;
        try {
          row.preview = preview();
          send(row);
          if (!row.preview || row.preview.blocked !== 0 || !row.preview.basic ||
              row.preview.basic.template !== VILLA_PREVIEW_ARGUMENTS[0] ||
              row.projection !== 1 || row.ray !== 1 || row.validation !== 1) return 0;
          const plane = at(0x6fb5e40).add(0xc0).readPointer();
          row.input_state = {plane: plane.toString(), update_tool: tool.toString()};
          if (!plane.isNull()) {
            const table = plane.readPointer();
            row.input_state.vtable = va(table);
            row.input_state.slot = va(table.add(8).readPointer());
            if (table.equals(at(0x57943a8)))
              row.input_state.current_tool = plane.add(0x78).readPointer().toString();
          }
          send({kind: 'villa_native_input_state_check', thread, state: row.input_state});
          if (plane.isNull() || !plane.readPointer().equals(at(0x57943a8)) ||
              !plane.readPointer().add(8).readPointer().equals(at(0x36e4eb0)))
            throw Error('original plane input virtual slot differs');
          attempted = true;
          tracking = true;
          counterStorage.writeU32(1);
          const result = {kind: 'villa_native_input_attempt', completed: false, thread,
            native_boundary: '0x36e4eb0', invoked_after_original: '0x36e6220',
            execution_mode: 'native_trampoline_after_original_update', input_state: row.input_state,
            preview: row.preview, coordinates_written: false, blocked_flag_written: false,
            direct_fusion_called: false, real_mouse_dispatch: false};
          send({...result, kind: 'villa_native_input_started'});
          inputEvent.writeByteArray(new Uint8Array(32));
          inputEvent.add(4).writeS32(1);
          inputEvent.add(12).writeS32(1);
          result.press_raw = hex(inputEvent, 32);
          inputPlane.writePointer(plane);
          pendingInput = result;
          return 1;
        } catch (failure) {
          attempted = true;
          send({kind: 'villa_native_input_error', reason: String(failure), thread,
            input_state: row.input_state});
        }
        return 0;
    }
    function finishInput() {
      try {
        const result = pendingInput;
        result.press_result = inputResults.readU8();
        result.original_press_clock = inputResults.add(8).readU64().toString();
        result.release_raw = hex(inputEvent, 32);
        result.release_result = inputResults.add(1).readU8();
        result.preview_after_release = preview();
        result.completed = true;
        send(result);
        globalThis.observeVillaNativeInputCounters();
      } catch (failure) {
        send({kind: 'villa_native_input_error', stage: 'native-result', reason: String(failure),
          thread: Process.getCurrentThreadId()});
      }
    }
    const originalUpdate = Interceptor.replaceFast(at(0x36e6220), counterModule.update_wrapper);
    originalUpdateSlot.writePointer(originalUpdate);
    Interceptor.flush();
    armed = true;
    send({kind: 'villa_native_input_armed', thread: Process.getCurrentThreadId(), guards: VILLA_INPUT_GUARDS});
  };
  globalThis.observeVillaNativeInputCounters = () => {
    if (!attempted) return;
    const counts = Array.from({length: 32}, (_, i) => counterStorage.add(i*4).readU32());
    const key = JSON.stringify(counts);
    if (key === lastCounters) return;
    lastCounters = key;
    const row = {kind: 'villa_native_input_native_counters', counts,
      original_params_before: hex(capturedBytes, 0x38),
      original_params_after: hex(capturedBytes.add(0x40), 0x38)};
    for (const [label, offset, size] of [['fusion_before', 0x80, counts[9]],
        ['fusion_after', 0x680, counts[11]]]) {
      row[label+'_bytes'] = size;
      if (size <= 8*0xa8 && size%0xa8 === 0) {
        row[label+'_raw'] = hex(capturedBytes.add(offset), size);
        const vector = Memory.alloc(24);
        vector.writePointer(capturedBytes.add(offset));
        vector.add(8).writePointer(capturedBytes.add(offset+size));
        row[label+'_actions'] = actions(vector);
      }
    }
    send(row);
  };
})();
