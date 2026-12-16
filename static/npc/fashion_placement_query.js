// Original two predicates only. This module grants no cast/spawn authority.
(() => {
 'use strict';
 const CYLINDER=0x1b24350, SUMMON=0x1b26510;
 const SPECS={20200822:{selector:[3,2,700],args:['600','0','0.2','0'],summon:true},
  20162010:{selector:[3,2,700],args:['200','320','0.4','60'],summon:true},
  20162022:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20162501:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20201911:{selector:[3,2,700],summon:true},
  20201912:{selector:[3,2,700],summon:true},
  20201913:{selector:[3,2,700],summon:true},
  20182863:{selector:[3,2,700],args:['550','0','0.3','0'],summon:true},
  20201310:{selector:[3,2,700],args:['180','0','0.4','0'],summon:true},
  20182667:{selector:[3,2,700],args:['180','0','0.4','0'],summon:true},
  20182601:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20162610:{selector:[3,2,700],args:['350','3000','0.4','0'],summon:true},
  20162720:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20164130:{selector:[3,2,700],args:['200','0','0.1','0'],summon:true},
  20164140:{selector:[3,2,700],args:['350','0','0.3','0'],summon:true},
  20182822:{selector:[3,2,700],args:['100','0','0.4','0'],summon:true},
  20162040:{selector:[3,2,700],args:['350','0','0.4','0'],summon:true},
  20182624:{selector:[3,2,700],args:['350','18500','0.2','0']},
  20182646:{selector:[3,2,700],args:['350','500','0.2','0']},
  20182781:{selector:[5,0,0],args:['50','0','0.9','0']},
  20182790:{selector:[3,2,700],args:['350','0','0.3','0'],summon:true},
  20201287:{selector:[3,2,700],args:['350','0','0.3','0'],summon:true},
  20200803:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20201284:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20201281:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20201466:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20201481:{selector:[5,0,700],args:['120','0','0.1','0'],summon:true},
  20201577:{selector:[3,2,700],args:['350','0','0.1','0'],summon:true},
  20201797:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20200961:{selector:[3,2,500],args:['120','0','0.1','0'],summon:true},
  20200918:{selector:[3,2,700],args:['150','0','1','0']},
  20201311:{selector:[3,2,700],args:['350','500','0.2','0']},
  202207143:{selector:[3,2,700],args:['200','0','0.1','0']},
  202207148:{selector:[3,2,700],args:['300','0','0.1','0']},
  20200743:{selector:[5,0,700],args:['500','0','0.4','0'],summon:true},
  20200716:{selector:[5,0,0],args:['500','3057','1','0']},
  20201205:{selector:[5,0,500],args:['180','0','0.4','0'],summon:true},
  20201206:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20201208:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20201209:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20201210:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20201211:{selector:[5,0,200],args:['180','0','0.4','0'],summon:true},
  20201212:{selector:[5,0,200],args:['90','0','0.4','0'],summon:true,ground:true},
  20201213:{selector:[5,0,200],args:['90','0','0.4','0'],summon:true,ground:true},
  20201214:{selector:[5,0,200],args:['90','0','0.4','0'],summon:true,ground:true},
  20201215:{selector:[5,0,200],args:['90','0','0.4','0'],summon:true,ground:true},
  20182876:{selector:[5,0,700],args:['500','0','0.4','0'],summon:true},
  20182877:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20182878:{selector:[3,2,200],args:['120','0','0.1','0'],summon:true},
  20182885:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20182886:{selector:[3,2,200],args:['90','0','0.4','0'],summon:true},
  20182887:{selector:[3,2,200],args:['180','0','0.4','0'],summon:true},
  20201592:{selector:[5,0,0],args:['50','0','0.5','0']},
  20201632:{selector:[5,0,0],args:['50','0','0.5','0']},
  20200709:{selector:[5,0,0],args:['300','0','0.4','0']},
  20200714:{selector:[5,0,0],args:['300','0','0.4','0']},
  20162407:{selector:[5,0,0],args:['350','1506','0.4','0']},
  20182846:{selector:[5,0,0],args:['350','1506','0.4','0']},
  20182662:{selector:[5,0,0],args:['240','200','0.2','0']},
  20182663:{selector:[0,1,238],identity:3,args:['240','200','0.2','0']},
  20201218:{selector:[0,1,1],identity:8,args:['90','0','0.4','0']},
  20201677:{selector:[0,1,0],identity:8,args:['240','200','0.2','0']},
  332000050:{selector:[0,1,225],identity:3,args:['240','200','0.2','0']},
  332000140:{selector:[0,1,100],identity:3,args:['150','500','0.2','0']},
  20201737:{selector:[0,1,227],identity:8,args:['350','200','0.2','0']},
  20201738:{selector:[0,1,227],identity:8,args:['350','200','0.2','0']},
  20201739:{selector:[0,1,226],identity:8,args:['350','200','0.2','0']},
  20201740:{selector:[0,1,216],identity:8,args:['350','200','0.2','0']},
  20201741:{selector:[0,1,210],identity:8,args:['350','200','0.2','0']},
  20201742:{selector:[0,1,226],identity:8,args:['350','200','0.2','0']},
  20201743:{selector:[0,1,227],identity:8,args:['350','200','0.2','0']},
  20201744:{selector:[0,1,226],identity:8,args:['350','200','0.2','0']},
  20201745:{selector:[0,1,226],identity:8,args:['350','200','0.2','0']},
  20201746:{selector:[0,1,227],identity:8,args:['350','200','0.2','0']},
  20201748:{selector:[0,1,227],identity:8,args:['400','200','0.5','0']},
  20201749:{selector:[0,1,227],identity:8,args:['400','200','0.5','0']},
  20201750:{selector:[0,1,227],identity:8,args:['400','200','0.5','0']},
  20201751:{selector:[0,1,226],identity:8,args:['400','200','0.5','0']},
  20201752:{selector:[0,1,216],identity:8,args:['400','200','0.5','0']},
  20201753:{selector:[0,1,210],identity:8,args:['400','200','0.5','0']},
  20201754:{selector:[0,1,226],identity:8,args:['400','200','0.5','0']},
  20201755:{selector:[0,1,227],identity:8,args:['400','200','0.5','0']},
  20201756:{selector:[0,1,226],identity:8,args:['400','200','0.5','0']},
  20201757:{selector:[0,1,226],identity:8,args:['400','200','0.5','0']},
  20182836:{selector:[0,1,100],identity:3,args:['100','200','0.4','0']},
  20162400:{selector:[0,1,100],identity:3,args:['370','1557','0.4','0']},
  20182872:{selector:[5,0,0],args:['240','500','0.2','0']},
  20182813:{selector:[5,0,0],args:['800','200','0.2','0']},
  20182800:{selector:[5,0,1],args:['350','0','0.3','0']},
  1109950:{selector:[5,0,0],args:['350','3000','0.4','0']},
  20200902:{selector:[5,0,0],args:['150','500','0.2','0']},
  20200914:{selector:[5,0,0],args:['150','500','0.2','0']},
  20201591:{selector:[5,0,0],args:['120','0','0.1','0']},
  20201621:{selector:[5,0,0],args:['120','0','0.1','0']},
  20201731:{selector:[5,0,0],args:['350','200','0.2','0']},
  20201736:{selector:[5,0,0],args:['350','200','0.2','0']},
  20201758:{selector:[5,0,0],args:['100','100','0.3','0']},
  20201759:{selector:[5,0,0],args:['300','200','0.2','0']},
  20201760:{selector:[5,0,0],args:['700','200','0.2','0']},
  20201761:{selector:[5,0,0],args:['500','200','0.2','0']},
  20201762:{selector:[5,0,0],args:['150','200','0.2','0']},
  20201813:{selector:[5,0,0],args:['150','150','0.3','0']},
  20201850:{selector:[5,0,0],args:['50','0','0.5','0']}};
 const GUARDS=[[CYLINDER,'488bc45556574154415541564157488d'],
               [SUMMON,'40554883ec608339010f297424400f29']];
 function position(value){
  if(!Array.isArray(value)||value.length!==3||value.some(v=>typeof v!=='number'||!Number.isFinite(v)||Math.abs(v)>2147483647))
   throw Error('Original physical XYZ required');
  return value.map(Math.fround);
 }
 function create(io,base){
  base=BigInt(base);const at=va=>base+BigInt(va)-0x400000n;
  function query(skill,point){
   if(!Number.isInteger(skill)||!Object.hasOwn(SPECS,skill))throw Error('Unsupported original placement skill');
   const spec=SPECS[skill];
   const predicates=[];
   if(spec.args)predicates.push('CheckBoundingCylinder');
   if(spec.summon)predicates.push('IsSummonPosLegally');
   point=position(point);const snapshots=[],limit=131072;let total=0;
   const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
   function read(p,n){
    if(typeof p!=='bigint'||p<0x10000n||p+BigInt(n)>=0x800000000000n||!Number.isInteger(n)||n<0||n>4096||(total+=n)>limit)
     throw Error('Original placement source read bounds');
    if(!n)return new Uint8Array();
    const b=Uint8Array.from(io.read(p,n));if(b.length!==n)throw Error('Partial original placement read');
    snapshots.push([p,b]);return b;
   }
   const view=b=>new DataView(b.buffer,b.byteOffset,b.byteLength);
   const q=p=>view(read(p,8)).getBigUint64(0,true),u=p=>view(read(p,4)).getUint32(0,true);
   function vec(p,stride,max,required=false){
    const b=q(p),e=q(p+8n),c=q(p+16n);
    if(!b&&!e&&!c&&!required)return [b,0];
    if(b<0x10000n||e<b||c<e||(e-b)%BigInt(stride)||e-b>BigInt(max*stride)||c-b>BigInt(max*stride*4)||required&&e===b)
     throw Error('Original placement vector bounds');
    return [b,Number(e-b)/stride];
   }
   function text(p,max=128){
    let result='';
    for(let offset=0;offset<max;offset+=16){
     for(const v of read(p+BigInt(offset),16)){
      if(!v)return result;
      if(v<32||v>126)throw Error('Original placement ASCII literal required');
      result+=String.fromCharCode(v);
     }
    }
    throw Error('Original placement literal bounds');
   }
   for(const [va,expected]of GUARDS)if((va===SUMMON?spec.summon:spec.args)&&hex(read(at(va),16))!==expected)throw Error('Original placement callback build mismatch');
   const world=q(at(0x6ee5058));if(!world)throw Error('Original placement world unavailable');
   const provider=q(at(0x67ef350));if(!provider||![0,1].includes(read(provider+0x225n,1)[0]))
    throw Error('Original placement terrain provider unavailable');
   const flag=read(provider+0x225n,1)[0];
   if(flag===0){
    const alt=q(at(0x67ef348)),receiver=alt?q(alt+0x38n):q(provider+0x98n);
    if(!receiver)throw Error('Original placement terrain receiver unavailable');
    const vt=q(receiver);if(!vt)throw Error('Original placement terrain receiver vtable unavailable');
    read(vt,8);read(receiver+8n,16);
   }else{
    const physics=q(at(0x67ef578));if(!physics)throw Error('Original placement physics scene manager unavailable');
    const b=q(physics+0x68n),e=q(physics+0x70n);
    if(e<b||(e-b)%8n||e-b>800000n||(!b&&e))throw Error('Original placement physics scene bounds');
    if(b!==e){const first=q(b);if(first)read(first,8);}
   }
   const manager=q(world+0x190n);if(!manager)throw Error('Original placement resources unavailable');
   if(spec.summon){
    const entities=q(world+0x78n),table=q(world+0x2f8n);
    if(!entities||!table)throw Error('Original placement resources unavailable');
    vec(entities+0x40n,8,100000);vec(table+0x78n,0x288,200000,true);
   }
   const buckets=q(manager+0x98n),count=u(manager+0xa0n);
   if(!buckets||count<1||count>1000000)throw Error('Original SkillData hash bounds');
   let node=q(buckets+BigInt(skill%count)*8n),definition=0n;const seen=new Set();
   while(node){
    if(seen.has(node)||seen.size>=128)throw Error('Original SkillData chain bounds');
    seen.add(node);const b=view(read(node,24));
    if(b.getUint32(0,true)===skill){definition=b.getBigUint64(8,true);break;}
    node=b.getBigUint64(16,true);
   }
   if(!definition)throw Error('Original placement skill unavailable');
   const raw=view(read(definition,0x238));
   if(raw.getUint32(0,true)!==skill||raw.getInt32(0xec,true)!==(spec.identity??4)||[0xb8,0xc0,0x10c].some((at,i)=>raw.getInt32(at,true)!==spec.selector[i]))
    throw Error('Original placement selector mismatch');
   const expression=raw.getBigUint64(0x120,true);
   if(!expression||q(expression)!==at(0x556fbf8))throw Error('Original SelectPosition expression mismatch');
   const [frames,nframes]=vec(expression+0x50n,0x30,8,true),cells={};
   if(nframes!==predicates.length)throw Error('Original SelectPosition frame count mismatch');
   function argumentsOf(cell){
    const [begin,n]=vec(cell+0x10n,16,4),result=[];
    for(let j=0;j<n;j++)result.push([Number(q(begin+BigInt(j*16))),text(q(begin+BigInt(j*16+8)))]);
    return result;
   }
   for(let f=0;f<nframes;f++){
    const predicate=predicates[f];
    const [begin,n]=vec(frames+BigInt(f*0x30),0x28,8,true);
    if(n!==2)throw Error('Original SelectPosition condition count mismatch');
    for(let i=0;i<n;i++){
     const cell=begin+BigInt(i*0x28),name=text(q(cell));
     if(i===1){if(name!=='Not'||argumentsOf(cell).length)throw Error('Original placement negation mismatch');continue;}
     if(name!==predicate)throw Error('Unexpected original placement predicate');
     const expected=name==='CheckBoundingCylinder'?spec.args:[];
     if(JSON.stringify(argumentsOf(cell))!==JSON.stringify(expected.map(v=>[0,v])))throw Error('Original placement arguments mismatch');
     cells[name]=cell;
    }
    const [ops,count]=vec(frames+BigInt(f*0x30+0x18),0x28,4,true),actual=[];
    for(let i=0;i<count;i++){const cell=ops+BigInt(i*0x28);actual.push([text(q(cell)),argumentsOf(cell)]);}
    const expected=predicate==='CheckBoundingCylinder'?[['BlockEvent',[[1,'All']]]]:[['ErrorMsg',[[0,'125019']]],['BlockEvent',[[1,'All']]]];
    if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error('Original SelectPosition failure operations mismatch');
   }
   function unchanged(){
    for(const [p,b]of snapshots)if(hex(Uint8Array.from(io.read(p,b.length)))!==hex(b))throw Error('Original placement source changed');
   }
   const scratch=new Uint8Array(0x48),ctx=view(scratch);ctx.setUint32(0,1,true);
   point.forEach((v,i)=>ctx.setFloat32(0x28+i*4,v,true));
   unchanged();
   const cylinder=spec.args?io.call(CYLINDER,scratch,cells.CheckBoundingCylinder):null;
   unchanged();
   const summon=spec.summon?io.call(SUMMON,scratch,cells.IsSummonPosLegally):null;
   unchanged();
   if(spec.args&&![0,1].includes(cylinder)||spec.summon&&![0,1].includes(summon))throw Error('Original predicate boolean result required');
   return {known:true,cylinder_ok:spec.args?!!cylinder:null,summon_ok:spec.summon?!!summon:null};
  }
  return {query};
 }
 const api={position,create,skills:Object.keys(SPECS).map(Number),
  targetSkills:Object.keys(SPECS).map(Number).filter(id=>SPECS[id].selector[0]===0),
  groundSkills:Object.keys(SPECS).map(Number).filter(id=>SPECS[id].selector[0]===3||SPECS[id].ground)};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else globalThis.__offlineFashionPlacementQuery=api;
})();
