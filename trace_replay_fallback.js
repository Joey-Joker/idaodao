'use strict';
// Experimental mutation, explicitly enabled by --replay-loose-file.
// Permit exactly one replay path to use the engine's existing physical fallback.
// Does not disable GFS globally or change the executable on disk.
{
  const exe = Process.getModuleByName('WuXia_Client_dx12.exe');
  Interceptor.attach(exe.base.add(0x72d210 - 0x400000), {
    onEnter(args) {
      this.replayPath = false;
      try {
        const name = args[1].readCString().replace(/\\/g, '/').toLowerCase();
        this.replayPath = name === 'log/savedpacket.dat';
      } catch (_) {}
    },
    onLeave(result) {
      if (this.replayPath) {
        const before = result.toInt32();
        result.replace(2);
        send({kind:'replay_loose_fallback', original_result:before, replacement:2,
              path:'log/savedpacket.dat', experimental:true});
      }
    }
  });
  send({kind:'replay_fallback_ready', scope:'Only log/savedpacket.dat'});
}
