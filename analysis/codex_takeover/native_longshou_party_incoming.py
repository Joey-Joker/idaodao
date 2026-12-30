"""共享谢晋原来袭：受方本人提交防护/HP后，唯一NPC owner推进调度。

不创建受方boss、不借玩家或机关授权。伤害、定力、职业防护、蝙蝠与神兵
沿原报价和Incoming管线；NPC反击/死亡只回原NPC Store。
"""
from dataclasses import dataclass,replace,asdict
import copy,hashlib,math,random,struct,time
from native_raid_team import TeamRejected
from native_dungeon_damage import DamageRejected,Combatant,CombatStats,POLICY,quote_npc_attack
from native_longshou_party import SharedNpcTarget

_SEAL=object()


def _hash(value):return hashlib.sha256(repr(value).encode('utf8')).hexdigest()


def seal_attack(attack):
    return _hash(tuple(attack[key]for key in(
        'event','owner','target','target_scene','generation','npc_identity','skill','flow',
        'npc','rng_before','npc_combat','phase','job','offset','skill_count','data','before_flow','aim','provider'))
        +(attack.get('leizang'),attack.get('leizang_final_attack'),attack.get('miaotianwang'),attack.get('azhu_at')))


@dataclass(frozen=True)
class Source:
    seal:object
    attack:object
    member:object
    actor:int
    skill:int
    flow:int
    signature:str
    def __deepcopy__(self,memo):return self


class Pending:
    def __init__(self,attack,member):
        self.attack=attack;self.member=member;self.prepared=None;self.committed=False
    @property
    def blocked(self):return not self.member.closed and self.attack['status']not in('complete','rejected','retired_committed')


def bind_source(source,*,registry,actor,skill,flow):
    if type(source)is not Source or source.seal is not _SEAL:raise ValueError('共享NPC实际来袭来源缺失')
    if(actor,skill,flow)!=(source.actor,source.skill,source.flow):raise ValueError('共享NPC来袭技能身份不符')
    validate_source(source,registry=registry)
    return source


def validate_source(source,*,registry=None,check_snapshots=True):
    if type(source)is not Source or source.seal is not _SEAL:raise ValueError('共享NPC来袭凭据不符')
    a=source.attack;m=source.member
    if source.signature!=a['seal']or source.signature!=seal_attack(a):
        raise ValueError('共享NPC来袭封存资料被改写')
    with m.manager.registry.lock:
        m._own(live=not a.get('target_committed',False))
        job=m.encounter.combat_active
        if job is None or(job['kind'],job['event'],job['source'],job['target'])!=('incoming',a['event'],a['owner'],a['target']):
            raise ValueError('共享NPC来袭预约已撤销')
        if m.lease.token!=a['target']or m.encounter.generation!=a['generation']or m.encounter.npc_identity!=a['npc_identity']:
            raise ValueError('共享NPC来袭成员或代次改变')
        if registry is not None and(registry.owner is not m.runtime or registry.controller is not m.runtime.c.active[0].entry_skills):
            raise ValueError('共享NPC来袭受方不是本人职业owner')
        if check_snapshots and(m.closed or m.encounter.closed or not m.ready or m.scene!=a['target_scene']):
            raise ValueError('共享NPC来袭受方已经离场')
    if registry is None:
        from native_career_target_registry import bind
        r=m.runtime;e=r.c.active[0].entry_skills
        registry=bind(r,e,dict(scope=(e.actor,m.encounter.map_id,r.scene,m.instance)))
    from native_longshou_party_combat import selected
    target=selected(registry,source.actor)
    if target is None or target.generation!=a['generation']or target.before!=a['npc']:
        raise ValueError('共享NPC来袭真实攻击快照不符')
    return target


def source_for(member):
    pending=getattr(member,'incoming',None)
    if pending is None or not pending.blocked:return None
    a=pending.attack
    if a['target']!=member.lease.token:return None
    return Source(_SEAL,a,member,a['npc']['actor'],a['skill'],a['flow'],a['seal'])


def begin(r,skill,phase,job,offset,skill_count,data,position,*,azhu_aim=None):
    """由原AI已选技能、原前摇/距离检查之后调用；本方法不扣任何玩家HP。"""
    member=r.shared_npc if azhu_aim is None else azhu_aim.hub.owner
    if member is None or not member.is_owner:raise ValueError('共享NPC来袭只能由唯一NPC owner产生')
    from native_longshou_party_combat import bind
    service=bind(member);encounter=member.encounter
    with member.manager.registry.lock:
        target=encounter.members.get(encounter.selected) if azhu_aim is None else azhu_aim.target
        if target is None or target.closed or not target.ready or target.snapshot is None:return []
        target_token=target.lease.token;target_scene=target.scene
    flow=(r.flow+1)&65535
    event=f'shared-npc:{member.instance}:{encounter.generation}:{skill}:{flow}'
    if not service.acquire_incoming(event,target_token):return []
    active=encounter.combat_active
    if azhu_aim is not None:active['npc_at']=azhu_aim.action.at
    npc=copy.deepcopy(active['npc'])
    if(npc['row']['boss_id'],npc['row']['template_id'],r.context['map_id'])!=(
        encounter.boss_id,encounter.template_id,encounter.map_id):raise ValueError('共享来袭与原场次首领身份不符')
    from native_dungeon_units import position as npc_position
    caster=replace(r._npc(),position=npc_position(npc,active['npc_at'])[0])
    attack=dict(event=event,owner=member.lease.token,target=target_token,target_scene=target_scene,
        npc=npc,npc_identity=active['npc_identity'],generation=active['generation'],skill=skill,flow=flow,
        phase=phase,job=copy.deepcopy(job),offset=offset,skill_count=skill_count,data=copy.deepcopy(data),
        npc_combat=asdict(caster),rng_before=r.rng.getstate(),status='pending',target_committed=False,
        before_flow=r.flow,aim=tuple(position),provider=r.attack_provider is not None)
    if azhu_aim is not None:attack['azhu_at']=azhu_aim.action.at
    attack['seal']=seal_attack(attack)
    with member.manager.registry.lock:
        member.incoming=Pending(attack,member)
        if target is not member:target.incoming=Pending(attack,target)
    event_name='shared_xiejin_incoming_queued' if azhu_aim is None else 'azhu_shared_npc_incoming_queued'
    r.emit(event_name,instance=r.instance,target=target.lease.actor,skill=skill,flow=flow)
    return []


def _caster(a):
    values=copy.deepcopy(a['npc_combat']);values['stats']=CombatStats(**values['stats'])
    return Combatant(**values)


def _quote(member,source,*,action=None):
    r=member.runtime;e=r.c.active[0].entry_skills;a=source.attack
    sample=r._sample()
    if sample is None:raise DamageRejected('shared_incoming_missing_actual_pose')
    position=tuple(sample[0]);npc=a['npc'];skill=a['skill'];job=a['job'];now=r.clock()
    environment=None;stack_read=None
    if action is not None:
        if action.at<a['azhu_at']:raise ValueError('阿筑受击早于首领原动作')
        now=action.at
    if 'leizang' in a:
        from native_leizang_shared import environment as leizang_environment
        environment=leizang_environment(source)
        from native_leizang_stacks_read import bind as bind_stack_read
        stack_read=bind_stack_read(r,e,environment)
        if stack_read is not None:
            position=environment.position;now=stack_read.at
    if 'miaotianwang' in a:
        from native_miaotianwang_shared import environment as miao_environment
        environment=miao_environment(source)
    physical=a['npc_combat']['position']
    if position[3]!=physical[3]:raise DamageRejected('shared_incoming_layer_changed')
    scope=(e.actor,member.encounter.map_id,r.scene,member.instance);powers=dict(r.effect.powers);powers.update(r.store.state.powers)
    if powers[0][0]<=0:raise DamageRejected('shared_incoming_target_dead')
    if 'leizang' not in a and 'leizang_final_attack' not in a and 'miaotianwang' not in a:
        from native_career_sister_incoming import prepare_attack
        selection=a['data']['nodes'][str(skill)].get('selection')or{}
        area=selection.get('method')in(2,5)and selection.get('modelType')in(2,3,4)
        sister=prepare_attack(r,e,skill,a['flow'],position,is_area_damage=area,shared_source=source)
        if sister is not None:
            return dict(store=sister.proposal.after_store_state,store_before=r.store.state,
                entry_before=copy.deepcopy(e.state),plan=sister.quote,sister_attack=sister)
        from native_taibai_current_source import check_feiyan_npc_target
        check_feiyan_npc_target(e,selection,scope,now)
    import native_career_incoming as career_incoming
    import native_career_action_owner as actions
    ctx=dict(scope=scope,position=position,private=True,powers=powers,_shared_npc_incoming=source)
    if action is not None:ctx=action.context(ctx)
    if stack_read is not None:ctx.update(_leizang_stack_read=stack_read,now=now)
    defence=career_incoming.bind(r,e,ctx,attacker=npc['actor'],skill=skill,flow=a['flow'],
        action_owner=actions,shared_npc_source=source)
    defender=defence.pre_quote_stats(r._player(position,context=ctx if action is not None else None))
    rng=random.Random();rng.setstate(a['rng_before'])
    args=dict(incoming=True,**defence.quote_arguments())
    r.document_control.avoid(skill,position)
    if job and job['stages'][job['index']]['cast_ms']and not r.attack_provider.inside_windup(skill,physical,position,job['direction']):
        raise DamageRejected('outside_original_aim_at_impact')
    caster=_caster(a)
    if 'leizang_final_attack' in a:
        from native_leizang_offline_shared import environment as final_environment
        environment=final_environment(source)
        plan=environment.quote(defender,incoming=True,incoming_modifiers=args.get('incoming_modifiers'))
    elif environment is not None:
        plan=environment.quote(defender,incoming=True,incoming_modifiers=args.get('incoming_modifiers'))
    elif r.document_control.knee(skill):
        plan=r.document_control.quote_knee(skill,caster,defender,policy=POLICY,rng=rng,now=now,**args)
    elif a['provider']:
        plan=r.attack_provider.quote_npc_attack(member.encounter.map_id,member.encounter.boss_id,skill,caster,defender,
            policy=POLICY,rng=rng,now=now,**args)
    else:plan=quote_npc_attack(skill,caster,defender,policy=POLICY,rng=rng,catalog_data=a['data'],**args)
    if plan['non_damaging']:raise DamageRejected('shared_original_non_damaging')
    if environment is None:defence.attach_npc_quote(plan)
    else:defence.attach_environment_quote(plan)
    from native_combat_effect_pipeline import quote,validate
    shield=getattr(e,'bianfu_controller',None);god=getattr(r.c,'shenbing_combat',None)
    read=action if action is not None else stack_read
    incoming=quote(scope,a['event'],plan['incoming_damage'],powers,(defence,shield,god),action_read=read)
    import native_bianfu_local_bridge as bridge
    local_fx=bridge.prepare_incoming(r,e,incoming,dict(ctx,powers=powers),action_read=read)
    transition=next(s.transition for s in incoming.stages if s.controller is defence)
    if local_fx:
        transition=defence.compose_auxiliary(transition,local_fx)
        incoming=replace(incoming,stages=tuple(replace(s,transition=transition)if s.controller is defence else s for s in incoming.stages))
    original=plan
    plan=career_incoming.protect_incoming_dingli(plan,transition)
    changes=incoming.power_changes();final_dp=tuple(plan['new_dingli'])
    if 3 in changes:
        cur,mx=changes[3];loss=plan['expected_dingli'][0]-plan['new_dingli'][0]
        final_dp=(max(0,min(mx,cur-loss)),mx);changes[3]=final_dp
    plan=dict(plan,damage=incoming.feedback_damage,new_hp=incoming.hp_after,new_dingli=final_dp,killed=incoming.killed)
    control=r.document_control.prepare(skill,plan,incoming,position,environment=environment)
    proposed=god.replace_state(r.store.state,incoming)if god else copy.deepcopy(r.store.state)
    proposed.powers[0]=tuple(plan['new_hp'])
    for index,pair in changes.items():
        if index in(0,1,4):proposed.powers[index]=pair
    # Shared NPC HP/death is represented by independent quotes; target Store stays personal.
    remote_deaths=tuple(row['receipt']for row in transition.effects.death_requests)
    proposed=defence.merge_store_proposal(transition,proposed,death_owner_prepared=remote_deaths)
    if environment is not None:environment.stage(proposed,control)
    from native_dungeon_leizang import Leizang
    if type(r.document_mechanics)is Leizang:r.document_mechanics.stage_boundary(proposed)
    from native_dungeon_miaotianwang import MiaoTianwang
    if type(r.document_mechanics)is MiaoTianwang:r.document_mechanics.stage_boundary(proposed)
    from native_miaotianwang_shared import stage_boundary as miao_boundary
    miao_boundary(r,proposed)
    from native_career_sister_incoming import prepare_owner_death
    sister_death=prepare_owner_death(r,e,proposed,state=transition.effects.state,event_id=incoming.event_id)
    if sister_death is not None:
        proposed=sister_death.after_store_state;sister_death.service.validate(sister_death)
        transition=defence.precompose_sister_death(transition,sister_death)
        incoming=replace(incoming,stages=tuple(replace(s,transition=transition)if s.controller is defence else s for s in incoming.stages))
    from native_changsheng_fusion_puppet import prepare_owner_death as puppet_owner_death
    puppet_death=puppet_owner_death(r,e,proposed,transition.effects)
    if puppet_death is not None:proposed=puppet_death.after_store_state
    from native_career_target_runtime import incoming_prepare
    motion=incoming_prepare(r,e,transition,proposed)
    from native_career_speed_runtime import incoming as prepare_speed
    speed=prepare_speed(r,e,transition,proposed)
    from native_career_self_conditions import prepare_incoming,validate as validate_break
    self_break=prepare_incoming(r,e,incoming,original,plan,proposed,final_dingli=final_dp)
    validate_break(self_break);validate(incoming,scope,powers)
    for support in local_fx:bridge.validate(support,support.before_powers)
    from native_dungeon_packets import build_npc_attack,build_unit_powers
    from skill_protocol import build_cast_visual_probe
    direction=job['direction']if job else math.atan2(position[1]-physical[1],position[0]-physical[0])
    packets=(list(build_npc_attack(skill,npc['actor'],a['flow'],routine=0x101,direction=direction,target=e.actor,
        damage=plan['damage'],current_hp=plan['new_hp'][0],maximum_hp=plan['new_hp'][1],critical=int(any(h['critical']for h in plan['hits']))))
        if plan['damage']else[build_cast_visual_probe(skill,npc['actor'],a['flow'],routine=0x101,caster_direction=direction)])
    packets.append(build_unit_powers(e.actor,dingli=final_dp))
    if control is not None:packets=control.feedback(packets)
    azhu_death=None
    if action is not None and plan['killed']:
        from native_dungeon_azhu_combat import member_control
        azhu_death=member_control(r.document_mechanics,proposed,'player-death')
    return dict(store=proposed,store_before=r.store.state,entry_before=copy.deepcopy(e.state),powers=powers,plan=plan,
        original=original,defence=defence,transition=transition,incoming=incoming,changes=changes,control=control,
        local_fx=local_fx,sister_death=sister_death,puppet_death=puppet_death,motion=motion,speed=speed,self_break=self_break,
        packets=packets,rng_after=rng.getstate(),direction=direction,remote_deaths=remote_deaths,azhu_death=azhu_death)


def _receive(pending,*,action=None):
    m=pending.member;r=m.runtime;e=r.c.active[0].entry_skills;a=pending.attack
    source=source_for(m);validate_source(source)
    if 'leizang_final_attack' in a:
        from native_leizang_offline_shared import validate_hit
        validate_hit(source)
    if pending.prepared is None:pending.prepared=_quote(m,source,action=action)
    p=pending.prepared
    if r.store.state is not p['store_before']or e.state!=p['entry_before']:raise ValueError('共享来袭受方保留状态在提交前改变')
    if 'sister_attack'in p:return _receive_sister(pending,action=action)
    from native_combat_effect_pipeline import validate,committed
    validate(p['incoming'],p['incoming'].scope,p['powers'])
    # Every packet and target-side NPC plan is prepared before the durable personal write.
    with m.manager.registry.lock:
        if a['status']!='pending':raise DamageRejected('shared_incoming_retired_before_commit')
        a['target_commit_started']=True
    r._commit(p['store'])
    with m.manager.registry.lock:
        a['target_committed']=True;a['status']='target_committed';pending.committed=True
        if m.closed or m.encounter.closed:raise RuntimeError('共享NPC在受方Store提交期间离场')
    import native_bianfu_local_bridge as bridge
    committed(p['incoming'])
    for support in p['local_fx']:bridge.committed(support,support.before_powers)
    career_result=p['defence'].install_after_store(p['transition'],death_owner_prepared=p['remote_deaths'])
    if p['sister_death']is not None:
        p['sister_death'].service.install_after_store(p['sister_death'],committed_store=r.store.state,action=p['transition'].effects)
    if p['puppet_death']is not None:p['puppet_death'].service.install(p['puppet_death'])
    r.effect.powers.update(p['changes']);r.effect.powers[3]=tuple(p['plan']['new_dingli'])
    from native_career_self_conditions import installed
    installed(p['self_break'],committed_store=r.store.state)
    from native_career_speed_runtime import installed as install_speed
    speed_packets,_=install_speed(r,e,p['speed'],())
    from native_career_target_runtime import installed as install_motion
    incoming_packets=tuple(packet for stage in p['incoming'].stages for packet in
        (career_result['packets']if stage.controller is p['defence']else stage.transition.packets))
    packets=[*p['packets'],*incoming_packets,*speed_packets,*install_motion(r,e,p['motion'])]
    for support in p['local_fx']:packets.extend(support.packets)
    if p['sister_death']is not None:packets.extend(p['sister_death'].packets)
    if p['puppet_death']is not None:packets.extend(p['puppet_death'].packets)
    packets.extend(r.document_control.installed(p['control']))
    if p['azhu_death'] is not None:
        from native_dungeon_azhu_combat import installed,finish_targets
        installed(p['azhu_death'])
        packets.extend(finish_targets(p['azhu_death']))
    from native_dungeon_packets import build_unit_powers,build_unit_dead
    if p['changes']:packets.append(build_unit_powers(e.actor,powers=p['changes']))
    if p['plan']['killed']:
        packets.extend(r._clear_casts());packets.append(build_unit_dead(e.actor,timestamp=int(time.time())));r.dead_at=r.clock()+5
    fx=p['transition'].effects
    from native_longshou_party_combat import action_payload,control_feedback
    npc_effects=action_payload(fx)
    controls=control_feedback(fx)
    from native_player_combat_skills import SHANGSHAN_COUNTER
    visual_id=struct.pack('>II',0x15f,SHANGSHAN_COUNTER)
    visuals=tuple(packet for packet in packets if packet[8:16]==visual_id)
    if controls or visuals:packets=[packet for packet in packets if packet not in controls and packet not in visuals]
    a['result']=dict(plan=copy.deepcopy(p['plan']),npc_rng_after=p['rng_after'],direction=p['direction'],
        quotes=npc_effects['quotes'],patches=npc_effects['patches'],
        packets=tuple(packets),control_feedback=controls,counter_visuals=visuals,
        target_actor=e.actor,receiver_rng_after=r.rng.getstate())
    if 'leizang' in a:
        a['result']['leizang_bound']=e.actor in r.context['leizang']['targets']
        r.emit('leizang_shared_committed',receipt=a['event'],actor=e.actor,hp=list(r.store.state.powers[0]),bound=a['result']['leizang_bound'])
    if 'miaotianwang' in a:
        from native_miaotianwang_shared import bound as miao_bound
        r.emit('miaotianwang_shared_received',receipt=a['event'],actor=e.actor,bound=miao_bound(r))
    if action is None:a['status']='received'
    event='shared_xiejin_incoming_committed' if action is None else 'azhu_shared_npc_incoming_committed'
    r.emit(event,instance=r.instance,actor=e.actor,skill=a['skill'],flow=a['flow'],
        hp=list(r.store.state.powers[0]),damage=p['plan']['damage'],killed=p['plan']['killed'])
    return packets


def _receive_sister(pending,*,action=None):
    from native_career_sister_incoming import validate,installed
    m=pending.member;r=m.runtime;a=pending.attack;p=pending.prepared;sister=p['sister_attack']
    validate(sister)
    with m.manager.registry.lock:
        if a['status']!='pending':raise DamageRejected('shared_incoming_retired_before_commit')
        a['target_commit_started']=True
    r._commit(p['store'])
    with m.manager.registry.lock:
        a['target_committed']=True;a['status']='target_committed';pending.committed=True
        if m.closed or m.encounter.closed:raise RuntimeError('共享NPC在妹妹Store提交期间离场')
    result=installed(sister,committed_store=r.store.state)
    packets=list(result['packets'])
    a['result']=dict(plan=copy.deepcopy(sister.quote),npc_rng_after=sister.rng_after,
        direction=sister.direction,quotes=(),patches=(),packets=tuple(packets),
        control_feedback=(),counter_visuals=(),target_actor=sister.capability.target.actor_id,
        receiver_rng_after=r.rng.getstate())
    if action is None:a['status']='received'
    r.emit('shared_npc_hit_sister',receipt=a['event'],instance=r.instance,owner=m.lease.actor,
        sister=sister.capability.target.actor_id,damage=sister.proposal.applied[0]['damage'])
    return packets


def _finish(pending,*,action=None):
    if 'miaotianwang' in pending.attack:
        from native_miaotianwang_shared import finish_attack
        return finish_attack(pending)
    if 'leizang' in pending.attack:
        from native_leizang_shared import finish_attack
        return finish_attack(pending)
    from native_longshou_party_combat import bind,apply_npc_patch,control_feedback_at
    m=pending.member;r=m.runtime;a=pending.attack;b=r.boss
    if id(b)!=a['npc_identity']or m.encounter.generation!=a['generation']or r.flow!=a['before_flow']:
        raise ValueError('共享NPC来袭提交后的原调度状态改变')
    result=a.get('result');packets=[];visuals=()
    if result is not None:
        quotes=result['quotes'];rng=random.Random();rng.setstate(result['npc_rng_after'])
        from native_leizang_shared_final import damage_expired
        if not a.get('counter_committed') and damage_expired(r):
            quotes=()
            a['counter_deadline_rejected']=True
        if quotes and not a.get('counter_committed'):
            from native_dungeon_units import stage_hits,install_hits
            proposed=copy.deepcopy(r.store.state)
            azhu=None
            if action is not None:
                from native_dungeon_azhu_combat import begin as azhu_begin,installed,finish_targets
                azhu=azhu_begin(r,proposed)
            stage_hits(r,proposed,quotes,rng,jiuchi=azhu,impact_receipt=a['event']+':counter')
            transition=azhu.seal(proposed) if azhu is not None else None
            prior=r.store.state
            try:r._commit(proposed)
            except Exception as error:
                if r.store.state is not prior:
                    a['status']='owner_fault';a['error']=str(error)
                    raise RuntimeError('共享反击NPC Store已提交后失败，禁止重放')from error
                raise
            a['counter_committed']=True
            if transition is not None:
                installed(transition)
                packets.extend(finish_targets(transition))
            packets.extend(install_hits(r,quotes))
        for actor,node in result['patches']:
            if actor!=b['actor']:raise ValueError('共享来袭反击补丁目标不符')
            now=r.clock();after,stop=apply_npc_patch(b,a['npc'],node,now)
            after['hp']=tuple(r.context['hp'][str(actor)]);b.clear();b.update(after)
            if stop is not None:
                r._cancel_walk_query()
                packets.extend((stop,*control_feedback_at(result['control_feedback'],node,now)))
                if result['counter_visuals'] and now<node['career_shared_control']['suppression'][1]:
                    visuals=result['counter_visuals']
        r.rng.setstate(rng.getstate())
        b.update(owned_facing_radians=result['direction'],owned_facing_verified=True,
            owned_facing_origin='server-authored shared NPC attack at actual target member')
        if quotes:bind(m).committed_counter_threat(a)
    r.flow=a['flow'];now=r.clock() if action is None else action.at;job=b.get('battle_sequence')
    if action is not None:
        if job!=a['job']:raise ValueError('阿筑共享首领施放阶段被替换')
        node=a['data']['nodes'][str(a['skill'])]
        packets.extend(r._finish_direct_boss_attack(b,now,a['phase'],job,node,a['offset'],a['skill_count']))
    elif a['job']is not None:
        if job!=a['job']:raise ValueError('共享NPC原前摇阶段被替换')
        packets.extend(r._finish_boss_stage(b,job,now,a['phase']))
    elif 'leizang_final_attack' not in a:
        from native_dungeon_mechanics import pace
        gap=max(1.2,2.5-.5*a['phase'])/pace(r)
        b['next_attack']=max(now+gap,b.get('bianfu_control_until',0),b.get('next_attack',0))
        cd=a['data']['nodes'][str(a['skill'])].get('cooldown',{}).get('length_ms')or 0
        b['skill_ready'][a['skill']]=now+max(gap,cd/1000)
        b['skill_index']=(b['skill_index']+a['offset']+1)%a['skill_count']
    if result is not None:
        # The NPC visual and affected actor powers are visible to all actual members.
        with m.manager.registry.lock:
            for member in m.encounter.members.values():
                if member.closed or not member.ready or member.lease.token==a['target']:continue
                member._queue(result['packets'])
    from native_longshou_party import Frame
    packets=[packet for packet in m.broadcast(packets)if type(packet)is not Frame]
    if visuals:
        with m.manager.registry.lock:
            for member in m.encounter.members.values():
                if not member.closed and member.ready:member._queue(visuals)
    bind(m).finish_incoming(a['event']);a['status']='complete'
    if 'leizang_final_attack' in a:
        from native_leizang_offline_shared import completed
        completed(pending)
    return packets


def poll(member):
    pending=getattr(member,'incoming',None)
    if pending is None:return poll_interrupts(member)
    a=pending.attack;packets=[]
    if a['status']in('target_fault','owner_fault'):
        raise RuntimeError('共享NPC来袭已提交后异常，禁止重放：'+a['error'])
    if a['status']=='pending'and a['target']==member.lease.token:
        from native_career_counter_motion import incoming_ready,discard as discard_counter
        if pending.prepared is None and not incoming_ready(member.runtime,member.runtime.c.active[0].entry_skills):return []
        try:packets.extend(_receive(pending))
        except DamageRejected as error:
            if a['status']=='pending':a['status']='missed'
            a['reason']=error.code
        except OSError:
            if a['target_committed']or pending.prepared is not None and member.runtime.store.state is not pending.prepared['store_before']:
                a['target_committed']=True;a['status']='target_fault';a['error']='受方Store提交后发生I/O异常'
                _retired_fault(pending)
                raise RuntimeError('共享来袭受方已提交后失败，禁止重放')
            with member.manager.registry.lock:
                a['target_commit_started']=False
                if a['status']=='retired_commit_pending':
                    a['status']='rejected'
                    member.encounter.incoming_history[a['event']]['status']='retired_uncommitted'
            if 'leizang' in a:raise
            return []
        except Exception as error:
            if a['target_committed']or pending.prepared is not None and member.runtime.store.state is not pending.prepared['store_before']:
                a['target_committed']=True;a['status']='target_fault';a['error']=str(error)
                _retired_fault(pending)
                raise RuntimeError('共享来袭受方已提交后安装失败，禁止重放')from error
            from native_career_incoming import Deferred
            from native_dungeon_control import AwaitGround
            if isinstance(error,(Deferred,AwaitGround)):return []
            raise
        finally:
            if a['target_committed']:discard_counter(member.runtime,member.runtime.c.active[0].entry_skills)
    if member.is_owner and a['status']in('received','missed'):
        try:packets.extend(_finish(pending))
        except OSError as error:
            if a.get('counter_committed')or a['status']=='owner_fault':
                a['status']='owner_fault';a['error']=str(error)
                raise RuntimeError('共享反击NPC已提交后安装失败，禁止重放')from error
            if 'leizang' in a:raise
            return packets
        except Exception as error:
            if a.get('counter_committed'):
                a['status']='owner_fault';a['error']=str(error)
                raise RuntimeError('共享反击NPC已提交后安装失败，禁止重放')from error
            raise
    if a['status']in('complete','rejected','retired_committed'):member.incoming=None
    return packets


def _retired_fault(pending):
    """断线与本人Store并发时，退休记录必须反映实际已提交事实。"""
    m=pending.member;a=pending.attack
    with m.manager.registry.lock:
        if not(m.closed or m.encounter.closed):return
        history=m.encounter.incoming_history[a['event']]
        history.update(status='retired_committed_fault',error=a['error'],target_committed=True,
            hp=tuple(m.runtime.store.state.powers[0]),plan=copy.deepcopy(pending.prepared['plan']))


def close(member,reason):
    """退休只记录结果，不跨线程执行受方安装或重放已提交伤害。"""
    pending=getattr(member,'incoming',None)
    if pending is None:return
    a=pending.attack;encounter=member.encounter
    with member.manager.registry.lock:
        if not hasattr(encounter,'incoming_history'):encounter.incoming_history={}
        if a['target_committed']and not member.is_owner and a['status']=='received':
            encounter.incoming_history[a['event']]=dict(status='receiver_left_ack_retained',reason=reason,
                target=a['target'],result=copy.deepcopy(a['result']))
            member.incoming=None
            return
        if a['target_committed']:
            encounter.incoming_history[a['event']]=dict(status='retired_committed',reason=reason,
                target=a['target'],result=copy.deepcopy(a.get('result')),error=a.get('error'),
                counter_committed=a.get('counter_committed',False))
            a['status']='retired_committed'
        elif a.get('target_commit_started'):
            encounter.incoming_history[a['event']]=dict(status='retired_commit_pending',reason=reason,target=a['target'])
            a['status']='retired_commit_pending'
        else:
            encounter.incoming_history[a['event']]=dict(status='rejected',reason=reason,target=a['target'])
            a['status']='rejected'
        active=encounter.combat_active
        if active is not None and(active.get('kind'),active.get('event'))==('incoming',a['event']):encounter.combat_active=None


def preclose(member):
    """owner注销前仍在本人线程，完成已到达的受方提交回执；不等待另一个线程。"""
    pending=getattr(member,'incoming',None)
    if pending is None or not member.is_owner:return []
    if pending.attack['status']in('received','missed'):
        if 'azhu_at' in pending.attack:
            from native_azhu_shared_incoming import poll as poll_azhu_incoming
            return poll_azhu_incoming(member)
        packets=_finish(pending);member.incoming=None;return packets
    if pending.attack['status']in('target_fault','owner_fault'):
        member.runtime.emit('shared_xiejin_incoming_close_fault',receipt=pending.attack['event'],
            status=pending.attack['status'],error=pending.attack['error'])
    return []


def interrupt_knee(member,cast_key,job,position):
    """原已提交无痕只发送打断提案；NPC owner在本人线程改原AI。"""
    with member.manager.registry.lock:
        member._own();encounter=member.encounter
        if not hasattr(encounter,'knee_interrupts'):encounter.knee_interrupts=[]
        event=(member.lease.token,cast_key,encounter.generation)
        if any(row['event']==event for row in encounter.knee_interrupts):return
        encounter.knee_interrupts.append(dict(event=event,source=member.lease.token,
            generation=encounter.generation,root=job['root'],index=job['index'],position=tuple(position)))


def poll_interrupts(member):
    if not member.is_owner or member.closed or member.encounter.closed:return []
    r=member.runtime;encounter=member.encounter
    with member.manager.registry.lock:
        pending=getattr(encounter,'knee_interrupts',[])
        if not pending or encounter.combat_active is not None:return []
        rows=list(pending);pending.clear()
    packets=[]
    for row in rows:
        source=encounter.members.get(row['source']);b=r.boss
        if source is None or source.closed or b is None or row['generation']!=encounter.generation:continue
        job=b.get('battle_sequence')
        if not job or(job['root'],job['index'])!=(row['root'],row['index']):continue
        p=row['position']
        if p[3]!=b['physical'][3]or math.dist(p[:3],b['physical'][:3])>500:continue
        packets.extend(r._interrupt_boss_stage(b,r.clock()));b['skill_ready'][row['root']]=r.clock()+15
        packets.extend(r._notice('无痕剑意打断了谢晋膝撞。'))
    from native_longshou_party import Frame
    return [packet for packet in member.broadcast(packets)if type(packet)is not Frame]
