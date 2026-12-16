// Calls only the pure native BE7 data decoder in freshly allocated memory.
// Does not dispatch messages or call UI/gameplay functions.
(() => {
const body=CODEC_BODY_HEX;
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
const bytes=Uint8Array.from(body.match(/../g),v=>parseInt(v,16));
const wire=Memory.alloc(bytes.length);wire.writeByteArray(bytes);
const decoded=Memory.alloc(0x9169c);decoded.writeByteArray(new Uint8Array(0x9169c));
const stream=Memory.alloc(24);stream.writePointer(wire);stream.add(8).writeU64(0);stream.add(16).writeU64(bytes.length);
const decode=new NativeFunction(at(0x3acdee0),'int',['pointer','pointer','int']);
const result=decode(decoded,stream,3);
send({kind:'mall_actor_info_codec_validation',result,cursor:String(stream.add(8).readU64()),
      length:bytes.length,type:decoded.readS32(),count:decoded.add(4).readS32(),
      firstActor:String(decoded.add(8).readU64()),marker:decoded.add(0x91698).readS32()});
})();
