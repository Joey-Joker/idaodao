"""Actual generated main-tick wrapper recovers from initially packed code."""
import json,subprocess,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_supply_ui_native import startup_wrapper

class StartupRetry(unittest.TestCase):
 def test_deferred_exact_guard_retry_preserves_tick_waits_for_original_code_and_throttles(self):
  script='''const vm=require('node:vm'),assert=require('node:assert/strict');
let now=0,decoded=false,attempts=0,previous=0,supply=0,reports=[];
const c={Date:{now:()=>now},send:r=>reports.push(r),
 __offlineNpcTerrainTick:()=>previous++,
 __offlineInstallIdentitySupplyUi:()=>{attempts++;if(!decoded)return {ok:false,reason:'guard lookup',observed:'packed'};
 c.__offlineIdentitySupplyUiTick=()=>supply++;return {ok:true,installed:true};}};
c.globalThis=c;vm.createContext(c);vm.runInContext(WRAPPER,c);
assert.equal(attempts,0); // No early Script.load installer call.
c.__offlineNpcTerrainTick();assert.equal(attempts,1);assert.equal(previous,1);assert.equal(supply,0);
now=500;c.__offlineNpcTerrainTick();assert.equal(attempts,1);assert.equal(previous,2);
now=1000;c.__offlineNpcTerrainTick();assert.equal(attempts,2);assert.equal(reports.length,1);
now=181000;c.__offlineNpcTerrainTick();assert.equal(attempts,3); // No three-minute lifetime cutoff.
decoded=true;now=182000;c.__offlineNpcTerrainTick();assert.equal(attempts,4);assert.equal(supply,1);
now=183000;c.__offlineNpcTerrainTick();assert.equal(attempts,4);assert.equal(supply,2);
c.__offlineIdentitySupplyUiTick=()=>{throw Error('isolated UI failure');};
now=184000;c.__offlineNpcTerrainTick();assert.equal(previous,7);assert.equal(reports.at(-1).ok,false);
console.log('decrypted-byte readiness retry and existing tick preserved');'''
  script=script.replace('WRAPPER',json.dumps(startup_wrapper()))
  out=subprocess.run(['node','-e',script],capture_output=True,text=True,timeout=20)
  self.assertEqual(out.returncode,0,out.stderr);self.assertIn('existing tick preserved',out.stdout)

if __name__=='__main__':unittest.main()
