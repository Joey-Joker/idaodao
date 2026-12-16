"""Read-only saved-state evidence; output never includes GM service tokens."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(HERE))
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from career_profiles import load_profiles
from native_growth_profile import compose_profile
from native_role_store import load_roles
ACTOR=281475032260659
role=next(r for r in load_roles(HERE/'offline_roles.json') if r['actor_id']==ACTOR)
path=HERE/f'role_inventory_{ACTOR}.mall.json';before=path.read_bytes()
state=PurchaseStore(path,ACTOR,MallCatalog().policies).state
profile=compose_profile(load_profiles(role['level'])[role['career']],state)
assert path.read_bytes()==before
digest=lambda value:hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
report={'actor':ACTOR,'level':role['level'],'source_sha256':hashlib.sha256(before).hexdigest(),
 'cultivation':state.cultivation,'cultivation_digest':digest(state.cultivation),
 'equipment':[(i.guid,i.template_id,i.container,i.position) for i in state.equipped],
 'primary':profile['primary'],'ratings':profile['_ratings'],'hp_mp':profile['powers'][:2],
 'wallets':state.wallets,'receipt_count':len(state.cultivation_history)}
tag=sys.argv[1] if len(sys.argv)>1 else 'current'
if tag not in ('before_restart','after_restart','current'):raise ValueError('Unknown evidence tag')
output=Path(__file__).parent/('acceptance_'+tag+'.json')
output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='cultivation'},ensure_ascii=False))
