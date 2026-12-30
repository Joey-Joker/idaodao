"""融合妹妹自主命中队友镜像：原Tick提交固定伤害，原本体Store确认。

LOCAL沿自主未满/翼杀已有数值规则；实际妹妹施法，影与七杀回血按同段
Source.key结算一次。提交后的回执不再借用一秒有效的提交前Source。
"""
from dataclasses import dataclass,replace
import copy,math
from native_dungeon_damage import damage_row
from native_career_image_owner import _hash
from native_career_image_remote import RemoteTarget,validate as validate_selection
from native_career_mechanic_state import profile_fingerprint,Draft

KIND='sister_autonomous';KEY='xueyi_autonomous_image_outbox';GAIN='xueyi_autonomous_gains'
RECEIVED='xueyi_autonomous_image_received';ACK_ACTION='sister_autonomous_image_ack';_SEAL=object()
POLICY='LOCAL original autonomous Source/cycle/RNG;actual sister caster;receiver-owned HP;one Source.key shadow/heal after positive committed hit'


def candidates(registry,origin,radius):
    from native_career_image_team import ATTR,Delivery
    from native_career_image_remote import target
    delivery=getattr(registry.owner.c,ATTR,None)
    if type(delivery)is not Delivery or delivery.team.c is not registry.owner.c:return ()
    rows=[]
    for key,offer in delivery.wanted().items():
        sent=delivery.delivered.get(key)
        if sent is None or sent['hp']is None:continue
        if offer['physical'][3]!=origin[3]or math.dist(offer['physical'][:3],origin[:3])>radius:continue
        t=target(registry,offer['actor'])
        if t is not None:rows.append(t)
    return tuple(rows)


def target_lock(t):
    if type(t)is not RemoteTarget:return t.generation
    p=t.selection;r=p.offer
    # 公网同代本体字典可由合法整图安装替换，source identity用已绑定的镜像生命期。
    return _hash((p.key,r['source_scope'],r['source_generation'],r['subject'],r['subject_generation'],r['identity']))


@dataclass(frozen=True)
class Strike:
    seal:object;source:object;selection:object;caster:object;target:object;signature:str
    def __deepcopy__(self,memo):return self


def _signature(p):
    from native_career_friendly_damage import _view
    return _hash((id(p.source),p.source.key,p.selection.token,_view(p.caster),_view(p.target)))


def validate_cap(p,skill,caster,target,incoming=False):
    from native_xueyi_autonomous import validate_source
    if type(p)is not Strike or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('封印自主妹妹镜像数值凭据必需')
    validate_source(p.source);validate_selection(p.selection)
    if(incoming or skill!=p.source.skill or caster!=p.caster or target!=p.target
       or caster!=p.source.service.defender()or caster.kind!='npc'or caster.enemy is not False
       or target.kind!='npc'or target.enemy is not True
       or not any(type(t)is RemoteTarget and t.selection is p.selection for t in p.source.targets)):
        raise ValueError('自主妹妹真实施法者或镜像本体数值来源改变')
    return 'outgoing'


def stage(source,target,catalog,rng,state):
    from native_dungeon_damage import Combatant,CombatStats,quote_attack,POLICY as DAMAGE_POLICY
    from native_career_damage_modifiers import bind
    from native_xueyi_autonomous import WING_KEY,ROOT,WING,attack_multiplier
    s=source.service;e=s.e;p=target.selection;row=p.offer;combat=row['combat'];caster=s.defender()
    victim=Combatant(row['subject'],'npc',*combat['hp'],dingli=combat['dingli'][0],max_dingli=combat['dingli'][1],
        level=combat['level'],position=tuple(row['physical']),stats=CombatStats(**combat['stats']),hp_floor=combat['hp_floor'],
        broken_dingli_multiplier=combat['broken_dingli_multiplier'])
    cap=Strike(_SEAL,source,p,caster,victim,'');cap=replace(cap,signature=_signature(cap))
    wing=source.ability==WING_KEY;root=source.entity['source_root'];flow=source.cycle['serial']%65536
    mods=bind(dict(damage_multiplier=attack_multiplier(e.profile,wing)),actor=caster.actor_id,target=victim.actor_id,
        root=source.skill,skill=source.skill,scope=(caster.actor_id,*source.scope[1:]),flow=flow,generation=source.entity['generation'],phase=source.key)
    plan=quote_attack(source.skill,caster,victim,policy=DAMAGE_POLICY,rng=rng,catalog_data=catalog,aggregate_combo=False,
        career_modifiers=mods,friendly_actor=cap,now=source.at)
    plan.update(target=target.actor,source_career_root=root,coefficient_from_root=WING if wing else ROOT,
        derived_event=True,trigger_recursive=False,actual_sister_source=True,actual_autonomous_image=True,
        sister_actor=caster.actor_id,sister_owner=e.actor,xueyi_autonomous_source=source.key,
        xueyi_autonomous_ability=source.ability,source_policy=POLICY)
    key='autonomous-image:'+_hash((source.key,p.key))
    offer=dict(key=key,transfer_kind=KIND,attacker=e.actor,attacker_scope=source.scope,attacker_generation=id(e),
        attacker_profile=source.profile,source_lease=row['source_lease'],source_scope=row['source_scope'],source_generation=row['source_generation'],
        image=target.actor,image_identity=row['identity'],subject=row['subject'],subject_generation=row['subject_generation'],
        subject_identity=row['subject_identity'],combat_revision=row['combat_revision'],source_root=row['source_root'],
        root=root,skill=source.skill,flow=flow,generation=source.entity['generation'],ordinal=source.cycle['phase'],
        expected_hp=plan['expected_hp'],new_hp=plan['new_hp'],damage=plan['damage'],plan=copy.deepcopy(plan),
        origin=source.cycle['origin'],direction=source.cycle['direction'],created=source.at,until=row['until'],
        autonomous_source=source.key,sister_life=tuple(source.cycle['life']),policy=POLICY)
    outbox=state.setdefault('status',{}).setdefault(KEY,{})
    if len(outbox)>=128 and key not in outbox:raise ValueError('自主镜像待确认请求超过原队伍有界队列')
    outbox[key]=offer
    quoted=e.__dict__.setdefault('_autonomous_image_quotes',{})
    for old,(prior,_)in list(quoted.items()):
        if prior.source.expires<=source.at:quoted.pop(old)
    quoted[key]=(cap,copy.deepcopy(offer))
    while len(quoted)>512:quoted.pop(next(iter(quoted)))
    committed=e.__dict__.get('_autonomous_image_committed',{})
    live=(e.state or{}).get('status',{}).get(KEY,{})
    for old in tuple(committed):
        if old not in live:committed.pop(old)
    return dict(kind='sister_autonomous_image_requested',key=key,source=source.key,source_root=root)


@dataclass(frozen=True)
class Committed:
    seal:object;owner:object;entry:object;row:dict;token:object;signature:str
    def __deepcopy__(self,memo):return self


def _committed_signature(p):return _hash((id(p.owner),id(p.entry),p.row,id(p.token)))


def _proof(owner,e,row,*,profile_change=None):
    p=getattr(e,'_autonomous_image_committed',{}).get(row['key'])
    if(type(p)is not Committed or p.seal is not _SEAL or p.signature!=_committed_signature(p)
       or p.owner is not owner or p.entry is not e or p.row!=row
       or owner.c.active[0].entry_skills is not e
       or tuple(row['attacker_scope'])!=e.scope or row['attacker_generation']!=id(e)
       or row['attacker_profile']!=profile_fingerprint(e.profile)):
        raise ValueError('原自主Tick已提交的精确镜像请求必需')
    if profile_change is None:
        if owner.c.profile is not e.profile:raise ValueError('自主镜像当前资料归属改变')
    else:
        from native_career_sister_profile import Change,_SEAL as CHANGE_SEAL,_signature
        q=profile_change
        if(type(q)is not Change or q.seal is not CHANGE_SEAL or q.signature!=_signature(q)
           or q.controller is not e or q.service.owner is not owner or q.scope!=e.scope
           or q.old_profile!=row['attacker_profile']or q.store is not owner.store.state
           or profile_fingerprint(owner.c.profile)not in(q.old_profile,q.new_profile)):
            raise ValueError('自主镜像资料切换终结必须绑定原Change凭据')
    return p


def validate_proposal(p):
    old=(p.before_state or{}).get('status',{}).get(KEY,{})
    for key,row in p.state.get('status',{}).get(KEY,{}).items():
        if key in old:continue
        cap,expected=p.controller._autonomous_image_quotes[key]
        if row!=expected:raise ValueError('自主镜像请求偏离原数值报价')
        validate_cap(cap,row['skill'],cap.caster,cap.target)
    for a in p.applied:
        if a.get('kind')==ACK_ACTION and receipt(p.owner,p.controller,a['row'])!=a['ack']:
            raise ValueError('自主镜像回执在攻击方Store前改变')


def installed_action(p):
    old=(p.before_state or{}).get('status',{}).get(KEY,{})
    added={k:r for k,r in p.state.get('status',{}).get(KEY,{}).items()if k not in old}
    if not added:return
    import native_career_action_owner as actions
    if(type(p)is not actions.ActionsProposal or p.seal is not actions._SEAL or actions._fingerprint(p)!=p.payload_sha256
       or p.token not in p.controller._career_action_installed):raise ValueError('自主镜像只接受原ActionOwner提交凭证')
    ledger=p.controller.__dict__.setdefault('_autonomous_image_committed',{})
    for key,row in added.items():
        proof=Committed(_SEAL,p.owner,p.controller,copy.deepcopy(row),p.token,'')
        ledger[key]=replace(proof,signature=_committed_signature(proof));p.controller._autonomous_image_quotes.pop(key,None)


def _same_sister(e,row):
    from native_xueyi_autonomous import _life
    branch=(e.state or{}).get('career_sister_owner',{});entity=branch.get('entity')
    return bool(entity and not branch['pending']and entity['hp'][0]>0 and _life(entity)==tuple(row['sister_life']))


def publish(c,e,value):
    from native_career_image_transfer import OUT
    if tuple(value['scope'])!=e.scope:return value
    for row in (e.state or{}).get('status',{}).get(KEY,{}).values():
        proof=_proof(c.sister_owner.owner,e,row)
        if proof.owner.c is c and e.clock()<row['until']and _same_sister(e,row):
            value[OUT]=(*value.get(OUT,()),copy.deepcopy(row))
    return value


def receiver_plan(row,*,hp=None,hp_floor=0):
    from native_career_image_area import rebase
    outgoing_actor(row)
    return rebase(row['plan'],tuple(row['current_hp']if hp is None else hp),hp_floor=hp_floor)


def outgoing_actor(row):
    p=row['plan']
    if(row.get('transfer_kind')!=KIND or p.get('actual_autonomous_image')is not True
       or p['sister_actor']!=p['caster']or p['sister_owner']!=row['attacker']
       or p['xueyi_autonomous_source']!=row['autonomous_source']or p['caster']!=row['sister_life'][0]
       or(p['caster']>>48)&15!=2):raise ValueError('真实自主妹妹caster与已提交请求不符')
    return p['caster']


def receipt(owner,e,row,*,profile_change=None):
    from native_raid_team import RaidTeam
    _proof(owner,e,row,profile_change=profile_change);team=getattr(owner.c,'team',None)
    if type(team)is not RaidTeam:return None
    with team.registry.lock:
        peer=team.registry._peer(team.lease,owner=True);ack=peer.image_receipts.get(row['key'])
        if(ack is None or ack['source_lease']!=row['source_lease']or ack['source_generation']!=row['source_generation']
           or tuple(ack['source_scope'])!=tuple(row['source_scope'])or ack['attacker_lease']!=team.lease.token
           or ack['attacker_generation']!=id(e)or tuple(ack['attacker_scope'])!=tuple(row['attacker_scope'])
           or ack['image_identity']!=row['image_identity']or peer.scene!=e.scope[2]
           or peer.nonce!=ack['recipient_nonce']or peer.nonce!=owner.c.session_nonce or e.clock()>=ack['until']):return None
        if ack['accepted']and ack['plan']!=receiver_plan(row,hp=ack['plan']['expected_hp'],hp_floor=ack['hp_floor']):
            raise ValueError('自主镜像ACK改变原固定命中结果')
        return copy.deepcopy(ack)


def claim_gain(state,key):
    done=state.setdefault('status',{}).setdefault(GAIN,[])
    if key in done:return False
    done.append(key);del done[:-512];return True


def retire_profile(change,state):
    """原资料提交边界：撤销未命中请求，已提交ACK只终结反馈，不给新资料收益。"""
    e=change.controller;owner=change.service.owner
    rows=(state or{}).get('status',{}).get(KEY,{})
    if not rows:return []
    from native_career_image_transfer import DONE,OUT
    team=owner.c.team;packets=[]
    with team.registry.lock:
        peer=team.registry._peer(team.lease,owner=True)
        received=[(r,ack)for r in rows.values()if(ack:=receipt(owner,e,r,profile_change=change))is not None]
        status=state['status'];done=status.setdefault(DONE,[])
        for row,ack in received:
            done.append(row['key']);packets.extend(_consume(owner,e,row,ack))
        status[DONE]=done[-256:]
        # 同一把受方提交锁内撤下旧广播，旧资料更新后也不能被远端补结算。
        if peer.combat is not None:
            peer.combat[OUT]=tuple(r for r in peer.combat.get(OUT,())if r['key']not in rows)
        status.pop(KEY,None)
        e._autonomous_image_committed.clear()
        e._autonomous_image_quotes.clear()
        e._xueyi_autonomous_sources.clear()
    return packets


def due(owner,e,now):
    return any(now>=r['until']+5 or receipt(owner,e,r)is not None for r in(e.state or{}).get('status',{}).get(KEY,{}).values())


def finish_receipts(e,action,context,sister):
    rows=action.state.get('status',{}).get(KEY,{})
    if not rows:return action,sister,False
    from native_career_image_transfer import DONE
    from native_xueyi_autonomous import _life
    from native_xueyi_fusion import apply_heals,hit,unclaimed
    import native_career_action_owner as actions,native_career_effects as effects
    state=copy.deepcopy(action.state);applied=[];expired=[];extra=[];healed=[];packets=[]
    powers=dict(context['powers']);powers.update(dict(action.power_changes));changes=dict(action.power_changes)
    service=action.owner.c.sister_owner;branch=service.ledger(state)
    for key,row in list(rows.items()):
        ack=receipt(action.owner,e,row)
        if ack is None:
            if context['now']>=row['until']+5:state['status'][KEY].pop(key);expired.append(key)
            continue
        state['status'][KEY].pop(key);state['status'].setdefault(DONE,[]).append(key)
        state['status'][DONE]=state['status'][DONE][-256:]
        state['status'].setdefault(RECEIVED,{})[key]=dict(accepted=ack['accepted'],source=row['autonomous_source'],at=context['now'])
        applied.append(dict(kind=ACK_ACTION,row=copy.deepcopy(row),ack=ack))
        if not ack['accepted']or ack['plan']['damage']<=0 or not claim_gain(state,row['autonomous_source']):continue
        facts=service.augment(dict(context,root=row['root'],generation=row['generation'],flow=row['flow'],ordinal=row['ordinal'],
            event_id=row['autonomous_source'],sister_attack_proven=True,sister_autonomous_event=row['autonomous_source'],
            target_is_player=False,damage=ack['plan']['damage'],powers=powers))
        entity=branch['entity'];same=bool(entity and not branch['pending']and entity['hp'][0]>0 and _life(entity)==tuple(row['sister_life']))
        facts['sister']['exists']=same
        if same:facts['sister'].update(copy.deepcopy(entity),revision=branch['revision'])
        from native_xueyi_mechanics import _gain
        d=Draft('autonomous:image_ack',e.profile,state,facts);_gain(d,'shadow',10,'impact.shadow10',sister=facts['sister'])
        if same:hit(d,facts['sister'])
        batch=d.finish();state=batch.install(state);gains=batch.power_changes();changes.update(gains);powers.update(gains)
        just,frames=apply_heals(service,branch,batch.actions);healed.extend(just);packets.extend(frames);extra.extend(unclaimed(batch.actions,just))
    if not applied and not expired:return action,sister,False
    done=state['status'].get(RECEIVED,{})
    while len(done)>256:done.pop(next(iter(done)))
    draft=copy.deepcopy(action.after_store_state)
    added=effects.prepare(e,extra,state,dict(context,powers=powers),registry=action.registry,
        cooldowns=action.owner.cooldowns,allocator_start=action.primitive.after_serial)
    if added.targets or added.cooldown_after or added.after_serial!=action.primitive.after_serial:raise ValueError('自主镜像ACK只能追加原影资源/自身租约')
    state=added.state
    if sister is not None:
        from native_career_state_patch import make
        from native_career_sister_owner import _signature as sister_signature,NAMESPACE
        state[NAMESPACE]=branch
        sister=replace(sister,state=copy.deepcopy(state),patch=make(sister.before_state,state),after_store_state=draft,
            applied=sister.applied+tuple(healed),signature='')
        sister=replace(sister,signature=sister_signature(sister))
    elif healed:
        sister=service._prepare('autonomous_image_ack',_hash([a['row']['key']for a in applied]),state,branch,
            store_draft=draft,applied=healed)
        state=sister.state;draft=sister.after_store_state
    primitive=replace(action.primitive,state=state,packets=action.primitive.packets+added.packets,
        applied=action.primitive.applied+added.applied,payload_sha256='')
    primitive=replace(primitive,payload_sha256=effects._fingerprint(primitive))
    result=replace(action,state=state,primitive=primitive,after_store_state=draft,packets=action.packets+tuple(packets),
        applied=action.applied+tuple(applied)+tuple(dict(kind='sister_autonomous_image_expired',key=k)for k in expired),
        power_changes=tuple(sorted(changes.items())),payload_sha256='')
    return replace(result,payload_sha256=actions._fingerprint(result)),sister,True


def _feedback(owner,e,row,ack):
    if not ack['accepted']:return []
    from skill_protocol import build_cast_visual_probe
    from native_dungeon_packets import append_damage_feedback,_cast_layout
    from native_item_effects import build_power_sync
    plan=ack['plan'];visual=build_cast_visual_probe(row['skill'],plan['caster'],row['flow'],routine=0x101,caster_direction=row['direction'])
    if plan['damage']:
        visual=append_damage_feedback(visual,[damage_row(row['subject'],plan)])
        targets,*_=_cast_layout(visual);offset=33+8*(len(targets)-1)
        if targets[-1]!=row['subject']:raise ValueError('自主妹妹原反馈目标槽改变')
        visual=visual[:offset]+row['image'].to_bytes(8,'big')+visual[offset+8:]
    frames=e.__dict__.setdefault('_remote_image_frames',{})
    frames[visual]=dict(owner=owner,entry=e,phase=None,scope=e.scope,key=row['key'],until=ack['until'],accepted=False,sent=False)
    while len(frames)>512:frames.pop(next(iter(frames)))
    return [visual,build_power_sync(row['image'],{0:tuple(plan['new_hp'])})]


def _consume(owner,e,row,ack):
    # 原Tick在队伍锁内校验并写盘；随后断线可注销邮箱，不能让已提交消费失败。
    # 仅触及ACK绑定的旧lease/nonce，永不把结果投递给重登连接。
    peer=owner.c.team.registry.peers.get(ack['attacker_lease'])
    if peer is not None:
        if peer.nonce!=ack['recipient_nonce']or peer.image_receipts.get(row['key'])!=ack:raise ValueError('已提交自主镜像回执消费时改变')
        del peer.image_receipts[row['key']]
    e._autonomous_image_committed.pop(row['key'])
    return _feedback(owner,e,row,ack)


def installed_tick(p):
    used=[a for a in p.action.applied if a.get('kind')==ACK_ACTION];packets=[]
    if used:
        if p.owner.store.state is not p.store or p.action.token not in p.controller._career_action_installed:raise ValueError('自主镜像ACK必须由原Tick Store安装')
        with p.owner.c.team.registry.lock:
            for a in used:packets.extend(_consume(p.owner,p.controller,a['row'],a['ack']))
    for a in p.action.applied:
        if a.get('kind')=='sister_autonomous_image_expired':p.controller._autonomous_image_committed.pop(a['key'])
    return packets


def poll_dead(e):
    """原Entry轮询终结死亡姐姐已提交的命中；原Store只记消费，不给生者收益。"""
    rows=(e.state or{}).get('status',{}).get(KEY,{})
    if not rows:return None
    proof=next(iter(getattr(e,'_autonomous_image_committed',{}).values()),None)
    if proof is None:return None
    owner=proof.owner
    if owner.store.state.powers[0][0]>0:return None
    from native_career_image_transfer import DONE
    with owner.c.team.registry.lock:
        received=[(r,ack)for r in rows.values()if(ack:=receipt(owner,e,r))is not None]
        if not received:return None
        state=copy.deepcopy(e.state)
        for row,ack in received:
            state['status'][KEY].pop(row['key']);state['status'].setdefault(DONE,[]).append(row['key'])
        state['status'][DONE]=state['status'][DONE][-256:]
        draft=copy.deepcopy(owner.store.state)
        if e.scope[3]:owner._commit(draft)
        else:owner.store._commit(draft)
        e.state=state;packets=[]
        for row,ack in received:packets.extend(_consume(owner,e,row,ack))
        return packets
