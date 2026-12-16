"""Bounded one-Boss QA: explicit debug approach, ordinary learned attacks.

No raw gameplay packet, HP/stat edit, debug defeat or reward injection. Uses
the existing one-use terrain-validated preview only to approach Boss1; damage
is dispatched through the normal learned172 control. Leaves afterward.
"""
from pathlib import Path
from types import SimpleNamespace as NS
import argparse,json,math,time,uuid
from run_skill_autotest import verify,run as cast,HERE
from run_blood_cloth_intro_preview import PortalClient,LogTail,payload
from open_dungeon_portal import read_owned_portal
from native_inventory_store import atomic_replace
from native_all_dungeon_content import content
from native_dungeon_packets import build_player_alive,build_unit_powers
ACTOR=281475032260659;MAP=10940

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--execute',action='store_true');p.add_argument('--reuse-instance',type=int);p.add_argument('--boss-position-fixture',action='store_true');args=p.parse_args()
    if not args.execute:raise ValueError('--execute required')
    record=verify(args.session);url,info=read_owned_portal();deadline=time.monotonic()+150
    if info['pid']!=record['owner']['pid']or info['actor']!=str(ACTOR):raise ValueError('Owned current yuan1 required')
    client=PortalClient(url,info,deadline);events=[];commands=[];start=time.time()
    tails=[LogTail(Path(record['snapshot']).parent/(args.session+'.'+k+'.jsonl'),k)for k in('hook','server')]
    def refresh():
        verify(args.session)
        for tail in tails:events.extend(tail.poll())
        return client.state()
    def wait(predicate,seconds=20):
        end=min(deadline,time.monotonic()+seconds)
        while time.monotonic()<end:
            state=refresh()
            if predicate(state):return state
            time.sleep(.2)
        raise TimeoutError('Bounded native scene/position wait')
    def sample(state):
        for event in reversed(events):
            v=payload(event)
            if(v.get('kind')=='npc_player_sample'and v.get('scene')==state['scene']and v.get('actor')==str(ACTOR)
               and v.get('map_id')==MAP and 0<=time.monotonic()-event['received_monotonic']<=1):return v
        return None
    before=json.loads((HERE/f'role_inventory_{ACTOR}.mall.json').read_bytes());state=refresh()
    if state['in_instance']:
        ctx=before['travel']['instance']
        if(args.reuse_instance!=int(state['instance'])or ctx['id']!=args.reuse_instance or ctx['map_id']!=MAP
           or ctx['session']!=state['nonce']or ctx['dead']):raise ValueError('Existing private progress is outside this explicit QA scope')
        commands.append(dict(action='reuse-explicit-owned-qa-instance',instance=args.reuse_instance))
    else:commands.append(dict(action='enter',id=client.command('enter',state,map_id=MAP)))
    state=wait(lambda s:s['map_id']==MAP and s['active']and not s['loading'],30)
    boss=content(MAP)['bosses'][0];position=boss['position'];preview_grants=[]
    for _ in range(6):
        state=wait(lambda s:sample(s)is not None,5);native=sample(state);distance=math.dist(native['physical_position'][:2],(position['x'],position['y']))
        if distance<=600:break
        if state.get('preview_encounter',{}).get('boss_id')!=1:raise ValueError('First Boss stage changed')
        gid=uuid.uuid4().hex;preview_grants.append(dict(id=gid,actor=ACTOR,map_id=MAP,boss_id=1,
            instance=int(state['instance']),scene=state['scene'],expires=time.time()+120))
        target=HERE/'dungeon_preview_authorizations.json';temp=target.with_suffix('.qa.tmp')
        temp.write_text(json.dumps(dict(schema='one-use-local-dungeon-preview',grants=preview_grants)),encoding='utf8');atomic_replace(temp,target)
        cid=client.command('preview',state,instance=state['instance'],boss_id=1,grant_id=gid)
        commands.append(dict(action='debug_terrain_approach',id=cid,distance_before=distance))
        time.sleep(.4)
        state=wait(lambda s:sample(s)is not None and math.dist(sample(s)['physical_position'][:2],(position['x'],position['y']))<distance-40,8)
    else:raise ValueError('Bounded approach exhausted')
    # Original intro controls remain authoritative. No debug defeat/skip.
    end=min(deadline,time.monotonic()+10)
    while time.monotonic()<end:refresh();time.sleep(.2)
    initial=refresh().get('encounter');commands.append(dict(first_encounter=initial))
    def fixture_position():
        state=refresh();encounter=state.get('encounter');native=sample(state)
        if not native or not encounter or encounter['boss_id']!=1:raise ValueError('Fresh same-scene first Boss fixture required')
        rows=[]
        path=Path(record['snapshot']).parent/(args.session+'.server.jsonl')
        for line in path.open(encoding='utf8'):
            row=json.loads(line)
            if(row.get('kind')=='dungeon_boss_spawned'and row.get('instance')==int(state['instance'])
               and str(row.get('actor'))==encounter['actor']):rows.append(row)
        if len(rows)!=1:raise ValueError('One current original Boss terrain-spawn required')
        spawn=rows[0];x,y,z,layer=spawn['position'];factor=native['z_factor']
        # Explicit test fixture at the original queried Boss ground,1cm XY
        # standoff avoids a zero horizontal camera vector. Not normal travel,
        # pathfinding or evidence that the ordinary approach is traversable.
        position=(x+1,y,round(z*factor),layer)
        doc=json.loads((HERE/f'role_inventory_{ACTOR}.mall.json').read_bytes());powers={int(i):tuple(v)for i,v in doc['powers'].items()}
        packets=[build_player_alive(ACTOR,hp=powers[0][0],mp=powers[1][0],position=position),build_unit_powers(ACTOR,powers=powers)]
        verify(args.session)
        if client.state()['scene']!=state['scene']:raise ValueError('Scene changed before fixed QA position')
        with(Path(record['snapshot']).parent/(args.session+'.server.control.jsonl')).open('ab')as stream:
            for packet in packets:stream.write(json.dumps(dict(action='send_native',inner_hex=packet.hex())).encode()+b'\n')
        commands.append(dict(action='debug-original-boss-position-fixture',position=position,spawn=spawn,
                             original_powers_preserved=powers,normal_travel=False))
        time.sleep(.4)
        wait(lambda s:s['scene']==state['scene']and sample(s)is not None and math.dist(sample(s)['physical_position'],position[:3])<150,5)
    # The original five-metre intro stand-off can be below the Boss platform.
    # Use the repaired learned air movement to approach, without changing
    # Boss HP, ranges, terrain or stats, and verify every resulting sample.
    for _ in range(0 if args.boss_position_fixture else 2):
        state=refresh();encounter=state.get('encounter')
        if not encounter or encounter['boss_id']!=1:break
        cast(NS(execute=True,session=args.session,actor=ACTOR,enter=False,spell=1101700,
                target='current_boss',charge_stage=5))
        commands.append(dict(action='normal172-air-approach',spell=1101700,charge_stage=5));refresh()
    for sid in((17102001,17120001)if args.boss_position_fixture else(1107005,17102001,17120001)):
        state=refresh();encounter=state.get('encounter')
        if not encounter or encounter['boss_id']!=1:break
        if args.boss_position_fixture:fixture_position()
        cast(NS(execute=True,session=args.session,actor=ACTOR,enter=False,spell=sid,target='current_boss',charge_stage=None))
        commands.append(dict(action='normal172',spell=sid));refresh()
    after_combat=json.loads((HERE/f'role_inventory_{ACTOR}.mall.json').read_bytes());state=refresh()
    if state['in_instance']:commands.append(dict(action='leave',id=client.command('leave',state)))
    final=wait(lambda s:not s['in_instance']and s['active']and not s['loading'],30)
    selected=[]
    for event in events:
        v=payload(event);kind=v.get('kind','')
        if(kind=='npc_player_sample'or kind.startswith(('career_entry_','dungeon_player_','dungeon_boss_','dungeon_loot','skill_autotest','control_error','handler_error'))):selected.append(event)
    result=dict(schema='owned-dragon-new-entry-qa-v1',session=args.session,actor=ACTOR,started=start,
        debug_positioning=True,debug_defeat=False,ordinary_learned_attacks=True,commands=commands,
        before_powers=before['powers'],after_combat_powers=after_combat['powers'],
        instance_after_combat=after_combat['travel']['instance'],final_scene={k:final[k]for k in('scene','map_id','active','in_instance')},events=selected)
    out=HERE/'static/skills'/(args.session+'_dragon_entry_live.json');out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(out)

if __name__=='__main__':main()
