// 隔离QA只观察实际窗口输入及原放置链，不合成事件或修改原返回值。
(() => {
  'use strict';
  const module = Process.getModuleByName('WuXia_Client_dx12.exe');
  const at = va => module.base.add(va - 0x400000);
  const va = p => p.isNull() ? null : p.sub(module.base).add(0x400000).toString();
  const hex = (p, n) => Array.from(new Uint8Array(p.readByteArray(n)),
    b => b.toString(16).padStart(2, '0')).join('');
  let armed = false, sequence = 0, updateCount = 0, lastSample = 0;
  const frames = new Map();
  const basic = p => ({rid: p.readU64().toString(), template: p.add(8).readS32(),
    parent: p.add(0x20).readU64().toString(),
    position: [0x2c, 0x30, 0x34].map(o => p.add(o).readFloat()),
    quaternion: [0x3c, 0x40, 0x44, 0x48].map(o => p.add(o).readFloat()),
    merged: p.add(0x4c).readS32()});
  function actions(vector) {
    const begin = vector.readPointer(), end = vector.add(8).readPointer();
    const size = end.sub(begin).toInt32();
    if (size < 0 || size % 0xa8 || size > 500*0xa8)
      throw Error('original action vector outside bounds');
    return Array.from({length: size/0xa8}, (_, i) => {
      const row = begin.add(i*0xa8);
      return {rid: row.readU64().toString(), kind: row.add(0x78).readS32(), basic: basic(row.add(8))};
    });
  }
  globalThis.armVillaNativePlacementInput = () => {
    if (armed) throw Error('physical input observer already armed');
    const mismatches = VILLA_INPUT_GUARDS.map(r => ({...r, actual: hex(at(r.site), r.bytes.length/2)}))
      .filter(r => r.actual !== r.bytes);
    if (mismatches.length) throw Error('physical input code guards differ: '+JSON.stringify(mismatches));
    Interceptor.attach(at(0x36e6220), {
      onEnter() {
        if (Date.now()-lastSample < 500) return;
        lastSample = Date.now();
        this.thread = Process.getCurrentThreadId();
        frames.set(this.thread, {kind:'villa_physical_preview', sample:++updateCount, at_ms:Date.now()});
      },
      onLeave() {
        if (this.thread === undefined) return;
        const row = frames.get(this.thread);
        frames.delete(this.thread);
        send(row);
      },
    });
    for (const [site, caller, label] of [[0x1511480,0x36e6317,'projection'],
        [0x36dcea0,0x36e636e,'ray'],[0x36d1a00,0x36e6478,'validation']]) {
      Interceptor.attach(at(site), {
        onEnter(args) {
          this.frame = frames.get(Process.getCurrentThreadId());
          if (!this.frame || !this.returnAddress.equals(at(caller))) {this.frame=null;return;}
          if (label==='projection') this.frame.pixels=[args[1].toInt32(),args[2].toInt32()];
          if (label==='ray') this.output=args[3];
        },
        onLeave(retval) {
          if (!this.frame) return;
          this.frame[label]=retval.toInt32()&255;
          if (label==='ray' && this.frame.ray===1) this.frame.ray_output_40=hex(this.output,0x40);
        },
      });
    }
    Interceptor.attach(at(0x36e4eb0), {
      onEnter(args) {
        this.event=args[1];
        this.row={kind:'villa_physical_input', sequence:++sequence, at_ms:Date.now(),
          phase:'enter', thread:Process.getCurrentThreadId(), caller:va(this.returnAddress),
          event_raw:hex(this.event,32), observer_only:true};
        send(this.row);
      },
      onLeave(retval) {send({...this.row,phase:'leave',result_al:retval.toInt32()&255});},
    });
    for (const [site,label] of [[0x36dbce0,'automatic_command'],[0x36dae10,'command_execute'],
        [0x2e26110,'fusion_dispatch']]) {
      Interceptor.attach(at(site), {
        onEnter(args) {
          this.row={kind:'villa_physical_chain',event:label,phase:'enter',at_ms:Date.now(),
            thread:Process.getCurrentThreadId(),caller:va(this.returnAddress)};
          if (label==='fusion_dispatch') {this.vector=args[1];this.row.actions=actions(this.vector);}
          send(this.row);
        },
        onLeave(retval) {
          const row={...this.row,phase:'leave',result_al:retval.toInt32()&255};
          if (label==='fusion_dispatch') row.actions=actions(this.vector);
          send(row);
        },
      });
    }
    armed=true;
    send({kind:'villa_physical_input_armed',at_ms:Date.now(),observer_only:true,
      coordinates_written:false,blocked_flag_written:false,synthetic_input:false,
      direct_fusion_called:false,guards:VILLA_INPUT_GUARDS});
  };
})();
