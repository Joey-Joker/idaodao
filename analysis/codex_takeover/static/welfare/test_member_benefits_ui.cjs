const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/../../native_member_benefits_ui.js','utf8');
const bytes=new Map([[0x280eef0,'40574883ec20488b157b616d04488bf9488b42104c8b4218'],[0x1f91510,'40565741564883ec4048c7442420feffffff48895c246048']]);
const hooks=new Map(),events=[],timers=[];
class P{constructor(value){this.value=value;}add(n){return new P(this.value+n);}readByteArray(n){return Buffer.from(bytes.get(this.value),'hex').subarray(0,n);}isNull(){return this.value===0;}readUtf8String(){return this.value;}}
const env={Process:{getModuleByName:()=>({base:new P(0x400000)})},Memory:{allocUtf8String:value=>new P(value)},Interceptor:{attach:(at,callbacks)=>hooks.set(at.value,callbacks)},send:x=>events.push(x),setTimeout:f=>timers.push(f),Uint8Array};
vm.runInNewContext(source,env);assert.deepEqual([...hooks.keys()],[0x280eef0,0x1f91510]);
assert.equal(events[0].kind,'member_offline_ui_ready');
let returned;const result={replace:value=>returned=value};
hooks.get(0x280eef0).onLeave(result);assert.equal(returned,1);
const lookup=hooks.get(0x1f91510);
for(const key of['UI_BACKFLOWPANEL_MEMBERSHIP_LV_DOWN_TIPS','STR_CASH_DART_BENEFIT_PERIOD','OFFLINE_MEMBERSHIP_QUOTA_TIPS','OFFLINE_MEMBERSHIP_CASH_TIPS']){
 const call={};returned=null;lookup.onEnter.call(call,[null,new P(key)]);lookup.onLeave.call(call,result);assert(returned instanceof P);assert(!returned.value.includes('{0}'));
}
for(const key of['UNRELATED_UI_KEY',0]){const call={};returned=null;lookup.onEnter.call(call,[null,new P(key)]);lookup.onLeave.call(call,result);assert.equal(returned,null);}
const count=hooks.size;bytes.set(0x280eef0,'00'.repeat(24));vm.runInNewContext(source,env);for(let i=0;i<180&&timers.length;i++)timers.shift()();assert.equal(hooks.size,count);assert.equal(events.at(-1).kind,'member_offline_ui_unavailable');
console.log('离线会员显示：现金活动、指定文案、无关键不变、字节守卫通过');
