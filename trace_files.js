'use strict';
// Early read-only file-open observation; no game code addresses are hooked.
const kb = Process.getModuleByName('KernelBase.dll');
for (const name of ['CreateFileW', 'CreateFileA']) {
  Interceptor.attach(kb.getExportByName(name), {
    onEnter(args) {
      try {
        const p = name.endsWith('W') ? args[0].readUtf16String() : args[0].readCString();
        this.path = p && p.toLowerCase().includes('savedpacket') ? p : null;
      } catch (_) { this.path = null; }
    },
    onLeave(result) {
      if (this.path) send({kind:'early_replay_file_open', path:this.path, result:result.toString()});
    }
  });
}
send({kind:'early_files_ready'});
