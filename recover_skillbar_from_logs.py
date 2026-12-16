"""Recover one role's last complete drag-save request from owned local logs.

Never overwrites an existing complete shortcut save. This repairs the old
server's ignored33F data once; future requests persist normally in Skills.
"""
import argparse,json,hashlib
from pathlib import Path
import offline_prototype as owned
from native_skillbar_store import SkillbarStore
from skillbar_protocol import decode_config_payload
from skill_protocol import request_body

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--actor',type=int,required=True);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    roles=json.loads((owned.HERE/'offline_roles.json').read_text(encoding='utf8'))['roles']
    role=next((r for r in roles if r['actor_id']==args.actor),None)
    if role is None:raise ValueError('Existing role required')
    store=SkillbarStore(owned.HERE,args.actor,role['career'])
    if store.path.exists():print('Complete shortcut save already exists; left unchanged');return
    latest=None
    for path in owned.session_paths():
        record=owned.load_record(path)
        if record.get('game_sha256')!=owned.EXPECTED_EXE:continue
        log=path.with_suffix('.server.jsonl')
        if not log.exists():continue
        with log.open(encoding='utf8') as stream:
            for line in stream:
                try:
                    event=json.loads(line)
                    if event.get('kind')!='request' or event.get('mid')!=0x33f or event.get('truncated'):continue
                    inner=bytes.fromhex(event['hex']);raw=request_body(0x33f,inner)
                    if int.from_bytes(inner[16:24],'big')!=args.actor:continue
                    parsed=decode_config_payload(raw)
                    if not any(init for init,_ in parsed['bars']) or not parsed['key_count']:continue
                    if latest is None or event['time']>latest[0]:latest=(event['time'],raw,path.stem,parsed)
                except (ValueError,KeyError,TypeError):continue
    if latest is None:print('No complete role-owned33F request found');return
    timestamp,raw,session,parsed=latest
    report=dict(actor=args.actor,career=role['career'],source_session=session,source_time=timestamp,
        payload_sha256=hashlib.sha256(raw).hexdigest(),bars=[dict(initialized=init,slots=[list(s) for s in slots]) for init,slots in parsed['bars']],applied=args.apply)
    if args.apply:
        store.save(raw)
        (owned.HERE/f'role_skillbar_{args.actor}.recovery.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
