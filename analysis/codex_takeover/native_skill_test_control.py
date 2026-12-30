"""One-use owned protocol self-tests, dispatched on the socket owner thread.

Only a currently learned normal skill may be chosen. Native role selection
must run through the client's original AutoSelectCharacter path; a synthetic
320 does not establish its local context and is explicitly rejected.
One fixed local grant permits one cast. No raw packet, code, arbitrary path, level/stat/HP edit
or UI input is accepted. This is synthetic C2S testing, never keyboard proof.
"""
from pathlib import Path
import json,math,re,struct,time
from native_inventory_store import no_duplicate_keys
from skill_protocol import decode_cast_request

SCHEMA='owned-offline-skill-test-v1';AUTH_FILE='skill_autotest_authorizations.json'
MAX_GRANTS=256;MAX_BYTES=65536

def uuid(value):return type(value)is str and re.fullmatch('[0-9a-f]{32}',value)is not None

def frame(mid,actor,body):return struct.pack('>IIQQI',28+len(body),mid,0,actor,mid)+body


def intrinsic_roll_row(skills,profile,sid):
    """QA an existing source-qualified HS route;never learn/grant a root."""
    from native_common_skills import HS_DIRECTIONS,hs_direction_rows
    if sid not in HS_DIRECTIONS:return None
    controller=getattr(skills,'entry_skills',None)
    original=hs_direction_rows(profile)
    meta=controller.data['entries'].get(sid,{})if controller else{}
    if(sid not in original or controller is None or not controller.handles(sid)
       or controller.actor!=skills.actor or meta.get('intrinsic')is not True or meta.get('common')is not True):
        raise ValueError('Source-qualified intrinsic roll authority unavailable')
    row=controller.row(sid)
    if(row['words'][15]&0xffffff!=256 or row['group_at8']!=sid or row['byte_at28']!=1
       or row['raw_sha256']!=original[sid]['raw_sha256']):
        raise ValueError('Original intrinsic roll definition changed')
    return row

def dispatch(server,session,command,*,clock=time.time):
    if (type(command)is not dict or set(command)!={'action','request_id','session'}or
        command['action']!='skill_autotest'or not uuid(command['request_id'])or not uuid(command['session'])):
        raise ValueError('Exact owned skill-test command required')
    token=command['session'];name=Path(server.log_path).name
    if name!=token+'.server.jsonl':raise ValueError('Skill test belongs to another server session')
    if session is None or getattr(session,'closed',False):raise ValueError('No current native replay session')
    matches=[c for c in session.handlers if hasattr(c,'roles')and hasattr(c,'active')and hasattr(c,'session_nonce')]
    if len(matches)!=1:raise ValueError('One owned career coordinator required')
    c=matches[0];path=Path(server.candidate).resolve().parent/AUTH_FILE
    with path.open('rb')as stream:raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('Skill test grant size limit')
    grant=json.loads(raw,object_pairs_hook=no_duplicate_keys)
    if (type(grant)is not dict or set(grant)!={'schema','session','actor','career','level','expires','requests'}or
        grant['schema']!=SCHEMA or grant['session']!=token or type(grant['actor'])is not int or
        not 0<grant['actor']<2**64 or (grant['actor']>>48)&15!=1 or type(grant['career'])is not int or
        not 0<=grant['career']<14 or type(grant['level'])is not int or not 1<=grant['level']<=200 or
        type(grant['expires'])not in(int,float)or not math.isfinite(grant['expires'])):
        raise ValueError('Invalid fixed skill test grant')
    now=clock()
    if type(now)not in(int,float)or not math.isfinite(now)or not now<=grant['expires']<=now+900:
        raise ValueError('Skill test grant expired or exceeds fifteen minutes')
    rows=grant['requests'];rid=command['request_id']
    if type(rows)is not dict or not 1<=len(rows)<=MAX_GRANTS or any(not uuid(k)or type(v)is not dict for k,v in rows.items()):
        raise ValueError('Skill test request grant bounds')
    entry=rows.get(rid)
    if entry is None:raise ValueError('No exact one-use skill-test grant')
    used=getattr(server,'_skill_test_used',set())
    if rid in used:raise ValueError('Skill-test grant already consumed')
    if len(used)>=MAX_GRANTS:raise ValueError('Skill-test receipt bound')
    roles=[r for r in c.roles.roles if r['actor_id']==grant['actor']]
    if len(roles)!=1:raise ValueError('Skill-test actor is not an existing local role')
    role=roles[0]
    if role['career']!=grant['career']or role['level']!=grant['level']:raise ValueError('Skill-test career/level changed')
    operation=entry.get('operation')
    if operation=='enter':
        raise ValueError('Use original client native AutoSelectCharacter0; synthetic320 lacks local role-selection context')
    elif operation=='cast':
        if set(entry)-{'charge_stage'}!={'operation','spell','target','scene','instance'}or not uuid(entry['scene']):
            raise ValueError('Exact learned skill-test scope required')
        sid=entry['spell']
        if type(sid)is not int or not 0<sid<2**31 or entry['target']not in('self','current_boss'):
            raise ValueError('Fixed normal skill/target required')
        if (c.role is None or c.role['actor_id']!=role['actor_id']or not c.scene_ready or
            c.npcs.scene!=entry['scene']or len(c.active)<3 or c.active[2].store.state.powers[0][0]<=0 or
            c.active[2].store.state.travel.get('pending')is not None):raise ValueError('Owned living scene not ready')
        skills=c.active[0];allowed=(set(c.profile['skills'])|set(c.profile.get('_offline_learning',{}).get('intrinsic_ids',()))
                                  |set(getattr(skills,'jump_ids',())))
        roll_row=intrinsic_roll_row(skills,c.profile,sid)
        if roll_row is not None:
            if entry['target']!='self':raise ValueError('Original intrinsic roll test requires self target')
            allowed.add(sid)
        # The native client emits this control leaf only after its own run
        # producer. QA may exercise that exact existing authority,not learn it.
        cleanup=False
        if sid==1105002:
            from native_jump_cleanup import can_cleanup
            controller=getattr(skills,'entry_skills',None)
            if controller is not None and callable(controller.authority)and controller.handles(sid):
                context=controller.authority('snapshot',dict(spell=sid,flow=0,target=0,observe_only=True))
                cleanup=can_cleanup(controller,context)
            if not cleanup or entry['target']!='self':raise ValueError('Native jump cleanup lacks its current producer')
        if (sid not in allowed and not cleanup)or sid not in skills.spells:raise ValueError('Skill not currently learned or intrinsic')
        row=next((r for r in skills.resources['rows']if r['id']==sid),None)
        if roll_row is not None:row=roll_row
        if cleanup:row=controller.row(sid)
        if row is None or(row['words'][15]>>16)&255:raise ValueError('Passive/unknown skill is not an active self-test')
        ctx=c.active[2].store.state.travel.get('instance');instance=ctx['id']if ctx else 0
        if type(entry['instance'])is not str or entry['instance']!=str(instance):raise ValueError('Skill-test instance changed')
        dungeon=c.dungeon;sample=None;target=0
        if ctx:
            if not dungeon or not dungeon.active()or ctx.get('session')!=c.session_nonce:raise ValueError('Owned dungeon unavailable')
            sample=dungeon._sample()
            if entry['target']=='current_boss':
                boss=dungeon.boss
                if not boss or boss['hp'][0]<=0 or dungeon.intros and dungeon.intros.blocked(boss['row']['boss_id']):
                    raise ValueError('Current living Boss not ready')
                target=boss['actor']
        else:
            if entry['target']!='self':raise ValueError('No private Boss in current public scene')
            world=getattr(c,'world_mobs',None)
            sample=world._sample()if world and world.active()else None
            if sample is None and dungeon and dungeon.terrain:
                sample=dungeon.terrain.player_sample(c.npcs.scene,role['actor_id'],c.npcs.map_id)
        if sample is None:raise ValueError('Fresh native position required')
        physical=sample[0]if isinstance(sample,tuple)else tuple(sample['physical_position'])+(sample['position'][3],)
        direction=0.
        if target:direction=math.atan2(dungeon.boss['physical'][1]-physical[1],dungeon.boss['physical'][0]-physical[0])
        from native_dungeon_debug_cast import fresh_flow
        if dungeon is None:
            from types import SimpleNamespace
            dungeon=SimpleNamespace(casts={})
        flow=fresh_flow(dungeon,skills)
        sequence=0
        if 'charge_stage'in entry:
            stage=entry['charge_stage'];controller=getattr(skills,'entry_skills',None)
            if sid!=1101700 or type(stage)is not int or not 1<=stage<=5 or controller is None:
                raise ValueError('Only the original five declared accumulation stages may be tested')
            children=controller.row(sid)['subSkills']['values']
            if len(children)!=5:raise ValueError('Original accumulation topology changed')
            sequence=children[stage-1]
        selector,raw=(3,b'')if roll_row is not None else(0,b'\x33')
        body=struct.pack('>IIHB',sequence,sid,flow,selector)+raw+struct.pack('>ffQB',direction,0.,target,0)
        packet=frame(0x172,role['actor_id'],body);mid=0x172
        if decode_cast_request(packet)['spell_id']!=sid:raise ValueError('Normal skill request encoding failed')
    else:raise ValueError('Only existing role entry and normal skill tests are supported')
    # Mark before invoking real handlers. A downstream rejection/failure is
    # still one attempt; never replay a possibly accepted movement or cast.
    server._skill_test_used=used|{rid}
    server.emit('skill_autotest_dispatched',request_id=rid,operation=operation,actor=role['actor_id'],
        spell=entry.get('spell'),typed_request_hex=packet.hex(),synthetic_c2s=True,keyboard_validation=False)
    result=c.handle_request(mid,packet)
    if type(result)not in(list,tuple)or any(type(p)is not bytes for p in result):raise ValueError('Invalid normal handler self-test response')
    server.emit('skill_autotest_response',request_id=rid,operation=operation,count=len(result),
        opcodes=[int.from_bytes(p[4:8],'big')for p in result])
    return result
