// Pure encode/decode in new allocations; does not dispatch or create an NPC.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const expected=[[0x3aee340,'448944241853574883ec28488bda488b'],[0x3aee950,'48895c240848896c2410488974242044']];
 for(const [va,h] of expected){const actual=Array.from(new Uint8Array(at(va).readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');if(actual!==h)throw Error('NPC codec signature mismatch');}
 const hex=NPC_IMAGE_HEX,bytes=Uint8Array.from(hex.match(/../g),x=>parseInt(x,16));
 const image=Memory.alloc(bytes.length);image.writeByteArray(bytes);
 const output=Memory.alloc(0x100000),stream=Memory.alloc(24);
 stream.writePointer(output);stream.add(8).writeU64(0);stream.add(16).writeU64(0x100000);
 const encode=new NativeFunction(at(0x3aee340),'int',['pointer','pointer','int']);
 const encoded=encode(image,stream,3),length=Number(stream.add(8).readU64());
 if(encoded!==0||length<=0||length>0x100000){send({kind:'npc_spawn_codec_check',encoded,length});return;}
 const decoded=Memory.alloc(bytes.length);decoded.writeByteArray(new Uint8Array(bytes.length));
 stream.writePointer(output);stream.add(8).writeU64(0);stream.add(16).writeU64(length);
 const decode=new NativeFunction(at(0x3aee950),'int',['pointer','pointer','int']);
 const result=decode(decoded,stream,3);
 send({kind:'npc_spawn_codec_check',encoded,length,result,cursor:String(stream.add(8).readU64()),
  actor:String(decoded.add(0x132).readU64()),template:decoded.add(0x15a).readS32(),name:decoded.add(0x13a).readUtf8String(),
  position:[decoded.add(0x19).readS32(),decoded.add(0x1d).readS32(),decoded.add(0x21).readS32(),decoded.add(0x25).readU8()],
  direction:decoded.add(0x15e).readFloat(),level:decoded.add(0x162).readU8(),instance:decoded.add(0x50b6).readS32()},output.readByteArray(length));
})();
