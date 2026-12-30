// Pure decoding of a Python-built test message, no message dispatch.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const expected='48895c240848896c2410488974242044';
 const actual=Array.from(new Uint8Array(at(0x3aee950).readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 if(actual!==expected)throw Error('NPC decoder signature mismatch');
 const hex=NPC_WIRE_HEX,bytes=Uint8Array.from(hex.match(/../g),x=>parseInt(x,16));
 const wire=Memory.alloc(bytes.length);wire.writeByteArray(bytes);
 const decoded=Memory.alloc(0x5fc6);decoded.writeByteArray(new Uint8Array(0x5fc6));
 const stream=Memory.alloc(24);stream.writePointer(wire);stream.add(8).writeU64(0);stream.add(16).writeU64(bytes.length);
 const decode=new NativeFunction(at(0x3aee950),'int',['pointer','pointer','int']);
 const result=decode(decoded,stream,3);
 send({kind:'npc_spawn_wire_check',result,cursor:String(stream.add(8).readU64()),length:bytes.length,
 actor:String(decoded.add(0x132).readU64()),template:decoded.add(0x15a).readS32(),name:decoded.add(0x13a).readUtf8String(),
 direction:decoded.add(0x15e).readFloat(),level:decoded.add(0x162).readU8(),state:decoded.add(0x163).readS8(),
 hpMask:decoded.add(0x5039).readU32(),hpCount:decoded.add(0x503d).readU8(),
 hp:decoded.add(0x503e).readS32(),maxHp:decoded.add(0x5042).readS32(),instance:decoded.add(0x50b6).readS32()});
})();
