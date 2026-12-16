"""Generate optional owned-script UI hooks; never attaches or executes by itself."""
from pathlib import Path
import json
from identity_performance_atlas import catalog
from identity_vitality_items import Catalog

def configuration():
 root=Path(__file__).resolve().parent
 evidence=json.loads((root/'static/identity/identity_ui_compat_audit.json').read_text(encoding='utf-8'))
 return dict(guards=evidence['guards'],atlas={str(k):dict(atlas_id=k,map_id=r['map_id'],pairs=[[c['id'],c['param']]for c in r['conditions']])for k,r in catalog()['rows'].items()},
  medicines={str(k):v['use_condition']for k,v in Catalog().data['items'].items()})

def build_hook(*,medicine_observe=False,atlas_leaves=False,medicine_arity=False,pet_capacity=False,original_knack_text=False):
 if any(type(v)is not bool for v in(medicine_observe,atlas_leaves,medicine_arity,pet_capacity,original_knack_text)):raise ValueError('Explicit UI hook switches')
 source=Path(__file__).with_suffix('.js').read_text(encoding='utf-8').replace('__OFFLINE_UI_COMPAT_CONFIG__',json.dumps(configuration(),ensure_ascii=True,separators=(',',':')))
 if original_knack_text:
  from native_career_knack_text_compile import processor_source
  source=processor_source()+'\n'+source
 return source+'''
;(() => { let attempts=0;
 function install() {
  const result=globalThis.__offlineInstallIdentityUiCompatibility('''+json.dumps(dict(medicine_observe=medicine_observe,atlas_leaves=atlas_leaves,medicine_arity=medicine_arity,pet_capacity=pet_capacity))+''');
  if (!result.ok && result.reason==='original_byte_guard' && ++attempts<180) setTimeout(install,500);
 }
 '''+('install();'if original_knack_text else'setTimeout(install,1000);')+'''
})();
'''
