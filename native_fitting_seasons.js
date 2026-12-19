// 原神明册缩略图浏览七期；按住 Ctrl/Shift 单击或原「前往神池」按钮才销毁重建切期抽奖。
(() => {'use strict';
 const config=__FITTING_SEASONS_CONFIG__;
 if(config.exe_sha256!=='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063')throw Error('fitting seasons executable contract');
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),v=>v.toString(16).padStart(2,'0')).join('');
 const guards=[[0x2dbfda5,'e81604ffff'],[0x2daf53e,'483bc77e05483bc67c5a0fbe44243f'],
  [0x2daeda0,'488bc4554154415541564157488d68a14881ec0001'],
  [0x331a820,'4055565741544155415641574883ec60'],
  [0x331ace0,'4889542410574883ec20488d05ef5e58'],
  [0x2db0940,'488bc448894808555356574154415541'],
  [0x2db01c0,'40574883ec70488bf9488b0d080ca403'],[0x2db08f0,'488d05897bb303c3'],
  [0x2dbfd2a,'488d8b10010000e87a1899fd488bd0'],[0x2befef0,'40574883ec4048c7442420feffffff'],
  [0x2db74fc,'e8ef89e3ff'],[0x2db558f,'e85ca9e3ff'],[0x2dbe7d0,'488d05299fb203c3']];
 let selected=config.seasons[6],installed=false,failed=false,lastGuard='',pending=null,built=null;
 let lookup,remove,open,keyState;
 let bookChoice=null;
 const mainClass=at(0x68e8480),bookClass=at(0x68e8700);
 // 原 FittingLotteryUnlockPanel.Refresh(method223) 只在 reward==null 时显示 Reward2 的「前往神池」
 // 按钮；S1..S6 有解锁奖励，只显示 Reward 领取面板并隐藏 Reward2，S7 才显示原抽奖按钮。
 // 故历史期抽奖入口取「按住 Ctrl/Shift 单击该期缩略图」，普通单击完全走原浏览与升阶。
 function shortcutHeld(){
  if(!keyState){
   const user32=Process.getModuleByName('user32.dll');
   keyState=new NativeFunction(user32.getExportByName('GetAsyncKeyState'),'int',['int']);
  }
  return (keyState(0x11)&0x8000)!==0||(keyState(0x10)&0x8000)!==0;
 }
 function choose(season,manager,ui,route){
  selected=season;
  built=null;
  // 原配置构造函数读取 manager+14，兑换商店面板读取 manager+10（shopId）。
  manager.add(0x10).writeS32(season.shop);
  manager.add(0x14).writeS32(season.pair[0]);
  remove(ui,mainClass);
  if(!lookup(ui,mainClass).isNull())throw Error('original fitting panel removal left registered panel');
  send({kind:'fitting_season_selected',season:season.season,task:season.task,lucky_draw_ids:season.pair,
   route});
 }
 const previous=globalThis.__offlineNpcTerrainTick;
 globalThis.__offlineNpcTerrainTick=function(){
  if(typeof previous==='function')previous.apply(this,arguments);
  if(failed)return;
  if(installed){
   if(pending){
    const request=pending;pending=null;
    const ui=at(0x67f0dd8).readPointer(),manager=at(0x67f0b38).readPointer();
    // 点击事件已返回 Flash 后才销毁神明册，避免在其自身回调中析构。
    if(!ui.isNull()&&!manager.isNull()&&lookup(ui,bookClass).equals(request.book)){
     remove(ui,bookClass);
     choose(request.season,manager,ui,'modifier_click_book_thumb_destroy_then_original_open');
     open(manager);
    }
   }
   return;
  }
  for(const [va,want]of guards){
   const observed=hex(at(va),want.length/2);
   // The bundled public-exit hook has already verified this exact lookup.
   // Accept only its private proof and the exact bytes recorded after attach.
   const ownLookup=va===0x331ace0&&typeof __offlineInstanceExitNativeAuthority!=='undefined'&&
    Object.getOwnPropertyDescriptor(globalThis,'__offlineInstanceExitNativeAuthority')===undefined&&
    __offlineInstanceExitNativeAuthority.acceptsAttached(globalThis,base.toString(),at(va).toString(),want,observed);
   if(observed!==want&&!ownLookup){const key=va+':'+observed;if(key!==lastGuard){lastGuard=key;send({kind:'fitting_seasons_waiting',site:va,observed,expected:want});}return;}
  }
  const listeners=[];
  try{
  lookup=new NativeFunction(at(0x331ace0),'pointer',['pointer','pointer']);
  remove=new NativeFunction(at(0x331a820),'void',['pointer','pointer']);
  open=new NativeFunction(at(0x2db01c0),'void',['pointer']);
  // 位于原神明册 OpenFittingLotteryPanel 分支；RBX 是原神明册对象。
  listeners.push(Interceptor.attach(at(0x2dbfda5),{onEnter(){
   const book=this.context.rbx;
   if(!bookChoice||!bookChoice.book.equals(book))throw Error('fitting book draw before original selected index');
   const season=bookChoice.season;
   const ui=at(0x67f0dd8).readPointer();
   if(ui.isNull())throw Error('fitting book entry without UI manager');
   choose(season,this.context.rcx,ui,'original_book_goto_button_destroy_then_original_open');
   // 保留原 E8 调用，让原路径创建、载入和显示面板。
  }}));
  listeners.push(Interceptor.attach(at(0x2daeda0),{onEnter(args){
   args[0].add(0x10).writeS32(selected.shop);
   args[0].add(0x14).writeS32(selected.pair[0]);
  }}));
  // 仅改这个函数原始 cmp 的操作数；R15D 是正在遍历的零基 LuaCfg 索引。
  // 原指令仍处理字符串日期、选项拷贝、GFx 生命周期，时钟/表内日期保持原值。
  listeners.push(Interceptor.attach(at(0x2daf53e),{onEnter(){
   const index=this.context.r15.toUInt32();
   this.context.rax=index===selected.lua_index?this.context.rdi.add(1):ptr(0);
  }}));
  listeners.push(Interceptor.attach(at(0x2db0940),{onEnter(args){this.panel=args[0];this.season=selected;},onLeave(){
   const point=this.panel.add(0x114).readS32(),bound=this.panel.add(0x118).readS32();
   if(point!==this.season.pair[0]||bound!==this.season.pair[1]){
    throw Error('fitting constructor/source mismatch S'+this.season.season+': '+point+','+bound);
   }
   built={panel:this.panel,season:this.season};
   send({kind:'fitting_season_panel_built',season:this.season.season,lucky_draw_ids:[point,bound],
    cards_and_request_ids_from_same_original_constructor:true});
  }}));
  // 此处原生代码已验证 RDX 索引，RDI 是数组长度；随后才拷贝选中 cfg 并刷新。
  // 历史期的任务缓存 book+130 合法为 -1，不能用它识别所选神明册。
  listeners.push(Interceptor.attach(at(0x2dbfd2a),{onEnter(){
   const book=this.context.rbx,index=this.context.rdx.toUInt32(),count=this.context.rdi.toUInt32();
   const season=config.seasons[index];
   if(count!==config.seasons.length||!season)throw Error('fitting original book array/index mismatch: '+count+'/'+index);
   bookChoice={book,season};
   // 原 ButtonGroup 对已选项不再发第二次 CLICK，双击不可用；打开神明册的原初始化事件同样经过这里
   // （原 configUI 先选中 mCfg 最后一项 S7），所以历史期抽奖入口只认按住 Ctrl/Shift 的单击，
   // 其余单击一律放行原路径：原代码拷贝所选项后照常调用原 Refresh(0x2dc0740) 显示该期装扮、
   // 坐骑、解锁奖励与「升阶」入口，不再销毁神明册，也不改写 manager+10/+14。
   // S7 打开时即自动选中，继续保留它原有的「前往神池」按钮作为抽奖入口。
   const draw=index<config.seasons.length-1&&shortcutHeld();
   pending=draw?{book,season}:null;
   send({kind:'fitting_season_book_click',season:season.season,selected_index:index,
    route:draw?'modifier_click_opens_season_lottery':'browse_original_book'});
  }}));
  // 只放行本面板原显示/抽取的两个精确caller；其他活动的原判定保持。
  listeners.push(Interceptor.attach(at(0x2befef0),{onLeave(result){
   if(!this.returnAddress.equals(at(0x2db7501))&&!this.returnAddress.equals(at(0x2db5594)))return;
   if(!built||built.season!==selected)return;
   const ui=at(0x67f0dd8).readPointer();
   if(ui.isNull()||!lookup(ui,mainClass).equals(built.panel))return;
   const panel=built.panel;
   if(panel.add(0x114).readS32()!==selected.pair[0]||panel.add(0x118).readS32()!==selected.pair[1]
      ||!selected.pair.includes(panel.add(0x110).readS32()))return;
   result.replace(ptr(1));
  }}));
  installed=true;
  send({kind:'fitting_seasons_installed',default_season:7,
   entry:'click_shenmingce_thumb_browses_original_season',
   draw_entry:'ctrl_or_shift_click_thumb_or_original_s7_goto_button',
   original_dates_unchanged:true,clock_unchanged:true});
  }catch(error){
   failed=true;
   for(const listener of listeners.reverse())listener.detach();
   send({kind:'fitting_seasons_install_error',error:String(error),detached:listeners.length});
   throw Error('fitting seasons install rolled back: '+String(error));
  }
 };
})();
