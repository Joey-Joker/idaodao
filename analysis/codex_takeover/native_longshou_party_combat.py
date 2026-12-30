"""共享谢晋的已付款Entry阶段与唯一NPC写入序列。

源方回调只保留在本人Service；跨线程队列只传独立报价、状态补丁和回执。
LOCAL仇恨=实际HP损失，描述倍率只合成一次；附近减仇恨范围1000cm。
"""
from collections import deque
from dataclasses import replace
import copy,hashlib,math,struct,time,threading
from native_longshou_party import SharedNpcTarget,_SEAL

POLICY='LOCAL shared Xiejin;actual HP threat;nearby1000cm;single NPC reservation'
THREAT_RADIUS_CM=1000


def bind(member):
    if member.combat is None:member.combat=Service(member)
    return member.combat


def service(owner):
    member=getattr(owner,'shared_npc',None)
    if member is None:return None
    if member.encounter.azhu_admission and member.is_owner:return None
    if member.closed:return member.combat if member.combat is not None and member.combat.pending is not None else None
    return bind(member)


def preclose(member):
    """源socket注销前等待已开始的NPC Store事务，然后仍由本人完成收益安装。"""
    s=member.combat
    if s is None:return []
    with member.manager.registry.lock:
        travel=member.runtime.store.state.travel
        pending=travel['pending'];job=member.encounter.combat_active
        gold_exit=(member.encounter.azhu_admission and travel['instance'] is None
            and pending is not None and pending['scope']=='instance_exit'
            and pending['previous_instance']['id']==member.instance
            and (s.pending is not None and 'gold_command' in s.pending
                or member.is_owner and job is not None and job['kind']=='gold'))
    if gold_exit:
        # 离场Store已提交。预约检查和撤销共用原锁，避免目标在线程间开始写盘。
        while True:
            with member.manager.registry.lock:
                job=member.encounter.combat_active
                owns_job=job is not None and (job['source']==member.lease.token or member.is_owner)
                if owns_job and job['status'] in ('target_fault','source_fault'):
                    raise RuntimeError('共享NPC结算尚未完成，保留源事务等待本人重试')
                waiting=(job['target_finished'] if owns_job
                    and job['status'] in ('target_committing','target_committed') else None)
                if waiting is None:
                    member.close('instance_exit')
                    break
            if not waiting.wait(30):
                raise RuntimeError('共享NPC写盘尚未结束，不能注销未完成的源事务')
        if member.is_owner:
            # 已撤销的目标动作也属于原离场清理，不能再恢复其旧Store提案。
            c=member.team.c
            c.scene_cleanup.extend(c._azhu_actions.close())
        # 调用方随后由本人Service.poll取消Portal；团长仅标记成员取消。
        return []
    with member.manager.registry.lock:
        job=member.encounter.combat_active
        waiting=(job['target_finished']if job is not None and job.get('source')==member.lease.token
            and job['status']in('target_committing','target_committed')else None)
    if waiting is not None and not waiting.wait(30):
        raise RuntimeError('共享NPC写盘尚未结束，不能注销未完成的源事务')
    from native_azhu_party_service import poll_member
    packets=poll_member(member)if (s.pending is not None
        or member.encounter.azhu_admission and s.blocked)else[]
    with member.manager.registry.lock:
        job=member.encounter.combat_active
        if(job is not None and job.get('source')==member.lease.token
            and job['status']in('target_committing','target_committed','committed','source_fault','target_fault')):
            raise RuntimeError('共享NPC结算尚未完成，保留源事务等待本人重试')
    return packets


def _event(phase):
    return 'phase:'+':'.join(str(phase[k])for k in('root','flow','generation','ordinal','skill'))


def gate_phase(owner,entry,packet,phase):
    s=service(owner)
    if s is None or phase['kind']!='default':return False
    cast=owner.casts.get((phase['root'],phase['flow']))
    if not cast:return False
    # 归玄原自身入口没有锁定目标，范围命中仍由共享NPC的唯一Store结算。
    self_guixuan=(entry.profile['id']==0 and phase['root']==18112101
        and entry.profile.get('_description_semantics_enabled')is True)
    if not cast.get('entry_scope',{}).get('boss')and not self_guixuan:return False
    return s.gate(packet,phase)


def selected(registry,actor):
    s=service(registry.owner)
    if s is None:return None
    return s.target(registry,actor)


def validate_target(target):
    if type(target)is not SharedNpcTarget or target.seal is not _SEAL:raise ValueError('共享NPC目标凭据缺失')
    current=selected(target.registry,target.actor)
    if current is None or current.generation!=target.generation or current.before!=target.before:
        raise ValueError('共享NPC预约状态已改变')
    return True


def entry_target(owner,actor):
    s=service(owner)
    if s is None:return None
    from native_career_target_registry import bind as registry_bind
    e=owner.c.active[0].entry_skills
    registry=registry_bind(owner,e,dict(scope=(e.actor,owner.context['map_id'],owner.scene,owner.instance)))
    return s.target(registry,actor)


def azhu_owner_threat(action,receipt,actions,*,cast=False):
    owner=action.owner
    member=owner.c.shared_npc
    if (member is None or member.closed or not member.is_owner
            or not member.encounter.azhu_admission or member.runtime is not owner):
        return
    with member.manager.registry.lock:
        encounter=member.encounter
        boss=owner.boss
        if boss is None or encounter.npc_identity!=id(boss):return
        node,before=action.before.targets[boss['actor']]
        if node is not boss:return
        targets=()
        quotes=()
        if cast:
            from native_dungeon_units import position
            physical=position(before,action.at)[0]
            point=action.position
            if (before['hp'][0]<=0 or point[3]!=physical[3]
                    or math.dist(point[:3],physical[:3])>THREAT_RADIUS_CM):
                return
            targets=((boss['actor'],encounter.generation),)
        elif before['hp'][0]>boss['hp'][0]:
            quotes=(dict(damage_plan=dict(expected_hp=before['hp'],new_hp=boss['hp'])),)
        else:return
        member._own()
        job=dict(kind='cast' if cast else 'phase',source=member.lease.token,event=receipt,
                 npc=boss,generation=encounter.generation)
        bind(member)._threat(job,dict(actions=actions,quotes=quotes,threat_targets=targets))


def prepare_cast_threat(owner,cast):
    if not cast.mechanic_context['private']:return (),()
    actions=tuple(a for a in cast.batch.actions if a['kind']in('threat_modify_request','threat_modifier'))
    if not actions:return (),()
    member=getattr(owner,'shared_npc',None)
    if member is None or (member.encounter.azhu_admission and member.is_owner):
        # 阿筑队长由本次动作保存的首领快照结算。
        return actions,()
    from native_dungeon_units import position
    from native_career_target_registry import inside_radius
    facts=cast.mechanic_context
    with member.manager.registry.lock:
        member._own()
        encounter=member.encounter
        npc=encounter.npc
        if (npc is not None and npc['hp'][0]>0
                and inside_radius(facts['position'],position(npc,facts['now'])[0],THREAT_RADIUS_CM)):
            return actions,((npc['actor'],encounter.generation),)
    return actions,()


def cast_installed(owner,prepared):
    s=service(owner)
    if s is None:
        from native_career_action_read import active
        action=active(owner)
        if action is None:return ()
    actions=prepared.threat_actions
    facts=prepared.cast.mechanic_context
    event=f'cast:{facts["root"]}:{facts["flow"]}:{facts["generation"]}'
    if s is None:
        if actions:azhu_owner_threat(action,event,actions,cast=True)
        return ()
    payload=action_payload(prepared.action)
    if not actions and not payload['patches']and not payload['quotes']:return ()
    from native_tangmen_bind_shared import stage_cast as stage_tangmen_bind
    payload['patches']=stage_tangmen_bind(owner,prepared.cast.controller,facts,prepared.action,payload['patches'])
    feedback=control_feedback(prepared.action)
    s.queue_cast(dict(event=event,threat_targets=prepared.threat_targets,
        position=tuple(facts['position']),actions=copy.deepcopy(actions),patches=payload['patches'],quotes=payload['quotes'],
        patch_bases=tuple((t.actor,copy.deepcopy(t.before))for t in prepared.action.targets if type(t)is SharedNpcTarget),
        target_lifetimes=tuple((t.actor,t.generation)for t in prepared.action.targets if type(t)is SharedNpcTarget),
        target_statuses=(),control_feedback=feedback,dingli_effects=payload['dingli_effects'],
        cast_quotes=copy.deepcopy(prepared.action.shared_cast_quotes),paid_rng_after=owner.rng.getstate(),
        cast_control_base=copy.deepcopy(prepared.action.shared_cast_control_base),
        cast_control_original=copy.deepcopy(prepared.action.state) if prepared.action.shared_cast_quotes else None,
        rng_after=prepared.action.rng_after,
        receipt=f'shared:cast:{facts["root"]}:{facts["flow"]}:{facts["generation"]}'))
    if s.member.encounter.azhu_admission:
        actors={actor for actor,_ in payload['patches']}
        return tuple(dict.fromkeys((*feedback,
            *(packet for packet in (*prepared.action.primitive.packets,*prepared.action.packets)
              if any(target_packet(packet,actor)for actor in actors)))))
    return feedback


def take_target_statuses(phase):
    """只把实际目标绑定的猛虎虚弱移到唯一NPC；不搬自状态或复制角色账本。"""
    if service(phase.owner)is None or phase.controller.profile['id']!=2:return ()
    statuses=phase.builder.state.get('career_semantics',{}).get('2',{}).get('statuses',{})
    key='weaken:'+str(phase.facts.get('target',0));row=statuses.get(key)
    if row is None:return ()
    if row.get('generation')!=phase.facts.get('target_generation'):raise ValueError('共享猛虎虚弱目标代次不符')
    statuses.pop(key)
    return (dict(row,key=key,source_actor=phase.controller.actor),)


def incoming_multiplier(source,now):
    # LOCAL：同名猛虎虚弱取最强有效值，多名神威不能重复相乘。
    return min((row['incoming_multiplier']for row in source.attack['npc'].get('shared_conditions',{}).values()
        if now<row['until']),default=1.)


def _merge_source_store(proposed,current):
    casts=proposed.travel['instance']['casts']
    proposed.travel['instance']=copy.deepcopy(current.travel['instance'])
    proposed.travel['instance']['casts']=list(dict.fromkeys((*current.travel['instance']['casts'],*casts)))[-256:]
    if 'dungeons'in current.travel:proposed.travel['dungeons']=copy.deepcopy(current.travel['dungeons'])


def validate_source_store_transition(transition,speed,final_store_draft):
    s,job=transition
    if type(s)is not Service or s.member.runtime is not speed.owner or not s.member.is_owner:
        raise ValueError('Exact shared source owner required for speed rebind')
    with s.member.manager.registry.lock:
        s.member._own(live=False)
        if (s.member.encounter.combat_active is not job or job['status']!='committed'
            or job['kind']!='phase' or job['source']!=s.member.lease.token
            or s.proposed is not final_store_draft or speed is not job['source_speed']):
            raise ValueError('Current committed shared phase reservation required for speed rebind')
        current=s.member.runtime.store.state
        if (speed.store_object is not job['source_store'] or speed.before_store!=job['source_store_snapshot']
            or job['source_store']!=job['source_store_snapshot']
            or job['target_store_before'] is not job['source_store']
            or current is not job['target_store_after'] or current!=job['target_store_snapshot']
            or speed.expected_store!=job['source_store_draft']
            or job['payload']['receipt']not in current.travel['instance']['casts']):
            raise ValueError('Exact committed shared Store transition required before speed rebind')
        expected=copy.deepcopy(job['source_store_draft'])
        _merge_source_store(expected,current)
        if final_store_draft!=expected:raise ValueError('Exact merged shared source draft required for speed rebind')
        return current


def stage_phase(owner,phase,packet,context,plan,career,private_hits,proposed,finish,*,target_motion=None):
    s=service(owner)
    if s is None or s.pending is None:return None
    patches=()
    quotes=tuple(private_hits)
    actions=()
    dingli_effects=()
    if career is not None:
        effects=action_payload(career.action)
        patches=effects['patches']
        dingli_effects=effects['dingli_effects']
        quotes+=tuple(career.action.quotes)
        actions=tuple(career.phase.builder.actions)
    payload=dict(plan=copy.deepcopy(plan),quotes=copy.deepcopy(quotes),patches=patches,
        actions=copy.deepcopy(actions),context=copy.deepcopy(context),receipt='shared:'+_event(phase),
        dingli_effects=dingli_effects,
        target_statuses=copy.deepcopy(career.shared_target_statuses if career is not None else()),
        rng_after=career.action.rng_after if career is not None else None,
        control_feedback=control_feedback(career.action) if career is not None else ())
    if target_motion is not None:payload['target_motion']=target_motion
    from native_career_speed_owner import Speed
    source_speed=career.speed if career is not None and type(career.speed)is Speed else None
    s.stage(payload,proposed,finish,source_speed=source_speed)
    return []


def action_payload(action):
    from native_career_action_owner import shared_dingli_effects
    nodes=dict(copy.deepcopy(action.private_nodes))
    for patch in action.primitive.targets:
        if type(patch.target)is SharedNpcTarget:nodes[patch.target.actor].update(copy.deepcopy(patch.changes))
    return dict(quotes=copy.deepcopy(action.quotes),patches=tuple(nodes.items()),
        dingli_effects=shared_dingli_effects(action),
        deaths=copy.deepcopy(tuple(d for d in action.death_requests if d.get('shared'))))

def target_packet(packet,actor):
    op=int.from_bytes(packet[4:8],'big')
    offset=16 if op==0x533 else 12
    return op in (7,0x161,0x162,0x168,0x533,0xda3) and int.from_bytes(packet[offset:offset+8],'big')==actor

def control_feedback(action):
    from native_zhenwu_visual_resources import (SHANGSHAN_PURSUIT_BUFF,SHANGSHAN_COUNTER_DOWN,
        SHANGSHAN_BRACE_GRAPPLE,SHANGSHAN_BRACE_RELATED,WEIMING_SHADOW_CONTROL)
    from native_player_combat_heguang import FIRST_SLOW_BUFF
    controls={p.target.actor:p.changes['career_shared_control'] for p in action.primitive.targets if 'career_shared_control'in p.changes}
    poxue={p.target.actor for p in action.primitive.targets if 'career_poxue_marker' in p.changes}
    slows={p.target.actor for p in action.primitive.targets
           if type(p.target)is SharedNpcTarget and 'heguang_slow_until' in p.changes}
    result=[]
    for packet in action.primitive.packets:
        mode=int.from_bytes(packet[4:8],'big')
        if mode not in (0x161,0x162):continue
        actor=int.from_bytes(packet[12:20],'big')
        offset=24 if mode==0x161 else 28
        buff=int.from_bytes(packet[offset:offset+4],'big')
        if actor in slows and buff==FIRST_SLOW_BUFF or actor in poxue and buff==160030:
            result.append(packet)
            continue
        if actor not in controls:continue
        shadow=controls[actor].get(WEIMING_SHADOW_CONTROL,{})
        defender=controls[actor].get('taibai_defender')
        if str(buff) in shadow or defender and any(b==buff for b,_,_ in defender['statuses']):
            result.append(packet)
            continue
        if mode==0x161:
            if buff in (1004,SHANGSHAN_PURSUIT_BUFF,SHANGSHAN_COUNTER_DOWN,
                        SHANGSHAN_BRACE_GRAPPLE,SHANGSHAN_BRACE_RELATED):
                result.append(packet)
    return tuple(result)


def _control_at(control,now):
    if 'canglong_source' in control:
        from native_taibai_current_source import CANGLONG_FLOAT_MS,CANGLONG_SUPPRESSION_MS
        airborne=now+CANGLONG_FLOAT_MS/1000
        suppression=now+CANGLONG_SUPPRESSION_MS/1000
        return dict(control,until=max(control['until'],airborne),airborne_until=max(control['airborne_until'],airborne),
            suppression=(control['canglong_source'],suppression))
    if 'taibai_defender' not in control:return control
    from native_taibai_current_source import TIANFENG_PRESSURE,TIANFENG_RELATED,FENGLEI_BIND
    defender=control['taibai_defender'];until=now+defender['seconds']
    result=dict(control)
    if defender['seconds']:result['until']=max(control['until'],until)
    if defender['airborne']:result['airborne_until']=until
    brace=dict(control.get('shangshan_brace_until',{}))
    for buff,ms,_ in defender['statuses']:
        if buff==TIANFENG_PRESSURE:result['suppression']=(defender['source'],now+ms/1000)
        elif buff in (TIANFENG_RELATED,FENGLEI_BIND,1054) or buff==1011 and defender['monster_bind']:
            brace[str(buff)]=now+ms/1000
    result['shangshan_brace_until']=brace
    return result


def committed_defender_statuses(target,receipt_key):
    member=target.member
    with member.manager.registry.lock:
        encounter=member.encounter
        if encounter.generation!=target.generation:return {}
        node=encounter.npc if encounter.bamen is None else encounter.bamen.nodes.get(target.actor)
        if node is None or node['actor']!=target.actor or not node['hp'][0]:return {}
        return dict(node.get(receipt_key,{}))


def control_feedback_at(packets,node,now):
    control=_control_at(node.get('career_shared_control',{}),now)
    from native_buff_protocol import build_buff_add,buff_add_with_remaining_lifetime
    from native_player_combat_heguang import FIRST_SLOW_BUFF
    from native_zhenwu_visual_resources import SHANGSHAN_COUNTER_DOWN,SHANGSHAN_PURSUIT_BUFF,WEIMING_SHADOW_CONTROL
    shadow=control.get(WEIMING_SHADOW_CONTROL,{})
    deadlines={int(buff):at for buff,at in {**control.get('shangshan_brace_until',{}),**shadow}.items()}
    if 'suppression' in control:
        deadlines[SHANGSHAN_PURSUIT_BUFF]=control['suppression'][1]
    if 'bound_until' in control:
        deadlines[SHANGSHAN_COUNTER_DOWN]=control['bound_until']
    finish=control.get('liyuan_finish')
    deadlines[1004]=max(deadlines.get(1004,0),control.get('airborne_until',0),
        finish['airborne_until']if finish and now<finish['delivery_until']else 0)
    defender=control.get('taibai_defender')
    defender_deadlines={buff:now+ms/1000 for buff,ms,_ in defender['statuses']} if defender is not None else {}
    if 'career_poxue_marker' in node:
        defender_deadlines[160030]=now+node['career_taibai_debuffs']['poxue']
    deadlines.update(defender_deadlines)
    result=[]
    for packet in packets:
        if int.from_bytes(packet[4:8],'big')==0x162:
            buff=int.from_bytes(packet[28:32],'big')
            if buff in defender_deadlines:until=deadlines[buff]
            elif buff==FIRST_SLOW_BUFF:until=node['heguang_slow_until']
            else:until=shadow[str(buff)]
            if now<until:result.append(packet)
            continue
        target,=struct.unpack_from('>Q',packet,12)
        buff,source,serial=struct.unpack_from('>IQI',packet,24)
        if buff==FIRST_SLOW_BUFF:
            if now<node['heguang_slow_until']:result.append(packet)
            continue
        if buff not in deadlines:
            result.append(packet)
            continue
        until=deadlines[buff]
        if now<until:
            duration,=struct.unpack_from('>I',packet,41)
            left=min(duration,max(1,round((until-now)*1000)))
            if buff in defender_deadlines:
                result.append(buff_add_with_remaining_lifetime(packet,left))
            else:
                result.append(build_buff_add(target,buff,source,serial,left,statuses=((12,1),)))
    return tuple(result)


def apply_npc_patch(b,base,proposal,now):
    from native_career_state_patch import make,apply
    owned=('career_shared_control','career_longzhu_until','career_taibai_debuffs','career_poxue_marker','career_zhenwu_debuffs')
    after=apply(b,make({k:v for k,v in base.items()if k not in owned},
        {k:v for k,v in proposal.items()if k not in owned}))
    longzhu=proposal.get('career_longzhu_until',0)
    if longzhu!=base.get('career_longzhu_until',0) and longzhu>now:
        after['career_longzhu_until']=max(after.get('career_longzhu_until',0),longzhu)
    from native_dungeon_units import position
    from native_dungeon_packets import build_npc_stop
    stop=None
    debuffs=proposal.get('career_taibai_debuffs',{})
    if after['hp'][0]:
        # 真武命中减益与伤害一同提交，保存耗时不占用描述中的有效期。
        for name,seconds in proposal.get('career_zhenwu_debuffs',{}).items():
            key={'longzhu':'career_longzhu_until','cannot_block':'cannot_block_until'}[name]
            after[key]=max(after.get(key,0),now+seconds)
        # 同名减益刷新受方期限，不按施法者人数叠加；免控不抵消减速和减命中。
        for name,seconds in debuffs.items():after['taibai_'+name+'_until']=now+seconds
        if 'career_poxue_marker' in proposal:
            after['poxue_received_statuses']={160030:(*proposal['career_poxue_marker'],after['taibai_poxue_until'])}
        if 'poxue'in debuffs and (after['step'] is None or 'start'in after['step']):
            physical,wire=position(b,now)
            after.update(physical=physical,wire=wire,step=None)
            stop=build_npc_stop(b['actor'],tuple(round(v)for v in wire[:3])+(wire[3],),0.)
    control=proposal.get('career_shared_control')
    if control is None or not after['hp'][0] or (
        after.get('control_immune')is True or after.get('super_armor')is True or after.get('superarmor')is True
        or now<after.get('super_armor_until',0)):
        return after,stop
    control=_control_at(control,now)
    defender=control.get('taibai_defender')
    if defender is not None:
        # 受方提交的原Buff流水及期限用于源方回读，拒绝时保留上一击的回执。
        after[defender['receipt_key']]={buff:(defender['source'],serial,now+ms/1000)
            for buff,ms,serial in defender['statuses']}
    finish=control.get('liyuan_finish')
    if finish and now<finish['delivery_until']:
        # 阵末时限只约束本次击飞，不能撤销同批次其他有效控制。
        control=dict(control)
        for key in ('until','airborne_until'):control[key]=max(control.get(key,0),finish[key])
        control['longzhu_seconds']=finish['longzhu_seconds']
    until=control.get('until',0)
    if 'wuyun_suppression_seconds'in control:
        until=max(until,now+control['wuyun_suppression_seconds'])
        after['wuyun_suppression_until']=until
    if 'suppression' in control:
        source,expiry=control['suppression']
        active={key:at for key,at in after.get('shangshan_suppression',{}).items()if now<at}
        if now<expiry:active[str(source)]=expiry
        else:active.pop(str(source),None)
        after['shangshan_suppression']=active
    else:expiry=0
    from native_zhenwu_visual_resources import WEIMING_SHADOW_CONTROL
    brace=control.get('shangshan_brace_until',{})
    shadow=control.get(WEIMING_SHADOW_CONTROL,{})
    lixian=control.get('lixian_suppression_until',0)
    if max(until,expiry,lixian,control.get('bound_until',0),*brace.values(),*shadow.values())<=now:return after,stop
    if now<lixian:
        after['lixian_suppression_until']=max(after.get('lixian_suppression_until',0),lixian)
    if shadow:
        active={buff:at for buff,at in after.get(WEIMING_SHADOW_CONTROL,{}).items() if now<at}
        for buff,at in shadow.items():
            if now<at:active[buff]=max(active.get(buff,0),at)
        after[WEIMING_SHADOW_CONTROL]=active
    if brace:
        active=after.setdefault('shangshan_brace_until',{})
        for buff,at in brace.items():
            if now<at:active[buff]=max(active.get(buff,0),at)
    physical,wire=position(b,now)
    after.update(physical=physical,wire=wire,step=None)
    if now<until:
        after.update(next_attack=max(after['next_attack'],until),
            career_control_until=max(after.get('career_control_until',0),until))
    if 'bound_until'in control:
        after['shangshan_bound_until']=max(after.get('shangshan_bound_until',0),control['bound_until'])
    if 'longzhu_seconds'in control:
        after['career_longzhu_until']=max(after.get('career_longzhu_until',0),now+control['longzhu_seconds'])
    if 'airborne_until'in control:
        after['career_airborne_until']=max(after.get('career_airborne_until',0),control['airborne_until'])
    return after,build_npc_stop(b['actor'],tuple(round(v)for v in wire[:3])+(wire[3],),0.)


class Service:
    def __init__(self,member):
        self.member=member;self.pending=None;self.finish=None;self.proposed=None
        self.executing=False;self.closed_reason=None;self.party_boundary=None
        encounter=member.encounter
        with member.manager.registry.lock:
            if not hasattr(encounter,'combat_queue'):
                encounter.combat_queue=deque();encounter.combat_active=None;encounter.combat_history={}

    @property
    def blocked(self):
        if self.pending is not None or self.member.is_owner and self.owner_busy:return True
        if self.member.encounter.azhu_admission:
            with self.member.manager.registry.lock:
                encounter=self.member.encounter
                jobs=(*encounter.combat_queue,encounter.combat_active)
                return any(job is not None and job['kind']=='cast'
                    and job['source']==self.member.lease.token for job in jobs)
        return False
    @property
    def owner_busy(self):
        from native_miaotianwang_shared import pending_batch
        return self.member.encounter.combat_active is not None or pending_batch(self.member)

    def gate(self,packet,phase,*,resume=None):
        event=_event(phase)
        with self.member.manager.registry.lock:
            self.member._own()
            if self.pending is not None:
                if self.pending['event']!=event:raise ValueError('共享NPC已有未结算原阶段')
                job=self.member.encounter.combat_active
                return not(job is not None and job['source']==self.member.lease.token and job['event']==event and job['status']=='granted')
            from native_azhu_party_service import remember
            remember(self)
            self.pending=dict(event=event,packet=packet,phase=phase,resume=resume)
            self.member.encounter.combat_queue.append(dict(kind='phase',source=self.member.lease.token,event=event,status='queued'))
        return True

    def queue_cast(self,payload):
        with self.member.manager.registry.lock:
            self.member._own()
            from native_azhu_party_service import remember
            remember(self)
            job=dict(kind='cast',source=self.member.lease.token,
                event=payload['event'],status='queued',payload=copy.deepcopy(payload))
            # 使用付款前按施放位置确定的首领代次，写盘期间不重选。
            job['payload']['target_lifetimes']=tuple(dict.fromkeys((*payload['target_lifetimes'],*payload['threat_targets'])))
            if self.member.encounter.azhu_admission:
                from native_azhu_shared_damage import seal_source
                encounter=self.member.encounter
                job['payload']['cast_lifetime']=(encounter.npc['actor'],encounter.generation)
                seal_source(self,job)
            self.member.encounter.combat_queue.append(job)

    def gate_tick(self,event,resume):
        with self.member.manager.registry.lock:
            self.member._own()
            if self.pending is not None:raise ValueError('共享NPC已有未结算事件')
            from native_azhu_party_service import remember
            remember(self)
            self.pending=dict(event=event,resume=resume)
            self.member.encounter.combat_queue.append(dict(kind='tick',source=self.member.lease.token,event=event,status='queued'))

    def target(self,registry,actor):
        from native_dungeon_units import position
        with self.member.manager.registry.lock:
            encounter=self.member.encounter;job=encounter.combat_active
            committed=job is not None and job['status']=='committed'and job['source']==self.member.lease.token
            self.member._own(live=not committed)
            if job is not None and(job.get('source')==self.member.lease.token or job.get('target')==self.member.lease.token):
                before=(job['bamen_nodes'].get(actor)if 'bamen_nodes'in job else job['npc'])
                if 'bamen_nodes'in job and (before is None or before['hp'][0]<=0
                    or not before.get('visible',True)or self.member.bamen_delivered.get(actor)!=job['generation']):
                    raise ValueError('八门预约目标尚未交付或已经离场')
                if before is not None and actor==before['actor']:
                    physical,wire=position(before,job['npc_at'])
                    return SharedNpcTarget(_SEAL,self.member,registry,actor,job['generation'],copy.deepcopy(before),physical,wire)
        return self.member.target(registry,actor)

    def stage(self,payload,proposed,finish,*,source_speed=None):
        with self.member.manager.registry.lock:
            self.member._own();job=self.member.encounter.combat_active
            if job is None or job['source']!=self.member.lease.token or job['event']!=self.pending['event']or job['status']!='granted':
                raise ValueError('共享NPC阶段没有当前预约')
            self.proposed=proposed;self.finish=finish
            if self.member.is_owner and job['kind']=='phase'and source_speed is not None:
                job['source_speed']=source_speed
                job['source_store']=self.member.runtime.store.state
                job['source_store_snapshot']=copy.deepcopy(job['source_store'])
                job['source_store_draft']=copy.deepcopy(proposed)
            job['payload']=copy.deepcopy(payload);job['status']='prepared'
            if self.member.encounter.azhu_admission:
                from native_azhu_shared_damage import seal_source
                seal_source(self,job)

    def acquire_incoming(self,token,target):
        if not self.member.is_owner:raise ValueError('NPC来袭只能由原NPC owner预约')
        with self.member.manager.registry.lock:
            self.member._own();encounter=self.member.encounter
            if encounter.combat_active is not None:return False
            from native_leizang_stacks_shared import continuation
            from native_miaotianwang_shared import continuation as miao_continuation
            if encounter.combat_queue and not(continuation(self.member,token,target)or miao_continuation(self.member,token,target)):return False
            encounter.combat_active=self._base(dict(kind='incoming',source=self.member.lease.token,
                target=target,event=token,status='incoming'))
            return True

    def acquire_mechanic(self,token,target):
        if not self.member.is_owner:raise ValueError('共享机制只能由NPC owner预约')
        with self.member.manager.registry.lock:
            self.member._own();encounter=self.member.encounter
            if encounter.combat_active is not None:return False
            from native_leizang_stacks_shared import continuation
            if encounter.combat_queue and not continuation(self.member,token,target):return False
            encounter.combat_active=self._base(dict(kind='leizang',source=self.member.lease.token,
                target=target,event=token,status='mechanic'))
            return True

    def finish_mechanic(self,token):
        with self.member.manager.registry.lock:
            self.member._own(live=False);job=self.member.encounter.combat_active
            if not self.member.is_owner or job is None or(job['kind'],job['event'])!=('leizang',token):
                raise ValueError('共享机制释放的预约不符')
            self.member.encounter.combat_active=None

    def finish_incoming(self,token):
        with self.member.manager.registry.lock:
            self.member._own();job=self.member.encounter.combat_active
            if not self.member.is_owner or job is None or(job['kind'],job['event'])!=('incoming',token):
                raise ValueError('NPC来袭释放的预约不符')
            self.member.encounter.combat_active=None

    def _base(self,job):
        r=self.member.runtime;b=r.boss
        if b is None or b['hp'][0]<=0:raise ValueError('共享NPC已结束')
        value=dict(job,npc=copy.deepcopy(b),npc_at=r.clock(),generation=self.member.encounter.generation,npc_identity=id(b))
        if self.member.encounter.bamen is not None:
            self.member.encounter.bamen.capture(value,r)
        return value

    def _threat(self,job,payload):
        encounter=self.member.encounter;key=(job['source'],job['event'])
        if key in encounter.threat_receipts:return
        value=encounter.threat.get(job['source'],0)
        if job['kind']=='cast':
            if (job['npc']['actor'],job['generation']) in payload['threat_targets']:
                for action in payload['actions']:
                    percent=action['percent']
                    if percent!=-50:raise ValueError('共享首片减仇恨仅接已有七杀50%规则')
                    value=value//2
            value+=sum(max(0,q['damage_plan']['expected_hp'][0]-q['damage_plan']['new_hp'][0])*100 for q in payload['quotes'])
        else:
            factor=1.
            for action in payload['actions']:
                if action['kind']=='threat_multiplier':factor*=action['factor']
            loss=sum(max(0,q['damage_plan']['expected_hp'][0]-q['damage_plan']['new_hp'][0])for q in payload['quotes'])
            value+=round(loss*100*factor)
        encounter.threat[job['source']]=value;encounter.threat_receipts.add(key)

    def committed_counter_threat(self,attack):
        """原NPC owner完成真实反击HP提交后，同一来袭回执只记一次实际损失。"""
        if not self.member.is_owner:raise ValueError('共享反击仇恨只能由NPC owner安装')
        with self.member.manager.registry.lock:
            self.member._own(live=False);job=self.member.encounter.combat_active
            if job is None or(job['kind'],job['event'],job['target'])!=('incoming',attack['event'],attack['target']):
                raise ValueError('共享反击仇恨缺少当前来袭预约')
            if not attack.get('counter_committed'):raise ValueError('共享反击HP尚未提交')
            quotes=attack['result']['quotes']
            self._threat(dict(kind='counter',source=attack['target'],event='counter:'+attack['event']),
                dict(actions=(),quotes=quotes))

    def _commit_target(self,job):
        r=self.member.runtime;b=r.boss;p=job['payload']
        if(id(b)!=job['npc_identity']or self.member.encounter.generation!=job['generation']
            or tuple(b['hp'])!=tuple(job['npc']['hp'])or tuple(b['dingli'])!=tuple(job['npc']['dingli'])):
            raise ValueError('共享NPC预约内权威状态被其他路径改变')
        if self.member.encounter.bamen is not None:
            proposed,rng=self.member.encounter.bamen.prepare_target(self,job)
            quotes=p['quotes']
        elif 'miaotianwang_prepared' in job:
            saved = job['miaotianwang_prepared']
            if r.store.state is not saved['before'] or saved['draft'] != saved['content']:
                raise ValueError('共享苗天王原Store或封存提案已改变')
            proposed, rng = saved['draft'], saved['rng']
            quotes = p['quotes']
        else:
            proposed=copy.deepcopy(r.store.state);rng=copy.deepcopy(r.rng)
            if job['kind'] in ('phase','tick') and job['source']==self.member.lease.token and p['rng_after']is not None:
                # 同owner的奖励随机序列接续原技能报价；源安装前仍保留原RNG用于CAS。
                rng.setstate(p['rng_after'])
            from native_dungeon_units import stage_hits,install_hits
            quotes=p['quotes']
            movement=p.get('target_motion')
            if movement is not None:
                npc_quote=next((q for q in reversed(quotes)if q['target']==movement['actor']),None)
                expected_hp=tuple(npc_quote['damage_plan']['new_hp'])if npc_quote is not None else tuple(job['npc']['hp'])
                if ((movement['actor'],movement['generation'])!=(b['actor'],job['generation'])
                    or movement['expected_hp']!=expected_hp):
                    raise ValueError('共享谢晋位移与预约NPC生命状态不符')
            stage_hits(r,proposed,quotes,rng,impact_receipt=p['receipt'])
            proposed.travel['instance']['casts']=(proposed.travel['instance']['casts']+[p['receipt']])[-256:]
            bases=dict(p.get('patch_bases',()))
            for actor,node in p['patches']:
                if actor!=b['actor']:raise ValueError('共享谢晋补丁目标不符')
                apply_npc_patch(b,bases.get(actor,job['npc']),node,r.clock())
            if self.member.encounter.miaotianwang is not None:
                from native_miaotianwang_shared import stage_boundary
                stage_boundary(r, proposed)
                r.document_mechanics.stage_boundary(proposed)
                job['miaotianwang_prepared'] = dict(
                    before=r.store.state, draft=proposed,
                    content=copy.deepcopy(proposed), rng=rng)
        with self.member.manager.registry.lock:
            if self.member.encounter.combat_active is not job:raise ValueError('共享NPC写入前预约已撤销')
            job['target_finished']=threading.Event();job['status']='target_committing'
        before_store=r.store.state
        try:r._commit(proposed)
        except Exception as error:
            with self.member.manager.registry.lock:
                source=self.member.encounter.members[job['source']]
                if r.store.state is not before_store:
                    job['status']='target_fault';job['error']=str(error)
                elif source.closed or self.member.closed:
                    job['status']='retired_uncommitted'
                    self.member.encounter.combat_history[(job['source'],job['event'])]='retired_uncommitted'
                    self.member.encounter.combat_active=None
                    if source.combat.pending is not None:source.combat.pending['cancel_reason']='shared_npc_retired_uncommitted'
                else:job['status']='prepared'
                job['target_finished'].set()
            raise
        job['target_committed_at']=r.clock()
        if 'source_speed'in job:
            job['target_store_before']=before_store
            job['target_store_after']=r.store.state
            job['target_store_snapshot']=copy.deepcopy(r.store.state)
        job['status']='target_committed'
        try:self._install_target(job,r,b,p,quotes,rng)
        except Exception as error:
            job['status']='target_fault';job['error']=str(error)
            raise RuntimeError('共享NPC已提交后安装失败，禁止重放伤害')from error
        finally:job['target_finished'].set()

    def _install_target(self,job,r,b,p,quotes,rng):
        if self.member.encounter.bamen is not None:
            return self.member.encounter.bamen.install_target(self,job,r,p,quotes,rng)
        from native_dungeon_units import install_hits
        packets=install_hits(r,quotes)
        packets.extend(self._install_target_effects(job,r,b,p))
        if job['source']==self.member.lease.token and job['kind'] in ('phase','tick'):job['target_rng_after']=rng.getstate()
        else:r.rng.setstate(rng.getstate())
        self._threat(job,p)
        if any(q['damage_plan']['killed']for q in quotes):
            from native_dungeon_packets import build_unit_dead
            packets.append(build_unit_dead(b['actor'],timestamp=int(time.time())))
        self.member.broadcast(packets)
        self.member.encounter.combat_history[(job['source'],job['event'])]='target_committed'
        job['status']='committed'

    def _install_target_effects(self,job,r,b,p):
        packets=[]
        bases=dict(p.get('patch_bases',()))
        dingli_effects=dict(p.get('dingli_effects',()))
        hit_dingli={q['target']:tuple(q['damage_plan']['new_dingli'])
                    for q in p['quotes'] if q['target'] in dingli_effects}
        for actor,node in p['patches']:
            if actor!=b['actor']:raise ValueError('共享谢晋补丁目标不符')
            now=r.clock()
            base=bases.get(actor,job['npc'])
            if actor in hit_dingli:
                # 额外定力效果接续本次已安装的普通命中报价，其他字段仍用原补丁基线。
                base=dict(base,dingli=hit_dingli[actor])
            after,stop=apply_npc_patch(b,base,node,now)
            if actor in dingli_effects and after['dingli']!=b['dingli']:
                from native_dungeon_packets import build_unit_powers
                feedback=build_unit_powers(actor,dingli=after['dingli'])
                if feedback not in p.get('target_feedback',()):packets.append(feedback)
            # HP comes only from the committed sequence of quoted hits.
            after['hp']=tuple(r.context['hp'][str(actor)])
            b.clear();b.update(after)
            slowed=(b['hp'][0]>0 and node.get('heguang_slow_serial')!=job['npc'].get('heguang_slow_serial')
                    and 'heguang_slow_serial' in node)
            if slowed:
                from native_player_combat_heguang import FIRST_SLOW_MS
                b['heguang_slow_until']=now+FIRST_SLOW_MS/1000
                node=dict(node,heguang_slow_until=b['heguang_slow_until'])
            if slowed and stop is None and 'start' in (b.get('step') or {}):
                from native_dungeon_units import position
                from native_dungeon_packets import build_npc_stop
                physical,wire=position(b,now)
                b.update(physical=physical,wire=wire,step=None)
                stop=build_npc_stop(actor,tuple(round(v)for v in wire[:3])+(wire[3],),0.)
            if stop is not None:packets.append(stop)
            if stop is not None or slowed:r._cancel_walk_query()
            if stop is not None or slowed or 'career_poxue_marker'in node and b['hp'][0]:
                packets.extend(control_feedback_at(p.get('control_feedback',()),node,now))
        for row in p['target_statuses']:
            key=str(row['source_actor'])+':'+row['key']
            b.setdefault('shared_conditions',{})[key]=copy.deepcopy(row)
        from native_wudu_soul_shared import KEY as WUDU_SOUL_KEY
        soul_rows=b.get(WUDU_SOUL_KEY)
        if soul_rows is not None:
            now=r.clock();encounter_scope=(r.context['map_id'],self.member.instance)
            active={key:row for key,row in soul_rows.items() if now<row['until']
                and row['generation']==job['generation']
                and (row['scope'][1],row['scope'][3])==encounter_scope}
            if active!=soul_rows:
                if active:b[WUDU_SOUL_KEY]=active
                else:b.pop(WUDU_SOUL_KEY)
        packets.extend(p.get('target_feedback',()))
        movement=p.get('target_motion')
        if movement is not None:
            reason=movement['reason']
            now=r.clock()
            if not reason and (b.get('control_immune')is True or b.get('super_armor')is True or b.get('superarmor')is True or now<b.get('super_armor_until',0)):
                reason='latest_explicit_immunity'
            if not reason:
                physical,wire=movement['physical'],movement['wire']
                end_at=now+movement['duration']
                r._cancel_walk_query()
                b.update(physical=physical[0],wire=wire[0],step=None,next_attack=max(b['next_attack'],end_at))
                if wire[0]!=wire[-1]:
                    b['step']=dict(path=physical,wires=wire,begin=now,end_at=end_at,career_gather_direction=movement['direction'],
                        lengths=tuple(math.dist(a[:2],z[:2])for a,z in zip(physical,physical[1:])))
                    b.update(owned_facing_radians=movement['direction'],owned_facing_verified=True,
                        owned_facing_origin='shared grounded NPC Move direction')
                packets.extend(movement['packets'])
            r.emit('career_target_motion_committed',source_event=movement['source_event'],target=b['actor'],
                cancelled=False,arrival_verified=False,
                handled=[]if reason else [movement['action'].get('mode',movement['action'].get('feature',movement['action']['kind']))],
                skipped=[reason]if reason else [])
        return packets

    def close(self,reason):
        with self.member.manager.registry.lock:
            self.closed_reason=reason
            encounter=self.member.encounter;token=self.member.lease.token
            encounter.combat_queue=deque(j for j in encounter.combat_queue if j['source']!=token)
            job=encounter.combat_active
            if job is not None and(job.get('source')==token or self.member.is_owner):
                if job['kind']=='gold' and job['status']=='committed':
                    from native_azhu_party_gold import retire_committed
                    retire_committed(self,job,reason)
                elif job['status']in('target_committing','target_committed','committed','target_fault','source_fault'):
                    encounter.combat_history[(job['source'],job['event'])]='committed_source_closed:'+reason
                    return
                encounter.combat_active=None
            if self.pending is not None and 'gold_command' in self.pending:
                self.pending['cancel_reason']=reason
            else:self.pending=None
            self.finish=None;self.proposed=None

    def _expire_final_job(self,job):
        if not self.member.is_owner or job['status'] not in ('granted','prepared'):
            return False
        from native_leizang_shared_final import damage_expired
        from native_shenwumen_bamen_party import failed
        bamen_failed=failed(self.member)
        if not bamen_failed and not damage_expired(self.member.runtime):
            return False
        with self.member.manager.registry.lock:
            encounter=self.member.encounter
            if encounter.combat_active is not job or job['status'] not in ('granted','prepared'):
                return False
            source=encounter.members[job['source']]
            if source is not self.member and job['status']=='granted' and source.combat.executing:
                return False
            if job['kind'] in ('phase','tick'):
                source.combat.pending['cancel_reason']='shared_bamen_wrong_gate'if bamen_failed else'shared_leizang_deadline'
            encounter.combat_history[(job['source'],job['event'])]='cancelled_bamen_wrong_gate'if bamen_failed else'cancelled_leizang_deadline'
            encounter.combat_active=None
        return True

    def poll(self):
        if self.member.encounter.azhu_admission and self.member.is_owner:
            from native_azhu_shared_damage import poll_owner
            return poll_owner(self)
        if self.executing:return []
        self.executing=True;packets=[]
        try:
            for _ in range(4):
                with self.member.manager.registry.lock:
                    self.member._own(live=False);encounter=self.member.encounter;job=encounter.combat_active
                    if self.pending is not None and self.pending.get('cancel_reason'):
                        from native_azhu_party_gold import cancel_source
                        cancel_source(self,self.pending['cancel_reason'])
                        if 'phase' in self.pending:
                            e=self.member.runtime.c.active[0].entry_skills
                            e.cancel(self.pending['cancel_reason'])
                            phase=self.pending['phase'];phase['done']=True
                            cast=self.member.runtime.casts.get((phase['root'],phase['flow']))
                            if cast is not None:cast['hit']=True
                        self.pending=None;self.finish=None;self.proposed=None
                    if self.member.closed and self.closed_reason is None:self.close('member_retired')
                    job=encounter.combat_active
                    if self.member.closed and(job is None or job['source']!=self.member.lease.token or job['status']!='committed'):break
                    from native_leizang_stacks_shared import pending_batch
                    from native_miaotianwang_shared import pending_batch as miao_pending_batch
                    if self.member.is_owner and job is None and encounter.combat_queue and not pending_batch(self.member)and not miao_pending_batch(self.member):
                        queued=encounter.combat_queue.popleft()
                        source=encounter.members.get(queued['source'])
                        if source is None or source.closed:continue
                        if(queued['source'],queued['event'])in encounter.combat_history:continue
                        if self.member.runtime.boss is None or self.member.runtime.boss['hp'][0]<=0:
                            if queued['kind'] in ('phase','tick'):source.combat.pending['cancel_reason']='shared_npc_defeated'
                            encounter.combat_history[(queued['source'],queued['event'])]='cancelled_npc_defeated'
                            continue
                        from native_leizang_shared_final import damage_expired
                        from native_shenwumen_bamen_party import failed
                        if failed(self.member):
                            if queued['kind']in('phase','tick'):source.combat.pending['cancel_reason']='shared_bamen_wrong_gate'
                            encounter.combat_history[(queued['source'],queued['event'])]='cancelled_bamen_wrong_gate'
                            continue
                        if damage_expired(self.member.runtime):
                            if queued['kind'] in ('phase','tick'):source.combat.pending['cancel_reason']='shared_leizang_deadline'
                            encounter.combat_history[(queued['source'],queued['event'])]='cancelled_leizang_deadline'
                            continue
                        if queued['kind']=='cast':
                            boss=self.member.runtime.boss
                            lifetimes=({(a,encounter.generation)for a,n in encounter.bamen.nodes.items()if n['hp'][0]>0}
                                if encounter.bamen is not None else{(boss['actor'],encounter.generation)})
                            if any(t not in lifetimes for t in queued['payload']['target_lifetimes']):
                                encounter.combat_history[(queued['source'],queued['event'])]='cancelled_npc_lifetime'
                                continue
                        job=self._base(queued);encounter.combat_active=job
                        job['status']='granted'if job['kind'] in ('phase','tick') else 'prepared'
                if job is None:break
                if self._expire_final_job(job):continue
                if job['status']=='target_fault':raise RuntimeError('共享NPC已提交安装异常：'+job['error'])
                if job['status']=='source_fault':raise RuntimeError('共享NPC源方已提交安装异常，禁止重放：'+job['error'])
                if self.member.is_owner and job['status']=='prepared':
                    if job['kind']=='tick' and self.member.runtime.clock()>=job['payload']['deadline']:
                        job['status']='expired'
                        continue
                    try:self._commit_target(job)
                    except OSError as error:
                        if job['status']=='retired_uncommitted':continue
                        if job['status']!='prepared':raise
                        self.member.runtime.emit('shared_xiejin_target_write_retry',receipt=job['event'],error=str(error))
                        break
                    continue
                if self.member.is_owner and job['kind']=='cast'and job['status']=='committed':
                    with self.member.manager.registry.lock:
                        encounter.combat_active=None
                        encounter.combat_history[(job['source'],job['event'])]='settled'
                    continue
                if (encounter.azhu_admission and job['source']==self.member.lease.token
                    and job['kind']=='cast'):
                    from native_azhu_paid_cast import requote,finish
                    if job['status']=='granted':requote(self,job)
                    elif job['status']=='committed':finish(self,job)
                    break
                if job['source']==self.member.lease.token and job['kind']=='gold':
                    if job['status']=='committed':
                        from native_azhu_party_gold import finish_source
                        packets.extend(finish_source(self,job))
                    break
                if job['source']!=self.member.lease.token or job['kind'] not in ('phase','tick'):break
                if job['status']=='expired':
                    with self.member.manager.registry.lock:encounter.combat_active=None
                    self.pending=None;self.finish=None;self.proposed=None
                    continue
                if job['status']=='granted':
                    resume=self.pending['resume']
                    if job['kind']=='tick':
                        waiting,result=resume()
                        valid=waiting
                    else:
                        if resume is None:
                            from native_entry_runtime import accept as resume
                        result=resume(self.member.runtime,self.pending['packet'])
                        phase=self.pending['phase']
                        valid=phase.get('valid')is True and not phase.get('done')
                    packets.extend(result or ())
                    if job['status']=='granted':
                        if not valid:
                            with self.member.manager.registry.lock:encounter.combat_active=None
                            self.pending=None
                        break
                elif job['status']=='committed':
                    if self.member.encounter.azhu_admission:
                        from native_azhu_shared_damage import validate_source
                        validate_source(self,job)
                    transition=None
                    if self.member.is_owner:
                        # The NPC commit changed the same owner's Store after the source draft.
                        current=self.member.runtime.store.state
                        _merge_source_store(self.proposed,current)
                        if 'source_speed'in job:transition=(self,job)
                    before=self.member.runtime.store.state
                    try:
                        if job['kind']=='tick':result=self.finish(self.proposed)
                        elif transition is not None:result=self.finish(shared_store_transition=transition)
                        else:result=self.finish()
                        packets.extend(result)
                    except OSError as error:
                        if self.member.runtime.store.state is not before:
                            job['status']='source_fault';job['error']=str(error)
                            raise RuntimeError('共享NPC源方已提交后安装失败，禁止重放')from error
                        self.member.runtime.emit('shared_xiejin_source_write_retry',receipt=job['event'],error=str(error));break
                    except Exception as error:
                        if self.member.runtime.store.state is not before:
                            job['status']='source_fault';job['error']=str(error)
                            raise RuntimeError('共享NPC源方已提交后安装失败，禁止重放')from error
                        raise
                    if self.member.is_owner:self.member.runtime.rng.setstate(job['target_rng_after'])
                    with self.member.manager.registry.lock:
                        job['status']='settled';encounter.combat_active=None
                        encounter.combat_history[(job['source'],job['event'])]='settled'
                    self.pending=None;self.finish=None;self.proposed=None
                else:break
            return packets
        finally:self.executing=False
