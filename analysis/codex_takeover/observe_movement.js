'use strict';
// Read-only input/state tracing on the already owned local game process.
const exe = Process.getModuleByName('WuXia_Client_dx12.exe');
let ticks = 0, moves = 0, last = 0, gateLast = 0, keyCalls=0;
function val(p, off, signed=false) {return signed ? p.add(off).readS32() : p.add(off).readU32();}
function actorDataLookup(category,rid) {
  try {
    const array=ptr('0x64396a8').readPointer();
    if(array.isNull())return {error:'no_table_array'};
    const table=array.add(category*8).readPointer();
    if(table.isNull())return {error:'no_table'};
    const count=table.add(0x18).readU32(), buckets=table.add(0x10).readPointer();
    if(!count||buckets.isNull())return {error:'empty_table',count};
    const bucket=Number(BigInt(rid.toString())%BigInt(count));
    const sentinel=buckets.add(count*8).readPointer();
    let node=buckets.add(bucket*8).readPointer();
    for(let i=0;i<256&&!node.isNull()&&!node.equals(sentinel);i++) {
      if(node.readU64().toString()===rid.toString())return {object:node.add(8).readPointer().toString(),count};
      node=node.add(0x10).readPointer();
    }
    return {object:null,count};
  }catch(e){return {error:String(e)};}
}
Interceptor.attach(exe.base.add(0x2563670-0x400000), {
  onEnter(args) {
    ticks++;
    const now = Date.now();
    if (now-last < 1000) return;
    last=now;
    try {
      const player = ptr('0x6ee5058').readPointer().add(0x130).readPointer();
      const gate = ptr('0x67f0e68').readPointer();
      const controller = ptr('0x6f73658').readPointer();
      const inputManager = ptr('0x6ee5058').readPointer();
      const keyMap = inputManager.add(0x70).readPointer();
      const defaults = inputManager.add(0x218).readPointer();
      let defaultCount = null;
      if(!defaults.isNull()) defaultCount=defaults.add(0x28).readPointer().sub(defaults.add(0x20).readPointer()).toInt32()/20;
      const ctl=player.add(0xda0).readPointer();
      const ctlOwner=ctl.isNull()?ptr(0):ctl.add(0x10).readPointer();
      const speedBits=(player.add(0xc64).readU32() ^ 0xa59cf5b6) >>> 0;
      const speedBytes=new ArrayBuffer(4);const speedView=new DataView(speedBytes);
      speedView.setUint32(0,speedBits,true);
      const locomotion=ctl.isNull()?null:{pointer:ctl.toString(),mode:ctl.add(0x20).readS32(),
        owner:ctlOwner.toString(),ownerVtable:ctlOwner.isNull()?null:ctlOwner.readPointer().toString(),
        ownerC64:ctlOwner.isNull()?null:ctlOwner.add(0xc64).readU32(),
        state:ctl.add(0x18).readS32(),flags:ctl.add(0x4c8).readU32(),limit184:ctl.add(0x184).readS32(),
        speed18c:ctl.add(0x18c).readFloat(),speed190:ctl.add(0x190).readFloat(),
        multiplier194:ctl.add(0x194).readFloat(),speed198:ctl.add(0x198).readFloat(),
        speed19c:ctl.add(0x19c).readFloat()};
      send({kind:'movement_state', ticks, moves, player:player.toString(),
        input:Array.from(new Uint8Array(args[0].add(0xb04).readByteArray(6))),
        field3564:val(player,0x3564,true),field3674:val(player,0x3674),
        fieldbec:val(player,0xbec),fieldbe8:val(player,0xbe8),
        globalGate:gate.isNull()?null:gate.add(0x24).readU8(),
        inputEnabled:controller.isNull()?null:controller.add(0x180).readU8(),
        keyboardMap:keyMap.toString(),keyboardCount:keyMap.isNull()?null:keyMap.add(0x2a).readS32(),
        keyboardInitialized:keyMap.isNull()?null:keyMap.add(0x20).readU8(),defaultCount,
        decodedMoveSpeed:speedView.getFloat32(0,true),locomotion,
        playerC44:player.add(0xc44).readU32(),playerC64:player.add(0xc64).readU32(),
        playerC64Qword:player.add(0xc64).readPointer().toString(),
        playerRid:player.add(0x508).readU64().toString(),
        actorData1:actorDataLookup(1,player.add(0x508).readU64()),
        actorData4:actorDataLookup(4,player.add(0x508).readU64()),
        speedVirtual:player.readPointer().add(0x308).readPointer().toString(),
        playerC84:player.add(0xc84).readU32(),
        keyContext:inputManager.add(0x210).readPointer().toString(),
        inputB4a:args[0].add(0xb4a).readU8(),inputBe8:args[0].add(0xbe8).readU8(),
        inputBea:args[0].add(0xbea).readU8(),
        fieldEbc:val(player,0xebc,true),fieldEf0:player.add(0xef0).readU8(),
        fieldEf7:player.add(0xef7).readU8(),fieldEb9:player.add(0xeb9).readU8(),
        fieldEb8:player.add(0xeb8).readU8(),vtable:player.readPointer().toString()});
    } catch(e) {send({kind:'movement_read_error',error:String(e)});}
  }
});
for (const va of [0x2560160,0x25620d0,0x2562680]) {
  Interceptor.attach(exe.base.add(va-0x400000), {
    onEnter(args) {
      try {
        const key=args[1].add(12).readU32();
        if([0x57,0x41,0x53,0x44,0x20,0x1b].includes(key))
          send({kind:'raw_movement_key',handler:'0x'+va.toString(16),key,state:args[1].add(8).readU32()});
      } catch(_){}
    }
  });
}
Interceptor.attach(exe.base.add(0x2567100-0x400000), {
  onEnter(args) {
    if(keyCalls++<50) send({kind:'forward_input_setter',action:args[1].toInt32(),pressed:args[2].toInt32()&255});
  }
});
Interceptor.attach(exe.base.add(0x1a25ca0-0x400000), {
  onEnter(args) {this.player=ptr(args[0].toString());},
  onLeave(result) {
    const now=Date.now();
    if(now-gateLast<1000)return;
    gateLast=now;
    send({kind:'move_gate_result',result:result.toInt32() & 255,player:this.player.toString()});
  }
});
Interceptor.attach(exe.base.add(0x1a80a10-0x400000), {
  onEnter(args) {
    moves++;
    if(moves<=10) send({kind:'move_from_input',moves,arg0:args[0].toString()});
  }
});
send({kind:'movement_observer_ready',pid:Process.id});
