// 原资讯只读行 -> 原复制构造函数 -> 独立渲染副本；按钮沿用原Lua跳转。
(() => {'use strict';
 const cfg=__WELFARE_NEWS_CONFIG__;
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),v=>v.toString(16).padStart(2,'0')).join('');
 const guards=[[0xb768e0,'488954241048894c24084883ec3848c7442420feffffff'],[0x1c88c11,'e8cadceefe']];
 function readString(p){const heap=p.add(15).readU8()&128,n=heap?p.add(8).readU32():15-p.add(15).readU8();if(n>4096)throw Error('资讯字符串超出原字段范围');return(heap?p.readPointer():p).readUtf8String(n);}
 function writeString(p,bytes,keep){
  p.writeByteArray(new Array(16).fill(0));
  if(bytes.length<=15){p.writeByteArray([...bytes,0]);p.add(15).writeU8(15-bytes.length);return;}
  const data=Memory.alloc(bytes.length+1);data.writeByteArray([...bytes,0]);keep.push(data);
  p.writePointer(data);p.add(8).writeU32(bytes.length);p.add(12).writeU32((0x80000000|bytes.length)>>>0);
 }
 let attempts=0,views=0,installed=false;
 function install(){
  if(installed)return;
  if(!guards.every(([va,bytes])=>hex(at(va),bytes.length/2)===bytes)){
   if(++attempts<180)setTimeout(install,500);else send({kind:'welfare_news_unavailable',reason:'original_copy_callsite_byte_guard'});return;
  }
  Interceptor.attach(at(0xb768e0),{
   onEnter(args){
    if(!this.returnAddress.equals(at(0x1c88c16)))return;
    const source=args[1];if(source.readS32()!==cfg.id)return;
    if(readString(source.add(8))!==cfg.title||readString(source.add(0x68))!==cfg.url){send({kind:'welfare_news_source_changed'});return;}
    const view=Memory.alloc(0xc0);view.writeByteArray(source.readByteArray(0xc0));this.keep=[view];
    // 本地说明适用于离线频道0；原预约行仅限官方频道1，会使整个页面为空。
    view.add(0x18).writeByteArray(new Array(24).fill(0));
    for(const s of cfg.strings)writeString(view.add(s.offset),s.bytes,this.keep);
    view.add(0x50).writeS32(1);view.add(0x88).writeS32(0);args[1]=view;
    send({kind:'welfare_news_projected',entry:cfg.id,view:++views,action:'QSConfig.BackFlowCfg.ShowOfflineWelfareInfo()',local_channels:[],original_dates_preserved:true});
   },onLeave(){this.keep=null;}
  });
  installed=true;send({kind:'welfare_news_ready',scope:'original_latest_page_row_copy_only'});
 }
 install();
})();
