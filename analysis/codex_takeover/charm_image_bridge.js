(() => {
 'use strict';
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=va=>base.add(va-0x400000);
 const guards=[
  [0x1cffd90,'40534883ec208b8158270000488bda83'],
  [0x6a9f20,'48895c240848896c2410488974241857'],
  [0x299cc94,'e8f73036ff'],
  [0x299d8cb,'e8c02436ff']
 ];
 const callers=new Set([at(0x299cc99).toString(),at(0x299d8d0).toString()]);
 let attempts=0;
 function install(){
  const ready=guards.every(([va,want])=>Array.from(new Uint8Array(at(va).readByteArray(want.length/2)),
   n=>n.toString(16).padStart(2,'0')).join('')===want);
  if(!ready){
   if(++attempts<180){setTimeout(install,500);return;}
   send({kind:'charm_image_bridge_unavailable',reason:'original_byte_guard'});return;
  }
  const url='http://127.0.0.1:__CHARM_IMAGE_PORT__',text=Memory.allocUtf8String(url);
  const assign=new NativeFunction(at(0x6a9f20),'pointer',['pointer','pointer','pointer'],'win64');
  Interceptor.attach(at(0x1cffd90),{
   onEnter(args){this.output=callers.has(this.returnAddress.toString())?args[1]:null;},
   onLeave(){if(this.output!==null)assign(this.output,text,text.add(url.length));}
  });
  Interceptor.flush();
  send({kind:'charm_image_bridge_installed',port:__CHARM_IMAGE_PORT__});
 }
 install();
})();
