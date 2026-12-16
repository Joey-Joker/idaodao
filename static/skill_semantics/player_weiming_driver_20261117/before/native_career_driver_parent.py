"""Current-description four-parent driver owner on actual paid Entry events.

Basic18101001 retains native18101501's presentation and600ms opening;
its LOCAL current-description coefficient is half the full three-hit sum.
All parents require a sealed committed Cast; a miss does not close admission.
Their2s window, remaining-stage budget,6/5/9 launch count and parent
coefficients are server-owned. Presentation uses captured shadow children;
damage retains local parent coefficients, with the described Daosheng half.
"""
from dataclasses import dataclass,replace
from collections import OrderedDict
import copy,math,struct
from native_career_cast_bridge import _hash
from native_career_mechanic_state import profile_fingerprint,NAMESPACE
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_facts import augment
from native_career_target_registry import bind,selected,within
from native_dungeon_damage import skill_metadata,player_from_profile,npc_from_content
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
from skill_protocol import build_cast_visual_probe
from native_buff_protocol import build_buff_add,build_buff_remove
from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL,resolved_hit,finish,installed as install_phase
from native_career_damage_modifiers import bind as bind_math
import native_career_action_owner as actions

ROOT=18102001;PARENTS=frozenset((18101001,18103001,18105001,18108001));ATTR='_career_driver_parent'
POLICY='LOCAL-description-driver-authenticated-parent-coefficient-reuse-v1';_SEAL=object()
MARKERS={18103001:180101,18105001:180106,18108001:180107}
MARKER_INSTANCE=0x53570003

def enabled(e):return bool(e and e.profile.get('_description_semantics_enabled')is True and e.profile['id']==0 and ROOT in e.profile.get('skills',()))
def _effect(owner):return owner.c.active[1].bag.effect_handler
def _context(owner,e):
    if getattr(owner,'context',None)is not None:
        from native_entry_runtime import _snapshot
        return _snapshot(owner,dict(spell=ROOT,flow=0,target=0,observe_only=True))
    from native_entry_world import snapshot
    return snapshot(owner,dict(spell=0,flow=0,target=0,observe_only=True))

@dataclass(frozen=True)
class Coefficient:
    leaf:int;row:dict;catalog:dict;hold:float;delay:float

@dataclass(frozen=True)
class Paid:
    seal:object;owner:object;entry:object;source:object;plan:object;root:int;flow:int;generation:int;scope:tuple;profile:str

@dataclass(frozen=True)
class Window:
    seal:object;paid:object;phase:object;ordinal:int;target:int;target_generation:int;until:float;specs:tuple;center:tuple

def _service(e,create=False):
    s=getattr(e,ATTR,None)
    if s is None and create:s=Service(e);setattr(e,ATTR,s)
    return s

def record_paid(prepared,proposal):
    """Generic CastBridge.installed, after final ActionOwner receipt exists."""
    from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL
    if type(prepared)is not Commit or prepared.seal is not CAST_SEAL:return []
    cast=prepared.cast;e=cast.controller;root=proposal['spell']
    if not enabled(e)or root not in PARENTS:return []
    from native_career_cast_bridge import _payload as cast_payload
    if(proposal.get('_career_cast')is not cast or cast.payload_sha256!=cast_payload(cast)
       or e.generation not in(cast.generation,proposal['generation'])or prepared.action.token not in getattr(e,'_career_action_installed',{})
       or prepared.action.owner is not cast.owner or proposal['generation']!=cast.generation+1):
        raise ValueError('Actual committed paid parent Cast required')
    paid=Paid(_SEAL,cast.owner,e,prepared,proposal,root,proposal['flow'],proposal['generation'],tuple(proposal['scope']),profile_fingerprint(e.profile))
    s=_service(e,True);packets=s.clear_window();s.paid=paid
    context=cast.original_context
    target=context.get('target')
    if target:
        view=selected(bind(cast.owner,e,context),target)
        s.window=Window(_SEAL,paid,None,0,target,view.generation,e.clock()+2,_remaining(paid,0),view.physical)
        if root==18101001:return packets # 原ZhenwuWindow持有180108标记及两秒期限。
        s.marker=MARKERS[root]
        packets.append(build_buff_add(e.actor,s.marker,e.actor,MARKER_INSTANCE,2000))
    return packets

def _spec(e,row,hold=.8,delay=0):
    from native_career_phase_sources import catalog
    data,leaves,_=catalog(e,row)
    return tuple(Coefficient(leaf,copy.deepcopy(row),data,max(.05,float(hold)),max(0,float(delay)))for leaf in leaves)

def _remaining(paid,ordinal):
    e=paid.entry;stages=paid.plan['stages'];specs=[]
    if paid.root==18101001:
        row=next(r for r in e.profile['resources']['rows']if r['id']==18101501)
        spec,=_spec(e,row,.6,600)
        fields=spec.catalog['nodes'][str(spec.leaf)]['fields']
        sources=[spec.catalog['nodes'][str(sid)]['fields']for sid in(18101101,18101301,18101401)]
        for key in('m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor'):
            fields[key]=sum(source[key]for source in sources)*.5
        return (spec,)
    if paid.root==18103001:
        mark=paid.plan.get('original_manual_chain')
        if mark:
            from native_career_manual_groups import SPECS
            from native_career_sequence import _stage,_closure
            # 同一同步重建只遍历一次当前源；付款/命中各自重新读取。
            closure=_closure(e,paid.root)
            stages=[_stage(e,paid.root,sid,source_closure=closure)for group in SPECS[(0,paid.root)]['groups'][mark['index']:]for sid in group]
        for stage in stages[ordinal:]:
            row=copy.deepcopy(stage['row'])
            # 原180201接管分支：CooperatorType=Puppet，RangeMax=6000。
            row['selection']['distanceMax']=6000
            specs.extend(_spec(e,row,stage['hold'],stage['delay']))
    else:
        stage=stages[0];specs=list(_spec(e,stage['row'],stage['hold'],stage['delay']))
        if len(specs)!=1:raise ValueError('Parent single coefficient required')
        if paid.root==18108001:
            from native_knack_effects import expand_groups
            groups=e.profile.get('_knack_deco_groups',());count=5 if 18108100 in groups else 9 if 18108300 in groups else 6
            for group in (18108100,18108300):
                if group in groups and not set(expand_groups([group]))<=set(e.profile.get('deco_ids',())):raise ValueError('Uncommitted driver count Knack')
            # 原始181082的0.4秒斩击动作可完整播放；当前武曲描述采用该快速节奏。
            # 原旧经脉+900ms与当前“加快”描述相反，不套用到本地五击方案。
            hold=.4 if 18108100 in groups else specs[0].hold
            specs=[replace(specs[0],hold=hold,delay=1200 if i==0 else 0)for i in range(count)]
    return tuple(specs)


def record_phase(prepared):
    """已提交阶段推进剩余段数；命中、未命中共用同一个施放窗口。"""
    from native_career_phase_bridge import Commit,_SEAL as SEAL
    if type(prepared)is not Commit or prepared.seal is not SEAL:return []
    p=prepared.phase;e=p.controller;s=_service(e);paid=s.paid if s else None
    if not enabled(e)or paid is None or p.issued['root']not in PARENTS:return []
    if(paid.owner is not p.owner or paid.entry is not e or paid.root!=p.issued['root']
       or paid.flow!=p.issued['flow']or paid.generation!=p.issued['generation']or e.generation!=paid.generation
       or e.scope!=paid.scope or profile_fingerprint(e.profile)!=paid.profile
       or not any(v is p.issued for v in e.issued.values())
       or prepared.action.token not in getattr(e,'_career_action_installed',{})):
        raise ValueError('Actual issued paid parent phase required')
    if s.window is None:return []
    ordinal=p.issued['ordinal'];specs=_remaining(paid,ordinal)
    if paid.root==18101001:
        s.window=replace(s.window,phase=p.issued,ordinal=ordinal,specs=specs)
        return []
    if not specs:return s.clear_window()
    s.window=replace(s.window,phase=p.issued,ordinal=ordinal,until=e.clock()+2,specs=specs)
    return [build_buff_add(e.actor,s.marker,e.actor,MARKER_INSTANCE,2000)]

class Service:
    def __init__(self,e):self.e=e;self.paid=None;self.window=None;self.marker=None;self.active=None;self.issued={};self.flow_serial=0xD000;self.seen=OrderedDict()
    def clear_window(self):
        packets=[build_buff_remove(self.e.actor,self.marker,MARKER_INSTANCE)]if self.marker else[]
        self.window=None;self.marker=None
        return packets
    def valid_window(self):
        w=self.window;e=self.e
        if not(w and w.seal is _SEAL and enabled(e)and e.scope==w.paid.scope and e.generation==w.paid.generation
            and profile_fingerprint(e.profile)==w.paid.profile and e.clock()<w.until):return False
        try:
            owner=w.paid.owner;ctx=_context(owner,e);registry=bind(owner,e,ctx)
            from native_dungeon_units import target as dungeon_target
            node=dungeon_target(owner,w.target)if registry.private else owner.state['mobs'].get(w.target)
            generation=id(node)if registry.private else node.get('generation')if node else None
            return tuple(ctx['scope'])==w.paid.scope and bool(node)and node['actor']==w.target and generation==w.target_generation
        except ValueError:return False
    def poll(self):
        a=self.active;e=self.e
        if self.window and (e.clock()>=self.window.until or e.generation!=self.window.paid.generation or e.scope!=self.window.paid.scope):
            return self.clear_window()
        if not a:return []
        if e.generation!=a['generation']or e.scope!=a['scope']or profile_fingerprint(e.profile)!=a['profile']:
            self.active=None;return []
        if a['pending']is not None:return [a['pending']['raw']]if e.clock()>=a['pending']['retry_at']else[]
        if e.clock()<a['next_at']:return []
        if a['index']>=len(a['window'].specs):self.active=None;return []
        self.flow_serial=(self.flow_serial+1)&65535
        if self.flow_serial==0:self.flow_serial=1
        spec=a['window'].specs[a['index']]
        raw=build_cast_visual_probe(ROOT,e.actor,self.flow_serial,routine=0x101,caster_direction=a['direction'])
        job=dict(raw=raw,spec=spec,ordinal=a['index']+1,wire_flow=self.flow_serial,retry_at=e.clock(),attempts=0)
        a['pending']=job;self.issued[raw]=job
        return [raw]

def can_cast(e):
    s=_service(e);return bool(s and s.valid_window())

def route_request(skills,request):
    e=skills.entry_skills
    if request['spell_id']!=ROOT or not enabled(e):return None
    from skill_support import build_cast_failure
    key=(ROOT,request['request_flow'])
    if key in skills.seen:return []
    if not can_cast(e):return [build_cast_failure(*key)]
    try:packets=e.authority('dedicated_driver',request)
    except (ValueError,OSError)as error:
        skills.emit('career_driver_rejected',reason=str(error),policy=POLICY);return [build_cast_failure(*key)]
    skills._cancel_pending();skills.seen[key]=packets
    return packets

def cast_authority(owner,request):
    pose=owner.wudu_entry_pose if getattr(owner,'context',None)is not None else owner.basic_attack_pose
    with pose():return _cast_authority(owner,request)

def _cast_authority(owner,request):
    e=owner.c.active[0].entry_skills;s=_service(e)
    if s is None or not s.valid_window()or s.window.paid.owner is not owner:raise ValueError('Actual committed parent2s window required')
    w=s.window;flow=request['request_flow'];key=(ROOT,flow);cast=owner.casts.get(key)
    if not cast or cast.get('charged'):raise ValueError('Actual new driver preflight required')
    ctx=_context(owner,e)
    try:target=selected(bind(owner,e,ctx),w.target)
    except ValueError:target=None
    ctx['target']=target.actor if target else None
    facts=augment(owner,e,ctx,root=ROOT,flow=flow,generation=e.generation+1,event_id=f'parent-driver-cast:{flow}:{e.generation+1}')
    facts.update(driver_parent_root=w.paid.root,driver_parent_flow=w.paid.flow,driver_parent_generation=w.paid.generation,
        legacy_driver_yin_cost_applied=True)
    state=e.fresh_state(ctx['scope']);transition=e.common.quote_skill_out(e,ROOT,ctx)if e.common and e.state else None
    if transition is not None:state=copy.deepcopy(transition['state']);state['version']+=1
    builder=Builder(e.profile,state,facts);builder.add('cast');batch=builder.finish()
    state=batch.apply_to_state(builder.source);meta=skill_metadata(ROOT,e.profile);powers=dict(ctx['powers'])
    binding=None
    from native_skill_cooldowns import binding as bind_cd,build_skill_cooldown
    binding=bind_cd(ROOT);cdkey=binding['cd_id']if binding else ROOT
    if owner.clock()<owner.cooldowns.get(cdkey,0):raise ValueError('Driver cooldown')
    mp,mx=powers[1]
    if mp<meta['mp_cost']:raise ValueError('Driver MP unavailable')
    if meta['mp_cost']:powers[1]=(mp-meta['mp_cost'],mx)
    # 当前客户端驱影 CostExtraFunc 的原始 cost(Yin,50)。
    yin,maximum=powers[9]
    if yin<50:raise ValueError('Driver requires 50 Yin')
    powers[9]=(yin-50,maximum)
    powers=batch.merge_powers(powers);changes={i:p for i,p in powers.items()if p!=tuple(ctx['powers'][i])}
    draft=copy.deepcopy(owner.store.state)
    for i,p in changes.items():
        if i in(0,1,4):draft.powers[i]=p
    receipt='driver-root:'+_hash((ctx['scope'],flow,e.generation+1,w.paid.root,w.paid.flow))
    if ctx['private']:draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
    # These delegate records are fulfilled by this actual source-bound owner.
    routed=[a for a in batch.actions if a['kind']!='delegate_mechanic']
    action=actions.prepare_actions(owner,e,routed,state,dict(facts,store_draft=draft,powers=powers),cooldowns=owner.cooldowns)
    actions.validate(action,cooldowns=owner.cooldowns);actions.validate_store_draft(action,action.after_store_state)
    ack=build_cast_visual_probe(ROOT,e.actor,flow,routine=1,caster_direction=request['caster_direction'])
    from native_zhenwu_shadow import cast_position
    presentation=cast_position(e,ROOT,ctx)
    packets=[]
    retreat,movement,unexecuted=_retreat(owner,e,w,ctx,flow)
    if transition is not None:packets.extend(transition['packets'])
    if binding and meta['cooldown_ms']:packets.append(build_skill_cooldown(binding,total_ms=meta['cooldown_ms']))
    try:
        if ctx['private']:owner._commit(action.after_store_state)
        else:owner.store._commit(action.after_store_state);owner.mall._restore()
    except OSError:owner.casts.pop(key,None);raise
    result=actions.install_after_store(action,cooldowns=owner.cooldowns,committed_store=owner.store.state)
    from native_career_target_motion_bridge import cancel
    packets.extend(cancel(e));e.cancel('description_driver_parent');e.generation+=1
    changes.update(dict(action.power_changes));_effect(owner).powers.update(changes)
    if changes:packets.append(build_unit_powers(e.actor,powers=changes))
    cast.update(charged=True,accepted=True,description_driver=True,dedicated_generation=e.generation)
    owner.cooldowns[cdkey]=owner.clock()+meta['cooldown_ms']/1000
    s.active=dict(window=w,owner=owner,flow=flow,generation=e.generation,scope=ctx['scope'],profile=profile_fingerprint(e.profile),
        direction=request['caster_direction'],index=0,next_at=e.clock()+w.specs[0].delay/1000,pending=None,receipt=receipt,
        center=target.physical if target else w.center,generation_map=copy.deepcopy(cast.get('generation_map')),
        shadow_wire=tuple(ctx['wire_position']),shadow_position=tuple(ctx['position']))
    # accepted() groups owned visuals ahead of ordinary packets. Keep the
    # position update with its owned acknowledgement to preserve wire order.
    presentation.extend(s.clear_window())
    if w.paid.root==18108001 and target:
        from native_zhenwu_driver_visuals import heguang_start
        presentation.extend(heguang_start(e,s.active,target,flow))
    basic=owner.c.active[0].zhenwu_window
    if w.paid.root==18101001:
        from native_puppet_protocol import build_puppet_turn
        from native_zhenwu_shadow import shadow_actor_id
        from skill_direction_protocol import with_cooperator_direction
        presentation.extend((build_puppet_turn(shadow_actor_id(e.actor),request['caster_direction']),
            with_cooperator_direction(build_cast_visual_probe(18101501,e.actor,flow,routine=0x21,caster_direction=request['caster_direction']),request['caster_direction'])))
        presentation.extend(basic.on_cast(ROOT))
    elif basic:presentation.extend(basic.clear_window())
    s.issued[ack]=dict(root=True,raw=ack,presentation=tuple(presentation))
    if retreat is not None:
        # The original local path predicts wire pose only. Fresh native sample
        # remains the impact/arrival authority; no physical/save teleport.
        movement[0].position=movement[1];packets.append(retreat)
        s.issued[retreat]=dict(root=True,raw=retreat,presentation=())
    owner.emit('career_driver_parent_started',parent=w.paid.root,flow=flow,stages=len(w.specs),
        unexecuted=unexecuted,policy=POLICY)
    return [*result['packets'],*packets,ack]

def _retreat(owner,e,w,context,flow):
    if w.paid.root not in(18101001,18103001):return None,None,[]
    heading=context.get('original_native_facing_radians');movement=getattr(owner.c.active[0],'movement',None)
    reason=None
    if(context.get('original_native_facing_origin')!='original-owned-actor-direction-read-only'
       or type(heading)not in(int,float)or not math.isfinite(heading)):reason='Actual native current body heading unavailable'
    elif context.get('native_grounded')is not True:reason='Original fresh grounded permission unavailable'
    elif movement is None or movement.actor!=e.actor or not movement.sampled:reason='Original owned sampled MovementState unavailable'
    if reason:return None,None,[dict(kind='retreat',source_root=ROOT,reason=reason,executed=False)]
    sample=owner._sample()
    physical=tuple(sample[0])if context['private']and sample else tuple(sample['physical_position'])+(sample['position'][3],)if sample else None
    if physical!=tuple(context['position']):raise ValueError('Actual driver retreat source pose changed')
    wire=tuple(sample[1])if context['private']else tuple(sample['position'])
    clone=copy.copy(movement);clone.position=wire
    from native_skill_motion import apply_rush_path
    raw=build_cast_visual_probe(18102201,e.actor,flow,routine=0x101,caster_direction=heading)
    packets,_=apply_rush_path([raw],18102201,heading,clone)
    return packets[0],(movement,clone.position),[]

def poll(e):
    s=_service(e);return s.poll()if s else[]

def owns(owner,raw):
    e=getattr(owner.c.active[0],'entry_skills',None);s=_service(e)if e else None
    return bool(s and raw in s.issued and (s.active is None or s.active['owner']is owner))

def _targets(owner,e,a,job,ctx,rng):
    registry=bind(owner,e,ctx);w=a['window'];spec=job['spec']
    origin=a['shadow_position']if w.paid.root in(18101001,18103001)else ctx['position']
    if w.paid.root==18101001:
        # 当前“前方范围”：原400cm/300cm高度，影子施放点和锁定朝向。
        # 前半圆为明确本地解释，不声称已恢复refPoint1的原服碰撞算法。
        candidates=within(registry,origin,400);direction=a['direction']
        return tuple(t for t in candidates if abs(t.physical[2]-origin[2])<=300
            and(t.physical[0]-origin[0])*math.cos(direction)+(t.physical[1]-origin[1])*math.sin(direction)>=0
            and(a['generation_map']is None or a['generation_map'].get(t.actor)==t.generation))
    if w.paid.root==18108001:
        try:center=selected(registry,w.target).physical;a['center']=center
        except ValueError:
            # A dead/despawned selection does not erase the already accepted
            # neighborhood. Its last actual physical center remains a ground
            # point; every later random victim is still a real locked spawn.
            node=owner.state['mobs'].get(w.target)if not ctx['private']else None
            if node and node.get('generation')==w.target_generation:center=tuple(node['physical_position'])
            else:center=a['center']
        candidates=within(registry,center,400)
        if a['generation_map']is not None:candidates=tuple(t for t in candidates if a['generation_map'].get(t.actor)==t.generation)
        return (candidates[rng.randrange(len(candidates))],)if candidates else()
    if w.paid.root==18105001:
        try:return (selected(registry,w.target),)
        except ValueError:return ()
    from native_career_area_owner import geometry,_direction
    g=geometry(spec.row);shape=g['shape']
    if shape in('zero_original_area','self_no_hostile_area'):return ()
    if shape in('selected_point','prefix_selected_only'):
        try:candidates=(selected(registry,w.target),)
        except ValueError:candidates=()
        direction=0;center=origin
    else:
        direction,_=_direction(g,dict(request=dict(caster_direction=a['direction'])),origin,registry,w.target)
        center=(origin[0]+math.cos(direction)*g['distanceOffset'],origin[1]+math.sin(direction)*g['distanceOffset'],origin[2],origin[3])
        candidates=within(registry,origin,g['scalar_max'])
    result=[]
    for target in candidates:
        q=target.physical;distance=math.dist(origin[:3],q[:3])
        if q[3]!=origin[3]or not g['distanceMin']<=distance<=g['scalar_max']:continue
        if shape in('selected_point','prefix_selected_only'):inside=True
        else:
            dx,dy,dz=(q[i]-center[i]for i in range(3));forward=dx*math.cos(direction)+dy*math.sin(direction);side=-dx*math.sin(direction)+dy*math.cos(direction)
            inside=not g['height']or abs(dz)<=g['height']
            if shape=='rectangle':inside=inside and 0<=forward<=g['range']and abs(side)<=g['width']/2
            else:
                inside=inside and dx*dx+dy*dy<=g['range']**2
                if shape=='sector'and dx*dx+dy*dy>0:inside=inside and forward/math.hypot(dx,dy)+1e-12>=math.cos(math.radians(g['angle']/2))
        if inside:result.append(target)
    return tuple(sorted(result,key=lambda t:t.actor))

def _phase(owner,e,a,job,context,builder,rng,target_count):
    w=a['window'];facts=augment(owner,e,context,root=ROOT,flow=a['flow'],generation=a['generation'],ordinal=job['ordinal'],phase=job['spec'].leaf,
        event_id=f'driver-parent:{a["generation"]}:{a["flow"]}:{job["ordinal"]}:{context.get("target")or 0}')
    facts.update(driver_parent_root=w.paid.root,driver_parent_flow=w.paid.flow,driver_parent_generation=w.paid.generation,
        shadow_hit=True,actual_skill_id=job['spec'].leaf,target_count=target_count,damage_source='owner')
    if w.paid.root==18101001:
        facts['coefficient_policy']='LOCAL current Daofa driver50percent of complete18101101/18101301/18101401 coefficient sum;original18101501 presentation'
    if w.paid.plan.get('original_manual_chain'):
        facts['manual_combo_key']=w.paid.plan['original_manual_chain']['combo_key']
        facts['zhenwu_empowered_combo']=w.paid.plan['original_manual_chain']['zhenwu_empowered']
    if builder is None:builder=Builder(e.profile,e.fresh_state(context['scope']),facts)
    before=builder.add('before_damage',**facts)if facts.get('target')else None
    modifiers=dict(before.modifiers)if before else{}
    if before and w.paid.root==18105001:modifiers['damage_multiplier']=modifiers.get('damage_multiplier',1)*.5
    modifier=bind_math(modifiers,actor=e.actor,target=facts['target'],root=ROOT,skill=job['spec'].leaf,
        scope=context['scope'],flow=a['flow'],generation=a['generation'],phase='LOCAL-driver:'+str(job['ordinal']))if before else None
    quoted=copy.copy(owner);quoted.rng=rng
    return Phase(PHASE_SEAL,owner,e,dict(root=ROOT,flow=a['flow'],generation=a['generation'],skill=job['spec'].leaf,ordinal=job['ordinal'],kind='dedicated'),
        e.scope,copy.deepcopy(e.state),e.generation,e.serial,profile_fingerprint(e.profile),builder,facts,rng,quoted,modifier,None,(),job['spec'].leaf)

def accept(owner,raw):
    """Original accepted() hook before its ordinary/default dispatch."""
    if not owns(owner,raw):return None
    pose=owner.wudu_entry_pose if getattr(owner,'context',None)is not None else owner.basic_attack_pose
    with pose():return _accept(owner,raw)

def _accept(owner,raw):
    e=owner.c.active[0].entry_skills;s=_service(e)
    record=s.issued[raw]
    if record.get('root'):return [*record['presentation'],raw]
    a=s.active
    if not a or a.get('pending')is not record:return []
    if e.generation!=a['generation']or e.scope!=a['scope']or profile_fingerprint(e.profile)!=a['profile']:
        s.active=None;return []
    job=record
    try:ctx=_context(owner,e)
    except ValueError:s.active=None;return []
    if tuple(ctx['scope'])!=a['scope']:s.active=None;return []
    from native_dungeon_units import target as dungeon_target,prepare_death,install_hits
    actual_target=dungeon_target(owner,a['window'].target)if ctx['private']else None
    if ctx['private']and(actual_target is None or actual_target['hp'][0]<=0):
        s.active=None;return []
    ctx=dict(ctx,target=None,target_powers={})
    rng=copy.deepcopy(owner.rng);targets=_targets(owner,e,a,job,ctx,rng);builder=None;phase=None
    world=None if ctx['private']else copy.deepcopy(owner.state);quotes=[];primary_deaths=[];damages=[];tail=[]
    draft=copy.deepcopy(owner.store.state);receipt='driver-phase:'+_hash((ctx['scope'],a['generation'],a['flow'],job['ordinal']))
    if ctx['private']and receipt in draft.travel['instance']['casts']:return []
    from native_shenbing_hit import quote_player
    from world_mob_combat import _mob,_context as world_context,apply_quote
    for target in targets:
        tctx=dict(ctx,target=target.actor)
        phase=_phase(owner,e,a,job,tctx,builder,rng,len(targets));builder=phase.builder
        origin=a['shadow_position']if a['window'].paid.root in(18101001,18103001)else ctx['position']
        caster=player_from_profile(e.profile,e.actor,hp=owner.store.state.powers[0],dingli=ctx['powers'].get(3),position=origin)
        if a['window'].paid.root in(18101001,18103001):caster=replace(caster,attack_source_actor=0)
        caster=e.modify_combatant(caster)
        caster=replace(caster,learned_skills=tuple(set(caster.learned_skills)|{job['spec'].leaf}),skill_catalog=job['spec'].catalog)
        npc=(owner._npc(target.node)if ctx['private']else _mob(target.before,world_context(owner.state),generation=target.generation,service_actor_ids=owner.c.npcs.by_actor))
        plan=quote_player(phase.quote_owner,job['spec'].leaf,caster,npc,root=ROOT,context=tctx,rng=rng,
            career_modifiers=phase.math,aggregate_combo=False,policy='offline-dungeon-combat-v1')
        if a['window'].paid.root==18101001:
            plan['career_driver_coefficient']=dict(policy=phase.facts['coefficient_policy'],original_formula_recovered=False,
                source_leaves=(18101101,18101301,18101401),factor=.5)
        resolved_hit(phase,plan,dingli_damage=plan['dingli_damage'])
        if(a['window'].paid.root==18105001 and plan['damage']>0
           and phase.facts.get('target_control_immune')is False):
            builder.actions.append(dict(kind='control',source_root=ROOT,target=target.actor,control='knockup',seconds=2,
                require_trusted_hostile=True,require_not_control_immune=True,native_animation_verified=False))
        plan=_extra_dingli(e,a,job,phase,plan,target.actor)
        quote=dict(context=world_context(owner.state)if not ctx['private']else dict(owner=e.actor,map_id=ctx['scope'][1],scene=ctx['scope'][2]),
            receipt=receipt,target=target.actor,generation=target.generation,template_id=target.before.get('template_id'),
            expected_position=target.physical,damage_plan=plan,death_token=f'{ctx["scope"][2]}:{target.actor}:{target.generation}'if plan['killed']else None,
            resources_consumed=False,rewards=None)
        quotes.append(quote)
        if ctx['private']:
            instance=draft.travel['instance'];instance['hp'][str(target.actor)]=list(plan['new_hp'])
            if plan['killed']:
                prepare_death(owner,draft,target.node,rng)
                primary_deaths.append(target.actor)
        else:
            world['receipts']=list(owner.state['receipts'])
            world,_=apply_quote(world,quote)
        if plan['damage']:damages.append((target.actor,plan['damage'],plan['new_hp'][0],int(any(h['critical']for h in plan['hits']))))
        tail.append(build_unit_powers(target.actor,hp=plan['new_hp'],dingli=plan['new_dingli']))
        if plan['killed']:
            import time
            tail.append(build_unit_dead(target.actor,timestamp=int(time.time())))
    if phase is None:phase=_phase(owner,e,a,job,ctx,None,rng,0)
    phase.builder.actions[:]=[a for a in phase.builder.actions if not(a.get('kind')=='delegate_mechanic'and a.get('feature')=='driver.coefficients')]
    if ctx['private']:draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
    else:world['receipts']=[*owner.state['receipts'],receipt][-512:]
    # A source-committed Heguang launch is distinct from a positive hit. The
    # current description grants Yang after launch5; the shared pure once key
    # suppresses a second award if five positive hits already granted it.
    if a['window'].paid.root==18108001:
        own=phase.builder.state.setdefault(NAMESPACE,{}).setdefault('0',dict(statuses={},once=[],counters={}))
        tag=f'{ROOT}:{a["generation"]}:{a["flow"]}';history=own['counters'].setdefault('driver_actual_launches:'+tag,[])
        if job['ordinal']not in history:history.append(job['ordinal'])
        once='once:yang:'+tag
        if len(history)>=5 and once not in own['once']:
            cur,mx=phase.builder.powers[10];phase.builder.powers[10]=(min(mx,cur+1),mx);own['once'].append(once)
    feedback=append_damage_feedback(raw,damages,caster=e.actor,skill_id=ROOT,request_flow=job['wire_flow'])if damages else raw
    # 专用子动作已由stage_packets播放；伤害回包不能再次启动181020驱影起手并覆盖它。
    feedback=bytearray(feedback);struct.pack_into('>H',feedback,35+8*feedback[32],0);feedback=bytes(feedback)
    commit=finish(phase,e.fresh_state(ctx['scope']),ctx,None,{},draft,world_draft=world,resolved=True,primary_deaths=tuple(primary_deaths),primary_quotes=tuple(quotes))
    # Last fresh checks precede the one original Store; an I/O failure leaves
    # exactly this issued stage queued with unchanged namespaces/HP/RNG.
    if s.active is not a or a['pending']is not job or e.generation!=a['generation']:raise ValueError('Driver stage source changed')
    try:
        if ctx['private']:owner._commit(commit.store)
        else:owner.store._commit(commit.store);owner.mall._restore()
    except OSError:
        job['attempts']+=1;job['retry_at']=e.clock()+.3
        if job['attempts']>3:s.active=None
        return []
    result=install_phase(commit);_effect(owner).powers.update(result['changes'])
    if ctx['private']:
        tail.extend(install_hits(owner,quotes,derived=result['quotes'],effects=commit.action))
    else:
        cast=owner.casts[(ROOT,a['flow'])]
        owner._install_hit(result['world'],[*quotes,*result['quotes']],(ROOT,a['flow']),dict(cast,entry_controller=id(e)),dict(skill_id=ROOT))
    a['index']+=1
    next_delay=a['window'].specs[a['index']].delay/1000 if a['index']<len(a['window'].specs)else 0
    a['next_at']=e.clock()+job['spec'].hold+next_delay;a['pending']=None
    s.issued[raw]=dict(done=True,raw=raw)
    while len(s.issued)>512:s.issued.pop(next(iter(s.issued)))
    owner.emit('career_driver_parent_phase_committed',parent=a['window'].paid.root,flow=a['flow'],ordinal=job['ordinal'],
        damage=sum(q['damage_plan']['damage']for q in quotes),targets=[q['target']for q in quotes],policy=POLICY)
    powers=[build_unit_powers(e.actor,powers=result['changes'])]if result['changes']else[]
    from native_zhenwu_driver_visuals import stage_packets
    return [*stage_packets(e,a,job,targets),feedback,*tail,*result['packets'],*powers]

def _extra_dingli(e,a,job,phase,primary,target):
    requests=[x for x in phase.builder.actions if x.get('kind')=='extra_dingli_damage'and x.get('feature')=='heguang.qisha']
    if not requests:return primary
    if len(requests)!=1 or a['window'].paid.root!=18108001 or job['ordinal']!=6:raise ValueError('Exact sixth Heguang Qisha stage required')
    action=requests[0];tag=f'driver_hits:{ROOT}:{a["generation"]}:{a["flow"]}'
    history=phase.builder.state[NAMESPACE]['0']['statuses'].get(tag)
    if(not history or history.get('ordinals')!=list(range(1,7))or set(history['targets'])!={target}
       or history.get('unknown_dingli')or action.get('target')!=target
       or type(action.get('amount'))is not int or action['amount']!=history['dingli_total']):
        raise ValueError('Six actual same-target original Dingli deltas required')
    plan=copy.deepcopy(primary);current,maximum=primary['new_dingli'];extra=min(current,action['amount'])
    guard=plan.get('rear_dingli_guard')
    if guard is not None and guard['blocked']:
        guard['stopped_dingli']+=extra;extra=0
    plan['new_dingli']=(current-extra,maximum);plan['dingli_damage']+=extra
    plan['dingli_broken']=maximum>0 and plan['new_dingli'][0]==0
    plan['local_post_primary_dingli']=dict(amount=extra,actual_six_hit_total=action['amount'],
        policy='existing LOCAL100percent completed six-hit Dingli;no additional HP damage or fake hit')
    phase.builder.actions.remove(action)
    return plan
