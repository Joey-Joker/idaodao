"""Pure current-save composition vs an owned ReadProcessMemory snapshot."""
import argparse,hashlib,json,sys
from pathlib import Path
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from native_role_store import load_roles
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from career_profiles import load_profiles
from native_growth_profile import compose_profile

def check(snapshot):
    memory=json.loads(snapshot.read_text(encoding='utf-8'))
    if memory.get('read_only') is not True or memory.get('method')!='ReadProcessMemory':raise ValueError('Owned pure snapshot required')
    actor=memory['actor'];role=next(r for r in load_roles(ROOT/'offline_roles.json') if r['actor_id']==actor)
    path=ROOT/('offline_inventory.mall.json' if actor==0x10000034fa031 else f'role_inventory_{actor}.mall.json')
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    state=PurchaseStore(path,actor,MallCatalog().policies).state
    profile=compose_profile(load_profiles(role['level'])[role['career']],state)
    stable=before==hashlib.sha256(path.read_bytes()).hexdigest()
    values={}
    for label,index in (('命中率',37),('格挡',38),('会心率',39),('韧劲',40),('会心伤害',41),('会心伤害抗性',42)):
        actual=memory['fight'][index];expected=profile['fight'][index]
        if actual['type']!=index:raise ValueError('Stale/mismapped native cache')
        values[label]=dict(wire=index,expected=expected,actual=actual['merged'],match=expected==actual['merged'],
            expected_display_percent=str(Decimal(expected)/10),actual_display_percent=str(Decimal(actual['merged'])/10))
    rating_matches={str(i):profile['fight'][i]==memory['fight'][i]['merged'] for i in (91,99)}
    return dict(session=memory['session'],actor=actor,level=role['level'],save_hash_stable=stable,
        status='verified' if stable and all(v['match'] for v in values.values()) and all(rating_matches.values()) else 'mismatch',
        rates=values,ratings=profile['_ratings'],rating_matches=rating_matches)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('snapshot',type=Path);args=parser.parse_args()
    print(json.dumps(check(args.snapshot),ensure_ascii=False,indent=2))
