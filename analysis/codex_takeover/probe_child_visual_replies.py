"""Replay corrected visual replies to the last real requests in one owned session."""
import json
from pathlib import Path
import time
from skill_child_visuals import build_base_branch_visuals

HERE=Path(__file__).resolve().parent
token='193a06e7e9624d4d84560b9815481685'
record=json.loads((HERE/'offline_sessions'/f'{token}.json').read_text())
if record['state']!='running':raise RuntimeError('Probe session is no longer running')
log=HERE/'offline_sessions'/f'{token}.server.jsonl'
events=[json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
resources=json.loads((HERE/'static/feature_resources/runtime_20261029_103807/skills.json').read_text(encoding='utf-8'))
control=log.with_suffix('.control.jsonl')
for spell in (15303001,15304001,15306001):
    request=next(e for e in reversed(events) if e['kind']=='skill_cast_request' and e['spell_id']==spell)
    packets=build_base_branch_visuals(spell,281475032260657,request['request_flow'],resources)
    with control.open('a',encoding='utf-8') as stream:
        for packet in packets:
            stream.write(json.dumps({'action':'send_native','inner_hex':packet.hex()})+'\n')
    print(json.dumps({'entry':spell,'reply_skills':[int.from_bytes(p[12:16],'big') for p in packets]}),flush=True)
    time.sleep(3)
