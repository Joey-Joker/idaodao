"""One-use debug-initiated Feique through the normal owned request path.

Not keyboard/input validation. No skill/grant/HP/resource/position edits.
The only direct Store write is an at-most-once authorization receipt BEFORE
dispatch. A normal cooldown/resource rejection still consumes that receipt.
"""
from pathlib import Path
import copy,json,math,re,struct,time
from native_inventory_store import no_duplicate_keys
from skill_protocol import decode_cast_request

SPELL=17104001
SCHEMA='one-use-local-dungeon-feique-cast'
AUTH_FILE='dungeon_feique_cast_authorizations.json'
# Complete owned9c88 request1793529183.1402826. The eight opaque transport
# header bytes are retained; this in-process Coordinator call has no socket
# transport counter. Body sequence0,target0/raw33,level-direction and empty
# interaction vector are exactly the observed original request schema.
ORIGINAL_REQUEST=bytes.fromhex('0000003900000172000000000000173d00010000034fa03300000172000000000104fc8100020033bfc90fdb3c1fd8000002b3cabdba28dd00')
SOURCE='offline_sessions/9c88a10d99ca4113a3dc642401446bd2.server.jsonl:1793529183.1402826'

def _uuid(v):return type(v)is str and re.fullmatch('[0-9a-f]{32}',v)is not None

def build_feique_request(actor,target,flow,direction):
    """Fixed captured17104001 only; no raw packet/skill/coordinate input."""
    if (type(actor)is not int or not 0<actor<2**64 or (actor>>48)&15!=1 or
        type(target)is not int or not 0<target<2**64 or (target>>48)&15!=2 or
        type(flow)is not int or not 1<=flow<=65535 or type(direction)not in(int,float) or
        not math.isfinite(direction) or abs(direction)>math.pi+1e-6):raise ValueError('Invalid fixed Feique request identity/flow/direction')
    frame=bytearray(ORIGINAL_REQUEST)
    struct.pack_into('>Q',frame,16,actor);struct.pack_into('>H',frame,36,flow)
    struct.pack_into('>f',frame,40,direction);struct.pack_into('>Q',frame,48,target)
    result=bytes(frame);req=decode_cast_request(result)
    if (req['sequence_id'],req['spell_id'],req['target_type'],req['target_raw'],req['interact_positions'])!=(0,SPELL,0,'33',[]):
        raise ValueError('Captured fixed Feique schema mismatch')
    return result

def fresh_flow(runtime,skills):
    """Prefer the high end, avoiding existing flows without mutating any seen."""
    used=set()
    for rows in (runtime.casts,getattr(skills,'seen',{}),getattr(getattr(skills,'wudu_advanced',None),'_seen',{}),
                 getattr(getattr(skills,'entry_skills',None),'seen',{})):
        for key in rows:
            if isinstance(key,tuple) and len(key)>=2 and type(key[1])is int:used.add(key[1])
    for row in getattr(skills,'pending',()):
        if isinstance(row,(tuple,list)) and len(row)>3 and type(row[3])is int:used.add(row[3])
    for flow in range(65535,0,-1):
        if flow not in used:return flow
    raise ValueError('没有未使用的施法序号')

def cast(runtime,command,*,wall_clock=time.time):
    r=runtime;ctx=r.context;b=r.boss;profile=r.c.profile;skills=r.c.active[0]
    from native_dungeon_runtime import actor_id
    required={'instance','boss_actor','boss_id','grant_id'}
    allowed=required|{'action','command_id','owner_lease','nonce','actor','scene','revision'}
    if type(command)is not dict or not required<=set(command) or not set(command)<=allowed:raise ValueError('固定飞雀调试指令格式无效')
    if ('action'in command and command['action']!='cast') or ('command_id'in command and not _uuid(command['command_id'])):raise ValueError('固定飞雀调试指令格式无效')
    if (not r.active() or not ctx or ctx['phase']!='active' or not b or b['hp'][0]<=0 or
        r.store.state.powers[0][0]<=0 or not _uuid(r.scene) or
        ctx.get('session')!=getattr(r.c,'session_nonce',None) or
        not 0<=r.index<len(r.rows) or r.rows[r.index]['boss_id']!=b['row']['boss_id']):raise ValueError('当前没有存活且就绪的首领/角色')
    if ((getattr(r.c,'role',None)or{}).get('actor_id')!=r.mall.actor or
        profile.get('id')!=5 or SPELL not in profile.get('skills',()) or
        getattr(skills,'actor',None)!=r.mall.actor or SPELL not in getattr(skills,'spells',()) or
        getattr(skills,'wudu_advanced',None)is None or not callable(getattr(r.c,'handle_request',None))):raise ValueError('需要已学习飞雀的当前五毒角色')
    if b['actor']!=actor_id(ctx['id'],b['row']['boss_id']) or b['hp'][1]!=b['row']['max_hp']:raise ValueError('当前首领原始身份或血量上限不符')
    expected=dict(actor=r.mall.actor,map_id=ctx['map_id'],boss_id=b['row']['boss_id'],boss_actor=b['actor'],instance=ctx['id'],scene=r.scene)
    if (command['instance']!=str(ctx['id']) or command['boss_actor']!=str(b['actor']) or
        type(command['boss_id'])is not int or command['boss_id']!=expected['boss_id'] or
        ('actor'in command and command['actor']!=str(r.mall.actor)) or ('scene'in command and command['scene']!=r.scene) or
        ('nonce'in command and command['nonce']!=getattr(r.c,'session_nonce',None))):raise ValueError('当前角色/场景/首领已变化')
    grant_id=command['grant_id']
    if not _uuid(grant_id):raise ValueError('需要明确的一次性飞雀调试授权')
    path=Path(r.store.path).parent/AUTH_FILE
    try:
        with path.open('rb') as source:raw=source.read(32769)
        if len(raw)>32768:raise ValueError('授权过长')
        data=json.loads(raw,object_pairs_hook=no_duplicate_keys)
    except (OSError,ValueError,UnicodeError) as error:raise ValueError('没有有效的本次飞雀调试授权') from error
    if (type(data)is not dict or set(data)!={'schema','grants'} or data.get('schema')!=SCHEMA or
        type(data.get('grants'))is not list or len(data['grants'])>128 or any(type(g)is not dict for g in data['grants'])):raise ValueError('飞雀调试授权格式无效')
    matches=[g for g in data['grants'] if g.get('id')==grant_id]
    if len(matches)!=1:raise ValueError('没有唯一的本次飞雀调试授权')
    grant=matches[0];now=wall_clock()
    if (set(grant)!=set(expected)|{'id','expires'} or
        any(type(grant.get(k))is not type(v) or grant[k]!=v for k,v in expected.items()) or
        type(now)not in(int,float) or not math.isfinite(now) or type(grant.get('expires'))not in(int,float) or
        not math.isfinite(grant['expires']) or not now<=grant['expires']<=now+600):raise ValueError('飞雀调试授权已过期或不属于当前场景/首领')
    key='dungeon-feique-cast.'+grant_id
    if key in r.store.state.gm_history:raise ValueError('本次飞雀调试授权已使用')
    if len(r.store.state.gm_history)>=4096:raise ValueError('一次性调试回执已满')
    scope=(r.instance,r.scene,r.index,b['actor'],b['hp'],id(profile),id(skills));nonce=r.c.session_nonce
    def ready():
        current=r.context
        if (not r.active() or not current or current['phase']!='active' or r.boss is not b or
            (r.instance,r.scene,r.index,b['actor'],b['hp'],id(r.c.profile),id(r.c.active[0]))!=scope or
            current.get('session')!=nonce or r.c.session_nonce!=nonce or
            (getattr(r.c,'role',None)or{}).get('actor_id')!=r.mall.actor or
            r.c.profile.get('id')!=5 or SPELL not in r.c.profile.get('skills',()) or
            r.store.state.powers[0][0]<=0 or current['hp'].get(str(b['actor']))!=list(b['hp'])):raise ValueError('飞雀调试所属角色/首领已变化')
        if r.intros and r.intros.blocked(b['row']['boss_id']):raise ValueError('请等首领登场镜头结束')
        sample=r._sample()
        if sample is None:raise ValueError('缺少新鲜原生位置样本')
        p=sample[0];target=b['physical'];step=b.get('step')
        if step:
            ratio=max(0.,min(1.,(r.clock()-step['begin'])/(step['end_at']-step['begin'])))
            target=tuple(step['start'][i]+(step['end'][i]-step['start'][i])*ratio for i in range(3))+(step['start'][3],)
        if p[3]!=target[3] or math.dist(p[:3],target[:3])>3000:raise ValueError('角色不在飞雀合法同层30米范围')
        return p,target
    position,target_position=ready();flow=fresh_flow(r,skills)
    packet=build_feique_request(r.mall.actor,b['actor'],flow,math.atan2(target_position[1]-position[1],target_position[0]-position[0]))
    proposed=copy.deepcopy(r.store.state)
    proposed.gm_history[key]=dict(command=dict(action=SCHEMA,grant_id=grant_id,spell_id=SPELL,request_flow=flow,**expected),
        result=dict(reserved=True,debug_initiated=True,keyboard_validation=False,normal_combat_validation=False,
                    normal_skill_pipeline=True,timestamp=int(now),request_source=SOURCE))
    # Do not mix the authorization receipt with manually edited combat pools.
    # Failed persistence makes no request. After persistence any downstream
    # rejection/error is one-use too: never retry a possibly accepted cast.
    r._commit(proposed)
    ready()
    r.emit('dungeon_debug_feique_cast_dispatched',grant_id=grant_id,request_flow=flow,spell_id=SPELL,
        debug_initiated=True,keyboard_validation=False,normal_skill_pipeline=True,**expected)
    reply=r.c.handle_request(0x172,packet)
    if type(reply)not in(list,tuple) or any(type(p)is not bytes for p in reply):raise ValueError('普通施法流程未返回有效回复')
    last=skills.wudu_advanced.last_result or{}
    accepted=(last.get('accepted')is True and last.get('spell')==SPELL and last.get('flow')==flow)
    r.emit('dungeon_debug_feique_cast_result',grant_id=grant_id,request_flow=flow,spell_id=SPELL,
        accepted=accepted,debug_initiated=True,keyboard_validation=False,normal_skill_pipeline=True,**expected)
    return [*reply,*r._notice('一次性飞雀调试请求已进入普通施法流程；该测试由调试入口发起。')]
