"""Explicitly bounded same-actor common-skill sequence; no UI/Store edits."""
from pathlib import Path
import argparse,json,time,uuid
from run_skill_autotest import verify,HERE
from native_skill_test_control import AUTH_FILE,SCHEMA
from native_inventory_store import atomic_replace
from run_blood_cloth_intro_preview import LogTail,payload
from open_dungeon_portal import read_owned_portal,check_portal_lease

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
    if not a.execute:raise ValueError('--execute required')
    record=verify(a.session);url,info=read_owned_portal();s=check_portal_lease(url,info)
    if s['actor']!='281475032260659'or info['pid']!=record['owner']['pid']:raise ValueError('Fixed existing yuan1 scene required')
    role=next(r for r in json.loads((HERE/'offline_roles.json').read_bytes())['roles']if r['actor_id']==int(s['actor']))
    roots=[1101700,1101700];ids=[uuid.uuid4().hex for _ in roots]
    requests={rid:dict(operation='cast',spell=root,target='self',scene=s['scene'],instance=str(s.get('instance')or 0))for rid,root in zip(ids,roots)}
    path=Path(record['snapshot']).parent/AUTH_FILE
    if path.exists():
        previous=json.loads(path.read_bytes())
        if previous.get('session')==a.session and previous.get('actor')==int(s['actor']):requests={**previous['requests'],**requests}
    raw=json.dumps(dict(schema=SCHEMA,session=a.session,actor=int(s['actor']),career=role['career'],level=role['level'],
        expires=time.time()+120,requests=requests)).encode();temporary=path.with_suffix('.'+ids[0]+'.tmp');temporary.write_bytes(raw);atomic_replace(temporary,path)
    tails=[LogTail(path.parent/(a.session+'.'+k+'.jsonl'),k)for k in('server','hook')];events=[]
    for rid in ids:
        verify(a.session)
        with(path.parent/(a.session+'.server.control.jsonl')).open('ab')as f:f.write(json.dumps(dict(action='skill_autotest',request_id=rid,session=a.session)).encode()+b'\n')
        time.sleep(1.1)
    end=time.monotonic()+5
    while time.monotonic()<end:
        verify(a.session)
        for tail in tails:events.extend(tail.poll())
        time.sleep(.2)
    selected=[]
    for event in events:
        v=payload(event)
        if v.get('request_id')in ids or v.get('kind')in('npc_player_sample','career_motion_issued','career_entry_rejected','career_entry_phase_committed','career_entry_cost_committed','handler_error','control_error','offline_mana_restored'):selected.append(event)
    out=HERE/'static/skills'/(a.session+'_'+ids[0]+'_sequence_live.json')
    out.write_text(json.dumps(dict(schema='owned-normal-skill-sequence-v1',session=a.session,request_ids=ids,roots=roots,
        synthetic_c2s=True,keyboard_validation=False,events=selected),ensure_ascii=False,indent=2),encoding='utf8')
    print(out)
if __name__=='__main__':main()
