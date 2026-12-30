"""Source-bound KongQueLing entry resources and exact per-phase target routes.

No separate state, cost writer, packet sender or hidden-child cast permission.
The existing Entry owner must call these hooks on proposed/authorized phases.
"""
import copy,hashlib,json,math,os,struct
from functools import lru_cache
from pathlib import Path

CORE=Path(__file__).resolve().parent
PATH=CORE/'static/shenbing/active_catalog.json'
GROUP=202663011
ROOTS={28:202663011,29:202663111,30:202663211,31:202663311,32:202664011}
POLICY='offline-original-shenbing-active-entry-v1'
GROUND_TOLERANCE_CM=60.

@lru_cache(maxsize=1)
def material():
    raw=PATH.read_bytes();data=json.loads(raw)
    if data.get('schema')!='original-shenbing-active-catalog-v1'or data.get('version')!=1:raise ValueError('Original Shenbing active catalog required')
    source=(CORE/data['source']['path']).read_bytes()
    if hashlib.sha256(source).hexdigest()!=data['source']['sha256']:raise ValueError('Original Shenbing active source changed')
    for sid,row in data['rows'].items():
        blob=bytes.fromhex(row['raw_hex'])
        if len(blob)!=0x238 or hashlib.sha256(blob).hexdigest()!=row['raw_sha256']or row['words']!=list(struct.unpack_from('<32I',blob))or row['words'][0]!=int(sid):
            raise ValueError('Original Shenbing active raw identity changed')
    return data

def owned_root(progress):
    if type(progress)is not dict or type(progress.get('rows'))is not dict:raise ValueError('Original Shenbing progress required')
    row=progress['rows'].get(13)
    if row is None:return None
    level=row.get('level')
    if type(level)is not int or not 0<=level<=32:raise ValueError('Original KongQueLing level')
    return ROOTS.get(level)

def project(profile,progress):
    """Annotate real learned root and material,never learn hidden children."""
    out=copy.deepcopy(profile);root=owned_root(progress)
    if root is None:
        out.pop('_shenbing_active',None);return out
    data=material()
    if root not in out.get('_shenbing_skills',())or root not in out.get('skills',()):
        raise ValueError('KongQueLing root must come from current saved Shenbing level')
    plan=data['routers'][str(root)]
    out['_shenbing_active']=dict(root=root,level=plan['level'],source=copy.deepcopy(data['source']),policy=POLICY)
    if type(out.get('resources'))is not dict or type(out['resources'].get('rows'))is not list:
        raise ValueError('Original profile skill resource rows required')
    used={root}|{c['skill']for calls in plan['routes'].values()for c in calls}
    original=out['resources']['rows'];index={row['id']:i for i,row in enumerate(original)}
    for sid in sorted(used):
        row=copy.deepcopy(data['rows'][str(sid)])
        if sid in index:original[index[sid]]=row
        else:original.append(row)
    return out

def entry_resources(profile):
    meta=profile.get('_shenbing_active');empty=dict(entries={},rows={})
    if not meta:return empty
    root=meta.get('root');data=material()
    if(root not in ROOTS.values()or root not in profile.get('_shenbing_skills',())or root not in profile.get('skills',())or
        meta.get('source')!=data['source']):raise ValueError('Unproved current KongQueLing active root')
    source=data['routers'][str(root)];used={root}
    used.update(c['skill']for route in source['routes'].values()for c in route)
    return dict(entries={root:dict(career=profile['id'],name='孔雀翎',mode='variant',xp=False,
        shenbing=True,policy=POLICY)},rows={sid:copy.deepcopy(data['rows'][str(sid)])for sid in used})

def route(profile,root,height):
    if type(height)not in(int,float)or not math.isfinite(height)or not 0<=height<=100000:
        raise ValueError('Fresh native KongQueLing height required')
    if root not in entry_resources(profile)['entries']:raise ValueError('KongQueLing root not currently owned')
    name='ground'if height==0 else'air'
    return name,copy.deepcopy(material()['routers'][str(root)]['routes'][name])

def _effective_height(context):
    height=context.get('native_height')
    if os.environ.get('TD_FAST_MOVEMENT')!='1':
        return height
    air=context.get('original_native_is_air')
    valid=type(height)in(int,float)and math.isfinite(height)and 0<=height<=100000
    # 实时战斗移动中 SkillFacts 地形采样（40cm 阈值 / 0.6s 周期）常返回 None，
    # 且斜坡/台阶上存在 <=60cm 微小高度差；非腾空或低空未采样时按地面路由处理。
    if air is not True:
        return 0. if (not valid or height<=GROUND_TOLERANCE_CM or context.get('native_grounded')) else height
    if not valid or height<=GROUND_TOLERANCE_CM:
        return 0.
    return height

def before_plan(controller,root,context,*,air_motion_supported=False):
    if root not in ROOTS.values():return context
    target=context.get('target')
    if type(target)is not int or target<=0 or target==controller.actor:raise ValueError('KongQueLing selected hostile target required')
    if context.get('target_is_player'):raise ValueError('Offline KongQueLing PvP is not enabled')
    height=_effective_height(context)
    name,calls=route(controller.profile,root,height)
    if name=='air'and air_motion_supported is not True:raise ValueError('Owned KongQueLing air motion not available')
    if name=='air' and os.environ.get('TD_FAST_MOVEMENT')!='1':
        # Explicit local all-stage preflight: don't charge a five-minute root
        # only to discover its original IsAir/11053 support gate is blocked.
        if not callable(getattr(controller,'check',None))or not callable(getattr(controller,'fresh_state',None)):
            raise ValueError('Original KongQueLing air support gate owner required')
        controller.check(material()['rows']['202664036'],controller.fresh_state(context['scope']),context)
    out=copy.deepcopy(context)
    out['native_height']=height
    out['shenbing_active_route']=dict(root=root,name=name,height=height,calls=calls,
        source=copy.deepcopy(material()['source']),policy=POLICY)
    return out

def prepare_plan(controller,plan,context):
    """After generic plan on cloned state, before any root cost commit."""
    root=plan['spell']
    if root not in ROOTS.values():return plan
    selected=context.get('shenbing_active_route')
    if not selected or selected['root']!=root:raise ValueError('KongQueLing route preflight required')
    expected={c['skill']:c for c in selected['calls']}
    if len(expected)!=len(selected['calls']):raise ValueError('Ambiguous KongQueLing child route')
    stages=plan['stages'];ids=[s['skill']for s in stages]
    # The self InterruptSkill stage can be gated by its original IsAir/Buff
    # predicate. All actual selected stages still retain source target mode.
    positions={c['skill']:i for i,c in enumerate(selected['calls'])}
    if(not ids or len(ids)!=len(set(ids))or any(s not in expected for s in ids)or
        [positions[s]for s in ids]!=sorted(positions[s]for s in ids)or ids[-1]!=selected['calls'][-1]['skill']):
        raise ValueError('KongQueLing selected phase differs from original route')
    out=copy.deepcopy(plan)
    for stage in out['stages']:
        call=expected[stage['skill']]
        stage['shenbing_active']=dict(root=root,target_mode=call['target_mode'],arguments=call['arguments'],
            route=selected['name'],source=selected['source'],policy=POLICY)
    out['shenbing_active']=copy.deepcopy(selected)
    return out

def phase_annotation(stage):
    """Caller copies this detached key into its issued native phase token."""
    return copy.deepcopy(stage.get('shenbing_active'))

def phase_context(controller,phase,context):
    """After original owner/scope CAS, before phase logic/damage quoting."""
    meta=phase.get('shenbing_active')
    if not meta:return context
    if(meta.get('root')!=phase['root']or meta.get('source')!=material()['source']or
        phase['root']not in entry_resources(controller.profile)['entries']):raise ValueError('Stale KongQueLing phase authority')
    source=material()['routers'][str(phase['root'])]['routes'].get(meta.get('route'),[])
    matches=[c for c in source if c['skill']==phase['skill']]
    if len(matches)!=1 or matches[0]['target_mode']!=meta.get('target_mode')or matches[0]['arguments']!=meta.get('arguments'):
        raise ValueError('KongQueLing phase differs from original typed cast')
    out=copy.deepcopy(context)
    if meta['target_mode']=='self':
        row=material()['rows'][str(phase['skill'])]
        if phase['skill']!=202664036 or any(row['words'][24:29]):raise ValueError('Only original zero-damage self InterruptSkill stage is allowed')
        out.update(target=controller.actor,target_is_player=True,target_is_boss=False,distance=0)
    elif meta['target_mode']!='selected_hostile':raise ValueError('Unknown KongQueLing original target mode')
    return out

def cooldown(root):
    if root not in ROOTS.values():return None
    return copy.deepcopy(material()['cooldowns'][str(root)])

def dispatch_request(c,mid,raw,normal):
    """Route KongQueLing single-target group/old-rank icon (e.g. 202663011) to owned rank."""
    if mid!=0x172 or type(raw)is not bytes or len(raw)<39:
        return normal(mid,raw)
    spell=int.from_bytes(raw[32:36],'big')
    if spell not in ROOTS.values():
        return normal(mid,raw)
    active=getattr(c,'active',())
    skills=active[0]if active else None
    e=getattr(skills,'entry_skills',None)
    if e is None or int.from_bytes(raw[16:24],'big')!=e.actor:
        return normal(mid,raw)
    owned=(e.profile or {}).get('_shenbing_active',{}).get('root')
    if owned not in ROOTS.values() or owned==spell or not e.handles(owned):
        return normal(mid,raw)
    flow=int.from_bytes(raw[36:38],'big')
    canonical=raw[:32]+owned.to_bytes(4,'big')+raw[36:]
    packets=normal(mid,canonical)
    if packets is not None:
        rewritten=[]
        actor_bytes=e.actor.to_bytes(8,'big')
        owned_bytes=owned.to_bytes(4,'big')
        spell_bytes=spell.to_bytes(4,'big')
        flow_bytes=flow.to_bytes(2,'big')
        for p in packets:
            if (len(p)==22 and int.from_bytes(p[4:8],'big')==0x17d
                and int.from_bytes(p[8:12],'big')==0x17d
                and p[12:16]==owned_bytes and p[16:18]==flow_bytes):
                rewritten.append(p[:12]+spell_bytes+p[16:])
            elif (len(p)>=37 and int.from_bytes(p[4:8],'big')==0x15f
                  and p[12:16]==owned_bytes and p[16:24]==actor_bytes
                  and p[32]==0 and p[33:35]==flow_bytes):
                rewritten.append(p[:12]+spell_bytes+p[16:])
            else:
                rewritten.append(p)
        packets=rewritten
    emit=getattr(skills,'emit',lambda *a,**k:None)
    emit('shenbing_active_request_routed',spell=spell,root=owned,flow=flow,policy=POLICY)
    return packets
