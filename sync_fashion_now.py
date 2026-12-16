"""Send one saved wardrobe snapshot to the currently owned, map-ready session."""
import json
from pathlib import Path
import offline_prototype as owned
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from fashion_protocol import build_wardrobe_info
HERE=Path(__file__).resolve().parent
matches=[]
for path in owned.RUNS.glob('*.json'):
    record=owned.load_record(path)
    if record.get('state')!='running' or not record.get('game'):continue
    handle=owned.owned_handle(record['game'])
    if handle:owned.close(handle);matches.append((path,record))
if len(matches)!=1:raise RuntimeError('Expected one owned live game')
path,record=matches[0]
events=[json.loads(s) for s in path.with_suffix('.server.jsonl').open(encoding='utf-8')]
actor=next(r['actor'] for r in reversed(events) if r['kind']=='local_role_selected')
if not any(r['kind']=='equipment_scene_ready_sync' for r in events):raise RuntimeError('Map is not ready')
save=HERE/('offline_inventory.mall.json' if actor==0x10000034fa031 else f'role_inventory_{actor}.mall.json')
state=PurchaseStore(save,actor,MallCatalog().policies).state
packet=build_wardrobe_info(state.fashion_owned.items(),sets={i:bytes.fromhex(v) for i,v in state.fashion_sets.items()},
    selected=state.fashion_active,locked=tuple(0 if i==1 or i in state.fashion_sets else 1 for i in range(1,31)),
    dyes=state.fashion_dyes,tie_dyes=state.fashion_tie_dyes)
if owned.load_record(path)['state']!='running':raise RuntimeError('Session changed before sync')
queue=path.with_suffix('.server.control.jsonl')
with queue.open('a',encoding='utf-8') as f:f.write(json.dumps({'action':'send_native','inner_hex':packet.hex()})+'\n')
print(json.dumps({'session':path.stem,'actor':actor,'selected':state.fashion_active,'owned':state.fashion_owned,'bytes':len(packet)}))
