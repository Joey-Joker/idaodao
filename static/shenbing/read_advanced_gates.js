// Pure reads: original GrowthOpenTable and manager's parsed QLS cooldown.
// 1CA409A/C1/CD binds world+430 to GrowthOpenTable; 783630 proves stride8.
// 2C85FBB..2C860CE loads SceneRuntimeCfg.qls_toggle_cooldown into manager+8.
(() => {
const mod=Process.getModuleByName('WuXia_Client_dx12.exe'),at=v=>mod.base.add(v-0x400000);
try {
const world=at(0x6ee5058).readPointer(),table=world.add(0x430).readPointer();
if(table.isNull())throw Error('GrowthOpenTable unavailable');
const begin=table.add(0x20).readPointer(),end=table.add(0x28).readPointer(),count=end.sub(begin).toInt32()/8;
if(!Number.isInteger(count)||count<0||count>1000)throw Error('GrowthOpenTable bounds');
const rows=[];for(let i=0;i<count;i++){const p=begin.add(i*8);rows.push({growth_type:p.readS32(),open_level:p.add(4).readS32()});}
const mgr=at(0x67f0aa0).readPointer();
send({kind:'shenbing_advanced_gates',world:String(world),table:String(table),count,rows,qls_toggle_cooldown:mgr.isNull()?null:mgr.add(8).readS32()});
}catch(e){send({kind:'shenbing_advanced_gates_error',error:String(e)});}
})();
