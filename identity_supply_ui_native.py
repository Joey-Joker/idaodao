"""Build the fixed local-supply startup hook; never attach to a live game."""
import json
from pathlib import Path
from identity_escort_local_supply import metadata

HERE=Path(__file__).resolve().parent
EXE_SHA='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'

def startup_wrapper():
    # Packed client code is not necessarily decrypted at Script.load. Retry
    # exact original guards from the EXISTING main tick; never relax a guard
    # or invoke native code from a timer/background receiver.
    return '''\n;(() => {
 const previous=globalThis.__offlineNpcTerrainTick;
 const options={enabled:true,exe_sha256:"'''+EXE_SHA+'''"};
 let installed=false,lastAttempt=null,lastReport=null,lastState='',attempts=0;
 function report(result,now){
  const state=JSON.stringify(result);
  if(state!==lastState||lastReport===null||now<lastReport||now-lastReport>=60000){
   lastState=state;lastReport=now;send({kind:'identity_supply_ui_startup',...result,attempts});
  }
 }
 globalThis.__offlineNpcTerrainTick=function(){
  if(typeof previous==='function')previous.apply(this,arguments);
  const now=Date.now();
  try{
   if(!installed&&(lastAttempt===null||now<lastAttempt||now-lastAttempt>=1000)){
    lastAttempt=now;attempts++;
    const result=globalThis.__offlineInstallIdentitySupplyUi(options);
    installed=result?.ok===true;report(result,now);
   }
   if(installed&&typeof globalThis.__offlineIdentitySupplyUiTick==='function')globalThis.__offlineIdentitySupplyUiTick();
  }catch(error){report({ok:false,reason:String(error)},now);}
 };
})();\n'''

def build_hook(*,config=None):
    if config is None:
        path=HERE/'offline_identity_rules.json'
        config=json.loads(path.read_text('utf8')) if path.exists() else {}
    settings=config.get('local_supply_ui',{})
    if settings.get('enabled')is not True:return ''
    if(settings.get('shop_id')!=3023 or settings.get('flag_price_silver')!=5000 or
       settings.get('flag_daily_limit')!=10):raise ValueError('Unknown local supply UI policy')
    source=metadata()
    if(source['price_silver'],source['daily_limit'])!=(5000,10):raise ValueError('Local supply UI/backend mismatch')
    text='\n'.join((HERE/name).read_text('utf8') for name in
        ('identity_supply_ui_hooks.js','identity_supply_ui_cache.js','identity_supply_ui_native.js'))
    return text+startup_wrapper()
