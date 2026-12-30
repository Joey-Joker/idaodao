"""Queue only missing supplies for one native Shenbing smoke check.

The owning game's GM loop performs every grant and its normal backup/receipt.
No active inventory JSON is edited by this script; retry IDs are deterministic.
"""
import argparse,json,time,uuid
from pathlib import Path
from gm_core import CommandBus
from native_role_store import load_roles

HERE=Path(__file__).resolve().parent

def prepare(actor):
    bus=CommandBus(HERE/'gm_commands.sqlite3');snapshot=bus.read_snapshot(actor)
    if not snapshot or not snapshot.get('online') or not 0<=time.time()-snapshot['updated_at']<6:
        raise ValueError('Enter the selected role and finish map loading first')
    roles=load_roles(HERE/'offline_roles.json') or []
    role=next(r for r in roles if r['actor_id']==actor)
    if snapshot['actor_id']!=str(actor) or snapshot['level']!=role['level'] or role['level']<79:
        raise ValueError('Role identity/level not ready')
    wanted=[];wallets={k:int(v) for k,v in snapshot['wallets'].items()}
    soul=max(0,20-wallets.get('shenbing_soul',0))
    silver=max(0,50000-wallets.get('silver',0)-wallets.get('bound_silver',0))
    if soul:wanted.append(('soul',dict(action='wallet',currency='shenbing_soul',amount=soul)))
    if silver:wanted.append(('silver',dict(action='wallet',currency='bound_silver',amount=silver)))
    materials=[]
    for tid,count in ((1082002,1),(1082001,10)):
        owned=sum(i['count'] for i in snapshot['items'] if i['template_id']==tid and i.get('subtype',0)==0)
        if count>owned:materials.append(dict(template_id=tid,count=count-owned,bound=1))
    if materials:wanted.append(('materials',dict(action='grant_batch',items=materials)))
    queued=[]
    for name,command in wanted:
        request_id=uuid.uuid5(uuid.NAMESPACE_URL,f'tianya:shenbing-smoke-v1:{actor}:{name}').hex
        old=bus.get(request_id)
        # A completed check is not a renewable source of test supplies.
        if old:
            queued.append(dict(id=request_id,state=old['state'],command=old['command']));continue
        bus.submit(actor,command,request_id)
        queued.append(dict(id=request_id,state='pending',command=command))
    return dict(actor=str(actor),name=role['name'],level=role['level'],
                wallet_before=wallets,bag_used=len(snapshot['items']),queued=queued)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--actor',type=int,required=True)
    print(json.dumps(prepare(parser.parse_args().actor),ensure_ascii=False))
