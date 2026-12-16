'use strict';
// Read-only observation of the selected process's native loopback protocol.
// Hooks do not change buffers, return values, branches, or exception handling.
const winsock = Process.getModuleByName('ws2_32.dll');
const kernel = Process.getModuleByName('KernelBase.dll');
for (const name of ['CreateFileW','CreateFileA']) {
  Interceptor.attach(kernel.getExportByName(name), {
    onEnter(args) {
      try {
        const path = name.endsWith('W') ? args[0].readUtf16String() : args[0].readCString();
        this.path = path && path.toLowerCase().includes('savedpacket') ? path : null;
      } catch (_) { this.path = null; }
    },
    onLeave(result) {
      if (this.path) send({kind:'replay_file_open', api:name, path:this.path, result:result.toString()});
    }
  });
}
const game = Process.getModuleByName('WuXia_Client_dx12.exe');
let dadDepth=0;
let da3Depth=0;
Interceptor.attach(game.base.add(0x1d15dd0-0x400000), {
  onEnter(args) {
    da3Depth++;
    try {send({kind:'actor_update_da3_handler',rid:args[0].add(4).readU64().toString(),
      count:args[0].add(12).readU8(),selector:args[0].add(14).readU8()});}
    catch(e){send({kind:'actor_update_da3_handler',error:String(e)});}
  },
  onLeave(result) {da3Depth--;}
});
Interceptor.attach(game.base.add(0x1d17d20-0x400000), {
  onEnter(args) {
    dadDepth++;
    try {send({kind:'actor_update_dad_handler',rid:args[0].add(4).readU64().toString(),
      count:args[0].add(12).readU8(),selector:args[0].add(14).readU8()});}
    catch(e){send({kind:'actor_update_dad_handler',error:String(e)});}
  },
  onLeave(result) {dadDepth--;}
});
Interceptor.attach(game.base.add(0x265d780-0x400000), {
  onEnter(args) {this.dad=dadDepth>0||da3Depth>0;this.rid=args[0].toString();},
  onLeave(result) {if(this.dad) send({kind:'dad_visual_lookup',rid:this.rid,result:result.toString()});}
});
Interceptor.attach(game.base.add(0x19d58f0-0x400000), {
  onEnter(args) {this.dad=dadDepth>0||da3Depth>0;this.category=args[0].toInt32();this.rid=args[1].toString();},
  onLeave(result) {if(this.dad) send({kind:'dad_actor_data_lookup',category:this.category,rid:this.rid,result:result.toString()});}
});
let speedUpdates=0;
Interceptor.attach(game.base.add(0x1a1ad20-0x400000), {
  onEnter(args) {this.actor=ptr(args[0].toString());},
  onLeave(result) {
    if(speedUpdates++>=12)return;
    try {
      const raw=this.actor.add(0xc64).readU32();
      const data=new DataView(new ArrayBuffer(4));data.setUint32(0,(raw^0xa59cf5b6)>>>0,true);
      send({kind:'avatar_speed_set',actor:this.actor.toString(),vtable:this.actor.readPointer().toString(),
            raw_c64:raw,decoded_c64:data.getFloat32(0,true)});
    } catch(e) {send({kind:'avatar_speed_read_error',error:String(e)});}
  }
});
for(const [va,label] of [[0x1d47700,'client_settings_handler'],[0x376c4a0,'client_settings_init']]) {
  Interceptor.attach(game.base.add(va-0x400000), {
    onEnter(args) {send({kind:label,stage:'enter'});},
    onLeave(result) {send({kind:label,stage:'leave'});}
  });
}
let observedPlayer = null;
Interceptor.attach(game.base.add(0x376b5a0 - 0x400000), {
  onEnter(args) { this.target = args[0].and(ptr('0xffffffff')).equals(ptr('0x34fa031')); },
  onLeave(result) {
    if (this.target && !result.isNull()) observedPlayer = ptr(result.toString());
  }
});
let sceneEntered = false, sceneFileMisses = 0;
Interceptor.attach(game.base.add(0x72d210 - 0x400000), {
  onEnter(args) {
    this.path = null;
    if (sceneEntered && sceneFileMisses < 40) {
      try { this.path = args[1].readCString(); } catch (_) {}
    }
  },
  onLeave(result) {
    if (this.path && result.toInt32() === 0 && sceneFileMisses++ < 40)
      send({kind:'scene_gfs_missing', path:this.path, note:'Index miss; not alone proof of fatal missing asset'});
  }
});
let mapLookups = 0;
Interceptor.attach(game.base.add(0x256e2c0 - 0x400000), {
  onEnter(args) { this.id = args[1].toInt32(); },
  onLeave(result) {
    if ((this.id === 10001 || this.id === 10050) && mapLookups++ < 12) {
      let bytes = null;
      try {
        if (!result.isNull()) bytes = Array.from(new Uint8Array(result.readByteArray(112)))
          .map(x=>x.toString(16).padStart(2,'0')).join('');
      } catch (_) {}
      send({kind:'map_config_lookup', map_id:this.id, result:result.toString(), header:bytes});
    }
  }
});
for (const [va, kind] of [[0x1d0f1b0, 'scene_enter_notification_handler'],
                           [0x1d1f630, 'map_load_entry']]) {
  Interceptor.attach(game.base.add(va - 0x400000), {
    onEnter(args) { if (kind === 'scene_enter_notification_handler') sceneEntered = true;
                   send({kind:kind, address:'0x'+va.toString(16),
                         note:'Entry observation is not proof of completed map load'}); },
    onLeave(result) {
      if (kind === 'scene_enter_notification_handler' && observedPlayer) {
        try {
          const fields = {};
          for (const offset of [0x114,0x118,0x11c,0x120,0x124,0x128,0x12c,0x130,0x134])
            fields['0x'+offset.toString(16)] = (observedPlayer.add(offset).readU32() ^ 0xa59cf5b6) >>> 0;
          send({kind:'player_after_scene', player:observedPlayer.toString(), decoded_fields:fields,
                header:Array.from(new Uint8Array(observedPlayer.readByteArray(416))).map(x=>x.toString(16).padStart(2,'0')).join('')});
        } catch(e) {send({kind:'player_observation_error',error:String(e)});}
      }
    }
  });
}
Interceptor.attach(game.base.add(0x1d46870 - 0x400000), {
  onEnter(args) {
    send({kind:'enter_game_response_handler', address:'exe+0x1946870', data:args[0].toString(),
          note:'Entry only; map load and player control require independent verification'});
  }
});
Interceptor.attach(game.base.add(0x1d46b20 - 0x400000), {
  onEnter(args) {
    send({kind:'create_role_response_handler', address:'exe+0x1946b20', data:args[0].toString(),
          note:'Entry observed; inspect subsequent state or UI before claiming role creation'});
  }
});
Interceptor.attach(game.base.add(0x1d46360 - 0x400000), {
  onEnter(args) {
    send({kind:'login_response_handler', address:'exe+0x1946360', data:args[0].toString(),
          note:'Entry observed; not by itself proof of successful state transition'});
  }
});
const peer = new NativeFunction(winsock.getExportByName('getpeername'), 'int', ['pointer','pointer','pointer']);
const local = new NativeFunction(winsock.getExportByName('getsockname'), 'int', ['pointer','pointer','pointer']);
function port(fn, sock) {
  const address = Memory.alloc(128), size = Memory.alloc(4); size.writeS32(128);
  if (fn(sock, address, size) !== 0) return null;
  return (address.add(2).readU8() << 8) | address.add(3).readU8();
}
let messages = 0;
for (const name of ['send','recv']) {
  Interceptor.attach(winsock.getExportByName(name), {
    onEnter(args) {
      this.sock = args[0]; this.buf = args[1]; this.requested = args[2].toInt32();
      this.lport = port(local, this.sock); this.rport = port(peer, this.sock);
      this.selected = this.lport === 5002 || this.rport === 5002;
      if (this.selected && name === 'send' && messages++ < 1200) {
        const n = Math.max(0, Math.min(this.requested, 4096));
        send({kind:name, socket:this.sock.toString(), local_port:this.lport,
              peer_port:this.rport, length:this.requested,
              hex:Array.from(new Uint8Array(this.buf.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('')});
      }
    },
    onLeave(result) {
      const n = result.toInt32();
      if (this.selected && name === 'recv' && n > 0 && messages++ < 1200) {
        send({kind:name, socket:this.sock.toString(), local_port:this.lport,
              peer_port:this.rport, length:n,
              hex:Array.from(new Uint8Array(this.buf.readByteArray(Math.min(n,4096)))).map(x=>x.toString(16).padStart(2,'0')).join('')});
      }
    }
  });
}
let exceptions = 0;
Process.setExceptionHandler(function(d) {
  if (exceptions++ < 30) {
    const m = Process.findModuleByAddress(d.address);
    send({kind:'first_chance_exception', type:d.type, address:d.address.toString(),
      module:m ? m.name : null, offset:m ? d.address.sub(m.base).toString() : null,
      memory:d.memory, rbx:d.context.rbx.toString(),
      note:'Not proof this exception terminates the process'});
  }
  return false;
});
send({kind:'ready', pid:Process.id, scope:'send/recv for port 5002 only'});
