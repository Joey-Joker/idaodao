"""Loopback-only offline dungeon navigator; only poll_replies calls gameplay.

HTTP threads read immutable cached UI state and enqueue bounded commands.
The owning game/socket thread verifies its live role/scene/transition before
calling the parent's entry/leave transaction adapters. No packet/code/path
input, Store writes, external assets or process control are accepted here.
"""
from pathlib import Path
from collections import deque
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlsplit,parse_qs
import copy,hashlib,hmac,json,os,re,secrets,threading,time,uuid

HERE=Path(__file__).resolve().parent
INFO_PATH=HERE/'offline_dungeon_portal.json'
MAX_BODY=2048;MAX_QUEUE=16;MAX_SEEN=256;COMMAND_TTL=15;SNAPSHOT_TTL=15

PAGE=r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>离线话本导航</title>
<style nonce="__STYLE__">body{font:16px/1.65 system-ui,sans-serif;background:#121b22;color:#e5edf2;max-width:1000px;margin:32px auto;padding:0 20px}h1{font-size:28px}section{background:#1d2b35;border:1px solid #354c5a;border-radius:12px;padding:20px;margin:18px 0}input,select,button{font:inherit;padding:9px 12px;border-radius:7px;border:1px solid #637987;background:#223a49;color:white}select{width:100%;margin:12px 0}button{cursor:pointer;background:#176b86;margin-right:12px}button:disabled{opacity:.45;cursor:default}.note{color:#bbcad4}.status{color:#79d1e7}#details{white-space:pre-line}#result{min-height:2em}#mechanic-map{display:block;width:100%;aspect-ratio:1;max-height:640px;background:#101b25;border:1px solid #506877;border-radius:8px}#mechanic-map text{font-family:system-ui,sans-serif;fill:#e5edf2}#mechanic-metrics{white-space:pre-line}#mechanic-legend{font-size:14px;color:#bbcad4}#mechanic-actions{display:flex;flex-wrap:wrap;gap:8px}#mechanic-actions button{margin:0}.other-layer{opacity:.3}#qin-score{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}#qin-score span{border-radius:7px;background:#2b4251;padding:6px 10px;font-size:19px;font-weight:600}#qin-score .done{color:#89d9b6;background:#1b3a37}#qin-score .current{color:#102333;background:#ffda80}#qin-keys[aria-pressed=true],#lamp-keys[aria-pressed=true],#hunt-keys[aria-pressed=true],#kaifeng-keys[aria-pressed=true]{background:#216c59}#kaifeng-action,#hunt-action,#hunt-time{display:block;font-weight:650;padding:6px 0}#kaifeng-action{white-space:pre-line}#kaifeng-action,#hunt-action{color:#ffdf81;font-size:19px}#kaifeng-action.throw,#hunt-action.throw{color:#8df7bf}#hunt-time{font-variant-numeric:tabular-nums;font-size:22px}#hunt-time[hidden]{display:none}#kaifeng-tip,#qin-tip,#lamp-tip,#hunt-tip{display:block;margin-top:8px}#mechanic.arena #mechanic-map{max-height:440px}#mechanic.arena #mechanic-map text{font-size:132px;paint-order:stroke;stroke:#101b25;stroke-width:22px}#mechanic.arena #mechanic-actions{align-content:start}#mechanic.arena button:focus-visible{outline:3px solid #ffda80}@media(min-width:850px){#mechanic.arena{display:grid;gap:12px 24px;grid-template-columns:1fr 1fr}#mechanic.arena strong,#mechanic.arena #mechanic-text{grid-column:1/3;margin:0}#mechanic.arena #mechanic-geometry{grid-column:1;grid-row:3/5}#mechanic.arena #qin-panel,#mechanic.arena #lamp-panel,#mechanic.arena #hunt-panel,#mechanic.arena #army-panel,#mechanic.arena #kaifeng-panel,#mechanic.arena #mechanic-actions{grid-column:2}#army-action{color:#ffdf81;font-size:19px}#mechanic.arena #mechanic-map [data-site^="strike:"] text{font-size:186px}#mechanic.arena{grid-template-rows:auto auto auto 1fr}}#qin-panel.relay{padding:12px 16px;border-radius:10px;background:#332927;border:1px solid #d28a60}#qin-panel.relay #qin-tip{color:#ffdcac;font-size:18px}#mechanic-actions .relay-key{color:#182535;background:#ffca72;border-color:#ffe7c2;font-weight:700}#mechanic.arena #mechanic-map [data-site] text{font-size:152px}#mechanic.arena #mechanic-map [data-site^="lamp:"] text{font-size:170px}</style>
<h1>离线话本导航</h1><p class="note">包含当前话本、旧版资源及隐藏话本。首领属性以原模板为基础，资料另列的血量与单人规则见各图说明。</p>
<section><div id="role">正在连接本机游戏…</div><div id="progress" class="status"></div></section>
<section id="mechanic" hidden><strong id="mechanic-title"></strong><p id="mechanic-text"></p><div id="qin-panel" hidden><button type="button" id="qin-keys" aria-pressed="false">启用听音与琴键</button><span id="qin-tip"></span><div id="qin-score" aria-label="已报琴音"></div></div><div id="lamp-panel" hidden><button type="button" id="lamp-keys" aria-pressed="false">启用方位提示音和灯阵按键</button><span id="lamp-tip"></span></div><div id="hunt-panel" hidden><button type="button" id="hunt-keys" aria-pressed="false">启用围猎按键</button><span id="hunt-time" hidden></span><span id="hunt-action" role="status"></span><span id="hunt-tip"></span></div><div id="kaifeng-panel" hidden><button type="button" id="kaifeng-keys" aria-pressed="false"></button><span id="kaifeng-action" role="status"></span><span id="kaifeng-tip"></span></div><div id="army-panel" hidden><strong id="army-action"></strong><p id="army-tip"></p></div><div id="mechanic-geometry" hidden><p id="mechanic-metrics" role="status"></p><svg id="mechanic-map" role="img" aria-label="阿筑离线场地：飞扇、花璇、灯柱、金扇和角色位置"></svg><p id="mechanic-legend">青色：玩家　红色：阿筑　灰色：灯柱　紫色：花璇　橙色虚线：点名落地范围　绿色／橙色／蓝色：春／夏／第三舞飞扇　金色菱形：可拾取金扇。淡色为不同层实体；图示以服务器已提交位置为准。</p></div><div id="mechanic-actions"></div></section>
<section><label>查找话本 <input id="search" placeholder="输入名称或地图编号"></label><select id="maps" size="12"></select><div id="details"></div><p><button id="enter" disabled>进入所选话本</button><button id="leave" disabled>退出当前话本</button></p><div id="result" role="status"></div></section>
<section id="fybattle-panel" hidden><h2>馥郁物品与独立账本</h2><p id="fybattle-money"></p><div id="fybattle-items"></div></section><script nonce="__SCRIPT__">'use strict';const csrf=__CSRF__;let state=null,selected=null,busy=false,lastMapsSig='';
const el=id=>document.getElementById(id);async function api(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(body),credentials:'same-origin',cache:'no-store'});const j=await r.json();if(!r.ok)throw Error(j.error||'请求未被接受');return j;}
function render(){if(!state)return;el('role').textContent=state.active?`${state.role_name} · 等级 ${state.level} · 当前地图 ${state.map_id}${state.loading?' · 场景加载中':''}`:'当前游戏角色尚未就绪，进入场景后将自动恢复。';el('progress').textContent=state.progress;const mapSel=el('maps'),old=selected,q=el('search').value.trim().toLowerCase();const filtered=state.maps.filter(m=>!q||`${m.name} ${m.map_id}`.toLowerCase().includes(q));const mapsSig=filtered.map(m=>`${m.map_id}|${m.name}|${m.mode}|${m.scope}`).join('\n');if(mapsSig!==lastMapsSig){const prevScroll=mapSel.scrollTop;mapSel.replaceChildren();for(const m of filtered){const o=document.createElement('option');o.value=String(m.map_id);o.textContent=`${m.name} — ${m.mode} / ${m.scope}`;mapSel.append(o);}lastMapsSig=mapsSig;if(old!==null&&filtered.some(m=>m.map_id===old)){mapSel.value=String(old);mapSel.scrollTop=prevScroll;}else if(filtered.length){mapSel.selectedIndex=0;}}selected=Number(mapSel.value)||null;details();if(state.last_result)el('result').textContent=state.last_result.message;}
function details(){const m=state&&state.maps.find(m=>m.map_id===selected);el('details').textContent=m?[`地图 ${m.map_id} · ${m.mode}`,m.requirements,m.rules,m.content_note].join('\n'):'';el('enter').disabled=busy||!state||!state.active||state.loading||state.in_instance||!m||!m.requestable;el('leave').disabled=busy||!state||!state.active||state.loading||!state.in_instance;mechanic();}
const qinKeys=el('qin-keys'),qinNames='宫商角徵羽';
let cueAudio=null,qinOutput=null,qinEnabled=false,qinCue='',qinStep='',qinTarget=null,qinPitch=null;
function qinTone(n,t){
  const o=cueAudio.createOscillator(),volume=cueAudio.createGain();
  o.frequency.value=[261.63,293.66,329.63,392,440][n-1];
  volume.gain.setValueAtTime(0,t);
  volume.gain.linearRampToValueAtTime(.09,t+.012);
  volume.gain.exponentialRampToValueAtTime(.0001,t+.38);
  o.connect(volume);volume.connect(qinOutput);o.start(t);o.stop(t+.4);
}
function qinControls(m){
  const g=m&&m.geometry,show=g&&g.kind==='qinmo';
  el('qin-panel').hidden=!show;
  if(!show||!qinEnabled||!g.cue){
    if(qinOutput)qinOutput.disconnect();
    qinOutput=null;qinCue='';
  }
  if(!show){
    qinEnabled=false;qinStep='';return;
  }
  el('qin-panel').classList.toggle('relay',g.mode==='relay');
  qinKeys.textContent=qinEnabled?'关闭听音与琴键':'启用听音与琴键';
  qinKeys.setAttribute('aria-pressed',String(qinEnabled));
  const key=[m.token,g.phase,g.mode,g.repairs].join('/');
  if(key!==qinStep){qinTarget=qinPitch=null;qinStep=key;}
  const cue=[m.token,g.phase,g.mode==='listen'?'l'+g.repairs:'c'+g.notes.length].join('/');
  if(qinEnabled&&g.cue&&qinCue!==cue){
    if(qinOutput)qinOutput.disconnect();
    qinOutput=cueAudio.createGain();qinOutput.connect(cueAudio.destination);
    const start=cueAudio.currentTime;
    if(g.mode==='listen'){
      const melody=[(g.cue+2)%5+1,(g.cue+3)%5+1,g.cue];
      melody.forEach((n,i)=>qinTone(n,start+.22*i));
    }else qinTone(g.cue,start);
    qinCue=cue;
  }
  const keys=el('qin-tip'),track=el('qin-score');
  track.replaceChildren();
  for(const [i,n] of g.notes.entries()){
    const cell=document.createElement('span');
    cell.className=i<g.played?'done':i===g.played?'current':'pending';
    cell.textContent=n.seat+'·'+n.name;
    track.append(cell);
  }
  let hint='青色箭头是你。靠近琴台六米内才可操作。';
  if(g.mode==='listen'){
    hint='末音是缺弦。Tab 选琴，1–5 选宫商角徵羽，F 补弦。已选 '+(qinTarget===null?'未选琴':(qinTarget+1)+' 琴')+' · '+(qinPitch?qinNames[qinPitch-1]:'未选音');
  }else if(g.mode==='maze'){
    hint='攻击同字琴童。在琴台旁点下方投音按钮，黄色音球到达后再投下一颗。';
  }else if(g.mode==='concert_ready'){
    hint='靠近任意琴台按 F 就座。单人指挥四席，逐音按 1–5。';
  }else if(g.mode==='concert'){
    hint='数字为琴席。照顺序按 1–5 弹宫商角徵羽。'+(g.wait>0?'距下一拍 '+g.wait.toFixed(2)+' 秒':g.played<g.notes.length?'可以弹奏':'等候报音');
  }else if(g.mode==='relay'){
    hint='第'+(g.relay+1)+'席晕眩！按 '+('QWER'[g.relay])+' 或点亮色按钮接手。保持就座，报音继续。';
  }
  keys.textContent=hint+(qinEnabled?'　Esc 停用琴键。':'　也可直接点按钮。');
}
qinKeys.addEventListener('click',()=>{
  qinEnabled=!qinEnabled;
  if(qinEnabled){
    if(!cueAudio)cueAudio=new AudioContext();
    cueAudio.resume();qinCue='';qinKeys.focus();
  }
  qinControls(state.mechanic);
});
el('mechanic').addEventListener('keydown',event=>{
  if(!qinEnabled||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.isComposing)return;
  const m=state.mechanic,g=m.geometry,k=event.key.toLowerCase();
  if(k==='escape'){qinEnabled=false;qinControls(m);return;}
  if(event.repeat)return;
  let op=null;
  if(g.mode==='listen'){
    if(k==='tab')qinTarget=qinTarget===null?(g.near[0]??0):(qinTarget+1)%4;
    else if(/^[1-5]$/.test(k))qinPitch=Number(k);
    else if(k==='f'&&qinTarget!==null&&qinPitch)op='repair:'+qinTarget+':'+qinPitch;
    else return;
  }else if(g.mode==='concert'&&/^[1-5]$/.test(k))op='note:'+k;
  else if(g.mode==='relay'&&/^[qwer]$/.test(k))op='relay:'+'qwer'.indexOf(k);
  else if(g.mode==='concert_ready'&&k==='f'&&g.near.length)op='sit:'+g.near[0];
  else return;
  event.preventDefault();
  if(op&&m.operations.some(a=>a.id===op&&a.enabled))command('mechanic',op);
  else qinControls(m);
});
const lampKeys=el('lamp-keys');
let lampEnabled=false,lampCue='',lampOutput=null;
function lampControls(m){
  const g=m&&m.geometry,show=g&&g.kind==='lanfengyue';
  el('lamp-panel').hidden=!show;
  if(!show)lampEnabled=false;
  const cue=lampEnabled&&g.cue!==null?m.token+'/'+g.cue:'';
  if(cue!==lampCue){
    if(lampOutput)lampOutput.disconnect();
    lampOutput=null;lampCue=cue;
    if(cue){
      const a=g.cue*Math.PI/3,start=cueAudio.currentTime;
      lampOutput=cueAudio.createStereoPanner();
      lampOutput.pan.value=Math.cos(a);
      lampOutput.connect(cueAudio.destination);
      for(let i=0;i<2;i++){
        const t=start+.23*i,o=cueAudio.createOscillator(),v=cueAudio.createGain();
        o.frequency.value=440+160*i*Math.sin(a);
        v.gain.setValueAtTime(0,t);v.gain.linearRampToValueAtTime(.1,t+.015);
        v.gain.exponentialRampToValueAtTime(.0001,t+.21);
        o.connect(v);v.connect(lampOutput);o.start(t);o.stop(t+.22);
      }
    }
  }
  if(!show)return;
  lampKeys.textContent=lampEnabled?'关闭方位提示音和灯阵按键':'启用方位提示音和灯阵按键';
  lampKeys.setAttribute('aria-pressed',String(lampEnabled));
  const help={
    shadows:'到灯旁六米内按 F 传蛊或接回，持蛊按 G 点灯。左右声道对应场地图左右，第二声升高为上，降低为下。',
    ordered:'显形时按喊话顺序击杀。青色粗圈标出下一只鬼，隐身时不可攻击。',
    possession:'走到对应灯旁，按 1–4 验证相应的鬼，显形后击杀。选错灯会放走该鬼。',
    complete:'四鬼已清，继续攻击首领。'
  };
  el('lamp-tip').textContent=help[g.stage]+(lampEnabled?' Esc 停用。':' 也可直接点按钮。');
}
lampKeys.addEventListener('click',()=>{
  lampEnabled=!lampEnabled;
  if(lampEnabled){
    if(!cueAudio)cueAudio=new AudioContext();
    cueAudio.resume();lampKeys.focus();
  }
  lampControls(state.mechanic);
});
el('mechanic').addEventListener('keydown',event=>{
  if(!lampEnabled||event.repeat||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.isComposing)return;
  const m=state.mechanic,k=event.key.toLowerCase();
  if(k==='escape'){lampEnabled=false;lampControls(m);return;}
  const op=m.operations.find(o=>{
    if(!o.enabled)return false;
    const [action,lamp,index]=o.id.split(':');
    if(action==='verify')return k===String(Number(index)+1);
    return action==='light'?k==='g':k==='f';
  });
  if(op){event.preventDefault();command('mechanic',op.id);}
});
const huntKeys=el('hunt-keys'),meats=['mouse','rabbit','marten'];
let huntEnabled=false;
function huntControls(m){
  const g=m&&m.geometry,show=g?.kind==='anuan';
  el('hunt-panel').hidden=!show;
  if(!show){huntEnabled=false;return;}
  huntKeys.textContent=huntEnabled?'停用围猎按键':'启用围猎按键';
  huntKeys.setAttribute('aria-pressed',String(huntEnabled));
  el('hunt-action').textContent=g.task;
  el('hunt-action').classList.toggle('throw',!!g.throw);
  const countdown=el('hunt-time');
  countdown.hidden=g.remaining===null;
  if(!countdown.hidden)countdown.textContent='俯冲倒数 '+g.remaining.toFixed(2)+' 秒';
  const tip={
    feeding:'F 赶宠或拾肉。靠近猎鹰按 1 鼠、2 兔、3 貂投喂。',
    countdown:'F 赶宠、拾肉或开启倒数。按 1 鼠、2 兔、3 貂投肉，早投也会消耗。',
    final:'按 1 鼠、2 兔、3 貂解穴。错序会从头开始，倒数继续。'
  };
  el('hunt-tip').textContent=tip[g.stage]+(huntEnabled?' Esc 停用。':' 也可直接点按钮。');
}
huntKeys.addEventListener('click',()=>{
  huntEnabled=!huntEnabled;
  if(huntEnabled)huntKeys.focus();
  huntControls(state.mechanic);
});
el('mechanic').addEventListener('keydown',event=>{
  if(!huntEnabled||event.repeat||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.isComposing)return;
  const m=state.mechanic,g=m.geometry,k=event.key.toLowerCase();
  if(k==='escape'){huntEnabled=false;huntControls(m);return;}
  const action={feeding:'feed',countdown:'throw',final:'release'}[g.stage];
  const op=m.operations.find(o=>o.enabled&&(k==='f'?/^(ready$|herd:|pickup:)/.test(o.id):
    /^[1-3]$/.test(k)&&o.id===action+':'+meats[Number(k)-1]));
  if(op){event.preventDefault();command('mechanic',op.id);}
});
const kaifengKeys=el('kaifeng-keys');
let kaifengToken=null;
function kaifengControls(m){
  const g=m?.geometry,field=g?.kind==='luxiaojia',yeer=g?.kind==='yeer',puppet=g?.kind==='puppet_xiaosiwu',ming=g?.kind==='mingyuexin',li=g?.kind==='liyutang',yz=g?.kind==='yezhiqiu',show=yz||field||yeer||puppet||ming||li||g?.kind==='yekai';
  el('kaifeng-panel').hidden=!show;
  if(!show||m.token!==kaifengToken)kaifengToken=null;
  if(!show)return;
  kaifengKeys.textContent=(kaifengToken?'停用':'启用')+(yz?'月光调息':li?'显形与援助':ming?'心剑与铁舞':puppet?'搜魂与解穴':yeer?'玄磁与五行':field?'花生田':'接刀')+'按键';
  kaifengKeys.setAttribute('aria-pressed',String(!!kaifengToken));
  el('kaifeng-action').textContent=g.task;
  el('kaifeng-action').classList.toggle('throw',!!(g.turn_ready||g.magnetic?.safe||ming&&(g.covered||g.safe)));
  if(yz){
    el('kaifeng-tip').textContent='在月光圈内手动使用静心凝神，完成后清个人心魔，首领魔气保留。'+
      (kaifengToken?' 此页按 F 调息，Esc 停用。':' 可点击下方按钮。');
    return;
  }
  if(li){
    const help=g.combo?'按 G 请求助手中场集合。每段按 3 米内的存活助手重新分摊，跑远仍会受伤。':
      g.stage==='reveal'?'手动按 F 显形。保持站定，离玉堂和存活精锐会现身 25 秒。':
      '中场到位后按 F 显形，靠近子桑不墨按 H 疗伤，按 G 集合。';
    el('kaifeng-tip').textContent=help+(kaifengToken?' Esc 停用。':' 也可直接点击按钮。');
    return;
  }
  if(ming){
    const help=g.p2?'1 至 7 按序接力，每眼靠近至 80 厘米内。第六眼后翻滚到第七眼。强化七叶看尸体遮挡。':'F 让影侍挡心剑。双花绽放前三段跳。';
    el('kaifeng-tip').textContent=help+(g.center?' G 在合击点等分悲煞气血。':'')+(kaifengToken?' Esc 停用。':' 也可点击按钮。');
    return;
  }
  if(puppet){
    const help=g.stage==='acupoint'?'按穴位编号指挥两位助手依次救援。错穴扣40%最大气血。':
      g.stage==='soul'?'走进绿色阵眼 3 米内按 F。每眼只能用一次，错序会失败。':
      '每三次圆弧后全屏。第四层四无会致死，避开丝线和飞刀。击破端点或引刀割线。';
    el('kaifeng-tip').textContent=help+(kaifengToken?' Esc 停用。':' 交互时也可点击按钮。');
    return;
  }
  if(yeer){
    el('kaifeng-tip').textContent='F 切磁极，'+(g.stage==='array'?'1 至 5 对应火金木土水，靠近匹配阵眼 3 米内按 G 点亮。错配会重开五轮。':g.objects.length?'G 在金遗骸旁补轮。引金轮割木后入火，靠木清土，带水龙卷进土域。':'吸溃同极贴近，荆棘异极远离。按火金木土水的顺序，每轮只留一只孔雀。')+(kaifengToken?' Esc 停用。':' 也可直接点击按钮。');
    return;
  }
  el('kaifeng-tip').textContent=(field?
    (g.stage==='farming'?'F 取用、播种或喷药。手持材料时步行，翻滚会丢失。':
     'F 拾取或启动金花生，1 投好花生给本体，G 点燃预览中的引信。点击按钮摆放或向指定分身投掷。'):
    g.stage==='barrage'?'避开红圈，留意下一波黄线，仍可攻击叶开。':
    'Tab 选择白刀，F 接刀。刀尖相碰后再按 F 转刀，早按会错转。')+
    (kaifengToken?' Esc 停用。':g.stage==='barrage'?'':' 也可直接点击按钮。');
}
kaifengKeys.addEventListener('click',()=>{
  kaifengToken=kaifengToken?null:state.mechanic.token;
  if(kaifengToken)kaifengKeys.focus();
  kaifengControls(state.mechanic);
});
el('mechanic').addEventListener('keydown',event=>{
  if(!kaifengToken||event.repeat||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||event.isComposing)return;
  const m=state.mechanic,k=event.key.toLowerCase();
  if(k==='escape'){kaifengToken=null;kaifengControls(m);return;}
  const field=m.geometry.kind==='luxiaojia';
  if(m.geometry.kind==='liyutang'||m.geometry.kind==='yezhiqiu'){
    if(busy||!state.active||state.loading)return;
    const id=m.geometry.kind==='yezhiqiu'?(k==='f'?'meditate':null):
      k==='f'?'reveal':k==='h'?'heal':k==='g'?'gather':null;
    if(m.operations.some(o=>o.enabled&&o.id===id)){event.preventDefault();command('mechanic',id);}
    return;
  }
  if(m.geometry.kind==='mingyuexin'){
    if(busy||!state.active||state.loading)return;
    const id=k==='f'?'guard':k==='g'?'align':/^[1-7]$/.test(k)?'cloth:'+(Number(k)-1):null;
    if(m.operations.some(o=>o.enabled&&o.id===id)){event.preventDefault();command('mechanic',id);}
    return;
  }
  if(m.geometry.kind==='puppet_xiaosiwu'){
    if(busy||!state.active||state.loading)return;
    const op=m.operations.find(o=>o.enabled&&(k==='f'&&o.id.startsWith('soul:')||
      o.id.startsWith('rescue:')&&o.shortcut===k));
    if(op){event.preventDefault();command('mechanic',op.id);}
    return;
  }
  if(m.geometry.kind==='yeer'){
    if(busy||!state.active||state.loading)return;
    const key=['huo','jin','mu','tu','shui'][Number(k)-1];
    const op=m.operations.find(o=>o.enabled&&(k==='f'&&o.id==='toggle_pole'||key&&o.id==='carry:'+key||
      k==='g'&&(o.id.startsWith('release_wheel:')||o.id==='light:'+m.geometry.carried)));
    if(op){event.preventDefault();command('mechanic',op.id);}
    return;
  }
  if(!field&&k==='tab')event.preventDefault();
  if(busy||!state.active||state.loading)return;
  const op=m.operations.find(o=>o.enabled&&(field?
    (k==='f'&&/^(take:|apply$|spray$|pickup:|startgold$)/.test(o.id)||
     k==='1'&&o.id==='throw:boss'&&m.geometry.held==='good'||k==='g'&&o.id.startsWith('ignite:')):
    (k==='tab'&&o.id.startsWith('select:')||k==='f'&&['catch','turn'].includes(o.id))));
  if(op){event.preventDefault();command('mechanic',op.id);}
});
function mechanic(){
  const m=state&&state.mechanic,lamps=m?.geometry?.kind==='lanfengyue',hunt=m?.geometry?.kind==='anuan';
  const kaifeng=['luxiaojia','yekai','yeer','puppet_xiaosiwu','mingyuexin','liyutang','yezhiqiu'].includes(m?.geometry?.kind);
  el('mechanic').classList.toggle('arena',kaifeng||m?.geometry?.kind==='chunyumodi'||hunt||lamps||m?.geometry?.kind==='qinmo'||m?.geometry?.kind==='hanyingying');
  el('army-panel').hidden=!['hanyingying','chunyumodi'].includes(m?.geometry?.kind);
  qinControls(m);lampControls(m);huntControls(m);kaifengControls(m);
  const actions=el('mechanic-actions');el('mechanic').hidden=!m;drawMechanic(m&&m.geometry);if(!m){actions.replaceChildren();return;}el('mechanic-title').textContent=m.title;el('mechanic-text').textContent=m.text;const ids=m.operations.map(op=>op.id).join(',');if(Array.from(actions.children,b=>b.dataset.operation).join(',')!==ids){actions.replaceChildren();for(const op of m.operations){const b=document.createElement('button');b.dataset.operation=op.id;b.addEventListener('click',()=>{if(qinEnabled)qinKeys.focus({preventScroll:true});if(lampEnabled)lampKeys.focus({preventScroll:true});if(huntEnabled)huntKeys.focus({preventScroll:true});if(kaifengToken)kaifengKeys.focus({preventScroll:true});command('mechanic',op.id);});actions.append(b);}}m.operations.forEach((op,i)=>{const b=actions.children[i];b.textContent=op.label;b.hidden=m.geometry?.kind==='yeer'&&op.id.startsWith('light:')&&!op.enabled||m.geometry?.kind==='luxiaojia'&&!op.enabled||lamps&&!m.geometry.near.includes(Number(op.id.split(':')[1]));b.classList.toggle('relay-key',(kaifeng&&op.enabled&&(op.id==='toggle_pole'&&m.geometry.magnetic&&!m.geometry.magnetic.matched||op.id==='catch'||op.id==='turn'&&m.geometry.turn_ready||op.id==='throw:boss'&&m.geometry.held==='good'))||(m.geometry?.kind==='qinmo'&&op.id==='relay:'+m.geometry.relay)||(hunt&&op.id==='throw:'+m.geometry.throw&&op.enabled));b.disabled=busy||!state.active||state.loading||!op.enabled;});}
function drawMechanic(g){
  const panel=el('mechanic-geometry'),svg=el('mechanic-map');
  panel.hidden=!g||!['azhu','coffins','medicine','swords','assassins','lianhua','yuye','pair','elements','flowers','coils','winter','wei','butterfly','bloodtower_elements','bloodtower_zhan','dingqiu','shewang','heiwugong','night','kuilei','qinmo','lanfengyue','anuan','hanyingying','luxiaojia','yekai','chunyumodi','yeer','puppet_xiaosiwu','mingyuexin','liyutang','yezhiqiu'].includes(g.kind);
  svg.replaceChildren();
  if(panel.hidden)return;
  const coffins=g.kind==='coffins';
  el('mechanic-legend').hidden=g.kind!=='azhu';
  if(g.kind==='pair'){
    drawPair(svg,g);
    return;
  }
  if(g.kind==='lianhua'||g.kind==='yuye'||g.kind==='flowers'){
    svg.setAttribute('aria-label',g.name+'场地：角色、机关范围和攻击预警');
    drawLianhua(svg,g);
    return;
  }
  if(g.kind==='assassins'){
    svg.setAttribute('aria-label','千面修罗的阴阳毒、针圈、救援和刺客预警');
    drawAssassins(svg,g);
    return;
  }
  if(g.kind==='qinmo'){drawQinmo(svg,g);return;}
  if(g.kind==='lanfengyue'){drawLamps(svg,g);return;}
  if(g.kind==='anuan'){drawHunt(svg,g);return;}
  if(g.kind==='hanyingying'){drawArmy(svg,g);return;}
  if(g.kind==='yezhiqiu'){drawYezhiqiu(svg,g);return;}
  if(g.kind==='liyutang'){drawLiyutang(svg,g);return;}
  if(g.kind==='mingyuexin'){drawMingyuexin(svg,g);return;}
  if(g.kind==='puppet_xiaosiwu'){drawPuppetXiao(svg,g);return;}
  if(g.kind==='yeer'){drawYeer(svg,g);return;}
  if(g.kind==='chunyumodi'){drawChunyumodi(svg,g);return;}
  if(g.kind==='luxiaojia'||g.kind==='yekai'){drawKaifeng(svg,g);return;}
  if(g.kind==='night'){drawNight(svg,g);return;}
  if(g.kind==='bloodtower_zhan'){
    drawZhan(svg,g);
    return;
  }
  if(g.kind==='butterfly'||g.kind==='bloodtower_elements'||g.kind==='dingqiu'||g.kind==='shewang'||g.kind==='heiwugong'||g.kind==='kuilei'){
    const titles={kuilei:'傀儡杀场投食餐桌、召唤物与红圈落点',butterfly:'玉蝴蝶索吻传染范围、光柱与分身毒阵',bloodtower_elements:'冶儿五行光圈与双方伤害变化',dingqiu:'丁裘四象陷阱与江洋大盗近身范围',shewang:'蛇王夺命伞、辰星坠和风卷狂龙',heiwugong:'黑蜈蚣白圈、飞轮、毒免杀手和中毒同伴'};
    svg.setAttribute('aria-label',titles[g.kind]);
    drawSitePlayer(drawSites(svg,g),g.player);
    el('mechanic-metrics').textContent=g.guidance;
    return;
  }
  if(g.kind==='wei'){
    drawWei(svg,g);
    return;
  }
  if(g.kind==='winter'){
    drawWinter(svg,g);
    return;
  }
  if(g.kind==='coils'){
    drawCoils(svg,g);
    return;
  }
  if(g.kind==='elements'){
    svg.setAttribute('aria-label','四大皆喜配对站位、消除范围与爆炸落点');
    const shape=drawSites(svg,g);
    drawSitePlayer(shape,g.player);
    el('mechanic-metrics').textContent=g.sites.some(s=>s.kind==='burst')?'红圈为爆炸落点':'蓝箭头是你，进入绿色圈配对，避开紫色圈';
    return;
  }
  if(g.kind==='swords'){
    svg.setAttribute('aria-label','燕孤白阵眼、落剑和角色位置');
    drawSwords(svg,g);
    return;
  }
  if(g.kind==='medicine'){
    svg.setAttribute('aria-label','万春流配药场地，药架、丹炉、求药谷民、过盛药盅和角色位置');
    drawMedicine(svg,g);
    return;
  }
  svg.setAttribute('aria-label',coffins?'江小鱼的本体、分身与招式范围':'阿筑离线场地：飞扇、花璇、灯柱、金扇和角色位置');
  if(coffins){drawCoffins(svg,g);return;}
  const seconds=t=>(Math.max(0,t-g.elapsed)/1000).toFixed(1),p=g.player.position,c=g.center;
  const phase=g.closed?'遭遇已结束':g.paused?'遭遇已暂停':'战斗时间 '+(g.elapsed/1000).toFixed(1)+'秒';
  const marks=g.marks.map(v=>'燕无落地 '+seconds(v.due)+'秒').join('；');
  el('mechanic-metrics').textContent=phase+' · 当前层 '+p[3]+'\n易伤 '+g.stacks+'层'+(g.stacks?'（剩余 '+seconds(g.stacks_until)+'秒）':'')+' · 持有金扇 '+g.tokens.length+'/4 · 投掷冷却 '+seconds(g.use_after)+'秒'+(g.flights.length?' · 在途 '+g.flights.length+'把':'')+'\n'+(g.cue||marks||(g.next_dance>g.elapsed?'绮愿三舞开始 '+seconds(g.next_dance)+'秒':'绮愿三舞进行中'))+(g.cue&&marks?' · '+marks:'');
  const points=[p,g.boss.position,...g.paths.map(v=>v.point),...g.lanterns.map(v=>v.position),...g.fans.map(v=>v.position),...g.flowers.map(v=>v.center),...g.gold.map(v=>v.position)];
  const extent=Math.max(3600,...points.flatMap(v=>[Math.abs(v[0]-c[0])+400,Math.abs(v[1]-c[1])+400]));
  svg.setAttribute('viewBox',[-extent,-extent,extent*2,extent*2].join(' '));
  function node(tag,attrs,parent=svg,text){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v]of Object.entries(attrs))n.setAttribute(k,String(v));if(text!==undefined)n.textContent=text;parent.append(n);return n;}
  function group(kind,point,label){const n=node('g',{'data-kind':kind,transform:`translate(${point[0]-c[0]} ${c[1]-point[1]})`});if(point[3]!==p[3])n.setAttribute('class','other-layer');node('title',{},n,label+' · 高度 '+point[2]+' · 层 '+point[3]);return n;}
  function circle(kind,point,radius,color,label,attrs={}){const n=group(kind,point,label);node('circle',Object.assign({cx:0,cy:0,r:radius,fill:color,'fill-opacity':.22,stroke:color,'stroke-width':20},attrs),n);return n;}
  function label(n,text,y=0){node('text',{'text-anchor':'middle','font-size':120,y},n,text);}
  node('line',{x1:-extent,y1:0,x2:extent,y2:0,stroke:'#263b49','stroke-width':10});node('line',{x1:0,y1:-extent,x2:0,y2:extent,stroke:'#263b49','stroke-width':10});
  for(const f of g.flowers){const n=circle('flower',f.center,f.radius,'#cf7deb','花璇：每0.1秒造成5000伤害');label(n,seconds(f.until)+'秒',40);}
  for(const m of g.marks){const n=circle('mark',m.position,m.radius,'#ffbc76','燕无点名：'+seconds(m.due)+'秒后在角色位置落地',{'stroke-dasharray':'55 35',fill:'none'});label(n,seconds(m.due)+'秒',-m.radius-60);}
  for(const [i,l]of g.lanterns.entries()){const n=circle('lantern',l.position,l.radius,'#aab8c2','灯柱'+(i+1)+'：遮挡飞扇',{'fill-opacity':.65});label(n,String(i+1),40);}
  for(const f of g.fans){const color={spring:'#83dca1',summer:'#ff9855',third:'#92b6ff'}[f.kind],n=circle('fan',f.position,f.radius,color,'飞扇：'+({spring:'春舞15000',summer:'夏舞30000',third:'第三舞15000'}[f.kind])+'基础伤害');const length=Math.hypot(...f.velocity),dx=f.velocity[0]/length*260,dy=-f.velocity[1]/length*260;node('line',{x1:0,y1:0,x2:dx,y2:dy,stroke:color,'stroke-width':24},n);node('path',{d:`M ${dx-dx*.25-dy*.18} ${dy-dy*.25+dx*.18} L ${dx} ${dy} L ${dx-dx*.25+dy*.18} ${dy-dy*.25-dx*.18}`,fill:'none',stroke:color,'stroke-width':24},n);}
  for(const [i,f]of g.gold.entries()){const n=group('gold',f.position,'金扇'+(i+1)+'：在1.8米内拾取');node('path',{d:'M 0 -100 L 90 0 L 0 100 L -90 0 Z',fill:'#ffd96d',stroke:'#fff1b5','stroke-width':16},n);label(n,String(i+1),-160);}
  const boss=circle('boss',g.boss.position,110,'#ff7272','阿筑 · 血量 '+g.boss.hp[0]+'/'+g.boss.hp[1],{'fill-opacity':1});label(boss,'阿筑',-180);
  const player=circle('player',p,g.player.radius,'#72e7f0','玩家',{'fill-opacity':1,'stroke-width':35});label(player,'你',-120);
  const scale=node('g',{transform:`translate(${-extent+250} ${extent-300})`});node('line',{x1:0,y1:0,x2:1000,y2:0,stroke:'#bbcad4','stroke-width':25},scale);node('text',{x:500,y:-70,'text-anchor':'middle','font-size':120},scale,'10米 · 上方为 +Y');
}
function drawLianhua(svg,g){
  const p=g.player,c=g.center;
  const items=[...g.zones,...g.units,...g.warnings,{position:p,radius:100},g.boss];
  const extent=Math.max(3200,...items.flatMap(v=>[Math.abs(v.position[0]-c[0])+(v.radius||v.length||120)+400,Math.abs(v.position[1]-c[1])+(v.radius||v.length||120)+400]));
  svg.setAttribute('viewBox',[-extent,-extent,extent*2,extent*2].join(' '));
  const font=extent*.047;
  function node(tag,attrs,parent=svg,text){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v]of Object.entries(attrs))n.setAttribute(k,String(v));if(text!==undefined)n.textContent=text;parent.append(n);return n;}
  function group(kind,point,title){
    const n=node('g',{'data-kind':kind,transform:`translate(${point[0]-c[0]} ${c[1]-point[1]})`});
    if(point[3]!==p[3])n.setAttribute('class','other-layer');
    node('title',{},n,title+' · 高度 '+point[2]+' · 层 '+point[3]);return n;
  }
  function label(n,text,y){node('text',{'text-anchor':'middle','font-size':font,y,stroke:'#101b25','stroke-width':font*.13,'paint-order':'stroke'},n,text);}
  function shape(n,s,attrs){
    if(s.shape==='rect'||s.radius===undefined){
      node('rect',{...attrs,x:s.centered?-s.length/2:0,y:-s.width/2,width:s.length,height:s.width,transform:`rotate(${-s.direction*180/Math.PI})`},n);
    }else if(s.angle!==undefined&&s.angle<360){
      const half=s.angle*Math.PI/360,r=s.radius,x=r*Math.cos(half),y=r*Math.sin(half);
      node('path',{...attrs,d:`M 0 0 L ${x} ${-y} A ${r} ${r} 0 ${s.angle>180?1:0} 1 ${x} ${y} Z`,transform:`rotate(${-s.direction*180/Math.PI})`},n);
    }else node('circle',{...attrs,r:s.radius},n);
  }
  const summary=g.zones.map(z=>z.label+'：'+z.detail+(z.position[3]!==p[3]?' · 不同层':' · 距中心'+(Math.hypot(p[0]-z.position[0],p[1]-z.position[1])/100).toFixed(1)+'米'));
  el('mechanic-metrics').textContent=g.guidance+'\n'+(g.legend||'青色：你　金色：机关　绿色：当前可操作　红色虚线：攻击预警；淡色为不同层。')+'\n'+summary.join('；');
  node('line',{x1:-extent,y1:0,x2:extent,y2:0,stroke:'#263b49','stroke-width':10});
  node('line',{x1:0,y1:-extent,x2:0,y2:extent,stroke:'#263b49','stroke-width':10});
  for(const z of g.zones){
    const color=z.danger?'#ff9696':z.available?'#8ce5a7':z.active?'#ffd96d':'#7e8b96',n=group(z.kind,z.position,z.label+' · '+z.detail);
    shape(n,z,{fill:z.color==='black'?'#111827':z.color==='white'?'#eef2ff':color,'fill-opacity':z.color?.85:z.active?.16:.05,stroke:color,'stroke-width':20,'stroke-dasharray':z.active?'none':'45 30'});
    if(z.kind==='circle')label(n,z.label,font*.35);
    else{label(n,z.label,-z.radius-font*.4);label(n,z.kind==='flower'?z.detail.split(' · ').at(-1):z.detail,z.radius+font*1.1);}
  }
  for(const w of g.warnings){
    const n=group('warning',w.position,w.label+' · '+w.remaining.toFixed(1)+'秒'),attrs={fill:'#ef7373','fill-opacity':.16,stroke:'#ff9696','stroke-width':20,'stroke-dasharray':'55 35'};
    shape(n,w,attrs);
    label(n,w.label+' '+w.remaining.toFixed(1)+'秒',-(w.radius||w.width/2)-font/2);
  }
  for(const u of g.units){
    const color=g.kind==='flowers'?{yellow:'#ffd96d',red:'#ff7777',blue:'#91d7ff'}[u.color]:u.color==='black'?'#111827':u.color==='white'?'#eef2ff':u.kind==='ice'?'#91d7ff':u.kind==='post'?'#aab8c2':u.kind==='monk'||u.kind==='vajra'?'#c8a8ff':'#ffad75';
    const n=group(u.kind,u.position,u.label+' · 气血 '+u.hp[0]+'/'+u.hp[1]);
    node('circle',{r:u.radius,fill:color,'fill-opacity':u.kind==='post'?.4:.9,stroke:u.color==='black'?'#aab8c2':color,'stroke-width':15},n);
    if(!['small','post'].includes(u.kind))label(n,u.label,u.kind==='ice'?u.radius+font*1.1:-u.radius-font/2);
  }
  const boss=group('boss',g.boss.position,g.name+' · 气血 '+g.boss.hp[0]+'/'+g.boss.hp[1]);
  node('circle',{r:100,fill:'#ff7272',stroke:'#ffc0c0','stroke-width':18},boss);label(boss,g.name,-160);
  const player=group('player',p,'你');node('circle',{r:65,fill:'#72e7f0',stroke:'#d9ffff','stroke-width':20},player);label(player,'你',Math.hypot(p[0]-g.boss.position[0],p[1]-g.boss.position[1])<300?180:-110);
  const scale=node('g',{transform:`translate(${-extent+250} ${extent-250})`});
  node('line',{x1:0,y1:0,x2:1000,y2:0,stroke:'#bbcad4','stroke-width':20},scale);node('text',{x:500,y:-60,'text-anchor':'middle','font-size':font},scale,'10米 · 上方为 +Y');
}
function drawAssassins(svg,g){
  const sites=g.field?.sites||[];
  const points=[g.player,...g.assassins.map(a=>a.position),...sites.map(s=>s.position)];
  if(g.wall){
    const [x,y]=g.wall.center,r=g.wall.radius;
    points.push([x-r,y-r],[x+r,y+r]);
  }
  const xs=points.map(p=>p[0]),ys=points.map(p=>-p[1]);
  const pad=g.assassins.length?g.length+160:520;
  const left=Math.min(...xs)-pad,top=Math.min(...ys)-pad;
  svg.setAttribute('viewBox',[left,top,Math.max(...xs)-left+pad,Math.max(...ys)-top+pad].join(' '));
  function shape(tag,attrs,parent=svg,text){
    const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [key,value] of Object.entries(attrs))node.setAttribute(key,value);
    if(text!==undefined)node.textContent=text;
    parent.append(node);
    return node;
  }
  if(g.wall)shape('circle',{cx:g.wall.center[0],cy:-g.wall.center[1],r:g.wall.radius,fill:'none',stroke:'#536e82','stroke-width':16,'stroke-dasharray':'55 35'});
  for(const s of sites){
    const color=({rescue:'#ffda70',white:'#ffffff',red:'#ff4a4a'})[s.kind]||(s.body?'#70baff':'#ff8580');
    const group=shape('g',{'data-site':s.key,'data-kind':s.kind,
      transform:'translate('+s.position[0]+' '+(-s.position[1])+')',
      class:s.position[3]===g.player[3]?'':'other-layer'});
    shape('circle',{r:s.radius,fill:color,'fill-opacity':s.kind==='red' ? .42 : .14,
      stroke:color,'stroke-width':16,'stroke-dasharray':s.kind==='needle'?'48 20':'none'},group);
    shape('text',{'text-anchor':'middle','font-size':s.kind==='rescue'?98:119,y:34,
      'paint-order':'stroke',stroke:'#0e1c26','stroke-width':18},group,s.label);
    shape('title',{},group,s.label+' '+s.radius/100+'米');
  }
  let danger=0,warning=0,tracking=0,resolving=0,turned=0;
  const labels=[];
  for(const a of g.assassins){
    const node=shape('g',{'data-assassin':a.key,'data-stage':a.stage,
      transform:'translate('+a.position[0]+' '+(-a.position[1])+')',
      class:a.position[3]===g.player[3]?'':'other-layer'});
    const color=a.turned&&a.inside?'#81ebbf':a.stage==='warning'?'#ff8078':a.stage==='track'?'#ffcf75':'#aab8c2';
    const heading=shape('g',{'data-heading':'',transform:'rotate('+(-a.direction*180/Math.PI)+')'},node);
    if(a.stage==='warning'){
      warning++;
      if(a.inside){if(a.turned)turned++;else danger++;}
      if(a.radius>0){
        const half=Math.min(g.width/2,a.radius),cap=Math.sqrt(a.radius*a.radius-half*half);
        shape('path',{'data-warning':'',d:'M 0 '+(-half)+' H '+cap+' A '+a.radius+' '+a.radius+
          ' 0 0 1 '+cap+' '+half+' H 0 Z',fill:color,'fill-opacity':a.inside ? .35 : .14,
          stroke:color,'stroke-width':a.inside?20:10,'stroke-dasharray':'45 25'},heading);
      }
    }else if(a.stage==='track')tracking++;
    else resolving++;
    shape('path',{d:'M -40 -42 L 90 0 L -40 42 Z',fill:color},heading);
    const seconds=(Math.ceil(a.remaining_ms/100)/10).toFixed(1);
    const label=a.number+' · '+(a.stage==='track'?'追踪 '+seconds+'秒':a.stage==='warning'?'伏击 '+seconds+'秒':'结算中');
    labels.push(label);
    const offset=a.stage==='warning'?a.radius*.8:140;
    const lx=offset*Math.cos(a.direction),ly=-offset*Math.sin(a.direction);
    shape('circle',{cx:lx,cy:ly,r:64,fill:'#15212b',stroke:color,'stroke-width':8},node);
    shape('text',{x:lx,y:ly+31,'font-size':92,'text-anchor':'middle'},node,String(a.number));
    shape('title',{},node,'刺客'+label);
  }
  const player=shape('g',{'data-kind':'player',transform:'translate('+g.player[0]+' '+(-g.player[1])+')'});
  shape('circle',{r:50,fill:'#86eeff',stroke:'#17242d','stroke-width':14},player);
  shape('text',{y:155,'font-size':110,'text-anchor':'middle'},player,'你');
  if(g.facing)shape('path',{d:'M 56 -38 L 164 0 L 56 38 Z',fill:'#86eeff',
    transform:'rotate('+(-Math.atan2(g.facing[1],g.facing[0])*180/Math.PI)+')'},player);
  const cue=danger?'身处 '+danger+' 个伏击范围，请侧移或转身面向刺客。':turned?'已转身识破 '+turned+' 名刺客，保持朝向。':warning?'当前不在伏击范围内。':tracking?'刺客正在追踪，留意锁定方向。':resolving?'伏击正在结算。':'等待下一波刺客。';
  el('mechanic-metrics').textContent=(g.field?g.field.status+'\n':'')+cue+' 追踪 '+tracking+' · 预警 '+warning+' · 结算 '+resolving+
    '。黄色为追踪，红色为已锁定范围，淡色为不同层刺客。\n'+labels.join('　');
}
function drawPair(svg,g){
  const [x,y]=g.peer,dx=g.player[0]-x,dy=y-g.player[1];
  const half=Math.max(g.high,Math.abs(dx),Math.abs(dy))+110;
  svg.setAttribute('viewBox',[-half,-half,2*half,2*half].join(' '));
  svg.setAttribute('aria-label',g.name+'站位和双方距离');
  function shape(tag,attrs){
    const item=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [key,value] of Object.entries(attrs))item.setAttribute(key,value);
    svg.append(item);
    return item;
  }
  const green='#78e8ba',red='#ff897f',color=g.red?red:green;
  shape('circle',{r:g.high,fill:green,'fill-opacity':.11,stroke:green,'stroke-width':5});
  if(g.low)shape('circle',{r:g.low,fill:'#281f25',stroke:red,'stroke-width':5});
  if(!g.broken)shape('line',{x1:0,y1:0,x2:dx,y2:dy,stroke:color,'stroke-width':11});
  shape('circle',{r:42,fill:'#ffc66e',stroke:'#fff5cd','stroke-width':4});
  shape('path',{d:'M 0 -33 L 26 26 L 0 14 L -26 26 Z',transform:'translate('+dx+' '+dy+')',
    fill:'#86eeff',stroke:'#17242d','stroke-width':4});
  const remaining=g.remaining===null?'':' · 剩余 '+Math.ceil(g.remaining/1000)+' 秒';
  const state=g.broken?'已断开':g.red?'红线掉血':'距离安全';
  el('mechanic-metrics').textContent='黄点为同伴 · 气血 '+g.hp+'% · 距离 '+(g.distance/100).toFixed(2)+' 米 · '+state+remaining;
}
function drawSites(svg,g){
  const sites=g.sites||[];
  const points=[g.player,...(g.bounds||[]),...(g.swords||[]).map(s=>s.position),...sites.map(s=>s.position)];
  if(g.kind==='bloodtower_zhan'&&g.center)points.push(g.center);
  if(g.kind==='night')points.push(g.guard,...(g.route||[]));
  if(g.kind==='hanyingying'){
    points.push(g.center,...g.lane);
    for(const {position:[x,y],radius:r} of sites)points.push([x-r,y-r],[x+r,y+r]);
    if(g.carpet)points.push(g.carpet.slice(0,2),g.carpet.slice(2));
  }
  if(g.kind==='anuan'){
    points.push(g.center);
    if(g.spin)points.push(g.spin);
    if(g.goal)points.push(g.goal);
  }
  if(g.kind==='lanfengyue'){
    points.push(g.center);
    if(g.fan){
      const {origin:[x,y],radius:r}=g.fan;
      const extent=r-g.sites[0].radius;
      points.push([x-extent,y-extent],[x+extent,y+extent]);
    }
  }
  const xs=points.map(p=>p[0]), ys=points.map(p=>-p[1]);
  const pad=g.kind==='hanyingying'?370:Math.max(g.radius||0,...sites.map(s=>s.radius))+110, left=Math.min(...xs)-pad, top=Math.min(...ys)-pad;
  svg.setAttribute('viewBox',[left,top,Math.max(...xs)-left+pad,Math.max(...ys)-top+pad].join(' '));
  function shape(tag,attrs,parent=svg){
    const item=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [key,value] of Object.entries(attrs))item.setAttribute(key,value);
    parent.append(item);
    return item;
  }
  const colors={red:'#ff8078',green:'#87eb99',blue:'#82bcff',column:'#f0f0f0',next:'#89ffe2',burst:'#ff6d68',open:'#5ddc8c',yellow:'#ffdb55',partner:'#ffdb55',phantom:'#ff9276',power:'#82caff'};
  for(const s of sites){
    const color=colors[s.kind]||'#e6d1fd', [x,y]=s.position;
    const node=shape('g',{'data-site':s.key,transform:'translate('+x+' '+(-y)+')'});
    shape('circle',{r:s.radius,stroke:color,'stroke-width':s.kind==='next'?24:10,fill:color,'fill-opacity':.15},node);
    let labelY=g.kind==='lanfengyue'&&s.key.startsWith('lamp:')?-320:-60;
    if(g.kind==='hanyingying')labelY=s.key.startsWith('strike:')?-480:s.kind==='yellow'?245:-155;
    if(g.kind==='anuan')labelY=s.key.startsWith('circle:')?-310:s.key.startsWith('animal:')?222:-150;
    shape('text',{'text-anchor':'middle',y:labelY,'font-size':95,fill:color},node).textContent=s.label;
  }
  return shape;
}
function drawSitePlayer(shape,p,scale=1){
  const player=shape('g',{'data-kind':'player',transform:'translate('+p[0]+' '+(-p[1])+')'+(scale===1?'':' scale('+scale+')')});
  shape('path',{d:'M 0 -65 L 52 52 L 0 30 L -52 52 Z',fill:'#86eeff',stroke:'#17242d','stroke-width':12},player);
  shape('title',{},player).textContent='你';
}
function drawArenaMarkers(svg,player,bounds,radius){
  const shape=drawSites(svg,{player,bounds,radius});
  const size=Math.max(92,Math.max(svg.viewBox.baseVal.width,svg.viewBox.baseVal.height)*.033);
  function ring([x,y],r,c,k,alpha=.16){
    return shape('circle',{cx:x,cy:-y,r,stroke:c,'stroke-width':Math.max(11,size*.08),fill:c,'fill-opacity':alpha,'data-kind':k});
  }
  function line([x,y],[u,v],c,k,width=18){
    return shape('line',{x1:x,y1:-y,x2:u,y2:-v,stroke:c,'stroke-width':width,'data-kind':k});
  }
  function label([x,y],text,dy,c='#f3f4ff',dx=0){
    shape('text',{transform:'translate('+(x+dx)+' '+(-y+dy)+') scale('+(size/132)+')',
      'text-anchor':'middle','font-weight':600,fill:c}).textContent=text;
  }
  return {shape,size,ring,line,label};
}
function drawYezhiqiu(svg,g){
  svg.setAttribute('aria-label','叶知秋的月光、分身、水龙卷、永久漩涡与魔傀行进路线');
  const bounds=[g.boss,...g.clones,...g.puppets,...g.tornadoes,...g.vortices.map(v=>v.point)];
  if(g.moon)bounds.push(g.moon);
  if(g.warning)bounds.push(g.warning);
  const {shape,size,ring,line,label}=drawArenaMarkers(svg,g.player,bounds,650);
  const red='#ff7974',green='#80ecbb',gold='#ffc56b',pink='#f590da',blue='#98b9ff';
  const legend=['青箭头是你','红点是叶知秋'];
  if(g.basic){
    const a=g.basic,[x,y]=a.origin;
    const pts=[[x,-y]];
    for(let i=-12;i<=12;i++){
      const d=a.direction+i*a.angle*Math.PI/4320;
      pts.push([x+a.length*Math.cos(d),-y-a.length*Math.sin(d)]);
    }
    shape('polygon',{points:pts.map(p=>p.join(',')).join(' '),stroke:red,fill:red,
      'stroke-width':12,'fill-opacity':.23,'data-kind':'basic'});
    legend.push('红扇形是剑气');
  }
  if(g.moon){
    ring(g.moon,g.moon_radius,green,'moon');
    label(g.moon,'月光',-g.moon_radius-size*.35,green);
  }
  if(g.warning)ring(g.warning,g.vortex_radius,gold,'warning').setAttribute('stroke-dasharray','36 22');
  for(const v of g.vortices)ring(v.point,g.vortex_radius,v.active?pink:gold,'vortex',.27);
  if(g.warning||g.vortices.length)legend.push('漩涡落点为金圈，生效后为粉圈');
  for(const p of g.tornadoes){
    line(p,g.player,blue,'pursuit',11).setAttribute('stroke-dasharray','30 21');
    ring(p,g.water_radius,blue,'tornado',.35);
  }
  if(g.tornadoes.length)legend.push('蓝圈是追击中的水龙卷');
  for(const p of g.puppets){
    line(p,g.boss,gold,'route',10).setAttribute('stroke-dasharray','24 24');
    ring(p,size*.4,gold,'puppet',1);
  }
  if(g.puppets.length)legend.push('橙点是魔傀');
  ring(g.boss,size*.47,red,'boss',1);
  for(const p of g.clones){
    ring(p,size*.43,pink,'clone',1);
    label(p,'分身',-size*.86,pink);
  }
  drawSitePlayer(shape,g.player,size/91);
  el('mechanic-metrics').textContent=legend.join(' · ');
}
function drawLiyutang(svg,g){
  svg.setAttribute('aria-label','离玉堂龙鳞刺、投刃与刀气范围、援兵、助手集合与勘破显形');
  const bounds=[g.center,...g.helpers.map(n=>n.position),...g.enemies.map(n=>n.position)];
  if(g.boss)bounds.push(g.boss);
  const attacks=g.attacks.map(a=>{
    if(a.center){bounds.push(a.center);return a;}
    const [x,y]=a.origin,c=Math.cos(a.direction),s=Math.sin(a.direction),r=a.width/2;
    const pts=[[0,-r],[a.length,-r],[a.length,r],[0,r]].map(([u,v])=>[x+u*c-v*s,y+u*s+v*c]);
    bounds.push(...pts);return {kind:a.kind,pts};
  });
  const {shape,size,ring,line,label}=drawArenaMarkers(svg,g.player,bounds,540);
  const red='#ff7974',green='#7ef5b9',gold='#ffc56b';
  const legend=['青箭头是你','蓝点是中场'];
  for(const a of attacks){
    if(a.center)ring(a.center,a.radius,red,a.kind,.25);
    else shape('polygon',{points:a.pts.map(([x,y])=>x+','+(-y)).join(' '),stroke:red,fill:red,
      'stroke-width':12,'fill-opacity':.22,'data-kind':a.kind});
  }
  if(g.combo){
    ring(g.player,300,g.shares>1?green:red,'share',.16);
    legend.push('圈内绿点参与分摊');
  }
  if(g.arrival){
    ring(g.arrival,30,green,'reveal',.35);
    legend.push('离开到达点 30 厘米会失去机会');
  }
  if(['arrival','reveal-warning','teleport'].includes(g.stage))
    line(g.player,g.center,'#8aceff','transfer',12).setAttribute('stroke-dasharray','30 20');
  ring(g.center,31,'#86baff','center',1);
  if(g.boss)ring(g.boss,size*.51,red,'boss',1);
  for(const n of g.enemies){
    const elite=n.kind==='elite';
    ring(n.position,size*.39,elite?'#df9dff':gold,n.kind==='throw'?'assassin':n.kind==='shield'?'soldier':'elite',.82);
  }
  if(g.enemies.length)legend.push('橙点是援兵，紫点是精锐');
  for(const n of g.helpers){
    const color=n.sharing?green:'#b0c2d0';
    if(n.guide&&!g.combo&&!g.arrival)ring(n.position,400,green,'heal',.055).setAttribute('stroke-dasharray','20 22');
    ring(n.position,Math.min(50,size*.45),color,n.guide?'guide':'guard',1);
    label(n.position,n.name,n.guide?-size*1.1:size*1.55,color,n.guide?-size*.8:size*1.05);
  }
  if(!g.combo&&!g.arrival&&g.helpers.some(n=>n.guide))legend.push('虚圈内可呼叫疗伤');
  drawSitePlayer(shape,g.player,g.arrival?Math.min(size/90,.37):size/90);
  el('mechanic-metrics').textContent=legend.join(' · ');
}
function drawMingyuexin(svg,g){
  svg.setAttribute('aria-label','明月心四剑、悲煞掩体、铁舞接力与七叶范围');
  const player=g.player||g.boss,bounds=[g.boss,...g.corpses,...g.eyes];
  for(const n of [...g.swords,...g.puppets,...g.hazards])bounds.push(n.position);
  if(g.center)bounds.push(g.center);
  const areas=[];
  for(const j of g.jobs){
    const [x,y]=j.origin,k=j.kind,d=j.direction;
    if(k==='heart'||j.enhanced||k==='root')continue;
    if(k==='flower'||k==='full'||j.target){
      const r=j.radius||4000;
      for(const [u,v]of j.centers||[j.target||j.origin]){
        bounds.push([u-r,v-r],[u+r,v+r]);
        areas.push({kind:k,center:[u,v],radius:r});
      }
    }else{
      const pts=[];
      if(k==='fan'){
        pts.push(j.origin);
        for(let i=-18;i<=18;i++)pts.push([x+3000*Math.cos(d+i*Math.PI/36),y+3000*Math.sin(d+i*Math.PI/36)]);
      }else{
        for(const [f,s]of [[0,-150],[3000,-150],[3000,150],[0,150]])
          pts.push([x+f*Math.cos(d)-s*Math.sin(d),y+f*Math.sin(d)+s*Math.cos(d)]);
      }
      bounds.push(...pts);areas.push({kind:k,pts});
    }
  }
  const {shape,size,ring,line,label}=drawArenaMarkers(svg,player,bounds,bounds.length===1?1300:565);
  const red='#ff7974',green='#7ef5b9',gold='#ffc56b',purple='#c7abff';
  const legend=['青箭头是你','红点是首领'];
  for(const a of areas){
    if(a.center)ring(a.center,a.radius,red,a.kind,.11);
    else shape('polygon',{points:a.pts.map(([x,y])=>x+','+(-y)).join(' '),stroke:red,fill:red,
      'stroke-width':16,'fill-opacity':.22,'data-kind':a.kind});
  }
  for(const n of g.hazards)ring(n.position,n.radius,n.kind==='wind'?purple:n.kind==='fire'?red:gold,n.kind,.42);
  if(g.hazards.length)legend.push('紫风 · 橙镖 · 红火');
  for(const j of g.jobs){
    if(j.kind==='heart'&&g.player)line(j.origin,player,j.guarded?green:red,'heart',size*.22);
    if(j.enhanced&&g.player){
      line(j.origin,player,g.covered?green:red,'ray',size*.2);
      if(!g.covered)label(player,'×',-size*.7,red);
    }
  }
  if(g.center){
    ring(g.center,300,green,'align');
    legend.push('绿圈是合击点');
  }
  const seen=new Set();
  for(const q of g.corpses){
    if(seen.has(q.join()))continue;
    seen.add(q.join());
    const [x,y]=q,w=Math.max(60,size*.42);
    shape('rect',{x:x-w,y:-y-w,width:w*2,height:w*2,rx:15,fill:purple,stroke:'#251f40','stroke-width':12,'data-kind':'corpse'});
  }
  if(g.corpses.length)legend.push('紫方块是掩体');
  for(const n of g.swords){
    ring(n.position,300,gold,'sword');
    label(n.position,n.name+' '+n.hp+'%',Math.max(size,310)+size*.88,gold);
  }
  for(const n of g.puppets){
    ring(n.position,Math.max(70,size*.45),gold,'puppet',1);
    label(n.position,n.name+' '+n.hp+'%',(n.name==='悲'?1.85:-1.1)*size,gold);
  }
  for(const [i,q]of g.eyes.entries()){
    const next=i===g.next_eye;
    ring(q,80,next?green:'#849eb2',next?'next-eye':'eye',next ? .68 : .25);
    if(next)label(q,String(i+1),size*.32,green,-size*1.35);
  }
  if(g.next_eye!==null)legend.push('绿号是下一眼');
  ring(g.boss,size*.52,red,'boss',1);
  if(g.player)drawSitePlayer(shape,player,size/84);
  el('mechanic-metrics').textContent=legend.join(' · ');
}
function drawPuppetXiao(svg,g){
  svg.setAttribute('aria-label','萧四无圆弧、丝线断口、飞刀轨迹、增防分身与救援穴位');
  const rescue=g.stage==='acupoint',b=g.attack;
  const bounds=rescue?[g.anchor]:[g.boss,...g.nodes,...g.adds.map(n=>n.position)];
  if(!rescue&&g.anchor)bounds.push(g.anchor);
  for(const s of g.eyes)bounds.push(s.position);
  for(const n of g.knives){
    bounds.push(n.position);
    if(n.target)bounds.push(n.target);
  }
  if(b&&!b.full){
    const [x,y]=b.origin;
    for(let i=-6;i<=6;i++){
      const d=b.direction+i*Math.PI/18;
      bounds.push([x+b.radius*Math.cos(d),y+b.radius*Math.sin(d)]);
    }
  }
  const shape=drawSites(svg,{player:rescue?g.anchor:g.player||g.boss,bounds,radius:rescue?210:bounds.length===1?1250:590});
  const size=Math.max(rescue?39:102,svg.viewBox.baseVal.width*.035);
  const legend=rescue?['绿圈是本次救援穴位','蓝点是移穴锚点']:['青箭头是你','红点是首领'];
  function ring([x,y],r,c,k,alpha=.15){
    return shape('circle',{cx:x,cy:-y,r,stroke:c,'stroke-width':rescue?5:13,fill:c,'fill-opacity':alpha,'data-kind':k});
  }
  function line([x,y],[u,v],color,k,width){
    return shape('line',{x1:x,y1:-y,x2:u,y2:-v,stroke:color,'stroke-width':width,'stroke-linecap':'round','data-kind':k});
  }
  function label([x,y],msg,dy,c='#f2f5f8'){
    const node=shape('text',{x,y:-y+dy,'text-anchor':'middle',stroke:'#111e25','stroke-width':size*.21,'paint-order':'stroke'});
    node.style.fontSize=size+'px';node.style.fill=c;node.textContent=msg;
  }
  if(b){
    const [x,y]=b.origin,r=b.radius;
    if(b.full){
      ring(b.origin,r,'#fc716a','full',.19);
      legend.push('全屏时三段跳');
    }else{
      const l=b.direction-Math.PI/3,h=b.direction+Math.PI/3;
      const d=['M',x,-y,'L',x+r*Math.cos(l),-y-r*Math.sin(l),'A',r,r,0,0,0,x+r*Math.cos(h),-y-r*Math.sin(h),'Z'].join(' ');
      shape('path',{d,stroke:'#ff8453','stroke-width':17,fill:'#ff7e4a','fill-opacity':.22,'data-kind':'arc'});
      legend.push('橙色扇形是锁定范围');
    }
  }
  if(!rescue){
    for(const [a,c]of g.links){
      line(a,c,'#ff6b82','silk-range',100).setAttribute('stroke-opacity',.13);
      line(a,c,'#f57c95','silk',18);
    }
    for(const n of g.nodes)ring(n,44,'#ffafc5','endpoint',1);
    if(g.links.length)legend.push('粉线有伤害，断口可通行');
    for(const n of g.knives){
      const [x,y]=n.position,d=n.direction;
      const end=[x+n.length*Math.cos(d),y+n.length*Math.sin(d)];
      line(n.position,end,'#fdd25e','aim',22).setAttribute('stroke-dasharray','54 48');
      if(n.target)ring(n.target,150,'#ffdb68','lock');
      else ring(n.position,87,'#ffe07d','knife',1);
    }
    if(g.knives.length)legend.push('黄线为飞刀方向');
    for(const n of g.adds){
      const color=n.seconds===g.adds[0].seconds?'#ffda63':'#bda3ff';
      ring(n.position,85,color,'add',.5);
      const dy=n.position[1]>g.boss[1]?-size*.94:size*1.67;
      label(n.position,n.number+'号'+(n.count>1?' ×'+n.count:''),dy,color);
    }
    ring(g.boss,Math.max(size*.47,61),'#ff7268','boss',1);
    if(g.anchor){
      ring(g.anchor,150,'#77c6f2','anchor');
      if(g.player)line(g.player,g.anchor,'#76c9ff','transfer',16).setAttribute('stroke-dasharray','35 29');
      legend.push('蓝圈是移穴落点');
    }
  }else{
    ring(g.anchor,24,'#93d8ff','anchor',1);
    label(g.anchor,'锚点',size*1.64);
  }
  for(const n of g.eyes){
    const color=n.used?'#8997a4':n.match?'#7ef5b9':'#ffc482';
    const node=ring(n.position,rescue?62:300,color,n.used?'used':rescue?'rescue':'soul',n.used ? .06 : n.match ? .27 : .08);
    if(n.used)node.setAttribute('stroke-dasharray',rescue?'10 8':'30 24');
    label(n.position,n.used?'✓ '+n.name:n.name,rescue?size*.33:n.near?-340-size*.24:size*.35,color);
  }
  if(g.stage==='soul')legend.push('绿圈可用，虚线已消耗');
  if(!rescue&&g.player)drawSitePlayer(shape,g.player,size/83);
  el('mechanic-metrics').textContent=legend.join(' · ');
}
function drawYeer(svg,g){
  svg.setAttribute('aria-label','冶儿玄磁安全范围、孔雀定力和五行机关');
  const bounds=[g.boss],m=g.magnetic;
  const colors={'火':'#ff9276','金':'#ffdb65','木':'#81e4b0','土':'#ddb99b','水':'#82caff'};
  for(const obj of [...g.peacocks,...g.eyes,...g.objects]){
    bounds.push(obj.position);
    if(obj.end)bounds.push(obj.end);
  }
  if(m){
    const [x,y]=m.center;
    bounds.push([x-m.outer,y-m.outer],[x+m.outer,y+m.outer]);
  }
  if(g.fire)bounds.push(g.fire);
  const shape=drawSites(svg,{player:g.player||g.boss,bounds,radius:bounds.length===1?1150:g.objects.length?940:610});
  const size=Math.max(94,Math.round(svg.viewBox.baseVal.width*.034));
  function ring([x,y],r,color,kind,opacity=.12){
    return shape('circle',{cx:x,cy:-y,r,stroke:color,'stroke-width':15,fill:color,'fill-opacity':opacity,'data-kind':kind});
  }
  function mark([x,y],msg,dy){
    const t=shape('text',{x,y:-y+dy,'text-anchor':'middle',stroke:'#101b24','stroke-width':size*.21,'paint-order':'stroke'});
    t.style.fontSize=size+'px';t.textContent=msg;
  }
  const legend=['青箭头是你','红点是冶儿'];
  if(m){
    const [x,y]=m.center, width=m.outer-m.inner;
    shape('circle',{cx:x,cy:-y,r:m.inner+width/2,stroke:'#53daac','stroke-width':width,'stroke-opacity':.16,fill:'none','data-kind':'safe-zone'});
    ring(m.center,m.outer,'#6ff2c5','outer',0);
    if(m.inner)ring(m.center,m.inner,'#ff9276','inner',0);
    legend.push('绿区为目标站位');
  }
  const labels={fire_pile:['火堆',200,'#ff745b'],wood_pillar:['木桩',400,'#91d592'],gold_wheel:['金轮',150,'#ffcd60'],
                earth:['土域',600,'#e5ae85'],water_tornado:['水龙卷',150,'#85caff'],remains:['遗骸',300,'#c9ac83']};
  for(const o of g.objects){
    const [label,r,color]=labels[o.kind], [x,y]=o.position;
    if(o.end)shape('line',{x1:x,y1:-y,x2:o.end[0],y2:-o.end[1],stroke:color,'stroke-width':24,'stroke-dasharray':'55 35','data-kind':'route'});
    const node=ring(o.position,r,color,o.kind,o.cut ? .03:.16);
    if(o.cut||o.kind==='remains')node.setAttribute('stroke-dasharray','40 24');
    const direction=['gold_wheel','water_tornado'].includes(o.kind)?1:-1;
    mark(o.position,o.cut?'残桩':label,direction*(r+size*.62)+size*.3);
  }
  for(const q of g.peacocks){
    const [x,y]=q.position,active=q.dingli===null;
    const color=q.broken?'#78909c':colors[q.name];
    ring(q.position,Math.max(125,size*.84),color,q.leave?'keep':q.broken?'broken':active?'attack':'break',q.leave ? .58:.22);
    mark(q.position,q.name,size*.35);
    const msg=active?'击杀':q.leave?'保留':q.broken?'已破':'定力 '+q.dingli;
    mark(q.position,msg,(y<g.boss[1]?1.55:-1.55)*size+.32*size);
  }
  for(const s of g.eyes){
    const selected=g.carried===s.key&&!s.lit;
    const circle=ring(s.position,300,s.lit?'#86f4bd':colors[s.name],s.lit?'lit':'eye',s.lit ? .45:.12);
    if(selected)circle.setAttribute('stroke-width',42);
    mark(s.position,s.name+(s.lit?' ✓':''),s.near?-300-size*.32:size*.35);
  }
  if(g.fire){ring(g.fire,200,'#ff7856','fire-target');mark(g.fire,'落火',-225);}
  ring(g.boss,Math.max(57,size*.49),'#ff786c','boss',1);
  if(g.player)drawSitePlayer(shape,g.player,size/93);
  el('mechanic-metrics').textContent=legend.join(' · ');
}
function drawChunyumodi(svg,g){
  svg.setAttribute('aria-label','淳于末迪刀气、鹰王俯冲落点、龙卷路径和熔岩安全环带');
  const bounds=[g.boss,g.center];
  if(g.eagle)bounds.push(g.eagle);
  if(g.dive)bounds.push(g.dive.target);
  for(const w of g.winds){bounds.push(w.position);if(w.end)bounds.push(w.end);}
  if(g.lava){
    const {center:[x,y],boundary:r}=g.lava;
    bounds.push([x-r,y-r],[x+r,y+r]);
  }
  const shape=drawSites(svg,{player:g.player||g.boss,bounds,radius:g.lava?300:940});
  const hints=[],legend=['青箭头是你','红点是首领'];
  function circle([x,y],r,color,alpha,kind){
    return shape('circle',{cx:x,cy:-y,r,stroke:color,'stroke-width':16,fill:color,'fill-opacity':alpha,'data-kind':kind});
  }
  function route([x,y],[u,v],color){
    shape('line',{x1:x,y1:-y,x2:u,y2:-v,stroke:color,'stroke-width':17,'stroke-dasharray':'45 30'});
  }
  function mark([x,y],text,offset){
    const label=shape('text',{x,y:offset-y,'text-anchor':'middle'});
    label.style.fontSize=(g.lava?190:g.phase===1?90:115)+'px';
    label.textContent=text;
  }
  if(g.lava){
    const {center,radius,boundary,distance}=g.lava;
    circle(center,boundary,'#79deae',.23,'boundary');
    circle(center,radius,'#fc7249',.64,'lava');
    legend.push('橙色岩浆','绿色安全环带');
    if(radius>=boundary)hints.push('岩浆已铺满全场');
    else if(distance!==null){
      const clearance=Math.min(distance-radius,boundary-distance);
      if(distance<=radius)hints.push('向外走，离开岩浆');
      else if(distance>boundary)hints.push('向内走，回到场边绿圈内');
      else hints.push('处在安全环带，距最近边界 '+(clearance/100).toFixed(1)+' 米');
    }
  }
  if(g.blade){
    const {origin:[x,y],fan,length:l,width:w,direction:d,inside}=g.blade;
    const arc=Math.sqrt(3)*l/2;
    const area=fan?'M0 0 L'+(l/2)+' '+(-arc)+' A'+l+' '+l+' 0 0 1 '+(l/2)+' '+arc+'Z':
      'M0 '+(-w/2)+'h'+l+'v'+w+'h'+(-l)+'Z';
    shape('path',{d:area,transform:'translate('+x+' '+(-y)+') rotate('+(-d*180/Math.PI)+')',
      stroke:'#ff9182','stroke-width':12,fill:'#ee6761','fill-opacity':.45,'data-kind':fan?'fan':'blade'});
    if(inside)hints.push('离开首领正面，横移或绕背');
    legend.push('红色刀气');
  }
  if(g.blast){
    circle(g.blast.center,g.blast.radius,'#ff7b72',.35,'blast');
    hints.push(g.mode==='pull'?'吸附后翻滚或解控，离开红圈':'离开首领身边 7 米红圈');
  }
  if(g.dive){
    route(g.eagle,g.dive.target,'#ffbf68');
    circle(g.dive.target,g.dive.radius,'#ffbf68',.33,'dive');
    hints.push('离开橙圈，鹰王会扑向锁定的落点');
    legend.push('橙圈为落点');
  }
  for(const w of g.winds){
    if(w.end)route(w.position,w.end,'#94bdf9');
    circle(w.position,220,'#94bdf9',.26,'wind');
  }
  if(g.winds.length){
    legend.push('蓝圈为龙卷');
    hints.push('沿外圈移动，让两股风相撞');
  }
  if(g.eagle){
    circle(g.eagle,g.lava?92:67,'#ffd36c',1,'eagle');
    mark(g.eagle,'鹰王',g.lava?-220:-130);
  }
  circle(g.boss,g.lava?91:60,'#ff796b',1,'boss');
  if(g.mode==='squat')hints.unshift('三段跳接穿云，保持腾空并向前移动至少 4 米');
  if(g.player)drawSitePlayer(shape,g.player,g.lava?1.8:1);
  el('mechanic-metrics').textContent=legend.join(' · ');
  el('army-action').textContent=g.task||(g.phase===1?'留意正面刀气':g.winds.length?'引导龙卷相撞':g.eagle?'优先击败鹰王':'攻击淳于末迪');
  el('army-tip').textContent=hints.join('。')||(g.phase===1?'90% 回到场中召出鹰王，站到首领侧后方。':'首领剩余 60% 气血时进入岩浆阶段。');
}
function drawKaifeng(svg,g){
  const farm=g.kind==='luxiaojia',field=g.stage==='farming';
  svg.setAttribute('aria-label',farm?'路小佳花生田、布阵格与引信预览':'叶开接刀站位、刀尖与飞镖轨迹');
  const bounds=[g.center];
  if(farm)bounds.push(...(field?g.sites:g.cells).map(n=>n.position));
  else{
    bounds.push(...Object.values(g.roles),...g.darts.map(d=>d.end));
    if(g.white)bounds.push(g.white,g.black);
    if(g.basic){
      const {origin:[x,y],direction:a,length:l}=g.basic;
      bounds.push([x+l*Math.cos(a),y+l*Math.sin(a)]);
    }
  }
  const shape=drawSites(svg,{player:g.player||g.center,bounds,radius:farm?530:g.basic?420:285});
  function dot([x,y],r,c,kind,opacity=1){
    return shape('circle',{cx:x,cy:-y,r,fill:c,'fill-opacity':opacity,stroke:c,'stroke-width':12,'data-kind':kind});
  }
  function line([x,y],[a,b],color,width,opacity=1){
    return shape('line',{x1:x,y1:-y,x2:a,y2:-b,stroke:color,'stroke-width':width,'stroke-opacity':opacity});
  }
  function label([x,y],text,dy,size=140){
    const t=shape('text',{x,y:dy-y,'text-anchor':'middle'});
    t.style.fontSize=size+'px';t.textContent=text;
  }
  let legend;
  if(farm){
    if(g.player)dot(g.player,g.reach,'#75dcf1','reach',.05);
    if(field){
      const worm=g.sites.find(s=>s.key==='worm'),fire=g.sites.find(s=>s.key==='fire');
      if(worm)line(worm.position,fire.position,'#ffa983',15,.8);
      for(const s of g.sites){
        const bug=s.key==='worm';
        dot(s.position,s.key==='fire'?150:92,bug?'#ff786b':s.key==='fire'?'#ffa540':'#9cd77b',s.key,.85);
        label(s.position,s.label,bug?285:-165,166);
      }
      legend='青圈为 6 米范围 · 沿橙线把害虫喷向火堆';
    }else{
      for(const c of g.cells){
        const [x,y]=c.position,linked=g.chain.includes(c.slot),hit=g.hits.includes(c.slot);
        shape('rect',{x:x-448,y:-y-448,width:896,height:896,rx:64,fill:hit?'#802928':linked?'#675126':'#20394a',
          'fill-opacity':.65,stroke:hit?'#ff807e':linked?'#ffdc7b':'#4c687a','stroke-width':linked||hit?26:10,'data-slot':c.slot+1});
        label(c.position,c.slot+1,-200,160);
        if(c.nut)dot(c.position,122,c.nut==='good'?'#8ddb91':'#bda5f6',c.nut);
        if(c.clone)label(c.position,hit?'命中分身':'分身',323,154);
      }
      dot(g.center,78,g.gold?'#ffcc3c':'#e3edd4','field');
      legend='绿好紫坏 · 中央是田 · 黄框连爆，红框炸分身';
    }
  }else{
    if(g.basic){
      const {origin:[x,y],direction:a,length:l,width:w}=g.basic;
      line([x,y],[x+l*Math.cos(a),y+l*Math.sin(a)],'#ff6962',w,.44);
    }
    if(g.explosion)dot(g.explosion,300,'#ff6962','explosion',.4);
    for(const d of g.darts){
      line(d.position,d.end,d.warning?'#ffdf81':'#ef8277',d.warning?14:22,.55);
      if(!d.warning)dot(d.position,100,'#ff8479','dart',.7);
    }
    const size=g.darts.length||g.basic?150:82;
    if(!g.darts.length&&!g.basic){
      for(const [role,p] of Object.entries(g.roles)){
        dot(p,150,g.role===role?'#92ed96':'#587182',role,.18);
        label(p,{north:'北',east:'东',south:'南',west:'西'}[role],role==='south'?252:-178,size);
      }
    }
    dot(g.center,55,'#ef8677','boss');
    label(g.center,'叶开',166,size);
    if(g.white){
      svg.prepend(line(g.white,g.black,'#ffe6a6',10));
      dot(g.black,85,'#02070d','black').setAttribute('stroke','#c6a9fa');
      dot(g.white,50,'#ffffff','white');
    }
    legend=g.darts.length?'黄线为待发飞镖 · 红线为已发路线 · 红圈内会受伤':
      g.basic?'红色长条为刀气，横向移出':g.explosion?'红圈为爆炸范围，立即离开':
      '绿圈为刀位 · 白点接刀，黑点靠近后看提示';
  }
  if(g.player)drawSitePlayer(shape,g.player);
  el('mechanic-metrics').textContent='青箭头为你 · '+legend;
}
function drawArmy(svg,g){
  svg.setAttribute('aria-label','韩莹莹兵阵、掉落、天龙扑击路线、断龙枪和增援预警');
  const shape=drawSites(svg,{...g,player:g.player||g.center});
  if(g.carpet){
    const [left,bottom,right,top]=g.carpet;
    const carpet=shape('rect',{x:left,y:-top,width:right-left,height:top-bottom,fill:'#dc504e','fill-opacity':.45,
      stroke:'#ff7b74','stroke-width':15,'data-kind':'carpet'});
    svg.prepend(carpet);
    shape('text',{x:(left+right)/2,y:-(bottom+top)/2+50,'text-anchor':'middle'}).textContent='红毯 · 禁入';
  }
  if(g.lane.length){
    const lane=shape('polyline',{points:g.lane.map(([x,y])=>x+','+(-y)).join(' '),fill:'none',stroke:'#ff886d',
      'stroke-width':g.width,'stroke-linecap':'round','stroke-linejoin':'round','stroke-opacity':.52,'data-kind':'lane'});
    svg.prepend(lane);
  }
  const [x,y]=g.center;
  shape('circle',{cx:x,cy:-y,r:80,fill:'#ff8182'});
  shape('text',{x,y:-y+235,'text-anchor':'middle'}).textContent='韩莹莹';
  if(g.player)drawSitePlayer(shape,g.player);
  const hints=[];
  if(!g.player)hints.push('等候角色位置');
  if(g.aoe!==null&&g.aoe<=3)hints.push('全屏 '+g.aoe.toFixed(1)+' 秒，准备起跳');
  if(g.rain!==null)hints.push('箭雨 '+g.rain.toFixed(1)+' 秒，'+(g.guard>g.rain?'已举盾':'准备举盾'));
  if(g.lane.length)hints.push('横移离开天龙扑击路线');
  if(g.sites.some(s=>s.key.startsWith('strike:')))hints.push('离开增援圈或三段跳接穿云');
  if(g.sites.some(s=>s.kind==='red'))hints.push('大圈，三段跳并保持腾空');
  if(g.sites.some(s=>s.kind==='phantom'))hints.push('小圈，避开重叠处');
  const has=k=>g.sites.some(s=>s.key.startsWith(k+':'));
  let title='清理小兵',tip='按盾、弓、骑顺序取得变身。导航在黄色掉落旁六米内拾取，解锁后可随时查看冷却。';
  if(has('ring')){
    title='断龙枪 · 第 '+(g.ring_count%4+1)+' 轮';
    tip='每杀一名枪兵就少一个圈。三轮小圈后接一轮大圈。小圈半径八米，两圈重叠会致命。大圈半径十二米，第三段跳后要保持腾空。';
  }else if(has('dragon')){
    title=g.lane.length?'天龙锁位':'天龙扑月';
    tip='横向离开四米宽的扑击路线。天龙扑空后会变绿，五秒内将它击杀。';
  }else if(has('small')){
    title='骑兵冲撞小盾';
    tip='先用弓清骑兵，再激活骑乘。到目标六米内冲向对应编号的小盾，每次撞中减五十定力。定力清空后可攻击。';
  }else if(has('horse')){
    title='弓兵射骑兵';tip='变身弓兵，在二十米内对同一名骑兵射击两次。';
  }else if(has('bow')){
    title='盾兵挡箭雨';tip='激活盾兵。箭雨落下前举盾，持续三秒。击杀弓兵后记得拾取变身。';
  }else if(g.aoe!==null){
    title='第二阶段 · 持续增援';tip='每四十五秒全屏一次，起跳避开。增援圈锁定脚下，同一落点的数字是攻击人数。每人命中扣四成最大气血。';
  }
  el('army-action').textContent=hints.join('　')||title;
  el('army-tip').textContent=tip;
  el('mechanic-metrics').textContent='青色箭头是你　蓝色为兵　黄色为掉落'+(g.carpet?'　避开北侧红毯':'');
}
function drawHunt(svg,g){
  svg.setAttribute('aria-label','阿暖围猎、宠物与夹子、猎鹰、投喂白圈和风车范围');
  const shape=drawSites(svg,{...g,player:g.player||g.center});
  if(g.spin){
    const ring=shape('circle',{cx:g.spin[0],cy:-g.spin[1],r:g.radius,fill:'#ff776c','fill-opacity':.28,
      stroke:'#ff8078','stroke-width':25,'data-kind':'spin'});
    svg.prepend(ring);
  }
  const [x,y]=g.center;
  shape('circle',{cx:x,cy:-y,r:82,fill:'#ff8078'});
  shape('text',{x,y:-y+254,'text-anchor':'middle'}).textContent='阿暖';
  let hint=g.spin?'风车下一击 ':'风车起手约 ';
  hint+=g.next_spin.toFixed(1)+' 秒';
  if(g.goal){
    const [gx,gy]=g.goal;
    shape('circle',{cx:gx,cy:-gy,r:98,fill:'none',stroke:'#ffe374','stroke-width':24,'data-kind':'goal'});
    if(g.player){
      const [px,py]=g.player;
      const line=shape('line',{x1:px,y1:-py,x2:gx,y2:-gy,stroke:'#ffe374','stroke-width':14,'stroke-dasharray':'42 38'});
      svg.prepend(line);
      const d=Math.hypot(...g.goal.slice(0,3).map((v,j)=>v-g.player[j]));
      hint+='　黄环目标 '+(g.goal[3]===g.player[3]?(d/100).toFixed(1)+' 米':'不同层');
    }
  }
  if(g.player)drawSitePlayer(shape,g.player);
  else hint+='　等候角色位置';
  el('mechanic-metrics').textContent=hint;
}
function drawLamps(svg,g){
  svg.setAttribute('aria-label','蓝奉月六灯、双影、鬼阵和锁定扇形');
  const shape=drawSites(svg,{...g,player:g.player||g.center});
  if(g.fan){
    const {origin:[x,y],direction:d,radius:r,angle}=g.fan;
    const h=angle*Math.PI/360,edge=a=>[x+r*Math.cos(a),-y-r*Math.sin(a)];
    const path=['M',x,-y,'L',...edge(d-h),'A',r,r,0,0,0,...edge(d+h),'Z'].join(' ');
    const fan=shape('path',{'data-kind':'fan',d:path,fill:'#ff776c','fill-opacity':.22,stroke:'#ff8078','stroke-width':12});
    svg.prepend(fan);
  }
  const [x,y]=g.center;
  shape('circle',{cx:x,cy:-y,r:100,fill:'#ff8078'});
  shape('text',{x,y:-y+245,'text-anchor':'middle'}).textContent='蓝奉月';
  if(g.player)drawSitePlayer(shape,g.player);
  el('mechanic-metrics').textContent=siteDistances(g,6,'灯');
}
function siteDistances(g,count,name){
  if(!g.player)return '等候角色位置';
  return g.sites.slice(0,count).map((s,i)=>{
    const p=s.position,d=Math.hypot(...p.slice(0,3).map((a,j)=>a-g.player[j]));
    return (i+1)+name+' '+(p[3]===g.player[3]?(d/100).toFixed(1)+'米':'不同层');
  }).join('　');
}
function drawQinmo(svg,g){
  svg.setAttribute('aria-label','琴魔四席、琴童与音球位置');
  const sites=g.sites.map((s,i)=>({
    ...s,key:'qin:'+i,radius:s.kind==='piano'?600:s.kind==='ball'?100:160,
    kind:s.kind==='piano'?(g.relay===i?'red':s.active?'green':'blue'):s.kind==='ball'?'yellow':s.kind==='word'?'red':'phantom'
  }));
  const shape=drawSites(svg,{player:g.player||g.center,sites});
  const [x,y]=g.center;
  shape('circle',{cx:x,cy:-y,r:90,fill:'#ff8078'});
  shape('text',{x,y:-y+238,'font-size':118,'text-anchor':'middle'}).textContent='琴魔';
  if(g.player)drawSitePlayer(shape,g.player);
  el('mechanic-metrics').textContent=siteDistances(g,4,'琴');
}
function drawNight(svg,g){
  svg.setAttribute('aria-label','夜探郡王府巡逻、守卫视野、火把与偃月刀');
  const shape=drawSites(svg,g),[x,y]=g.guard,d=g.direction,r=g.radius;
  if(g.route){
    const [a,b]=g.route;
    shape('line',{x1:a[0],y1:-a[1],x2:b[0],y2:-b[1],stroke:'#b2bbd9','stroke-width':14,'stroke-dasharray':'60 36'});
  }
  if(r){
    const h=g.angle*Math.PI/360;
    const edge=a=>[x+r*Math.cos(a),-y-r*Math.sin(a)];
    const sector=['M',x,-y,'L',...edge(d-h),'A',r,r,0,0,0,...edge(d+h),'Z'].join(' ');
    shape('path',{d:sector,fill:'#ff8078','fill-opacity':.18,stroke:'#ff8078','stroke-width':12});
  }
  shape('circle',{cx:x,cy:-y,r:60,fill:'#ff8078'});
  shape('line',{x1:x,y1:-y,x2:x+120*Math.cos(d),y2:-y-120*Math.sin(d),stroke:'#fff','stroke-width':18});
  if('？！'.includes(g.guidance[0]))
    shape('text',{x,y:-y-110,'text-anchor':'middle',fill:'#ffdb55','font-size':175}).textContent=g.guidance[0];
  drawSitePlayer(shape,g.player);
  el('mechanic-metrics').textContent=g.guidance;
}
function drawZhan(svg,g){
  svg.setAttribute('aria-label','展梦魂方阵、圆阵、围攻与余烬');
  const shape=drawSites(svg,g);
  if(g.center){
    const [x,y]=g.center,r=g.radius;
    const safe=g.square===undefined,color=safe?'#89ffe2':'#ff8078';
    const style={stroke:color,'stroke-width':18,fill:color,'fill-opacity':.13};
    if(g.square)shape('rect',{...style,x:x-r,y:-y-r,width:2*r,height:2*r});
    else shape('circle',{...style,cx:x,cy:-y,r});
    shape('text',{x,y:-y-r-22,fill:color,'text-anchor':'middle','font-size':85}).textContent=
      safe?(r?'安全区':'余烬覆盖全场'):(g.square?'固定方阵':'圆阵');
  }
  drawSitePlayer(shape,g.player);
  el('mechanic-metrics').textContent=g.guidance;
}
function drawWei(svg,g){
  svg.setAttribute('aria-label','魏无牙缠骨锁、瘴毒墙和同色引鼠');
  const shape=drawSites(svg,g);
  let detail='';
  function line(a,b,color,dashed){
    shape('line',{x1:a[0],y1:-a[1],x2:b[0],y2:-b[1],stroke:color,'stroke-width':14,'stroke-dasharray':dashed?'42 28':'none'});
  }
  if(g.phase==='green'||g.phase==='red'){
    const ring=[...g.sites.map(s=>s.position),g.player], color=g.phase==='green'?'#87eb99':'#ff8078';
    ring.forEach((p,i)=>line(ring[(i+5)%6],p,color,g.wrong.includes(i)));
    detail=g.wrong.length>=2?'全链受伤':g.wrong.length?'单段受伤':'站位正确';
    detail+=' · 同伴最低气血 '+Math.min(...g.allies)+'%';
  }
  if(g.phase==='wall'){
    const [x,y]=g.center,w=g.width;
    shape('rect',{x:x-w,y:-y-w,width:w*2,height:w*2,fill:'#87eb99','fill-opacity':.06,stroke:'#d699ff','stroke-width':36});
    const exit=g.sites.find(s=>s.key.startsWith('gate'));
    line(g.sites.find(s=>s.key===exit.kind+'_arrow').position,exit.position,'#89ffe2',true);
    detail='紫框内可站立 · 半宽 '+(w/100).toFixed(1)+' 米';
  }
  if(g.phase==='bombs'&&g.lead!==null){
    const rat=g.sites.find(s=>s.key==='rat'+g.lead),gate=g.sites.find(s=>s.key==='gate'+g.lead);
    line(rat.position,gate.position,'#89ffe2',true);
    line(rat.position,g.player,'#fff',false);
  }
  drawSitePlayer(shape,g.player);
  el('mechanic-metrics').textContent=[g.guidance,(g.remaining_ms/1000).toFixed(1)+' 秒',detail].filter(Boolean).join(' · ');
}
function drawWinter(svg,g){
  svg.setAttribute('aria-label','大宫主极寒侵袭、冰封同伴和遮挡位置');
  const shape=drawSites(svg,g);
  const [x,y]=g.sites[1].position,[u,v]=g.sites[0].position;
  const distance=Math.hypot(u-x,v-y);
  if(g.remaining_ms<=3000&&distance){
    const [p,q]=g.player;
    const length=Math.max(250,Math.hypot(p-u,q-v))/distance;
    shape('line',{x1:x,y1:-y,x2:u,y2:-v,stroke:'#ff8078','stroke-width':13,'stroke-dasharray':'32 18'});
    shape('line',{x1:u,y1:-v,x2:u+(u-x)*length,y2:-v-(v-y)*length,stroke:'#89ffe2','stroke-width':180,opacity:.28});
  }
  drawSitePlayer(shape,g.player);
  el('mechanic-metrics').textContent=g.guidance;
}
function drawCoils(svg,g){
  svg.setAttribute('aria-label','苏夜来线圈、连线和穿柱顺序');
  const shape=drawSites(svg,g);
  for(const line of g.lines){
    const [x,y]=line.start,[u,v]=line.end;
    shape('line',{x1:x,y1:-y,x2:u,y2:-v,stroke:line.held?'#86eeff':'#a5a9bd',
      'stroke-dasharray':line.held?'none':'18 16','stroke-width':line.held?16:7,'data-link':line.color});
  }
  drawSitePlayer(shape,g.player);
  el('mechanic-metrics').textContent=g.guidance;
}
function drawSwords(svg,g){
  const shape=drawSites(svg,g),sites=g.sites||[];
  let active=0, soon=Infinity;
  for(const s of g.swords){
    const [x,y,,layer]=s.position, warm=s.remaining_ms>0;
    const node=shape('g',{'data-sword':s.key,transform:'translate('+x+' '+(-y)+')',
      class:layer===g.player[3]?'':'other-layer'});
    const color=warm?'#ffcf75':'#ff8078';
    const circle=shape('circle',{r:g.radius,fill:color,'fill-opacity':s.inside ? .24 : .09,
      stroke:color,'stroke-width':s.inside?22:11},node);
    if(warm)circle.setAttribute('stroke-dasharray','44 26');
    shape('title',{},node).textContent=warm?'落剑预警':'持续伤害范围';
    shape('path',{d:'M -14 -80 L 14 -80 L 14 44 L 0 76 L -14 44 Z M -48 -55 H 48',fill:color,stroke:color,'stroke-width':12},node);
    if(s.inside){
      if(warm)soon=Math.min(soon,s.remaining_ms);
      else active++;
    }
  }
  drawSitePlayer(shape,g.player);
  const cues=[];
  if(active)cues.push('身处 '+active+' 个伤害圈，请移出红圈');
  if(Number.isFinite(soon))cues.push('脚下落剑将在 '+(Math.ceil(soon/100)/10).toFixed(1)+' 秒后生效');
  if(!cues.length)cues.push(g.swords.length?'你在剑圈外':sites.length?'蓝色箭头为本人，按上方提示站位':'等待阵眼');
  el('mechanic-metrics').textContent='已落 '+g.swords.length+' 把剑 · '+cues.join(' · ');
}
function drawMedicine(svg,g){
  const amber='#ffce74', cold='#8be3fa', hot='#ffa59a';
  function shape(tag,attrs,parent=svg){
    const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [key,value] of Object.entries(attrs))node.setAttribute(key,value);
    parent.append(node);
    return node;
  }
  const points=[g.player,...g.sites.map(site=>site.position)];
  if(g.cup){const [x,y,z,layer]=g.cup.position,r=g.cup.radius;points.push([x-r,y-r,z,layer],[x+r,y+r,z,layer]);}
  if(g.fire){const [x,y,z,layer]=g.fire.position,r=g.fire.radius;points.push([x-r,y-r,z,layer],[x+r,y+r,z,layer]);}
  if(g.guizong){const [x,y,z,layer]=g.guizong.position,r=g.guizong.radius;points.push([x-r,y-r,z,layer],[x+r,y+r,z,layer]);}
  const xs=points.map(p=>p[0]), ys=points.map(p=>-p[1]);
  const left=Math.min(...xs)-260, top=Math.min(...ys)-260;
  svg.setAttribute('viewBox',[left,top,Math.max(...xs)-left+260,Math.max(...ys)-top+260].join(' '));
  const target=g.sites.find(site=>site.key===g.target);
  if(target){
    shape('line',{x1:g.player[0],y1:-g.player[1],x2:target.position[0],y2:-target.position[1],
      stroke:amber,'stroke-width':12,'stroke-dasharray':'34 34'});
  }
  if(target&&g.requests&&g.requests.state==='active'&&['cold','hot'].includes(target.kind)){
    shape('circle',{'data-kind':'medicine-area',cx:target.position[0],cy:-target.position[1],
      r:g.requests.radius,fill:'#96f0ce20',stroke:'#96f0ce','stroke-width':12});
  }
  for(const site of g.sites){
    const [x,y,,layer]=site.position;
    const node=shape('g',{'data-site':site.key,transform:'translate('+x+' '+(-y)+')',
      class:layer===g.player[3]?'':'other-layer'});
    shape('title',{},node).textContent=site.label;
    if(site===target)shape('circle',{r:130,fill:'none',stroke:amber,'stroke-width':16},node);
    const patient=site.kind==='cold'||site.kind==='hot';
    const color=patient?(site.kind==='cold'?cold:hot):amber;
    shape(patient?'circle':'rect',patient?{r:76,fill:color}:{x:site.kind==='furnace'?-190:-116,y:-63,width:site.kind==='furnace'?380:232,height:126,rx:20,fill:color},node);
    const text=shape('text',{'text-anchor':'middle',y:26,'font-size':site.kind==='furnace'?62:78},node);
    text.style.fill='#101b25';
    text.textContent=patient?(site.kind==='cold'?'寒':'热')+site.label.slice(3,-1):site.label;
  }
  if(g.cup){
    const cup=g.cup,[x,y]=cup.position;
    const node=shape('g',{'data-kind':'overfull-cup','data-key':cup.key,
      transform:'translate('+x+' '+(-y)+')',class:cup.same_layer?'':'other-layer'});
    shape('circle',{r:cup.radius,fill:'#f3855440',stroke:'#ff9166','stroke-width':18},node);
    shape('rect',{x:-85,y:-65,width:170,height:130,rx:25,fill:amber},node);
    shape('title',{},node).textContent='过盛药盅：10秒内靠近4米承伤消除';
    shape('text',{'text-anchor':'middle',y:-cup.radius-35,'font-size':100},node).textContent=
      '过盛药盅 '+(cup.remaining_ms>0?(cup.remaining_ms/1000).toFixed(1)+'秒':'结算中');
  }
  if(g.fire){
    const fire=g.fire,[x,y]=fire.position,color=fire.element==='cold'?cold:hot;
    const node=shape('g',{'data-kind':'triple-fire',transform:'translate('+x+' '+(-y)+')',
      class:fire.same_layer?'':'other-layer'});
    shape('circle',{r:fire.radius,fill:color+'30',stroke:color,'stroke-width':18,'stroke-dasharray':'45 25'},node);
    shape('title',{},node).textContent='药火三叠：离开6米范围，或到丹炉调药中断';
    shape('text',{'text-anchor':'middle',y:fire.radius+110,'font-size':100},node).textContent=
      (fire.element==='cold'?'寒':'热')+'性药火 · 剩余'+fire.remaining+'次 · '+
      (fire.remaining_ms>0?(fire.remaining_ms/1000).toFixed(1)+'秒':'结算中');
  }
  if(g.guizong){
    const mark=g.guizong,[x,y]=mark.position;
    const node=shape('g',{'data-kind':'guizong',transform:'translate('+x+' '+(-y)+')'});
    shape('circle',{r:mark.radius,fill:'#d59cff18',stroke:'#d59cff','stroke-width':20,'stroke-dasharray':'60 30'},node);
    shape('title',{},node).textContent='万药归宗：药气随你移动，5秒后在你身上爆发';
    shape('text',{'text-anchor':'middle',y:-mark.radius-45,'font-size':100},node).textContent=
      '万药归宗 · '+(mark.remaining_ms>0?(mark.remaining_ms/1000).toFixed(1)+'秒':'结算中');
  }
  const player=shape('g',{'data-kind':'player',transform:'translate('+g.player[0]+' '+(-g.player[1])+')'});
  shape('path',{d:'M 0 -77 L 58 58 L 0 36 L -58 58 Z',fill:'white',stroke:'#22313c','stroke-width':12},player);
  const color={cold:'寒',hot:'热',neutral:'中性'};
  const held=g.medicine?'携带'+color[g.medicine]+'药':g.material?'携带'+color[g.material]+'药材':'空手';
  const next=target?'前往'+target.label+'（'+(Math.hypot(target.position[0]-g.player[0],target.position[1]-g.player[1])/100).toFixed(1)+' 米）':
    '当前层没有对应目标';
  el('mechanic-metrics').textContent=held+' · '+next+' · 已治好 '+g.effective+' 人。蓝色编号需寒药，红色编号需热药。';
  if(g.requests){
    const q=g.requests;
    el('mechanic-metrics').textContent+=' 心魔寒热 '+(q.state==='active'?
      '第'+q.round+'轮 · '+q.served+'/'+q.target+'人 · 剩余'+(q.remaining_ms/1000).toFixed(1)+'秒；到丹炉调成中性药，再投给各组中间谷民（本地3米范围）。':
      q.state==='ready'?'第'+q.round+'轮地形准备中，尚未计时。':'已结算'+q.completed+'/3轮。');
  }
  if(g.enraged)el('mechanic-metrics').textContent+=' 已暴走：后续伤害翻倍，重置后解除（本地规则）。';
  if(g.cup)el('mechanic-metrics').textContent+=' 过盛药盅：'+(g.cup.same_layer?'靠近橙圈承伤消除，超时全场爆炸。':'位于其他楼层。');
  if(g.fire)el('mechanic-metrics').textContent+=' 药火三叠：'+(g.fire.same_layer?'到丹炉转换同属性药材/成药，或离开虚线圈；剩余'+g.fire.remaining+'次。':'位于其他楼层。');
  if(g.guizong)el('mechanic-metrics').textContent+=' 万药归宗：你被点名，远离队友；紫圈随你移动，5秒后在你身上爆发。本地本人承伤20%，多人波及待接。';
}
function drawCoffins(svg,g){
  const center=g.boss, player=g.player, warning=g.warning;
  const xy=pos=>[pos[0]-center[0],center[1]-pos[1]];
  const clones=g.clones||[];
  const points=[player,...g.coffins.map(c=>c.position),...clones.map(c=>c.position)];
  if(warning)points.push(warning.origin);
  const extent=Math.max(1600,...points.flatMap(pos=>xy(pos).map(v=>Math.abs(v)+700)));
  svg.setAttribute('viewBox',[-extent,-extent,extent*2,extent*2].join(' '));
  function shape(tag,attrs,parent=svg){
    const item=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [key,value] of Object.entries(attrs))item.setAttribute(key,value);
    parent.append(item);
    return item;
  }
  function group(kind,pos){
    const [x,y]=xy(pos);
    return shape('g',{'data-kind':kind,transform:`translate(${x} ${y})`,class:pos[3]===player[3]?'':'other-layer'});
  }
  function marker(kind,pos,radius,color,name,dy){
    const node=group(kind,pos);
    shape('circle',{r:radius,fill:color},node);
    shape('text',{y:dy,'text-anchor':'middle','font-size':92},node).textContent=name;
    return node;
  }
  let cue=g.phase==='fight'?'飞燕逐月将在开场阶段释放，预警出现后离开橙圈。':'躲在木棺后挡长条，再避开落棺。玄铁棺青圈能避开新锁定。';
  if(g.phase==='final')cue=!g.clones_started?'留好余音，39%出现分身，优先攻击本体。':
    clones.length?'还有 '+clones.length+' 具分身，优先攻击本体。':'集中攻击本体。';
  if(warning){
    const node=group(warning.kind,warning.origin);
    if(warning.kind==='strip'){
      const [dx,dy]=warning.direction;
      shape('rect',{x:0,y:-warning.width/2,width:warning.length,height:warning.width,
        transform:'rotate('+Math.atan2(-dy,dx)*180/Math.PI+')',fill:'#e44c58','fill-opacity':.45},node);
      cue='长条已锁定，向侧面闪避或躲到棺材后。';
    }else{
      shape('circle',{r:warning.radius,fill:'#ff9646','fill-opacity':.32,stroke:'#ffad59','stroke-width':12},node);
      const skill=warning.kind==='drop'?'落棺将至':warning.kind==='clone'?'分身飞燕逐月':'飞燕逐月';
      cue=skill+'，离开橙色'+warning.radius/100+'米圈。';
    }
    cue+=' 剩余 '+(Math.ceil(warning.remaining_ms/100)/10).toFixed(1)+' 秒';
  }
  for(const c of g.coffins){
    const iron=c.kind==='iron';
    if(iron)shape('circle',{r:g.iron_radius,fill:'#48cdb6','fill-opacity':.2,stroke:'#48cdb6','stroke-width':10},group('safe',c.position));
    marker(c.kind,c.position,g.cover_radius,iron?'#84cfc8':'#d3a775',iron?'玄铁':'木棺',c.kind==='iron'?110:-65);
  }
  clones.forEach((c,i)=>marker('clone',c.position,52,'#c39aff','分身'+(i+1),145));
  marker('boss',center,65,'#ff8087',g.phase==='final'?'本体':'小魔星',-90);
  marker('player',player,50,'#74e8fc','你',122);
  if(g.phase==='dice'&&g.dice){
    const d=g.dice, last=d.rolls.length?d.rolls[d.rolls.length-1]:null;
    cue='小魔星10点，已掷 '+d.rolls.length+'/5 次。'+(last?'最近三骰 '+last.join(' + ')+' = '+last.reduce((a,b)=>a+b,0)+' 点。':'');
    cue+=d.state==='antidote'?'靠近场边酸菜鱼3米内或点击服药。':'靠近骰子按F或点击掷骰，三骰总和大于10取解药。';
  }
  if(g.dice?.next_poison_ms!=null)cue+=' 仍在中毒，每3秒损失3%最大气血。';
  el('mechanic-metrics').textContent=cue;
}
function commandId(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');}
async function command(action,operation){if(!state||busy)return;busy=true;details();try{const b={action,command_id:commandId(),owner_lease:state.owner_lease,nonce:state.nonce,actor:state.actor,scene:state.scene,revision:state.revision};if(action==='enter')b.map_id=selected;if(action==='mechanic')Object.assign(b,{instance:state.instance,boss_actor:state.encounter.actor,boss_id:state.encounter.boss_id,mechanic_token:state.mechanic.token,mechanic_round:state.mechanic.round,operation});await api('/api/command',b);el('result').textContent='指令已提交，请查看游戏反馈。';}catch(e){el('result').textContent=e.message;}finally{busy=false;details();}}
el('search').addEventListener('input',render);el('maps').addEventListener('change',()=>{selected=Number(el('maps').value)||null;details();});el('enter').addEventListener('click',()=>command('enter'));el('leave').addEventListener('click',()=>command('leave'));
const fySelection=new Set();
function renderFY(){
  const panel=el('fybattle-panel'),f=state&&state.fybattle;panel.hidden=!f;if(!f)return;
  el('fybattle-money').textContent='独立馥郁币（原币种15）：'+(f.wallets['15']||0)+'；侠影令（原币种23）：'+f.partner_tokens+'。';
  const body=el('fybattle-items');body.replaceChildren();
  function button(parent,label,fields){const b=document.createElement('button');b.textContent=label;b.disabled=busy||!state.active||state.loading;b.onclick=()=>fyCommand(fields);parent.appendChild(b);return b;}
  const sellable=f.containers.filter(c=>c.wire_id===42).flatMap(c=>c.items).filter(i=>i.sell_price>0);
  const liveGuids=new Set(sellable.map(i=>i.guid));for(const guid of fySelection)if(!liveGuids.has(guid))fySelection.delete(guid);
  const sale=document.createElement('p');body.appendChild(sale);
  const choose=document.createElement('button');choose.textContent='全选可售材料';choose.disabled=busy||!sellable.length;choose.onclick=()=>{sellable.forEach(i=>fySelection.add(i.guid));renderFY();};sale.appendChild(choose);
  const clear=document.createElement('button');clear.textContent='取消选择';clear.disabled=busy||!fySelection.size;clear.onclick=()=>{fySelection.clear();renderFY();};sale.appendChild(clear);
  const selected=sellable.filter(i=>fySelection.has(i.guid)),total=selected.reduce((sum,i)=>sum+i.sell_price*i.count,0);
  const sell=button(sale,'出售选中'+selected.length+'堆，获得'+total+'馥郁令',{operation:'sell',sales:selected.map(i=>({guid:i.guid,count:i.count}))});sell.disabled=sell.disabled||!selected.length;
  function free(c){const occupied=new Set(c.items.map(i=>i.slot));for(let n=0;n<c.capacity;n++)if(!occupied.has(n))return n;return null;}
  function row(title,item,source,slot){const p=document.createElement('p');p.textContent=title+' · '+item.name+' × '+item.count+' ';body.appendChild(p);
    if(source===42&&item.sell_price>0){const box=document.createElement('input');box.type='checkbox';box.checked=fySelection.has(item.guid);box.disabled=busy;box.setAttribute('aria-label','选择出售'+item.name);box.onchange=()=>{if(box.checked)fySelection.add(item.guid);else fySelection.delete(item.guid);renderFY();};p.appendChild(box);p.appendChild(document.createTextNode('单价'+item.sell_price+'馥郁令 '));}
    if(item.openable)button(p,'开启',{operation:'open',container:42,slot});
    for(const c of f.containers){if(c.wire_id===source||c.wire_id===44||source===44&&c.wire_id!==42)continue;const destination_slot=free(c);if(destination_slot===null)continue;
      const label={'warehouse':'仓库','bag':'行囊','safe':'保险箱'}[c.name];button(p,'转入'+label,{operation:'transfer',source,source_slot:slot,destination:c.wire_id,destination_slot,count:item.count});}}
  for(const c of f.containers){const h=document.createElement('h3');h.textContent=({'warehouse':'仓库','bag':'行囊','safe':'保险箱','equipment':'专用装备'}[c.name])+' '+c.items.length+'/'+c.capacity;body.appendChild(h);for(const i of c.items){row('格'+i.slot,i,c.wire_id,i.slot);if(c.wire_id===42)for(const slot of i.wearable_slots||[])button(body,'穿戴'+i.name,{operation:'transfer',source:42,source_slot:i.slot,destination:44,destination_slot:slot,count:1});}}
  const h=document.createElement('h3');h.textContent='本人普通背包中的可转入实物';body.appendChild(h);for(const i of f.ordinary)row('背包格'+i.slot,i,2,i.slot);
}
async function fyCommand(fields){if(!state||busy)return;busy=true;renderFY();try{
  await api('/api/command',{action:'fybattle',command_id:commandId(),owner_lease:state.owner_lease,nonce:state.nonce,actor:state.actor,scene:state.scene,revision:state.revision,...fields});
  el('result').textContent='馥郁物品指令已提交，请查看游戏反馈。';
}catch(e){el('result').textContent=e.message;}finally{busy=false;renderFY();}}
async function update(){try{state=await api('/api/state',{});render();renderFY();}catch(e){el('result').textContent=e.message;}setTimeout(update,state&&state.mechanic?150:2000);}update();</script></html>'''

def _u64(value):return type(value)is int and 0<value<2**64
def _uuid(value):
    return type(value)is str and bool(re.fullmatch('[0-9a-f]{32}',value))
def _equal(value,expected):
    return type(value)is str and hmac.compare_digest(value.encode('utf-8'),expected.encode('utf-8'))
def _unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key]=value
    return result

class Portal:
    def __init__(self,coordinator,catalog,content_provider,enter_callback,leave_callback,emit,*,start_http=True,native_ready=None,defeat_callback=None,preview_callback=None,cast_callback=None,fybattle=None):
        self.c=coordinator;self.enter=enter_callback;self.leave=leave_callback;self.emit=emit
        self.fybattle=fybattle
        self.fybattle_maps=set() if fybattle is None else {e['map_id'] for e in fybattle.portal_entries()}
        self.defeat=defeat_callback
        if preview_callback is not None and not callable(preview_callback):raise ValueError('Preview callback required')
        self.preview=preview_callback
        if cast_callback is not None and not callable(cast_callback):raise ValueError('Fixed Feique cast callback required')
        self.cast=cast_callback
        if native_ready is not None and not callable(native_ready):raise ValueError('Native readiness callback required')
        self.native_ready=native_ready
        self.owner_thread=threading.get_ident();self.lock=threading.RLock();self.closed=False
        self.owner_lease=uuid.uuid4().hex;self.csrf=secrets.token_hex(32);self.page_token=secrets.token_hex(32);self.cookie=secrets.token_hex(32)
        self.style_nonce=secrets.token_hex(16);self.script_nonce=secrets.token_hex(16)
        self.queue=deque();self.seen={};self.revision=0;self.identity=None;self.transition=None;self.last_result=None
        self.http=None;self.http_thread=None;self.port=0;self.info_path=INFO_PATH
        role=getattr(coordinator,'role',None) or {};self.actor=role.get('actor_id');self.nonce=getattr(coordinator,'session_nonce',None)
        if not _u64(self.actor) or type(self.nonce)is not str or not 1<=len(self.nonce)<=128:raise ValueError('Portal requires an active owned role session')
        raw=catalog.data if hasattr(catalog,'data') else catalog
        rows=raw.get('entries') if isinstance(raw,dict) else None
        if not isinstance(rows,list) or not 1<=len(rows)<=256:raise ValueError('Original dungeon entries required')
        if fybattle is not None:rows=[*rows,*fybattle.portal_entries()]
        self.maps={}
        for entry in rows:
            mid=entry.get('map_id')
            if type(mid)is not int or not 0<mid<2**31 or mid in self.maps:raise ValueError('Unique original dungeon map IDs required')
            self.maps[mid]=self._describe(entry,content_provider)
        self.cached={};self._refresh()
        if type(start_http)is not bool:raise ValueError('Portal HTTP flag')
        if start_http:
            portal=self
            class Handler(BaseHTTPRequestHandler):
                def log_message(self,*args):pass
                def do_GET(self):self.serve(b'')
                def do_POST(self):
                    try:
                        self.connection.settimeout(2)
                        length=self.headers.get('Content-Length','')
                        if self.headers.get('Transfer-Encoding') or not re.fullmatch('[0-9]{1,6}',length) or not 0<=int(length)<=MAX_BODY:
                            self.serve(None);return
                        body=self.rfile.read(int(length))
                        if len(body)!=int(length):self.serve(None);return
                        self.serve(body)
                    except (TimeoutError,OSError):self.close_connection=True
                def do_OPTIONS(self):self.serve(None)
                def serve(self,body):
                    if any(len(self.headers.get_all(key,[]))>1 for key in ('Host','Origin','Cookie','Content-Length','Content-Type','X-CSRF-Token')):
                        status,headers,payload=portal._json(400,dict(error='重复请求头已拒绝'))
                    else:status,headers,payload=portal._dispatch(self.command,self.path,dict(self.headers.items()),body)
                    self.send_response(status)
                    for key,value in headers.items():self.send_header(key,value)
                    self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)
            self.http=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.http.daemon_threads=True
            self.port=self.http.server_address[1]
            self.http_thread=threading.Thread(target=self.http.serve_forever,kwargs=dict(poll_interval=.2),daemon=True,name='offline-dungeon-portal')
            self.http_thread.start()
            try:self._write_info()
            except Exception:self.close();raise

    @property
    def origin(self):return 'http://127.0.0.1:'+str(self.port)
    @property
    def url(self):return self.origin+'/?token='+self.page_token

    def _describe(self,entry,provider):
        if self.fybattle is not None and entry['map_id'] in self.fybattle_maps:return self.fybattle.describe(entry)
        plane=entry.get('planes',[{}])[0];scope=entry.get('scope',{});kind=plane.get('plane_type')
        mode={'E_PLANETYPE_SINGLE':'单人','E_PLANETYPE_TEAM':'组队','E_PLANETYPE_RAID':'团队','E_PLANETYPE_CT_OBSESSION':'执念之境'}.get(kind,'特殊模式')
        minima=[];other=[]
        for candidate in plane.get('active_gate',{}).get('candidates',[]):
            a=candidate.get('attributes',{})
            for key,value in a.items():
                match=re.fullmatch('Cond([0-9]+)Type',key)
                if not match:continue
                stem='Cond'+match[1]
                if value=='E_ICT_LEVEL' and a.get(stem+'Param1','').isdigit():minima.append(int(a[stem+'Param1']))
                elif value=='E_ICT_QUEST_COMPLETED':other.append('含原任务门槛（离线规则另行校验）')
                elif value not in ('E_ICT_TEAM','E_ICT_RAID'):other.append('含待还原的原版条件')
        minimum=max(minima,default=1);quota=plane.get('quota',{})
        if entry['map_id']==10127:minimum=max(minimum,entry['reference_minimum_level'])
        requirements='等级 '+str(minimum)+' 起；离线规则允许单角色挑战组队与团队话本'
        if quota.get('type')=='E_PELT_WEEKLY':requirements+='；原版周限 '+str(quota.get('limit'))+' 次'
        if entry['map_id']==10127:requirements+='。每周五至周日每天中午十二点至午夜开放。'
        if other:requirements+='；'+'；'.join(sorted(set(other)))
        try:
            content=provider(entry['map_id'])
            available=isinstance(content,dict) and content.get('entry_allowed') is not False and not content.get('portal_disabled',False)
            count=len(content.get('bosses',[])) if isinstance(content,dict) else 0
            note='已配置 '+str(count)+' 名首领；流程与奖励采用标注的离线规则' if count else '未提供首领清单；场景与可用玩法由本地校验'
            if not available:note='当前离线内容尚未满足进入条件'
        except Exception:
            content={};available=False;count=0;note='当前离线内容尚未配置，暂不可进入'
        if not entry.get('scene_logic_ids'):
            note+='；原事件标识缺失，使用离线流程，可从本页退出'
        from dungeon_rule_descriptions import describe_rules
        rules=describe_rules(entry['map_id'],content)
        return dict(map_id=entry['map_id'],name=str(entry.get('name') or '话本 '+str(entry['map_id'])),mode=mode,
            scope='当前界面' if scope.get('in_latest_UI') else '旧版资源' if scope.get('in_older_UI') else '隐藏资源 · 离线导航',
            minimum_level=minimum,requirements=requirements,boss_count=count,available=available,content_note=note,
            rules=rules+'\n未知条件不会自动放行；缺失的原版机制使用以上列明的离线复建。')

    def _read_main(self):
        role=getattr(self.c,'role',None) or {};travel=getattr(self.c,'travel',None);npcs=getattr(self.c,'npcs',None)
        actual_actor=role.get('actor_id');nonce=getattr(self.c,'session_nonce',None)
        location=copy.deepcopy(getattr(travel,'location',{}) or {})
        progress={}
        if travel is not None:
            mall=getattr(travel,'mall',None);store=getattr(mall,'store',None);state=getattr(store,'state',None)
            # Read only the few scalar fields needed on the owning thread.
            # Never copy the potentially large saved combat/reward journal.
            progress=getattr(state,'travel',{}) or {}
        instances=getattr(self.c,'instances',None);context=getattr(instances,'context',None) if instances is not None else progress.get('instance')
        scene=getattr(npcs,'scene',None) or getattr(travel,'scene',None) or ''
        active=not self.closed and actual_actor==self.actor and nonce==self.nonce and _uuid(scene)
        if travel is not None and getattr(travel,'actor',self.actor)!=self.actor:active=False
        loading=bool(progress.get('pending') or not getattr(self.c,'scene_ready',False) or not _uuid(scene))
        private=bool(context);iid=context.get('id') if isinstance(context,dict) else None
        if private and (not _u64(iid) or context.get('phase') not in ('active','complete')):loading=True
        if private and (context.get('map_id')!=location.get('map_id') or context.get('session',self.nonce)!=self.nonce):active=False
        if travel is not None and getattr(travel,'scene',None) not in (None,scene):loading=True
        if self.native_ready is not None:
            try:ready=self.native_ready(scene,self.actor,location.get('map_id'))
            except Exception:ready=False
            if ready is not True:active=False
        key=(actual_actor,nonce,scene,location.get('map_id'),str(iid) if iid else None,loading,active)
        if self.transition:
            if key!=self.transition and not loading:self.transition=None
            else:loading=True
        text='尚未进入话本'
        if private:
            current=self.maps.get(context.get('map_id'),{});dead=context.get('dead',[])
            from native_dungeon_runtime import actor_id
            total=current.get('boss_count',0)
            n=sum(actor_id(iid,boss_id)in dead for boss_id in range(1,total+1))if isinstance(dead,list)and _u64(iid)else 0
            text=('已通关' if context.get('phase')=='complete' else '已击败 '+str(n)+(('/'+str(total)) if total else '')+' 名首领')+' · 可用本页退出返回入口'
        dungeon=getattr(self.c,'dungeon',None);boss=getattr(dungeon,'boss',None)
        from native_longshou_party import LEIZANG,session as shared_session
        member=shared_session(self.c)
        shared_member=bool(private and member is not None and not member.is_owner
            and (member.encounter.plane_id in LEIZANG or member.encounter.miaotianwang is not None
                 or member.encounter.bamen is not None and member.encounter.bamen.haochuzi is not None)
            and member.instance==iid)
        if shared_member:
            with member.manager.registry.lock:
                room=member.manager.registry.rooms.get(member.encounter.team_id)
                owner=member.manager.registry.peers.get(member.encounter.owner_lease.token)
                available=(not member.closed and not member.encounter.closed and member.ready
                    and member.delivered==member.encounter.generation and room is not None
                    and member.lease in room.members and member.encounter.owner_lease in room.members
                    and room.leader==member.encounter.owner_lease.actor and owner is not None
                    and owner.lease is member.encounter.owner_lease and owner.connection.fileno()>=0)
                boss=copy.deepcopy(member.encounter.npc)if available else None
            text='共享第'+str(member.encounter.boss_id)+'位首领 · 个人记录 '+text
        encounter=(dict(boss_id=boss['row']['boss_id'],actor=str(boss['actor']),hp=list(boss['hp']))
            if private and boss and boss['hp'][0]>0 else None)
        rows=getattr(dungeon,'rows',None);index=getattr(dungeon,'index',None);preview_encounter=None
        if (active and not loading and private and context.get('phase')=='active'
                and (not shared_member or available)
                and isinstance(rows,(list,tuple)) and type(index)is int and 0<=index<len(rows)
                and (boss is None or boss['hp'][0]>0)):
            row=rows[index];bid=row.get('boss_id') if isinstance(row,dict) else None
            if type(bid)is int and 0<bid<2**31:preview_encounter=dict(boss_id=bid)
        from native_dungeon_mechanics import state as mechanic_state
        mechanic=mechanic_state(dungeon)if encounter and active and not loading and(not shared_member or member.encounter.leizang is not None or member.encounter.miaotianwang is not None or member.encounter.azhu_admission or member.encounter.bamen is not None and member.encounter.bamen.haochuzi is not None)else None
        return dict(active=active,actor=str(actual_actor) if _u64(actual_actor) else '',nonce=str(nonce or ''),scene=scene,
            owner_lease=self.owner_lease,role_name=str(role.get('name') or '当前角色'),level=role.get('level',0),map_id=location.get('map_id'),
            fybattle=self.fybattle.snapshot() if self.fybattle is not None else None,
            loading=loading,in_instance=private,instance=str(iid) if iid else None,progress=text,encounter=encounter,preview_encounter=preview_encounter,mechanic=mechanic,shared_member=shared_member),key

    def _refresh(self):
        if threading.get_ident()!=self.owner_thread:raise RuntimeError('Portal gameplay snapshots require owning game thread')
        state,key=self._read_main()
        with self.lock:
            if key!=self.identity:self.revision+=1;self.identity=key
            state['revision']=self.revision;state['last_result']=copy.deepcopy(self.last_result)
            state['maps']=[dict(row,requestable=row['available'] and type(state['level'])is int and state['level']>=row['minimum_level']
                and (row['map_id']!=10127 or self.c.instances.catalog.kuilei_open())) for row in self.maps.values()]
            self.cached=state
            self.refreshed_at=time.monotonic()
        return state

    def _json(self,status,value,*,cookie=False):
        headers={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}
        if cookie:headers['Set-Cookie']='portal_session='+self.cookie+'; HttpOnly; SameSite=Strict; Path=/'
        return status,headers,json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8')

    def _dispatch(self,method,path,headers,body):
        # No access to coordinator/Store/content provider from this method.
        h={k.lower():v for k,v in headers.items()}
        if type(path)is not str or len(path)>512:return self._json(400,dict(error='请求路径无效'))
        try:target=urlsplit(path)
        except ValueError:return self._json(400,dict(error='请求路径无效'))
        if self.closed:return self._json(410,dict(error='此导航已关闭'))
        if h.get('host')!='127.0.0.1:'+str(self.port) or target.scheme or target.netloc:return self._json(403,dict(error='无效的本机来源'))
        if method=='GET' and target.path=='/':
            query=parse_qs(target.query)
            if set(query)!={'token'} or len(query['token'])!=1 or not _equal(query['token'][0],self.page_token):return self._json(403,dict(error='请从本机导航入口打开'))
            if h.get('origin') not in (None,self.origin) or h.get('sec-fetch-site') not in (None,'none','same-origin'):
                return self._json(403,dict(error='不接受跨站打开'))
            text=PAGE.replace('__STYLE__',self.style_nonce).replace('__SCRIPT__',self.script_nonce).replace('__CSRF__',json.dumps(self.csrf))
            status,out,_=self._json(200,{},cookie=True);out['Content-Type']='text/html; charset=utf-8'
            out['Content-Security-Policy']="default-src 'none'; script-src 'nonce-"+self.script_nonce+"'; style-src 'nonce-"+self.style_nonce+"'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            return status,out,text.encode('utf-8')
        if method!='POST' or target.path not in ('/api/state','/api/command') or target.query:return self._json(405,dict(error='不支持此请求'))
        cookies=SimpleCookie()
        try:cookies.load(h.get('cookie',''))
        except Exception:return self._json(403,dict(error='无效会话'))
        received=cookies.get('portal_session');received=received.value if received else ''
        if (h.get('origin')!=self.origin or h.get('sec-fetch-site') not in (None,'same-origin') or
                not _equal(h.get('x-csrf-token',''),self.csrf) or not _equal(received,self.cookie)):
            return self._json(403,dict(error='来源或会话校验失败'))
        if h.get('transfer-encoding') or h.get('content-type','').split(';')[0].strip().lower()!='application/json' or type(body)is not bytes or len(body)>MAX_BODY:
            return self._json(400,dict(error='请求格式或长度无效'))
        try:
            value=json.loads(body.decode('utf-8'),object_pairs_hook=_unique_object)
            if type(value)is not dict:raise ValueError()
        except (ValueError,UnicodeError):return self._json(400,dict(error='请求内容无效'))
        with self.lock:
            snapshot=self.cached
            if time.monotonic()-self.refreshed_at>SNAPSHOT_TTL:
                snapshot=dict(snapshot,active=False,loading=True)
            if target.path=='/api/state':
                if value:return self._json(400,dict(error='状态请求不接受参数'))
                return self._json(200,copy.deepcopy(snapshot))
            try:self._validate(value,snapshot)
            except ValueError as error:return self._json(409,dict(error=str(error)))
            cid=value['command_id']
            if cid in self.seen:return self._json(409,dict(error='重复指令已拒绝'))
            if len(self.queue)>=MAX_QUEUE:return self._json(429,dict(error='等待指令过多，请稍后再试'))
            self.seen[cid]='queued';self.queue.append((copy.deepcopy(value),time.monotonic()))
            return self._json(202,dict(queued=True,command_id=cid))

    def _validate(self,command,state):
        base={'action','command_id','owner_lease','nonce','actor','scene','revision'};action=command.get('action')
        extra=({'operation','sales'} if command.get('operation')=='sell' else {'operation','container','slot'} if command.get('operation')=='open' else {'operation','source','source_slot','destination','destination_slot','count'}) if action=='fybattle' else {'map_id'} if action=='enter' else {'instance','boss_actor','boss_id','grant_id'} if action in ('defeat','cast') else {'instance','boss_id','grant_id'} if action=='preview' else {'instance','boss_actor','boss_id','mechanic_token','mechanic_round','operation'}if action=='mechanic'else set()
        if action not in ('enter','leave','defeat','preview','cast','mechanic','fybattle') or set(command)!=(base|extra):raise ValueError('不支持的导航指令')
        if not _uuid(command['command_id']):raise ValueError('无效指令编号')
        for key in ('owner_lease','nonce','actor','scene','revision'):
            if type(command[key])is not type(state.get(key)) or command[key]!=state.get(key):raise ValueError('角色或场景已变化，请刷新后重试')
        if not state.get('active') or state.get('loading'):raise ValueError('角色无效或场景正在加载')
        if action=='enter':
            mid=command['map_id']
            row=self.maps.get(mid) if type(mid)is int else None
            if not row or not row['available']:raise ValueError('此话本当前不可进入')
            if state.get('in_instance'):raise ValueError('请先退出当前话本')
            if type(state.get('level'))is not int or state['level']<row['minimum_level']:raise ValueError('角色等级不足')
        elif not state.get('in_instance'):raise ValueError('当前没有可退出的话本')
        elif action=='fybattle':
            if self.fybattle is None or state.get('fybattle') is None or command['operation'] not in ('open','transfer','sell'):
                raise ValueError('当前没有可用的馥郁物品操作')
            if command['operation']=='sell':
                sales=command['sales']
                if type(sales)is not list or not 1<=len(sales)<=40:raise ValueError('请选择1至40堆行囊材料')
                for row in sales:
                    if (type(row)is not dict or set(row)!={'guid','count'}or type(row['guid'])is not str
                        or re.fullmatch('[1-9][0-9]{0,19}',row['guid'])is None or not 0<int(row['guid'])<2**64
                        or type(row['count'])is not int or not 1<=row['count']<=65535):raise ValueError('馥郁出售条目无效')
                if len({row['guid']for row in sales})!=len(sales):raise ValueError('同一堆材料不可重复出售')
            for field in extra - {'operation','sales'}:
                value=command[field]
                if type(value)is not int or not 0<=value<=65535:raise ValueError('馥郁物品操作字段无效')
            if command['operation']=='open' and command['container']!=42:raise ValueError('仅行囊物品可开启')
        elif action=='mechanic':
            boss=state.get('encounter');mechanic=state.get('mechanic')
            if not boss or not mechanic:raise ValueError('当前没有可交互的话本机关')
            if (command['instance']!=state['instance']or command['boss_actor']!=boss['actor']or
                type(command['boss_id'])is not int or command['boss_id']!=boss['boss_id']or
                command['mechanic_token']!=mechanic['token']or type(command['mechanic_round'])is not int or
                command['mechanic_round']!=mechanic['round']):raise ValueError('首领或机制轮次已变化')
            if not any(o['id']==command['operation']and o['enabled']for o in mechanic['operations']):raise ValueError('当前站位或时机不允许此机关操作')
        elif action in ('defeat','cast'):
            if state.get('shared_member'):raise ValueError('共享成员的首领调试需要原NPC owner')
            boss=state.get('encounter')
            callback=self.defeat if action=='defeat' else self.cast
            if not callable(callback) or not boss:raise ValueError('当前没有可调试的存活首领')
            if (command['instance']!=state['instance'] or command['boss_actor']!=boss['actor'] or
                type(command['boss_id'])is not int or command['boss_id']!=boss['boss_id'] or not _uuid(command['grant_id'])):raise ValueError('首领或一次性授权已变化')
        elif action=='preview':
            boss=state.get('preview_encounter')
            if not callable(self.preview) or not boss:raise ValueError('当前没有可预览的首领')
            if (type(command['instance'])is not type(state['instance']) or command['instance']!=state['instance'] or
                    type(command['boss_id'])is not int or command['boss_id']!=boss['boss_id'] or not _uuid(command['grant_id'])):raise ValueError('首领或一次性授权已变化')

    def poll_replies(self,*,leave_only=False):
        if threading.get_ident()!=self.owner_thread:raise RuntimeError('Portal commands require owning game/socket thread')
        if self.closed:return []
        self._refresh();packets=[]
        for _ in range(4):
            with self.lock:
                if not self.queue:break
                if leave_only:
                    index=next((i for i,(command,_)in enumerate(self.queue)if command['action']=='leave'),None)
                    if index is None:break
                    command,queued_at=self.queue[index]
                    del self.queue[index]
                else:command,queued_at=self.queue.popleft()
            state=self._refresh();cid=command['command_id']
            try:
                if time.monotonic()-queued_at>COMMAND_TTL:raise ValueError('指令已过期，请刷新后重试')
                self._validate(command,state)
                before=self.identity
                action=command['action']
                if action=='mechanic':
                    from native_dungeon_zhangjing import current as zhang_current
                    zhang = zhang_current(self.c.dungeon)
                    if zhang is not None:
                        zhang.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='绊马操作等待本人保存。')
                        continue
                    from native_dungeon_yannantian import current as yan_current
                    yan = yan_current(self.c.dungeon)
                    if yan is not None:
                        yan.native_power.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='嫁衣神功等待站位及读条结算。')
                        continue
                    from native_dungeon_jiangxiaoyu import current as jiang_current
                    jiang = jiang_current(self.c.dungeon)
                    if jiang is not None:
                        jiang.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='掷骰或服药等待本人保存。')
                        continue
                    from native_dungeon_wanchunliu import current as wan_current
                    wan = wan_current(self.c.dungeon)
                    if wan is not None:
                        wan.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='取药、炼药、调药或投药等待本人保存。')
                        continue
                    from native_dungeon_liqinglian import current as li_current
                    li = li_current(self.c.dungeon)
                    if li is not None:
                        li.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='取酒或对饮等待本人保存。')
                        continue
                    from native_dungeon_rongsuwen import current as rong_current
                    rong = rong_current(self.c.dungeon)
                    if rong is not None:
                        rong.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='消田或破盾操作等待本人保存。')
                        continue
                    from native_dungeon_conglongxuan import current as clx_current
                    clx = clx_current(self.c.dungeon)
                    if clx is not None:
                        clx.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='敲钟操作等待本人保存。')
                        continue
                    from native_dungeon_huamanlou import current as hua_current
                    hua = hua_current(self.c.dungeon)
                    if hua is not None:
                        hua.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='心境操作等待本人保存。')
                        continue
                    from native_dungeon_ximen import current as ximen_current
                    ximen = ximen_current(self.c.dungeon)
                    if ximen is not None:
                        ximen.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='灵犀一指等待本人保存。')
                        continue
                    from native_dungeon_luxiaofeng import current as lu_current
                    lu = lu_current(self.c.dungeon)
                    if lu is not None:
                        lu.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='花灯操作等待本人保存。')
                        continue
                    from native_dungeon_xuezi import current as xuezi_current
                    xuezi=xuezi_current(self.c.dungeon)
                    if xuezi is not None:
                        xuezi.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='雪子机关等待本人保存。')
                        continue
                    from native_dungeon_xuewumei import current as xue_current
                    from native_dungeon_peidaoshi import current as pei_current
                    xue=xue_current(self.c.dungeon) or pei_current(self.c.dungeon)
                    if xue is not None:
                        xue.p2.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='机关操作等待本人保存。')
                        continue
                    from native_dungeon_juezhi import JuezhiPuppets
                    if type(self.c.dungeon.document_mechanics)is JuezhiPuppets:
                        self.c.dungeon.document_mechanics.combo.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='解除束缚等待本人Store提交。')
                        continue
                    from native_dungeon_xianhe import Xianhe
                    if type(self.c.dungeon.document_mechanics) is Xianhe:
                        self.c.dungeon.document_mechanics.preparation.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='营地操作等待本人Store提交。')
                        continue
                    from native_haochuzi_shared import current as shared_food
                    food=shared_food(self.c.dungeon)
                    if food is not None:
                        food.enqueue(self.c.dungeon.shared_npc,command)
                        self.last_result=dict(command_id=cid,status='queued',message='投食等待本人及首领Store提交。')
                        continue
                    from native_dungeon_haochuzi import Haochuzi
                    if type(self.c.dungeon.document_mechanics) is Haochuzi:
                        from native_dungeon_mechanics import interact
                        interact(self.c.dungeon,command)
                        self.last_result=dict(command_id=cid,status='queued',message='投食等待本人Store提交。')
                        continue
                    if command['operation'].startswith('stack_form:'):
                        self.c.dungeon.document_mechanics.stacks.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='卷轴等待本人Store提交，成功后本轮对应抗性生效。')
                        continue
                    if command['operation'].startswith('seal_form:'):
                        self.c.dungeon.document_mechanics.seals.enqueue(command)
                        self.last_result=dict(command_id=cid,status='queued',message='本轮变身等待本人Store提交。')
                        continue
                    shared=self.c.dungeon.shared_npc
                    if shared is not None and shared.encounter.miaotianwang is not None:
                        shared.encounter.miaotianwang.enqueue(shared,command)
                        self.last_result=dict(command_id=cid,status='queued',message='缠影救援等待目标本人提交。')
                        continue
                    if shared is not None and shared.encounter.leizang is not None:
                        shared.encounter.leizang.enqueue(shared,command)
                        self.last_result=dict(command_id=cid,status='queued',message='藏之缚救援等待目标本人提交。')
                        continue
                    from native_azhu_party_receiver import is_mechanic
                    if is_mechanic(self.c.dungeon.document_mechanics):
                        self.last_result=dict(command_id=cid,status='queued',message='机关指令正在等待位置与地面结算。')
                        packets.extend(self.c.queue_azhu_portal(self,command))
                        continue
                    from native_dungeon_mechanics import interact
                    reply=interact(self.c.dungeon,command)
                else:reply=(self.fybattle.portal_command(command) if action=='fybattle' else self.enter(command['map_id'],cid) if action=='enter' else self.defeat(command) if action=='defeat' else self.preview(command) if action=='preview' else self.cast(command) if action=='cast' else self.leave(cid))
                if not isinstance(reply,(list,tuple)) or not reply or any(type(packet)is not bytes for packet in reply):raise ValueError('本地场景切换未被接受')
                packets.extend(reply)
                if action in ('enter','leave'):self.transition=before
                self.last_result=dict(command_id=cid,status='executed',message='馥郁物品请求已处理，请查看游戏反馈。'if action=='fybattle'else'机关操作已执行，请查看游戏反馈。'if action=='mechanic'else'本次调试击败已执行。' if action=='defeat' else '当前首领预览已提交。' if action=='preview' else '一次性飞雀调试请求已提交普通施法流程。' if action=='cast' else '场景切换已提交，请查看游戏窗口。')
                self.emit('dungeon_portal_command',action=command['action'],command_id=cid,map_id=command.get('map_id'),actor=self.actor)
            except Exception as error:
                self.last_result=dict(command_id=cid,status='rejected',message='导航未执行：'+str(error)[:240])
                self.emit('dungeon_portal_rejected',command_id=cid,actor=self.actor,error=str(error)[:240])
            with self.lock:
                self.seen[cid]=self.last_result['status']
                while len(self.seen)>MAX_SEEN:self.seen.pop(next(iter(self.seen)))
        self._refresh();return packets

    def cancel_azhu_command(self,command,reason):
        if threading.get_ident()!=self.owner_thread:raise RuntimeError('Portal commands require owning game/socket thread')
        cid=command['command_id']
        with self.lock:
            if self.seen.get(cid)!='queued':return
            self.seen[cid]='rejected'
            self.last_result=dict(command_id=cid,status='rejected',message=reason)
        self.emit('dungeon_portal_rejected',command_id=cid,actor=self.actor,error=reason)

    def complete_azhu_command(self,command):
        if threading.get_ident()!=self.owner_thread:raise RuntimeError('Portal commands require owning game/socket thread')
        cid=command['command_id']
        if self.closed or self.seen.get(cid)!='queued':raise ValueError('阿筑机关指令不属于待执行导航队列')
        before_store=self.c.dungeon.store.state
        try:
            self._validate(command,self._refresh())
            packets=self.c.dungeon.azhu_interact(command)
        except ValueError as error:
            if self.c.dungeon.store.state is not before_store:raise
            self.last_result=dict(command_id=cid,status='rejected',message='导航未执行：'+str(error)[:240])
            self.emit('dungeon_portal_rejected',command_id=cid,actor=self.actor,error=str(error)[:240])
            packets=[]
        else:
            from native_azhu_party_receiver import Receiver
            if type(self.c.dungeon.document_mechanics)is Receiver:
                return packets
            self.last_result=dict(command_id=cid,status='executed',message='机关操作已执行，请查看游戏反馈。')
            self.emit('dungeon_portal_command',action='mechanic',command_id=cid,actor=self.actor)
        with self.lock:
            self.seen[cid]=self.last_result['status']
            while len(self.seen)>MAX_SEEN:self.seen.pop(next(iter(self.seen)))
        return packets

    def _write_info(self):
        info=dict(schema='tianya-local-dungeon-portal',version=1,url=self.url,nonce=self.nonce,owner_lease=self.owner_lease,
            actor=str(self.actor),pid=os.getpid(),created=int(time.time()),loopback=True)
        temporary=self.info_path.with_name('.'+self.info_path.name+'.'+self.owner_lease+'.tmp')
        try:
            with temporary.open('wb') as output:
                output.write((json.dumps(info,ensure_ascii=False,indent=2)+'\n').encode('utf-8'));output.flush();os.fsync(output.fileno())
            os.replace(temporary,self.info_path)
        finally:
            if temporary.exists():temporary.unlink()

    def close(self):
        with self.lock:self.closed=True;self.queue.clear()
        if self.http:self.http.shutdown();self.http.server_close();self.http=None
        if self.http_thread and self.http_thread is not threading.current_thread():self.http_thread.join(timeout=1)
        if self.port and self.info_path.exists():
            try:
                info=json.loads(self.info_path.read_text(encoding='utf-8'))
                if info.get('owner_lease')==self.owner_lease:self.info_path.unlink()
            except (ValueError,OSError):pass
