'use strict';
// Standalone observational probe. No game-memory, return-value, or PC writes.
// Reserve hardware watchpoint slot 3; do not combine with another slot-3 probe.
// Load before the first world input tick. First C64 write is captured, then disarmed.
// Checked against Frida 17.24.2 and official JS API / Windows backend sources.
const watchGame = Process.getModuleByName('WuXia_Client_dx12.exe');
const WATCH_SLOT = 3;
let watchTarget = null, watchPlayer = null, watchBefore = null;
let watchArmed = false, watchDone = false, watchPending = false;
const watchedThreads = new Map();
let watchPoll = null, watchTimeout = null;
function watchVA(va) { return watchGame.base.add(va - 0x400000); }
function watchHex(p, n) {
  try { return Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join(''); }
  catch(e) { return String(e); }
}
function watchDecoded(raw) {
  const d = new DataView(new ArrayBuffer(4));
  d.setUint32(0,(raw ^ 0xa59cf5b6) >>> 0,true);
  return d.getFloat32(0,true);
}
function watchStop(reason) {
  watchDone = true;
  if (watchPoll !== null) { clearInterval(watchPoll); watchPoll = null; }
  if (watchTimeout !== null) { clearTimeout(watchTimeout); watchTimeout = null; }
  for (const [id,t] of watchedThreads) {
    try { t.unsetHardwareWatchpoint(WATCH_SLOT); }
    catch(e) { send({kind:'c64_watch_unset_error',thread:id,error:String(e)}); }
  }
  watchedThreads.clear();
  send({kind:'c64_watch_stopped',reason});
}
function watchAddThreads() {
  if (watchDone || !watchArmed) return;
  for (const t of Process.enumerateThreads()) {
    if (watchedThreads.has(t.id)) continue;
    try {
      if (typeof t.setHardwareWatchpoint !== 'function') throw new Error('API unavailable');
      t.setHardwareWatchpoint(WATCH_SLOT,watchTarget,4,'w');
      watchedThreads.set(t.id,t);
    } catch(e) { send({kind:'c64_watch_arm_error',thread:t.id,error:String(e)}); }
  }
}
if (Process.platform !== 'windows' || Process.arch !== 'x64') {
  throw new Error('This diagnostic requires Windows x64 CONTEXT layout');
}
Process.setExceptionHandler(details => {
  const tid = Process.getCurrentThreadId();
  const t = watchedThreads.get(tid);
  if (!t || details.type !== 'single-step' || watchTarget === null) return false;
  // Windows AMD64 CONTEXT: Dr3=0x60, Dr6=0x68. Read only to attribute our trap.
  // Other debug exceptions continue through the original host exception chain.
  try {
    const native = details.nativeContext;
    if (native.isNull() || !native.add(0x60).readPointer().equals(watchTarget) ||
        (native.add(0x68).readU32() & (1 << WATCH_SLOT)) === 0) return false;
  } catch(e) { return false; }
  // Backend explicitly supports unsetting current-thread DR state in its exception handler.
  t.unsetHardwareWatchpoint(WATCH_SLOT);
  watchedThreads.delete(tid);
  if (!watchDone) {
    watchDone = true;
    const c = details.context;
    const registers = {};
    for(const r of ['rax','rbx','rcx','rdx','rsi','rdi','rbp','rsp','r8','r9','r10','r11','r12','r13','r14','r15'])
      registers[r] = c[r].toString();
    let after = null, qword = null, stack = [];
    try { after = watchTarget.readU32(); qword = watchTarget.readPointer().toString(); } catch(e) {}
    try { stack = Thread.backtrace(c,Backtracer.ACCURATE).map(x=>({address:x.toString(),symbol:DebugSymbol.fromAddress(x).toString()})); } catch(e) {}
    send({kind:'c64_write_captured',thread:tid,player:watchPlayer.toString(),
      address:watchTarget.toString(),before:watchBefore,after,
      beforeSpeed:watchDecoded(watchBefore),afterSpeed:after===null?null:watchDecoded(after),qword,
      exceptionAddress:details.address.toString(),pc:c.pc.toString(),registers,stack,
      codeStart:c.pc.sub(32).toString(),codeHex:watchHex(c.pc.sub(32),48),
      note:'x64 data-breakpoint PC normally follows the writing instruction; inspect preceding bytes'});
    setImmediate(()=>watchStop('first_write_captured'));
  }
  return true;
});
const watchListener = Interceptor.attach(watchVA(0x2563670), {
  onEnter(args) {
    if (watchArmed || watchPending || watchDone) return;
    try {
      const world = watchVA(0x6ee5058).readPointer();
      const p = world.add(0x130).readPointer();
      if (p.isNull()) return;
      const raw = p.add(0xc64).readU32();
      if (raw !== 0xe67df5b6) return; // Arm while known constructor speed is still intact.
      watchPending = true;
      watchPlayer = p; watchTarget = p.add(0xc64); watchBefore = raw;
      setImmediate(()=>{
        if (watchDone) return;
        if (Process.isDebuggerAttached()) { watchStop('debugger_present_slot_not_reserved'); return; }
        if (watchTarget.readU32() !== watchBefore) {
          send({kind:'c64_watch_missed_arming_window',raw:watchTarget.readU32()});
          watchStop('changed_before_arm'); return;
        }
        watchArmed = true;
        watchAddThreads();
        send({kind:'c64_watch_armed',player:watchPlayer.toString(),target:watchTarget.toString(),
          before:watchBefore,threads:Array.from(watchedThreads.keys()),slot:WATCH_SLOT});
        watchPoll = setInterval(watchAddThreads,250);
        watchTimeout = setTimeout(()=>watchStop('90_second_limit'),90000);
      });
    } catch(e) { send({kind:'c64_watch_prepare_error',error:String(e)}); }
  }
});
rpc.exports = { stop() { watchListener.detach(); watchStop('explicit_stop'); } };
send({kind:'c64_watch_ready',frida:Frida.version,platform:Process.platform,arch:Process.arch});
