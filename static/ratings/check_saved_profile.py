"""Read-only comparison: saved role/resources -> composition -> sent515 values."""
from pathlib import Path
import argparse,hashlib,json,re,struct,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

def check(session):
    if not re.fullmatch('[0-9a-f]{32}',session):raise ValueError('Invalid owned session token')
    log=ROOT/'offline_sessions'/f'{session}.server.jsonl'
    events=[]
    with log.open(encoding='utf-8') as stream:
        for line in stream:
            if not line.endswith('\n'):continue
            events.append(json.loads(line))
    chosen=[r for r in events if r.get('kind')=='local_role_selected']
    if not chosen:return {'status':'waiting_for_role'}
    chosen=chosen[-1];actor=chosen['actor']
    from native_role_store import load_roles
    role=next(r for r in load_roles(ROOT/'offline_roles.json') if r['actor_id']==actor)
    save=ROOT/('offline_inventory.mall.json' if actor==0x10000034fa031 else f'role_inventory_{actor}.mall.json')
    before=hashlib.sha256(save.read_bytes()).hexdigest()
    from native_purchase_store import PurchaseStore
    from native_mall_catalog import MallCatalog
    from career_profiles import load_profiles
    from native_growth_profile import compose_profile
    state=PurchaseStore(save,actor,MallCatalog().policies).state
    profile=compose_profile(load_profiles(role['level'])[role['career']],state)
    stable=before==hashlib.sha256(save.read_bytes()).hexdigest()
    primary={};fight={};frames=0
    for event in events:
        if event.get('time',0)<chosen['time'] or event.get('kind')!='response' or event.get('mid')!=0x515:continue
        packet=bytes.fromhex(event['hex'])
        if len(packet)!=event['length']:raise ValueError('Incomplete logged515')
        offset=12
        for destination in (primary,fight):
            count=struct.unpack_from('>h',packet,offset)[0];offset+=2
            for _ in range(count):
                kind,basic,merged,transformable=struct.unpack_from('>Biii',packet,offset);offset+=13
                destination[kind]=dict(basic=basic,merged=merged,transformable=transformable)
        if offset+4!=len(packet):raise ValueError('Unexpected515 tail')
        frames+=1
    expected=profile['_ratings']
    received={key:fight.get(index) for key,index in (('gongli',91),('zhanli',99))}
    score_match=all(received[key] and received[key]['merged']==expected[key] for key in expected)
    primary_match=all(primary.get(i,{}).get('merged')==v for i,v in enumerate(profile['primary']))
    return dict(status='verified' if stable and score_match and primary_match else 'inconclusive_or_mismatch',
        session=session,actor=actor,level=role['level'],save_hash_stable=stable,frames=frames,
        expected_primary=profile['primary'],wire_primary=[primary.get(i) for i in range(6)],
        expected_ratings=expected,wire_ratings=received,score_match=score_match,primary_match=primary_match)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('session');args=parser.parse_args()
    print(json.dumps(check(args.session),ensure_ascii=False))
