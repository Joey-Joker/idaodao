# Production before SHA256: 119ed483a34fc621be3f4222f34c2d92cebece6e5becf07ead100124a280e4e5
"""Current-description four-parent driver owner on actual paid Entry events.

Basic18101001 retains native18101501's presentation and600ms opening;
its LOCAL current-description coefficient is half the full three-hit sum.
All parents require a sealed committed Cast; a miss does not close admission.
Their2s window, remaining-stage budget, launch count and parent
coefficients are server-owned. Presentation uses captured shadow children;
damage retains local parent coefficients, with the described Daosheng half.
"""
from dataclasses import dataclass,replace
from collections import OrderedDict
import copy,math,pickle,struct
from native_career_cast_bridge import _hash
from native_career_mechanic_state import profile_fingerprint,NAMESPACE,selected_knack
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_facts import augment
from native_career_target_registry import bind,in_front_half_circle,selected,within
from native_dungeon_damage import skill_metadata,player_from_profile,DamageRejected,damage_row
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
from skill_protocol import build_cast_visual_probe
from native_buff_protocol import build_buff_add,build_buff_remove
from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL,resolved_hit,finish,installed as install_phase
from native_career_damage_modifiers import bind as bind_math
import native_career_action_owner as actions
from native_career_action_read import now as action_now

ROOT=18102001;PARENTS=frozenset((18101001,18103001,18105001,18108001));ATTR='_career_driver_parent'
RETREAT_PARENTS=frozenset((18101001,18103001))
POLICY='LOCAL-description-driver-authenticated-parent-coefficient-reuse-v1';_SEAL=object()
MARKERS={18103001:180101,18105001:180106,18108001:180107}
MARKER_INSTANCE=0x53570003
DAFA_SHADOW_RADIUS=400
DAFA_SHADOW_HEIGHT=300
HEGUANG_SHADOW_RADIUS=400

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
    automatic:bool=False
    implicit_target:bool=False

def _service(e,create=False):
    s=getattr(e,ATTR,None)
    if s is None and create:s=Service(e);setattr(e,ATTR,s)
    return s

def automatic_weiming(owner,e,proposal,context):
    if proposal['spell']!=18103001 or not enabled(e) or not context.get('target'):return False
    from native_career_mechanic_state import selected_knack
    from native_player_combat_weiming import NATIVE
    mark=proposal.get('original_manual_chain')
    if mark is None or mark[NATIVE] or mark['index']!=0 or not selected_knack(e.profile,18112200):return False
    from native_career_target_registry import Target
    from native_longshou_party import SharedNpcTarget
    return type(selected(bind(owner,e,context),context['target'])) in (Target,SharedNpcTarget)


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
    from native_zhenwu_shouzhong_swords import DAFA, ROOT as SWORDS
    if root==DAFA and proposal.get('ack_spell')==SWORDS:
        s=_service(e)
        return s.clear_window() if s is not None else []
    paid=Paid(_SEAL,cast.owner,e,prepared,proposal,root,proposal['flow'],proposal['generation'],tuple(proposal['scope']),profile_fingerprint(e.profile))
    s=_service(e,True);packets=s.clear_window();s.paid=paid
    context=cast.original_context
    target=context.get('target')
    if root==18101001 and context['private'] and cast.owner.shared_npc is None:
        # 单人话本的道法后续以影子为中心；原先点选的小怪可能被本体击杀。
        s.window=Window(_SEAL,paid,None,0,0,0,action_now(e)+2,_remaining(paid,0),tuple(context['position']))
        return packets
    if root==18101001 and not context['private'] and (not target or (target>>48)&15!=1):
        # 道法后续按影子前方选敌，范围窗口绑定已付款本体。
        s.window=Window(_SEAL,paid,None,0,0,0,action_now(e)+2,(),tuple(context['position']))
        return packets
    from native_player_combat_heguang import POJUN_REPLACEMENT
    if root==18108001 and proposal.get('ack_spell')==POJUN_REPLACEMENT:
        target=target_generation=0
        if context['private'] and cast.owner.shared_npc is not None:
            # 共享成员使用已付款施放的目标；成员本地 boss 可以为空。
            view=selected(bind(cast.owner,e,context),context['target'])
            target,target_generation=view.actor,view.generation
        s.window=Window(_SEAL,paid,None,0,target,target_generation,action_now(e)+2,_remaining(paid,0),tuple(context['position']),automatic=True)
        return packets
    if root==18108001 and not target:
        from native_player_combat_heguang import pojun_area_enabled
        if pojun_area_enabled(e.profile):
            s.window=Window(_SEAL,paid,None,0,0,0,action_now(e)+2,_remaining(paid,0),tuple(context['position']))
            s.marker=MARKERS[root]
            packets.append(build_buff_add(e.actor,s.marker,e.actor,MARKER_INSTANCE,2000))
            return packets
    if target:
        view=selected(bind(cast.owner,e,context),target)
        s.window=Window(_SEAL,paid,None,0,target,view.generation,action_now(e)+2,_remaining(paid,0),
            view.physical,prepared.automatic_weiming,context.get('heguang_implicit_target',False))
        if s.window.automatic or root==18101001:return packets # 普通道法的180108归原ZhenwuWindow。
        s.marker=MARKERS[root]
        packets.append(build_buff_add(e.actor,s.marker,e.actor,MARKER_INSTANCE,2000))
    return packets

def install_automatic_driver(e,plan):
    s=_service(e);w=s.window if s is not None else None
    if w is None or not w.automatic or w.paid.plan is not plan:return None
    paid=w.paid;owner=paid.owner;ctx=paid.source.cast.original_context
    cast=owner.casts[paid.root,paid.flow]
    if (w.seal is not _SEAL or paid.seal is not _SEAL or paid.entry is not e
        or e.generation!=paid.generation or e.scope!=paid.scope or profile_fingerprint(e.profile)!=paid.profile
        or not cast['charged'] or cast['entry_controller']!=id(e) or cast['entry_generation']!=paid.generation):
        raise ValueError('自动分身须绑定同一代次已付款本体')
    if paid.root==18103001:
        from native_changsheng_five_source import _rows as manual_sources
        e.state['combos'].pop(str(paid.root),None)
        manual_sources(e).pop(paid.root,None)
    s.clear_window()
    s.active=dict(window=w,owner=owner,flow=paid.flow,generation=paid.generation,scope=paid.scope,profile=paid.profile,
        direction=plan['direction'],index=0,next_at=action_now(e)+w.specs[0].delay/1000,pending=None,
        center=w.center,generation_map=copy.deepcopy(cast.get('generation_map')),shadow_wire=tuple(ctx['wire_position']),
        shadow_position=tuple(ctx['position']),cancellation=e.cancellation_serial)
    if paid.root==18108001:
        from native_player_combat_heguang_driver_area import forward_geometry
        s.active['heguang_pojun_geometry']=forward_geometry(s.active)
        s.active['receipt']=paid.source.action.token
    owner.emit('career_driver_parent_started',parent=paid.root,flow=paid.flow,stages=len(w.specs),
        automatic=True,policy=POLICY)
    return len(w.specs)


def _spec(e,row,hold=.8,delay=0):
    from native_career_phase_sources import catalog
    data,leaves,_=catalog(e,row)
    return tuple(Coefficient(leaf,copy.deepcopy(row),data,max(.05,float(hold)),max(0,float(delay)))for leaf in leaves)

def dafa_spec(e):
    from native_career_phase_sources import _node,_overlay
    from native_dungeon_damage import node_from_profile,original_catalog
    row=copy.deepcopy(next(r for r in e.profile['resources']['rows']if r['id']==18101501))
    # The shared scalar quote guard encloses the front half-circle and independent height.
    row['selection'].update(distanceMax=math.hypot(DAFA_SHADOW_RADIUS,DAFA_SHADOW_HEIGHT),heightMax=DAFA_SHADOW_HEIGHT)
    node=_node(e,row)
    if node['has_logic'] or node['declared_subskills']:
        spec,=_spec(e,row,.6,600)
    else:
        body={str(sid):node_from_profile(e.profile,sid) for sid in (18101101,18101301,18101401)}
        data,leaves,_=_overlay(dict(nodes=body,source=copy.deepcopy(original_catalog()['source'])),node)
        leaf,=leaves
        spec=Coefficient(leaf,row,data,.6,600)
    fields=spec.catalog['nodes'][str(spec.leaf)]['fields']
    sources=[spec.catalog['nodes'][str(sid)]['fields']for sid in(18101101,18101301,18101401)]
    for key in('m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor'):
        fields[key]=sum(source[key]for source in sources)*.5
    return spec


def dafa_front(origin,position,direction):
    return in_front_half_circle(origin,position,direction,DAFA_SHADOW_RADIUS,height_cm=DAFA_SHADOW_HEIGHT)


def heguang_shadow_row(paid):
    from native_player_combat_heguang import FLAG,HEGUANG,pojun_area_enabled,pojun_shadow_row
    if pojun_area_enabled(paid.entry.profile):
        return pojun_shadow_row(paid.entry.stage_row(HEGUANG,HEGUANG))
    if paid.plan.get(FLAG) is True:
        return paid.entry.stage_row(HEGUANG,HEGUANG)
    return paid.plan['stages'][0]['row']


def _remaining(paid,ordinal):
    e=paid.entry;stages=paid.plan['stages'];specs=[]
    if paid.root==18101001:
        return (dafa_spec(e),)
    if paid.root==18103001:
        mark=paid.plan.get('original_manual_chain')
        if mark:
            from native_career_manual_groups import SPECS
            from native_career_sequence import _stage,_closure
            # 闭包和各段在一次同步重建内读取同一份原行；付款/命中仍各自重新读取。
            source=copy.copy(e);rows={}
            def source_row(sid):
                if sid not in rows:rows[sid]=e.row(sid)
                return copy.deepcopy(rows[sid])
            source.row=source_row
            closure=_closure(source,paid.root)
            stages=[_stage(source,paid.root,sid,source_closure=closure)for group in SPECS[(0,paid.root)]['groups'][mark['index']:]for sid in group]
        from native_career_phase_sources import _special_catalog,_node,_overlay
        from native_dungeon_damage import _profile_catalog
        base=None
        for stage in stages[ordinal:]:
            row=copy.deepcopy(stage['row'])
            # 原180201接管分支：CooperatorType=Puppet，RangeMax=6000。
            row['selection']['distanceMax']=6000
            current=_special_catalog(e,row)
            if current is None:
                # 仅本次同步重建复用不可变源；每段仍独立校验并克隆目录。
                if base is None:base=_profile_catalog(pickle.dumps(e.profile,protocol=5))
                current=_overlay(pickle.loads(base),_node(e,row))
            data,leaves,_=current
            specs.extend(Coefficient(leaf,copy.deepcopy(row),data,max(.05,float(stage['hold'])),max(0,float(stage['delay'])))for leaf in leaves)
    else:
        stage=stages[0]
        row=heguang_shadow_row(paid) if paid.root==18108001 else stage['row']
        from native_career_phase_sources import _node,_overlay,_special_catalog
        current=_special_catalog(e,row)
        if current is None:
            node=_node(e,row)
            if node['has_logic'] or node['declared_subskills']:
                from native_dungeon_damage import catalog_from_profile
                data=catalog_from_profile(e.profile)
            else:
                from native_dungeon_damage import original_catalog
                data={'nodes':{},'source':copy.deepcopy(original_catalog()['source'])}
            current=_overlay(data,node)
        data,leaves,_=current
        specs=[Coefficient(leaf,copy.deepcopy(row),data,max(.05,float(stage['hold'])),max(0,float(stage['delay'])))
               for leaf in leaves]
        if len(specs)!=1:raise ValueError('Parent single coefficient required')
        if paid.root==18108001:
            from native_zhenwu_mechanics import heguang_driver_count
            from native_player_combat_heguang import FLAG
            count=heguang_driver_count(e.profile,empowered=paid.plan.get(FLAG) is True)
            specs=[replace(specs[0],delay=1200 if i==0 else 0)for i in range(count)]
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
    ordinal=p.issued['ordinal']
    if paid.root==18101001:
        specs=s.window.specs or _remaining(paid,ordinal)
        s.window=replace(s.window,phase=p.issued,ordinal=ordinal,specs=specs)
        return []
    specs=_remaining(paid,ordinal)
    if not specs:return s.clear_window()
    s.window=replace(s.window,phase=p.issued,ordinal=ordinal,until=action_now(e)+2,specs=specs)
    return [build_buff_add(e.actor,s.marker,e.actor,MARKER_INSTANCE,2000)]

class Service:
    def __init__(self,e):self.e=e;self.paid=None;self.window=None;self.marker=None;self.active=None;self.issued={};self.flow_serial=0xD000;self.seen=OrderedDict()
    def clear_window(self):
        packets=[build_buff_remove(self.e.actor,self.marker,MARKER_INSTANCE)]if self.marker else[]
        self.window=None;self.marker=None
        return packets
    def valid_window(self):
        w=self.window;e=self.e
        if not(w and not w.automatic and w.seal is _SEAL and enabled(e)and e.scope==w.paid.scope and e.generation==w.paid.generation
            and profile_fingerprint(e.profile)==w.paid.profile and action_now(e)<w.until):return False
        try:
            owner=w.paid.owner;ctx=_context(owner,e);registry=bind(owner,e,ctx)
            if w.target==0:
                if registry.private and w.paid.root==18101001:
                    return owner.shared_npc is None and registry.scope==w.paid.scope
                player=owner.c.player_combat
                if w.phase is None or not w.phase['valid'] or not w.phase['done'] or not w.specs:
                    return False
                if w.paid.root==18101001:
                    return player is None or not player.blocked
                from native_player_combat_heguang import pojun_area_enabled
                return w.paid.root==18108001 and pojun_area_enabled(e.profile) and player is not None and not player.blocked
            if (w.target>>48)&15==1:
                from native_player_combat_driver import valid_window
                return valid_window(owner,e,w)
            if registry.private and owner.shared_npc is not None:
                return tuple(ctx['scope'])==w.paid.scope and selected(registry,w.target).generation==w.target_generation
            from native_dungeon_units import target as dungeon_target
            node=dungeon_target(owner,w.target)if registry.private else owner.state['mobs'].get(w.target)
            generation=id(node)if registry.private else node.get('generation')if node else None
            return tuple(ctx['scope'])==w.paid.scope and bool(node)and node['actor']==w.target and generation==w.target_generation
        except ValueError:return False
    def poll(self,*,single=False,retreat_requeries=None):
        a=self.active;e=self.e
        if self.window and (action_now(e)>=self.window.until or e.generation!=self.window.paid.generation or e.scope!=self.window.paid.scope):
            return self.clear_window()
        if not a:return []
        if (a.get('player_binding') or a['window'].target==0 or a['window'].automatic) and e.cancellation_serial!=a['cancellation']:
            self.active=None;return []
        if e.generation!=a['generation']or e.scope!=a['scope']or profile_fingerprint(e.profile)!=a['profile']:
            self.active=None;return []
        packets=[]
        if 'retreat'in a:
            ready,packet=_poll_retreat(a,e,retreat_requeries=retreat_requeries)
            if ready:
                del a['retreat']
                if packet is not None:
                    self.issued[packet]=dict(root=True,presentation=(),retreat=a)
                    packets.append(packet)
            elif a['window'].paid.root!=18101001:return []
            if single and ready:return packets
        if a['pending']is not None:
            if 'player_request' not in a['pending'] and e.clock()>=a['pending']['retry_at']:
                packets.append(a['pending']['raw'])
            return packets
        if action_now(e)<a['next_at']:return packets
        if a['index']>=len(a['window'].specs):
            if 'retreat' not in a and not packets:self.active=None
            return packets
        self.flow_serial=(self.flow_serial+1)&65535
        if self.flow_serial==0:self.flow_serial=1
        spec=a['window'].specs[a['index']]
        raw=build_cast_visual_probe(ROOT,e.actor,self.flow_serial,routine=0x101,caster_direction=a['direction'])
        job=dict(raw=raw,spec=spec,ordinal=a['index']+1,wire_flow=self.flow_serial,retry_at=e.clock(),attempts=0)
        a['pending']=job;self.issued[raw]=job
        return [*packets,raw]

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
        from native_career_action_read import active
        if isinstance(error,OSError) and active(e) is not None:raise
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
    if ctx['private'] and owner.shared_npc is not None and (target is None or target.generation!=w.target_generation):
        raise ValueError('Original shared driver target generation changed')
    ctx['target']=target.actor if target else None
    facts=augment(owner,e,ctx,root=ROOT,flow=flow,generation=e.generation+1,event_id=f'parent-driver-cast:{flow}:{e.generation+1}')
    facts.update(driver_parent_root=w.paid.root,driver_parent_flow=w.paid.flow,driver_parent_generation=w.paid.generation,
        legacy_driver_yin_cost_applied=True)
    from native_player_combat_heguang import FLAG,pojun_area_enabled
    if w.paid.root==18108001:
        facts['heguang_driver_empowered']=w.paid.plan.get(FLAG) is True
    state=e.fresh_state(ctx['scope'])
    from native_zhenwu_visual_resources import CHONGYING_BUFF, check_counter_skill
    # 原 18102001 NeedsStatusFunc 在影合击组或双剑五连期间拦截手动驱影。
    now=action_now(e)
    from native_player_combat_weiming import native_combo
    if (e.members(state,e.actor,'Group',CHONGYING_BUFF,now) or e.members(state,e.actor,'ID',180102,now)
        or native_combo(e,ctx['scope'])):
        raise ValueError('原驱影在影合击或双剑五连期间不可用')
    check_counter_skill(e,state,ctx['scope'],ROOT,flow)
    transition=e.common.quote_skill_out(e,ROOT,ctx)if e.common and e.state else None
    if transition is not None:state=copy.deepcopy(transition['state']);state['version']+=1
    builder=Builder(e.profile,state,facts);builder.add('cast');batch=builder.finish()
    state=batch.apply_to_state(builder.source);meta=skill_metadata(ROOT,e.profile);powers=dict(ctx['powers'])
    binding=None
    from native_skill_cooldowns import binding as bind_cd,build_skill_cooldown
    binding=bind_cd(ROOT);cdkey=binding['cd_id']if binding else ROOT
    if action_now(owner)<owner.cooldowns.get(cdkey,0):raise ValueError('Driver cooldown')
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
    if transition is not None:packets.extend(transition['packets'])
    if binding and meta['cooldown_ms']:packets.append(build_skill_cooldown(binding,total_ms=meta['cooldown_ms']))
    from native_entry_driver_action import prepare_root,complete_root
    completion=prepare_root(action,s,cast,request,ctx,target,changes,cdkey,ack)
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
    owner.cooldowns[cdkey]=action_now(owner)+meta['cooldown_ms']/1000
    s.active=dict(window=w,owner=owner,flow=flow,generation=e.generation,scope=ctx['scope'],profile=profile_fingerprint(e.profile),
        direction=request['caster_direction'],index=0,next_at=action_now(e)+w.specs[0].delay/1000,pending=None,receipt=receipt,
        center=target.physical if target else w.center,generation_map=copy.deepcopy(cast.get('generation_map')),
        shadow_wire=tuple(ctx['wire_position']),shadow_position=tuple(ctx['position']),cancellation=e.cancellation_serial)
    if cast.get('player_relation')is not None:
        relation=cast['player_relation']
        s.active.update(player_binding=(relation.target.token,relation.target_snapshot.entry_id))
    # accepted() groups owned visuals ahead of ordinary packets. Keep the
    # position update with its owned acknowledgement to preserve wire order.
    presentation.extend(s.clear_window())
    if w.paid.root==18108001:
        pojun = pojun_area_enabled(e.profile)
        if target and not (pojun and w.implicit_target):
            from native_zhenwu_driver_visuals import heguang_start
            presentation.extend(heguang_start(e,s.active,target,flow))
        if pojun:
            from native_player_combat_heguang_driver_area import forward_geometry
            s.active['heguang_pojun_geometry']=forward_geometry(s.active)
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
    unexecuted=[]
    if w.paid.root in RETREAT_PARENTS:
        try:s.active['retreat']=_begin_retreat(owner,e,ctx,flow)
        except (ValueError,OSError)as error:
            unexecuted.append(dict(kind='retreat',source_root=ROOT,reason=str(error),executed=False))
    owner.emit('career_driver_parent_started',parent=w.paid.root,flow=flow,stages=len(w.specs),
        unexecuted=unexecuted,policy=POLICY)
    packets=[*result['packets'],*packets,ack]
    if completion is not None:complete_root(completion,s,action,cast,receipt,packets)
    return packets

def _retreat_query(owner,scope,wire,heading,generation,flow):
    from native_career_counter_motion import retreat_points
    points=retreat_points(wire,heading+math.pi,f'driver-retreat:{generation}:{flow}')
    ticket=owner.terrain.request(scope[2],scope[0],scope[1],list(points),wire[2])
    if not ticket:raise ValueError('Original driver retreat terrain unavailable')
    return points,ticket

def _begin_retreat(owner,e,context,flow):
    from native_entry_motion import sample,QUERY_SECONDS
    heading=context.get('original_native_facing_radians')
    if(context.get('original_native_facing_origin')!='original-owned-actor-direction-read-only'
       or type(heading)not in(int,float)or not math.isfinite(heading)):
        raise ValueError('Actual native current body heading unavailable')
    if context.get('original_native_is_air')is True:raise ValueError('Original driver retreat requires ground')
    scope=context['scope'];begin=sample(owner,scope);wire=begin['position']
    origin=tuple(begin['physical_position'])+(wire[3],)
    if origin!=tuple(context['position']):raise ValueError('Actual driver retreat source pose changed')
    points,ticket=_retreat_query(owner,scope,wire,heading,e.generation,flow)
    raw=build_cast_visual_probe(18102201,e.actor,flow,routine=0x101,caster_direction=heading)
    return dict(origin=origin,heading=heading,points=points,ticket=ticket,terrain=owner.terrain,
        deadline=e.clock()+QUERY_SECONDS,raw=raw)


def _poll_retreat(a,e,*,retreat_requeries=None):
    from native_career_counter_motion import grounded_path
    from native_entry_motion import sample,MAX_DRIFT
    from skill_movement_protocol import with_move_path,MovePoint
    job=a['retreat'];owner=a['owner'];scope=a['scope']
    try:
        if a['cancellation']!=e.cancellation_serial or job['terrain']is not owner.terrain:
            raise ValueError('Original driver retreat source was revoked')
        if e.clock()>=job['deadline']:raise ValueError('Original driver retreat ground query expired')
        answer=job['terrain'].take(job['ticket'])
        if answer is None:return False,None
        current=sample(owner,scope);origin=job['origin']
        from native_air_fact import project as project_air
        if(current['position'][3]!=origin[3] or project_air(dict(scope=scope),current).get('original_native_is_air')is True):
            raise ValueError('Actual driver retreat ground origin changed')
        pos=current['physical_position']
        if math.dist(pos[:2],origin[:2])>MAX_DRIFT:
            # 普攻的最后一段前移可晚于驱影请求。只为原朝向内的前移重查脚下地形。
            from native_entry_motion import DISTANCE
            dx=pos[0]-a['shadow_position'][0];dy=pos[1]-a['shadow_position'][1]
            hx=math.cos(job['heading']);hy=math.sin(job['heading'])
            if (a['window'].paid.root!=18101001 or not 0<dx*hx+dy*hy<DISTANCE
                or abs(dx*hy-dy*hx)>MAX_DRIFT):
                raise ValueError('Actual driver retreat ground origin changed')
            wire=current['position']
            points,ticket=_retreat_query(owner,scope,wire,job['heading'],a['generation'],a['flow'])
            rebound=dict(points=points,ticket=ticket,origin=tuple(pos)+(wire[3],))
            if retreat_requeries is not None:retreat_requeries.append((job,copy.deepcopy(rebound)))
            job.update(rebound)
            return False,None
        # 第一处地形采样就是本次施放起点，普攻前移后也能核实当前脚下地面。
        from native_skill_facts import GROUND_TOLERANCE
        path=grounded_path(owner,scope,job['points'],current,answer,origin_tolerance=GROUND_TOLERANCE)
        if len(path)<2:raise ValueError('Original driver retreat path is blocked')
        # Original 18102201 uses a negative dash group. The path retreats
        # while the original body heading stays on the wire.
        return True,with_move_path(job['raw'],[MovePoint(*p)for p in (path[0],path[-1])],job['heading'])
    except (ValueError,OSError)as error:
        owner.emit('career_driver_retreat_rejected',parent=a['window'].paid.root,flow=a['flow'],reason=str(error))
        return True,None

def poll(e):
    s=_service(e);return s.poll()if s else[]

def next_stage_delay(e):
    service=_service(e)
    active=service.active if service is not None else None
    if active is None or active['pending'] is not None:return None
    window=active['window']
    if (active['index']>=len(window.specs) or active['scope']!=e.scope
        or active['generation']!=e.generation or active['cancellation']!=e.cancellation_serial
        or 'retreat' in active and window.paid.root!=18101001):
        return None
    delay=active['next_at']-e.clock()
    return delay if delay>0 else None

def owns(owner,raw):
    e=getattr(owner.c.active[0],'entry_skills',None);s=_service(e)if e else None
    return bool(s and raw in s.issued and (s.active is None or s.active['owner']is owner))

def heguang_near(center,position):
    return position[3]==center[3] and math.dist(center[:3],position[:3])<=HEGUANG_SHADOW_RADIUS


def _targets(owner,e,a,job,ctx,rng,heguang_peers=()):
    registry=bind(owner,e,ctx);w=a['window'];spec=job['spec']
    origin=a['shadow_position']if w.paid.root in(18101001,18103001)else ctx['position']
    if w.paid.root==18101001:
        # 当前“前方范围”：原400cm/300cm高度，影子施放点和锁定朝向。
        # 前半圆为明确本地解释，不声称已恢复refPoint1的原服碰撞算法。
        candidates=within(registry,origin,DAFA_SHADOW_RADIUS,height_cm=DAFA_SHADOW_HEIGHT);direction=a['direction']
        return tuple(t for t in candidates if dafa_front(origin,t.physical,direction)
            and(a['generation_map']is None or a['generation_map'].get(t.actor)==t.generation))
    if w.paid.root==18108001:
        if 'heguang_pojun_geometry' in a:
            from native_player_combat_heguang_driver_area import contains
            from native_player_combat_heguang import POJUN_SHADOW_MAX_CM,POJUN_SHADOW_HEIGHT_CM
            geometry=a['heguang_pojun_geometry']
            candidates=within(registry,geometry[0],POJUN_SHADOW_MAX_CM,height_cm=POJUN_SHADOW_HEIGHT_CM)
            return tuple(sorted((t for t in candidates if contains(geometry,t.physical)
                and(a['generation_map'] is None or a['generation_map'].get(t.actor)==t.generation)),key=lambda t:t.actor))
        center=a['center']
        anchor_view=next((peer for peer in heguang_peers if peer.lease.actor==w.target),None)
        if anchor_view is not None:
            center=tuple(anchor_view.context['position'])
        elif (w.target>>48)&15!=1:
            # NPC 使用原代次的位置。真人失去可选资格后保留最后一次有效回执位置。
            try:anchor=selected(registry,w.target)
            except ValueError:anchor=None
            node=owner.state['mobs'].get(w.target)if not ctx['private']else None
            if anchor is not None and anchor.generation==w.target_generation:center=anchor.physical
            elif node and node.get('generation')==w.target_generation:center=tuple(node['physical_position'])
        a['center']=center
        candidates=within(registry,center,HEGUANG_SHADOW_RADIUS)
        if a['generation_map']is not None:candidates=tuple(t for t in candidates if a['generation_map'].get(t.actor)==t.generation)
        peers=tuple(peer for peer in heguang_peers if heguang_near(center,peer.context['position']))
        if not candidates and len(peers)==1:return peers
        candidates=(*candidates,*peers)
        return (candidates[rng.randrange(len(candidates))],)if candidates else()
    if w.paid.root==18105001:
        try:return (selected(registry,w.target),)
        except ValueError:return ()
    from native_career_area_owner import geometry,_direction,inside_shape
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
        if w.automatic and (target.actor,target.generation)!=(w.target,w.target_generation):continue
        q=target.physical;distance=math.dist(origin[:3],q[:3])
        if q[3]!=origin[3]or not g['distanceMin']<=distance<=g['scalar_max']:continue
        if shape in('selected_point','prefix_selected_only')or inside_shape(g,center,direction,q):
            result.append(target)
    return tuple(sorted(result,key=lambda t:t.actor))

def _phase(owner,e,a,job,context,builder,rng,target_count,player_count=None,damage_count=None):
    w=a['window'];facts=augment(owner,e,context,root=ROOT,flow=a['flow'],generation=a['generation'],ordinal=job['ordinal'],phase=job['spec'].leaf,
        event_id=f'driver-parent:{a["generation"]}:{a["flow"]}:{job["ordinal"]}:{context.get("target")or 0}')
    facts.update(driver_parent_root=w.paid.root,driver_parent_flow=w.paid.flow,driver_parent_generation=w.paid.generation,
        shadow_hit=True,actual_skill_id=job['spec'].leaf,target_count=target_count,damage_source='owner')
    if player_count is not None:
        facts.update(target_player_count=player_count,player_target_count=player_count)
    if w.paid.root==18101001:
        facts['coefficient_policy']='LOCAL current Daofa driver50percent of complete18101101/18101301/18101401 coefficient sum;original18101501 presentation'
    if w.paid.plan.get('original_manual_chain'):
        facts['manual_combo_key']=w.paid.plan['original_manual_chain']['combo_key']
        facts['zhenwu_empowered_combo']=w.paid.plan['original_manual_chain']['zhenwu_empowered']
    if builder is None:builder=Builder(e.profile,e.fresh_state(context['scope']),facts)
    before=builder.add('before_damage',**facts)if facts.get('target')else None
    modifiers=dict(before.modifiers)if before else{}
    if before and w.paid.root==18105001:modifiers['damage_multiplier']=modifiers.get('damage_multiplier',1)*.5
    if before and damage_count is not None:
        from native_player_combat_heguang import pojun_area_multiplier
        modifiers['damage_multiplier']=modifiers.get('damage_multiplier',1)*pojun_area_multiplier(damage_count)
    modifier=bind_math(modifiers,actor=e.actor,target=facts['target'],root=ROOT,skill=job['spec'].leaf,
        scope=context['scope'],flow=a['flow'],generation=a['generation'],phase='LOCAL-driver:'+str(job['ordinal']))if before else None
    quoted=copy.copy(owner);quoted.rng=rng
    return Phase(PHASE_SEAL,owner,e,dict(root=ROOT,flow=a['flow'],generation=a['generation'],skill=job['spec'].leaf,ordinal=job['ordinal'],kind='dedicated'),
        e.scope,copy.deepcopy(e.state),e.generation,e.serial,profile_fingerprint(e.profile),builder,facts,rng,quoted,modifier,None,(),job['spec'].leaf)

def _quote_stage_targets(owner,e,a,job,ctx,targets,rng,shared,geometry,target_count,player_count,damage_count):
    from native_shenbing_hit import quote_player
    from world_mob_combat import _mob,_context as world_context
    catalog=job['spec'].catalog
    if geometry is not None:
        catalog=copy.deepcopy(catalog)
        from native_player_combat_heguang import POJUN_SHADOW_MAX_CM
        for skill in (job['spec'].leaf,job['spec'].row['id']):
            node=catalog['nodes'].get(str(skill))
            if node and node.get('selection') is not None:
                node['selection']['distanceMax']=POJUN_SHADOW_MAX_CM
    builder=None
    for target in targets:
        tctx=dict(ctx,target=target.actor)
        phase=_phase(owner,e,a,job,tctx,builder,rng,target_count,player_count,damage_count);builder=phase.builder
        origin=geometry[0] if geometry is not None else (
            a['shadow_position']if a['window'].paid.root in(18101001,18103001)else ctx['position'])
        caster=player_from_profile(e.profile,e.actor,hp=owner.store.state.powers[0],dingli=ctx['powers'].get(3),position=origin)
        if geometry is not None or a['window'].paid.root in(18101001,18103001):caster=replace(caster,attack_source_actor=0)
        caster=e.modify_combatant(caster)
        caster=replace(caster,learned_skills=tuple(set(caster.learned_skills)|{job['spec'].leaf}),skill_catalog=job['spec'].catalog)
        npc=(owner._npc(target.before if shared is not None else target.node)if ctx['private']else
            _mob(target.before,world_context(owner.state),generation=target.generation,service_actor_ids=owner.c.npcs.by_actor))
        try:
            plan=quote_player(phase.quote_owner,job['spec'].leaf,caster,npc,root=ROOT,context=tctx,rng=rng,
                career_modifiers=phase.math,aggregate_combo=False,policy='offline-dungeon-combat-v1',
                catalog_data=catalog)
        except DamageRejected as error:
            if error.args!=('target_out_of_range',):raise
            continue
        if a['window'].paid.root==18101001:
            plan['career_driver_coefficient']=dict(policy=phase.facts['coefficient_policy'],original_formula_recovered=False,
                source_leaves=(18101101,18101301,18101401),factor=.5)
        resolved_hit(phase,plan)
        if(a['window'].paid.root==18105001 and not plan['killed'] and any(hit['hit'] for hit in plan['hits'])
           and phase.facts.get('target_control_immune')is False):
            builder.actions.append(dict(kind='control',source_root=ROOT,target=target.actor,control='knockup',seconds=2,
                require_trusted_hostile=True,require_not_control_immune=True,native_animation_verified=False))
        yield phase,target,plan

def accept(owner,raw,*,completion=None):
    """Original accepted() hook before its ordinary/default dispatch."""
    if not owns(owner,raw):return None
    pose=owner.wudu_entry_pose if getattr(owner,'context',None)is not None else owner.basic_attack_pose
    with pose():return _accept(owner,raw,completion=completion)

def grant_heguang_launch_yang(builder,ordinal,generation,flow):
    if ordinal!=5 or selected_knack(builder.profile,18108300):return
    own=builder.state[NAMESPACE]['0']
    receipt=f'once:yang:{ROOT}:{generation}:{flow}'
    if receipt not in own['once']:
        current,maximum=builder.powers[10]
        builder.powers[10]=(min(maximum,current+1),maximum)
        own['once']=(own['once']+[receipt])[-512:]


def _finish_stage(s,a,job,at):
    a['index']+=1
    delay=a['window'].specs[a['index']].delay/1000 if a['index']<len(a['window'].specs)else 0
    a['next_at']=at+job['spec'].hold+delay
    a['pending']=None
    raw=job['raw']
    s.issued[raw]=dict(done=True,raw=raw)
    while len(s.issued)>512:s.issued.pop(next(iter(s.issued)))

def _accept(owner,raw,*,completion=None):
    e=owner.c.active[0].entry_skills;s=_service(e)
    record=s.issued[raw]
    if record.get('root'):
        retreat=record.get('retreat')
        if retreat is not None:
            s.issued[raw]=dict(done=True,raw=raw)
            if(s.active is not retreat or e.generation!=retreat['generation']or e.scope!=retreat['scope']
               or e.cancellation_serial!=retreat['cancellation']):return []
        return [*record['presentation'],raw]
    a=s.active
    shared_phase=record.get('shared_phase')
    if shared_phase is not None and shared_phase.get('done'):
        if a and a.get('pending') is record:s.active=None
        return []
    if not a or a.get('pending')is not record:
        if shared_phase is not None:shared_phase['valid']=False
        return []
    window=a['window']
    if (e.generation!=a['generation'] or e.scope!=a['scope'] or profile_fingerprint(e.profile)!=a['profile']
        or (window.automatic or window.target==0) and e.cancellation_serial!=a['cancellation']):
        if shared_phase is not None:shared_phase['valid']=False
        s.active=None;return []
    cast_key=(window.paid.root if window.automatic else ROOT,a['flow'])
    if window.automatic:
        original=owner.casts.get(cast_key)
        if (original is None or not original['charged'] or original['entry_controller']!=id(e)
            or original['entry_generation']!=a['generation']):
            s.active=None;return []
    job=record
    if 'player_request'in job:return []
    try:ctx=_context(owner,e)
    except ValueError:ctx=None
    if ctx is None or tuple(ctx['scope'])!=a['scope']:
        if shared_phase is not None:shared_phase['valid']=False
        s.active=None;return []
    from native_player_combat_driver import ACK_SECONDS,accept as accept_player,area_peers,resume_daofa
    from native_player_combat_heguang_driver_area import AREA,contains,begin as begin_heguang_area,collect as collect_heguang_area,resume as resume_heguang_area
    if AREA in job:
        area=job[AREA]
        if area['applying']:return resume_heguang_area(owner.c.player_combat,a,job)
        contacts=collect_heguang_area(owner.c.player_combat,a,job)
        if contacts is None:return []
        area['hit_peers']=contacts
    if 'daofa_targets'in job:return resume_daofa(owner.c.player_combat,a,job)
    player_selected=(a['window'].target>>48)&15==1
    daofa_public=a['window'].paid.root==18101001 and not ctx['private']
    daofa_area=daofa_public and a['window'].target==0
    heguang=a['window'].paid.root==18108001
    heguang_public=heguang and not ctx['private']
    pojun_geometry=a.get('heguang_pojun_geometry')
    if player_selected and not (daofa_public or heguang_public):
        try:return accept_player(owner.c.player_combat,a,job)
        except ValueError as error:
            s.active=None;owner.emit('career_driver_player_rejected',reason=str(error),policy=POLICY);return []
    from native_dungeon_units import target as dungeon_target,prepare_death,install_hits
    from native_longshou_party_combat import service as shared_service,stage_phase as stage_shared_phase
    shared=shared_service(owner) if ctx['private'] else None
    if shared is not None:
        shared_phase=job.setdefault('shared_phase',dict(root=ROOT,flow=a['flow'],generation=a['generation'],
            ordinal=job['ordinal'],skill=job['spec'].leaf,valid=True))
        window=a['window']
        try:live=selected(bind(owner,e,ctx),window.target)
        except ValueError:live=None
        if not (window.automatic and pojun_geometry is not None) and (live is None or live.generation!=window.target_generation):
            shared_phase['valid']=False;s.active=None;return []
        if shared.gate(raw,shared_phase,resume=accept):return []
    elif ctx['private'] and window.paid.root not in (18101001,18108001):
        actual_target=dungeon_target(owner,a['window'].target)
        if actual_target is None or actual_target['hp'][0]<=0:
            s.active=None;return []
    ctx=dict(ctx,target=None,target_powers={})
    rng=copy.deepcopy(owner.rng);phase=None
    peers=area_peers(getattr(owner.c,'player_combat',None),a)if daofa_public or heguang_public else ()
    if pojun_geometry is not None:
        if AREA not in job:
            peers=tuple(sorted((p for p in peers if contains(pojun_geometry,p.context['position'])),key=lambda p:p.lease.actor))
            if peers:
                begin_heguang_area(owner.c.player_combat,a,job,peers,owner.rng.getstate())
                contacts=collect_heguang_area(owner.c.player_combat,a,job)
                if contacts is None:return []
                job[AREA]['hit_peers']=contacts
        if AREA in job:
            live={(peer.lease.token,peer.entry_id) for peer in peers}
            peers=tuple(peer for peer in job[AREA]['hit_peers'] if (peer.lease.token,peer.entry_id) in live)
    whiff=job.get('heguang_whiff')is True
    targets=()if whiff else _targets(owner,e,a,job,ctx,rng,peers if heguang_public else ())
    if heguang and shared is None and pojun_geometry is None and not targets and not whiff:
        s.active=None;return []
    if heguang_public and pojun_geometry is None and targets and any(targets[0] is candidate for candidate in peers):
        from native_player_combat_relation import Rejected
        from native_player_combat_transfer import TransferRejected
        from native_raid_team import TeamRejected
        previous_rng=owner.rng.getstate();owner.rng.setstate(rng.getstate())
        try:return accept_player(owner.c.player_combat,a,job,peer=targets[0])
        except (Rejected,TransferRejected,TeamRejected)as error:
            owner.emit('career_driver_player_rejected',reason=str(error),policy=POLICY)
            targets=()
        finally:
            if 'player_request'not in job:owner.rng.setstate(previous_rng)
    peer=peers[0]if daofa_public and not daofa_area and peers else None
    if daofa_public and not targets:
        if peer is not None:
            try:return accept_player(owner.c.player_combat,a,job,peer=peer)
            except ValueError as error:
                owner.emit('career_driver_player_rejected',reason=str(error),policy=POLICY)
        if player_selected:s.active=None;return []
    world=None if ctx['private']else copy.deepcopy(owner.state);quotes=[];primary_deaths=[];damages=[];tail=[];quoted_targets=[]
    draft=copy.deepcopy(owner.store.state);receipt='driver-phase:'+_hash((ctx['scope'],a['generation'],a['flow'],job['ordinal']))
    if ctx['private']and receipt in draft.travel['instance']['casts']:return []
    from world_mob_combat import _context as world_context,apply_quote
    player_count=len(peers)if pojun_geometry is not None else None
    target_count=len(targets)+(player_count or 0)
    damage_count=None
    empowered_pojun=False
    if pojun_geometry is not None:
        from native_player_combat_heguang import FLAG
        empowered_pojun=a['window'].paid.plan.get(FLAG) is True
        damage_count=target_count if empowered_pojun else player_count
    if empowered_pojun:
        # Keep reward RNG outside the replay so a different damage tier cannot change later hit rolls.
        start_rng=rng.getstate()
        for _ in range(3):
            rng.setstate(start_rng)
            target_plans=tuple(_quote_stage_targets(owner,e,a,job,ctx,targets,rng,shared,pojun_geometry,
                                                 target_count,player_count,damage_count))
            hits=sum(any(hit['hit'] for hit in plan['hits']) for _,_,plan in target_plans)
            if hits+player_count==target_count:break
            target_count=damage_count=hits+player_count
        else:raise ValueError('Empowered Heguang NPC hit count did not converge before Store')
    else:
        target_plans=_quote_stage_targets(owner,e,a,job,ctx,targets,rng,shared,pojun_geometry,
                                         target_count,player_count,damage_count)
    for phase,target,plan in target_plans:
        quoted_targets.append(target)
        quote=dict(context=world_context(owner.state)if not ctx['private']else dict(owner=e.actor,map_id=ctx['scope'][1],scene=ctx['scope'][2]),
            receipt=receipt,target=target.actor,generation=target.generation,template_id=target.before.get('template_id'),
            expected_position=target.physical,damage_plan=plan,death_token=f'{ctx["scope"][2]}:{target.actor}:{target.generation}'if plan['killed']else None,
            resources_consumed=False,rewards=None)
        quotes.append(quote)
        if ctx['private'] and shared is None:
            instance=draft.travel['instance'];instance['hp'][str(target.actor)]=list(plan['new_hp'])
            if plan['killed']:
                prepare_death(owner,draft,target.node,rng)
                primary_deaths.append(target.actor)
        elif not ctx['private']:
            world['receipts']=list(owner.state['receipts'])
            world,_=apply_quote(world,quote)
        if plan['damage']:damages.append(damage_row(target.actor,plan))
        if shared is None:tail.append(build_unit_powers(target.actor,hp=plan['new_hp'],dingli=plan['new_dingli']))
        if shared is None and plan['killed']:
            import time
            tail.append(build_unit_dead(target.actor,timestamp=int(time.time())))
    targets=quoted_targets
    if not quotes:phase=_phase(owner,e,a,job,ctx,None,rng,0)
    phase.builder.actions[:]=[a for a in phase.builder.actions if not(a.get('kind')=='delegate_mechanic'and a.get('feature')=='driver.coefficients')]
    if ctx['private']:draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
    else:world['receipts']=[*owner.state['receipts'],receipt][-512:]
    if a['window'].paid.root==18108001:
        grant_heguang_launch_yang(phase.builder,job['ordinal'],a['generation'],a['flow'])
    feedback=append_damage_feedback(raw,damages,caster=e.actor,skill_id=ROOT,request_flow=job['wire_flow'])if damages else raw
    # 专用子动作已由stage_packets播放；伤害回包不能再次启动181020驱影起手并覆盖它。
    feedback=bytearray(feedback);struct.pack_into('>H',feedback,35+8*feedback[32],0);feedback=bytes(feedback)
    commit=finish(phase,e.fresh_state(ctx['scope']),ctx,None,{},draft,world_draft=world,resolved=True,primary_deaths=tuple(primary_deaths),primary_quotes=tuple(quotes))
    # Last fresh checks precede the one original Store; an I/O failure leaves
    # exactly this issued stage queued with unchanged namespaces/HP/RNG.
    if s.active is not a or a['pending']is not job or e.generation!=a['generation']:raise ValueError('Driver stage source changed')
    def install_committed():
        result=install_phase(commit);_effect(owner).powers.update(result['changes'])
        if ctx['private']:
            if shared is None:tail.extend(install_hits(owner,quotes,derived=result['quotes'],effects=commit.action))
        else:
            cast=owner.casts[cast_key]
            owner._install_hit(result['world'],[*quotes,*result['quotes']],cast_key,dict(cast,entry_controller=id(e)),dict(skill_id=ROOT))
        if damages:
            from npc_terrain import show_native_damage_if_missing
            show_native_damage_if_missing(owner.terrain,ctx['scope'],feedback)
        from native_zhenwu_driver_visuals import stage_packets
        powers=[build_unit_powers(e.actor,powers=result['changes'])]if result['changes']else[]
        if pojun_geometry is not None:
            from native_player_combat_heguang_driver_area import stage_packets as pojun_packets
            aim=(*(t.actor for t in targets),*(p.lease.actor for p in peers))
            packets=[*pojun_packets(e,job,pojun_geometry,aim),feedback,*tail,*result['packets'],*powers]
            owner.emit('career_driver_parent_phase_committed',parent=window.paid.root,flow=a['flow'],ordinal=job['ordinal'],
                damage=sum(q['damage_plan']['damage']for q in quotes),targets=[q['target']for q in quotes],policy=POLICY)
            if peers:
                job['area_npc_receipt']=receipt
                owner.rng.setstate(rng.getstate())
                from native_player_combat_heguang_driver_area import apply as apply_heguang_area
                return [*packets,*apply_heguang_area(owner.c.player_combat,a,job,peers,target_count,
                                                       damage_count,rng.getstate())]
            _finish_stage(s,a,job,action_now(e))
            return packets
        if daofa_area and peers:
            from types import SimpleNamespace
            job.update(area_npc_receipt=receipt,daofa_targets=peers,daofa_deadline=e.clock()+ACK_SECONDS)
            aim=(*targets,*(SimpleNamespace(actor=view.lease.actor)for view in peers))
            return [*stage_packets(e,a,job,aim),feedback,*tail,*result['packets'],*powers,
                    *resume_daofa(owner.c.player_combat,a,job)]
        if peer is not None:
            job['area_npc_receipt']=receipt
            # NPC 已提交。真人目标若在其后离开或撤销切磋，只结束真人部分。
            try:
                player_packets=accept_player(owner.c.player_combat,a,job,peer=peer)
            except ValueError as error:
                owner.emit('career_driver_player_rejected',reason=str(error),policy=POLICY)
            else:
                return [*stage_packets(e,a,job,targets),feedback,*tail,*result['packets'],*powers,*player_packets]
        _finish_stage(s,a,job,action_now(e))
        owner.emit('career_driver_parent_phase_committed',parent=a['window'].paid.root,flow=a['flow'],ordinal=job['ordinal'],
            damage=sum(q['damage_plan']['damage']for q in quotes),targets=[q['target']for q in quotes],policy=POLICY)
        return [*stage_packets(e,a,job,targets),feedback,*tail,*result['packets'],*powers]

    if shared is not None:
        def finish_shared():
            owner._commit(commit.store)
            return install_committed()
        return stage_shared_phase(owner,shared_phase,raw,ctx,None,commit,quotes,commit.store,finish_shared)
    try:
        if ctx['private']:owner._commit(commit.store)
        else:owner.store._commit(commit.store);owner.mall._restore()
    except OSError:
        if completion is not None:raise
        job['attempts']+=1;job['retry_at']=e.clock()+.3
        if job['attempts']>3:s.active=None
        return []
    packets=install_committed()
    if completion is not None:
        from native_entry_driver_action import complete_hit
        s.last_completion=complete_hit(completion,s,a,job,commit,receipt,quotes,packets)
    return packets
