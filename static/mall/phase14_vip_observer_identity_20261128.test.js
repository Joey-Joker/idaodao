'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const {createRequire}=require('node:module');
const fixturePath=path.resolve(__dirname,'../learning/test_status_vip_observer_20261127.js');
const fixtureText=fs.readFileSync(fixturePath,'utf8');
const cut=fixtureText.indexOf("\ntest('interface','not installed'");
assert(cut>0,'synthetic fixture definitions must end before the historical tests');
const sourcePath=process.argv[2]?path.resolve(process.argv[2]):path.resolve(__dirname,'../learning/status_vip_observer_20261127.js');
const fixtureRequire=createRequire(fixturePath);
const {fixture,resources}=new Function('require',fixtureText.slice(0,cut)+'\nreturn {fixture,resources};')(
 name=>name==='./status_vip_observer_20261127.js'?require(sourcePath):fixtureRequire(name));
const rows=[];
function sample(f,known,value){
 const got=f.run();
 assert.equal(got.known,known,JSON.stringify(got));
 assert.equal(got.value,value,JSON.stringify(got));
 return got;
}
for(const change of ['actor_RID','actor_root'])for(const recovery of ['vip_first','clock_first']){
 const row={name:'observed clock-selector '+change+' switch then unwind and return: '+recovery,passed:false};
 try{
  const f=fixture();f.prime();sample(f,true,true);
  const baselineEmitted=f.events.length;
  if(change==='actor_RID')f.q(f.root+0x508n,f.rid+7n);
  else{
   const otherRoot=f.root+0x10000n;
   f.q(otherRoot,f.at(0x54aee18));f.w(otherRoot+0xe91n,[0]);f.q(otherRoot+0x508n,f.rid);
   f.q(f.world+0x130n,otherRoot);
  }
  // The native tick entered and selector identity read finished. It then left
  // without time64/store-complete observations, as on an aborted/unwound tick.
  f.clock({skipTime:true,skipDone:true,skipWrite:true});
  assert.equal(f.ctrl.stats().dropped,0,'no invalid callback or memory input was required');
  assert.equal(f.ctrl.stats().active_scopes,0,'the incomplete tick left its scope');
  assert.equal(f.events.length,baselineEmitted,'no new clock or VIP consume was committed');
  f.q(f.root+0x508n,f.rid);f.q(f.world+0x130n,f.root);
  row.after_return=f.run();
  assert.equal(row.after_return.known,false,'old authorization resurrected after an observed identity switch: '+JSON.stringify(row.after_return));
  assert.equal(row.after_return.value,null);
  if(recovery==='vip_first'){f.vip();sample(f,false,null);f.clock();}
  else{f.clock();sample(f,false,null);f.vip();}
  sample(f,true,true);row.passed=true;
 }catch(error){row.error=String(error.message);}
 finally{while(resources.length)resources.pop().stop();}
 rows.push(row);
}
const report={suite:'phase14_vip_observer_identity',scope:'new synthetic memory/callback counterexamples only; fixture definitions reused without running historical test bodies; no game or account sampling',
 source_path:sourcePath,source_sha256:crypto.createHash('sha256').update(fs.readFileSync(sourcePath)).digest('hex'),
 fixture_path:fixturePath,fixture_prefix_sha256:crypto.createHash('sha256').update(fixtureText.slice(0,cut)).digest('hex'),
 cases:rows.length,passed:rows.filter(x=>x.passed).length,failed:rows.filter(x=>!x.passed).length,rows};
process.stdout.write(JSON.stringify(report,null,2)+'\n');process.exitCode=report.failed?1:0;
