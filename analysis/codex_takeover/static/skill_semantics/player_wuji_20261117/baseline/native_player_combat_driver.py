"""微明/道生已结算本体的驱影；影子打击沿原真人双owner事务。"""
from dataclasses import dataclass,replace
import copy,math,struct
from native_player_combat_skills import DRIVER,WEIMING,DAOSHENG,LEAVES
from native_player_combat_phase import Source,_signature,_sha,_phase_identity,_cast_identity,_facts,quote_source
from native_career_driver_parent import _service,_remaining,_SEAL as PARENT_SEAL,Window
from native_career_mechanic_state import profile_fingerprint

_SEAL=object()
ACK_SECONDS=2. # LOCAL：每个已签发影子段等待受方提交的期限；不延长原两秒接管窗口。


def window_change(service,source,request,ack):
    service.tx.validate_ack(request,ack)
    e=source.entry;s=_service(e);w=s.window if s else None
    if w is None or w.paid.root not in(WEIMING,DAOSHENG):return None,()
    if(w.paid.owner is not source.owner or w.paid.entry is not e or w.paid.flow!=source.phase['flow']
       or w.paid.generation!=source.generation or w.paid.root!=source.phase['root']):
        raise ValueError('玩家本体回执与原付款窗口不符')
    specs=_remaining(w.paid,source.phase['ordinal'])if ack.accepted else()
    remaining=round((ack.value['plan']['quoted_at']+2-e.clock())*1000)if ack.accepted else 0
    if not specs or remaining<=0:
        from native_buff_protocol import build_buff_remove
        from native_career_driver_parent import MARKER_INSTANCE
        return (s,None,None),(build_buff_remove(e.actor,s.marker,MARKER_INSTANCE),)if s.marker else()
    # 窗口从受方报价时点开始；迟到ACK不重新授予两秒。
    window=replace(w,phase=source.phase,ordinal=source.phase['ordinal'],specs=specs,
                   until=ack.value['plan']['quoted_at']+2)
    from native_buff_protocol import build_buff_add
    from native_career_driver_parent import MARKER_INSTANCE
    return (s,window,s.marker),(build_buff_add(e.actor,s.marker,e.actor,MARKER_INSTANCE,
                          remaining),)


def valid_window(owner,e,w):
    from native_player_combat_weiming import settled
    service=owner.c.player_combat
    if(service is None or service.closed or w.paid.root not in(WEIMING,DAOSHENG) or w.phase is None or w.phase.get('valid')is not True
       or not settled(owner,e,w.phase)or not w.specs):return False
    with service.manager.registry.lock:
        token=service.manager.registry.actors.get(w.target)
        if token is None:return False
        lease=service.manager.registry.peers[token].lease
        snapshot=service.manager.relations._snapshot(lease)
        return snapshot.entry_id==w.target_generation and snapshot.context['powers'][0][0]>0


def preflight_window(owner,e):
    s=_service(e)
    if s is None or not s.valid_window()or s.window.paid.root not in(WEIMING,DAOSHENG):
        raise ValueError('真人驱影需要已完成受方ACK的原父技能窗口')
    _parent_marker(s.window)
    return s.window


def _parent_marker(window):
    from native_career_sequence import _get,_payload
    paid=window.paid;sequence=_get(paid.plan)
    phase_source=window.phase['career_sequence']
    if(sequence is not phase_source.sequence or sequence.payload_sha256!=_payload(sequence)):
        raise ValueError('真人驱影冲盈标记必须属于原已付款密封父序列')
    if paid.root==WEIMING:
        if paid.plan['original_manual_chain']!=sequence.plan['original_manual_chain']:
            raise ValueError('真人驱影微明手动阶段身份改变')
        return sequence.plan['original_manual_chain']
    from native_player_combat_daosheng import FLAG
    if(paid.root!=DAOSHENG or len(sequence.plan['stages'])!=1 or len(window.specs)!=1
       or window.specs[0].leaf!=DAOSHENG or window.phase['root']!=DAOSHENG
       or window.phase['ordinal']!=1 or window.specs[0].row!=sequence.plan['stages'][0]['row']):
        raise ValueError('道生驱影必须来自原已付款唯一主击系数')
    return dict(daosheng_empowered=sequence.plan.get(FLAG)is True,sequence_sha256=sequence.payload_sha256)


def authority(service,permit,*,target,flow,snapshot,target_snapshot):
    """关系签发只接本owner真实窗口或当前pending影子job，绝不信任客户端leaf。"""
    e=service.entry;s=_service(e)
    if type(permit)is Window:
        if(permit.seal is not PARENT_SEAL or permit is not preflight_window(service.host,e)
           or permit.target!=target or permit.target_generation!=target_snapshot.entry_id):
            raise ValueError('真人驱影原付款窗口改变')
        return None
    a,job=permit
    if(s is None or s.active is not a or a['owner']is not service.host or a['pending']is not job
       or s.issued.get(job['raw'])is not job or a['window'].paid.root not in(WEIMING,DAOSHENG)
       or a['window'].target!=target or a['flow']!=flow or e.generation!=a['generation']
       or a['player_binding']!=(target_snapshot.lease.token,target_snapshot.entry_id)
       or e.cancellation_serial!=a['cancellation']
       or e.scope!=a['scope']or profile_fingerprint(e.profile)!=a['profile']
       or job['ordinal']!=a['index']+1 or job['spec']is not a['window'].specs[a['index']]):
        raise ValueError('真人驱影必须是本owner已付款的当前唯一影子段')
    marker=_parent_marker(a['window'])
    return dict(parent=a['window'].paid.root,skill=job['spec'].leaf,ordinal=job['ordinal'],
        origin=tuple(a['shadow_position']),body_position=tuple(snapshot.context['position']),
        phase='LOCAL-driver:'+str(job['ordinal']),parent_flow=a['window'].paid.flow,
        parent_generation=a['window'].paid.generation,
        **(dict(daosheng=marker)if a['window'].paid.root==DAOSHENG else{}))


@dataclass(frozen=True)
class DriverSource(Source):
    active:object;job:object;body_position:tuple;active_stamp:str;spec_stamp:str


def _active_stamp(a):
    w=a['window']
    return _sha((id(w),id(w.paid),w.target,w.target_generation,w.paid.root,w.paid.flow,
        a['flow'],a['generation'],a['scope'],a['profile'],a['index'],a['shadow_position'],a['shadow_wire'],a['receipt'],
        a['player_binding'],a['cancellation'],_parent_marker(w)))


def _driver_signature(s):
    return _sha((_signature(s),id(s.active),id(s.job),s.body_position,s.active_stamp,s.spec_stamp))


def request_facts(relation,facts):
    if relation.root!=DRIVER or relation.driver is None or relation.driver['parent']!=DAOSHENG:return None
    job=relation.service._reservation(relation);metadata=relation.driver
    if(_sha(facts)!=_sha(job.request.payload['source']['facts'])
       or facts['root']!=DRIVER or facts['phase']!=DAOSHENG or facts['ordinal']!=1 or facts['last_phase']is not True
       or facts['flow']!=relation.flow or facts['generation']!=relation.source_snapshot.generation
       or facts['driver_parent_root']!=DAOSHENG or facts['driver_parent_flow']!=metadata['parent_flow']
       or facts['driver_parent_generation']!=metadata['parent_generation']
       or facts['daosheng_driver_source']!=metadata['daosheng']or facts['target']!=relation.target.actor):
        raise ValueError('道生驱影事实必须绑定原Request及已付款父技能')
    return facts


def prepare(service,a,job,relation):
    e=service.entry;owner=service.host;metadata=relation.driver
    context=service.context(DRIVER,a['flow'],a['window'].target)
    context['position']=metadata['origin'];powers=copy.deepcopy(context['powers'])
    distance=math.dist(context['position'][:3],context['target_position'][:3]);now=e.clock()
    facts=_facts(e,context,powers,a['flow'],a['generation'],job['ordinal'],distance,now,DRIVER,job['spec'].leaf)
    facts.update(driver_parent_root=metadata['parent'],driver_parent_flow=metadata['parent_flow'],
        driver_parent_generation=metadata['parent_generation'],shadow_hit=True,actual_skill_id=job['spec'].leaf,
        last_phase=job['ordinal']==len(a['window'].specs))
    mark=_parent_marker(a['window'])
    if metadata['parent']==WEIMING:
        facts.update(manual_combo_key=mark['combo_key'],zhenwu_empowered_combo=mark['zhenwu_empowered'])
    else:
        facts.update(daosheng_driver_source=copy.deepcopy(mark))
    state=e.fresh_state(context['scope']);modifiers=quote_source(e.profile,state,facts)
    from native_dungeon_damage import player_from_profile
    caster=player_from_profile(e.profile,e.actor,hp=powers[0],dingli=powers[3],position=facts['position'])
    caster=e.modify_combatant(caster,context=facts)
    caster=replace(caster,attack_source_actor=0,learned_skills=tuple(set(caster.learned_skills)|{job['spec'].leaf}),
                   skill_catalog=copy.deepcopy(job['spec'].catalog))
    phase=dict(root=DRIVER,skill=job['spec'].leaf,flow=a['flow'],generation=a['generation'],
        ordinal=job['ordinal'],kind='driver',last=facts['last_phase'],valid=True,expires=now+ACK_SECONDS,done=False)
    cast=owner.casts[(DRIVER,a['flow'])]
    result=DriverSource(_SEAL,owner,e,phase,cast,owner.store.state,context['scope'],copy.deepcopy(e.state),powers,
        _sha(e.profile),e.serial,e.generation,facts,copy.deepcopy(job['spec'].row),caster,modifiers,None,
        _phase_identity(phase),_cast_identity(cast),'',a,job,metadata['body_position'],_active_stamp(a),_sha(job['spec']))
    result=replace(result,signature=_driver_signature(result));validate(result)
    return result


def validate(source,*,stage='prepare'):
    s=source
    if type(s)is not DriverSource or s.seal is not _SEAL or s.signature!=_driver_signature(s):
        raise ValueError('真人影子段源提案已改变')
    e=s.entry;owner=s.owner;a=s.active;job=s.job;service=_service(e)
    if(stage not in('prepare','settle')or service is None or service.active is not a
       or a['pending']is not job or service.issued.get(job['raw'])is not job
       or owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile or not owner.active()
       or getattr(e,'_career_cast_owner',None)is not owner or owner.casts.get((DRIVER,a['flow']))is not s.cast
       or s.cast.get('charged')is not True or s.cast.get('dedicated_generation')!=e.generation
       or s.phase['done']or _phase_identity(s.phase)!=s.phase_identity or _cast_identity(s.cast)!=s.cast_identity
       or owner.store.state is not s.store or e.state!=s.before_state or _sha(e.profile)!=s.profile
       or e.serial!=s.serial or e.generation!=s.generation or e.scope!=s.scope
       or e.cancellation_serial!=a['cancellation']
       or _active_stamp(a)!=s.active_stamp or _sha(job['spec'])!=s.spec_stamp):
        raise ValueError('真人影子段源状态、窗口或当前段已改变')
    powers=dict(owner.c.active[1].bag.effect_handler.powers);powers.update(owner.store.state.powers)
    if powers!=s.before_powers or powers[0][0]<=0:raise ValueError('真人影子段源资源改变')
    if stage=='prepare':
        sample=owner._sample()
        if(sample is None or tuple(sample['physical_position'])+(sample['position'][3],)!=s.body_position
           or e.clock()>=s.phase['expires']):raise ValueError('真人影子段本体姿态或期限失效')
    from native_player_combat_phase import _validate_target_facts
    _validate_target_facts(s,s.facts)
    return True


def accept(service,a,job):
    from native_player_combat_service import _encode_source
    if 'player_request'in job:return []
    e=service.entry;target=a['window'].target
    service.c.fashion_youyu.publish_current()
    relation=service.manager.relations.authorize(service.lease,target,root=DRIVER,flow=a['flow'],driver=(a,job),driver_owner=service)
    previous=service.relations.get(target)
    if previous is not None:service.manager.relations.grants.pop(previous.token,None)
    service.relations[target]=relation
    source=prepare(service,a,job,relation)
    key=f"player-driver:{a['flow']}:{a['generation']}:{job['ordinal']}"
    payload=dict(relation=relation.token,source_snapshot=relation.source_snapshot.signature,
        source=_encode_source(source),driver=copy.deepcopy(relation.driver),rng=service.host.rng.getstate(),key=key)
    service.sources[key]=source;service.raw[key]=job['raw']
    try:token=service.tx.submit(key,relation.target,payload,deadline=source.phase['expires'])
    except Exception:
        service.sources.pop(key);service.raw.pop(key);service.manager.relations.grants.pop(relation.token,None);raise
    job['player_request']=token
    return []


def visuals(source,target_facts):
    # 使用受方实际报价时的位置；逻辑影子位置随成功ACK安装。
    from types import SimpleNamespace
    from native_zhenwu_driver_visuals import stage_packets
    a=source.active;draft=dict(a);position=target_facts['target_position']
    wire=target_facts['target_wire_position']
    target=SimpleNamespace(actor=source.facts['target'],physical=position,wire=wire)
    packets=stage_packets(source.entry,draft,source.job,(target,))
    return tuple(packets),draft


def install(service,source,ack,visual):
    s=_service(source.entry);a=source.active;job=source.job
    source.phase['done']=True
    s.issued[job['raw']]=dict(done=True,raw=job['raw'])
    while len(s.issued)>512:s.issued.pop(next(iter(s.issued)))
    if not ack.accepted:s.active=None;return
    a['shadow_position']=visual['shadow_position'];a['shadow_wire']=visual['shadow_wire']
    a['index']+=1;a['pending']=None
    delay=a['window'].specs[a['index']].delay/1000 if a['index']<len(a['window'].specs)else 0
    a['next_at']=ack.value['plan']['quoted_at']+job['spec'].hold+delay
    service.host.emit('career_driver_parent_phase_committed',parent=a['window'].paid.root,flow=a['flow'],
        ordinal=job['ordinal'],damage=ack.value['plan']['damage'],targets=[source.facts['target']],
        policy='LOCAL player receiver Store/ACK original paid parent shadow stage')


def feedback(raw):
    raw=bytearray(raw);struct.pack_into('>H',raw,35+8*raw[32],0)
    return bytes(raw)
