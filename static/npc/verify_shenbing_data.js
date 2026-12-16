// Pure original Shenbing data decoder; no real actor or UI is touched.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const signature='48895c2408574883ec20488b4210488b';
 const actual=Array.from(new Uint8Array(at(0x3ac5a30).readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 if(actual!==signature)throw Error('Shenbing decoder signature mismatch');
 const bytes=Uint8Array.from(SHENBING_DATA_HEX.match(/../g),x=>parseInt(x,16));
 const input=Memory.alloc(bytes.length),output=Memory.alloc(0x452d),stream=Memory.alloc(24);
 input.writeByteArray(bytes);output.writeByteArray(new Uint8Array(0x452d));
 stream.writePointer(input);stream.add(8).writeU64(0);stream.add(16).writeU64(bytes.length);
 const result=new NativeFunction(at(0x3ac5a30),'int',['pointer','pointer','int'])(output,stream,3);
 const count=output.readS32(),rows=[];
 if(count>=0&&count<=100)for(let i=0;i<count;i++){
  const p=output.add(4+i*0xb1),n=p.add(8).readS32(),children=[];
  if(n>=0&&n<=10)for(let j=0;j<n;j++){const c=p.add(12+j*16);children.push([c.readS32(),c.add(4).readS32(),c.add(8).readS32(),c.add(12).readS32()]);}
  rows.push({id:p.readS32(),level:p.add(4).readS32(),children,zhanli:p.add(0xac).readS32(),zhuhun:p.add(0xb0).readU8()});
 }
 send({kind:'shenbing_native_decode',result,cursor:Number(stream.add(8).readU64()),length:bytes.length,count,rows,
   qls:output.add(0x4528).readU8(),toggle_time:output.add(0x4529).readS32()});
})();
