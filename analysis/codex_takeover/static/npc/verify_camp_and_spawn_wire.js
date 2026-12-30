// Pure native decoders on scratch allocations, never game message dispatch.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 function decode(va,signature,hex,size){
  const actual=Array.from(new Uint8Array(at(va).readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
  if(actual!==signature)throw Error('codec signature mismatch '+va.toString(16));
  const bytes=Uint8Array.from(hex.match(/../g),x=>parseInt(x,16)),wire=Memory.alloc(bytes.length),native=Memory.alloc(size),stream=Memory.alloc(24);
  wire.writeByteArray(bytes);native.writeByteArray(new Uint8Array(size));
  stream.writePointer(wire);stream.add(8).writeU64(0);stream.add(16).writeU64(bytes.length);
  const result=new NativeFunction(at(va),'int',['pointer','pointer','int'])(native,stream,3);
  return {native,result,length:bytes.length,cursor:Number(stream.add(8).readU64())};
 }
 const camp=decode(0x3ac1040,'488bc24c8bc9488b4a08488b5210482b',CAMP_WIRE_HEX,0x223),c=camp.native;
 send({kind:'camp_wire_check',result:camp.result,length:camp.length,cursor:camp.cursor,
  count:c.readS16(),first:c.add(2).readS16(),camp99:c.add(2+99*2).readS16(),last:c.add(2+255*2).readS16(),
  hostile_count:c.add(0x202).readU8(),hostile_first:c.add(0x203).readU8(),hostile_last:c.add(0x222).readU8()});
 const spawn=decode(0x3aee950,'48895c240848896c2410488974242044',SPAWN_CAMP_HEX,0x5fc6),s=spawn.native;
 send({kind:'spawn_camp_wire_check',result:spawn.result,length:spawn.length,cursor:spawn.cursor,
  name:s.add(0x13a).readUtf8String(),camp:s.add(0x4ff5).readS32(),nature:s.add(0x4ff9).readS32(),
  hp_mask:s.add(0x5039).readU32(),hp_count:s.add(0x503d).readU8(),hp:s.add(0x503e).readS32(),max_hp:s.add(0x5042).readS32()});
})();
