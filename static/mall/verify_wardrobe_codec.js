// Pure native 48C decoder, using only newly allocated output and stream memory.
(() => {
const body=CODEC_BODY_HEX,bytes=Uint8Array.from(body.match(/../g),v=>parseInt(v,16));
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const wire=Memory.alloc(bytes.length);wire.writeByteArray(bytes);
const decoded=Memory.alloc(0x400000);decoded.writeByteArray(new Uint8Array(0x400000));
const stream=Memory.alloc(24);stream.writePointer(wire);stream.add(8).writeU64(0);stream.add(16).writeU64(bytes.length);
const decode=new NativeFunction(base.add(0x3afa990-0x400000),'int',['pointer','pointer','int']);
const result=decode(decoded,stream,3);
send({kind:'mall_wardrobe_codec_validation',result,cursor:String(stream.add(8).readU64()),length:bytes.length,
      selected:decoded.add(0x1e1795).readU8(),firstFashion:decoded.add(0x1e1796).readS32()});
})();
