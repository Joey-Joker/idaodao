"""Bounded one-use normal C2S test for the current owned local session.

Existing character only; no raw packet/input or Store/stat edits. --execute
is required. Evidence retains fresh native samples separately from issuance.
"""
from pathlib import Path
import argparse,hashlib,json,time,uuid
import offline_prototype as owned
from native_skill_test_control import SCHEMA,AUTH_FILE
from run_blood_cloth_intro_preview import LogTail,payload
from native_inventory_store import atomic_replace,no_duplicate_keys
HERE=Path(__file__).resolve().parent

def verify(token):
    path=owned.RUNS/(token+'.json');record=owned.load_record(path)
    if record.get('token')!=token or record.get('state')!='running':raise ValueError('Current owned running session required')
    for field in('owner','game'):
        handle=owned.owned_handle(record[field])
        if not handle:raise ValueError('Owned process exited or creation identity changed')
        owned.close(handle)
    return record

def run(args):
    if not args.execute:raise ValueError('Explicit --execute required')
    if args.enter:raise ValueError('Use startup native auto-selection; synthetic320 is disabled after a native crash')
    if len(args.session)!=32 or any(x not in'0123456789abcdef'for x in args.session):raise ValueError('Exact session token required')
    record=verify(args.session);roles=json.loads((HERE/'offline_roles.json').read_bytes())['roles']
    matches=[r for r in roles if r['actor_id']==args.actor]
    if len(matches)!=1:raise ValueError('Existing unique actor required')
    role=matches[0];request_id=uuid.uuid4().hex;entry=dict(operation='enter'if args.enter else'cast')
    if not args.enter:
        from open_dungeon_portal import read_owned_portal,check_portal_lease
        url,info=read_owned_portal();state=check_portal_lease(url,info)
        if info['pid']!=record['owner']['pid']or state['actor']!=str(args.actor):raise ValueError('Portal current actor/session mismatch')
        entry.update(spell=args.spell,target=args.target,scene=state['scene'],instance=str(state.get('instance')or 0))
        if getattr(args,'charge_stage',None)is not None:entry['charge_stage']=args.charge_stage
    path=Path(record['snapshot']).parent/AUTH_FILE;requests={}
    if path.exists():
        raw=path.read_bytes()
        if len(raw)>65536:raise ValueError('Previous grant too large')
        previous=json.loads(raw,object_pairs_hook=no_duplicate_keys)
        if previous.get('session')==args.session and previous.get('actor')==args.actor:requests=previous['requests']
    if len(requests)>=256:raise ValueError('One-session request bound reached')
    requests[request_id]=entry
    grant=dict(schema=SCHEMA,session=args.session,actor=args.actor,career=role['career'],level=role['level'],expires=time.time()+120,requests=requests)
    raw=json.dumps(grant,ensure_ascii=False,sort_keys=True).encode()
    if len(raw)>65536:raise ValueError('Grant exceeds fixed bound')
    temporary=path.with_suffix('.'+request_id+'.tmp');temporary.write_bytes(raw);atomic_replace(temporary,path)
    paths={s:owned.RUNS/(args.session+'.'+s+'.jsonl')for s in('server','hook')}
    tails=[LogTail(path,s)for s,path in paths.items()];events=[]
    command=dict(action='skill_autotest',request_id=request_id,session=args.session)
    verify(args.session)
    with(owned.RUNS/(args.session+'.server.control.jsonl')).open('ab')as stream:stream.write(json.dumps(command).encode()+b'\n')
    deadline=time.monotonic()+25;response=None;after=None
    while time.monotonic()<deadline:
        verify(args.session)
        for tail in tails:
            for row in tail.poll():
                p=payload(row)
                if p.get('request_id')==request_id or p.get('kind')in('npc_player_sample','career_entry_phase_committed','career_motion_issued','dungeon_player_hit','offline_mana_restored','handler_error','control_error','offline_common_readiness_granted'):
                    events.append(row)
                if p.get('request_id')==request_id and p.get('kind')=='skill_autotest_response':response=row;after=time.monotonic()+5
                if p.get('kind')=='control_error':raise ValueError('Server control rejected: '+str(p))
        if after and time.monotonic()>=after:break
        time.sleep(.2)
    report=dict(schema='owned-normal-skill-autotest-evidence-v1',session=args.session,actor=args.actor,
        request_id=request_id,request=entry,synthetic_c2s=True,keyboard_validation=False,
        response_observed=response is not None,source_offsets={t.source:[t.initial_offset,t.offset]for t in tails},events=events)
    target=HERE/'static/skills'/(args.session+'_'+request_id+'_live.json');target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(report=str(target),response_observed=response is not None,request_id=request_id,events=len(events)),ensure_ascii=False))
    if response is None:raise ValueError('No owned normal response within bounded test')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--actor',type=int,default=281475032260659)
    g=p.add_mutually_exclusive_group(required=True);g.add_argument('--enter',action='store_true');g.add_argument('--spell',type=int)
    p.add_argument('--target',choices=('self','current_boss'),default='self');p.add_argument('--execute',action='store_true')
    p.add_argument('--charge-stage',type=int,choices=range(1,6))
    run(p.parse_args())
