"""Generate,never load,an explicitly armed read-only final-verification script."""
from pathlib import Path
import json
from static.skill_semantics.audit_native_animation_rate import GUARDS
from static.skill_semantics.audit_native_animation_identity import GUARDS as IDENTITY_GUARDS
from static.skill_semantics.audit_native_animation_phase_identity import GUARDS as PHASE_GUARDS

HERE=Path(__file__).resolve().parent
HEADS={
 'full_graph_key':(0x5487808,b'ControlParameters|ActionSpeedScale\0'.hex()),
 'curve_element_name':(0x522a488,b'stAnimationSpeedScale\0'.hex()),
 'curve_entry':(0x29fd760,'4889742410574883ec60488b81a80000'),
 'slot_entry':(0x29fdd10,'488974241841564883ec504863c2488bf1'),
 'actor_cache_entry':(0x1a8f150,'48895c24084889742410574883ec30'),
 'curve_graph_call_and_return':(0x29fd8ac,'ff93e8010000410f28c8488b'),
 'slot_graph_call_and_return':(0x29fde0a,'ff93e8010000440f28442420'),
}

def configuration(**limits):
 defaults=dict(max_records=128,max_instances=16,max_per_instance=16,max_curve_points=16,max_errors=8)
 bounds=dict(max_records=(1,512),max_instances=(1,32),max_per_instance=(1,32),max_curve_points=(1,32),max_errors=(1,16))
 if set(limits)-set(defaults):raise ValueError('Only bounded diagnostic sampling limits are configurable')
 defaults.update(limits)
 for name,value in defaults.items():
  if type(value)is not int or not bounds[name][0]<=value<=bounds[name][1]:raise ValueError('Bounded diagnostic '+name+' required')
 guards={**GUARDS,**HEADS,**IDENTITY_GUARDS,**PHASE_GUARDS,
  'resolver_world_pointer':(0x265d798,'488b1db9788804')}
 return dict(defaults,module='WuXia_Client_dx12.exe',module_size=143314944,image_base=0x400000,
  guards=[dict(name=n,va=va,bytes=list(bytes.fromhex(data)))for n,(va,data)in guards.items()])

def hook_source(**limits):
 source=(HERE/'native_animation_rate_diagnostic.template.js').read_text(encoding='utf8')
 return source.replace('__ANIMATION_DIAGNOSTIC_CONFIG__',json.dumps(configuration(**limits),separators=(',',':')))

if __name__=='__main__':
 # Offline preparation only. Parent intentionally decides when/if to load it.
 path=HERE/'native_animation_rate_diagnostic.prepared.js'
 path.write_text(hook_source(),encoding='utf8')
 print(json.dumps(dict(path=str(path),loaded=False,default_armed=False),ensure_ascii=False))
