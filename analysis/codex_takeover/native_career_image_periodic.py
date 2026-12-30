"""已确认远端镜像命中产生的原周期效果，沿双方原Tick和Store交付。

使用原periodic Source的已防御伤害、间隔和次数；不二次暴击、防御、
扣定力或触发命中回调。镜像到期后不再产生新请求，已提交回执可消费。
"""
import copy
from native_career_image_owner import _hash
from native_career_mechanic_state import profile_fingerprint
from native_career_image_remote import RemoteTarget,validate as validate_selection,select
from native_career_periodic_owner import quote as quote_periodic,_cap
from native_raid_team import RaidTeam

KEY='remote_image_periodic_outbox';RECEIVED='remote_image_periodic_received'
POLICY='LOCAL original confirmed primary periodic Source;receiver-owned HP;no second defense/crit/RNG or recursive hit'


def claims(e,action,context):
    if action['kind']!='owned_after_defense':return False
    row=(e.state or{}).get('status',{}).get('career_periodic_sources',{}).get(action.get('periodic_slot'))
    if row is None:return False
    cap=_cap(e,row,context)
    return (cap.key==action.get('periodic_cap')and cap.target==action.get('target')and cap.root==action.get('source_root')
        and cap.target_generation==action.get('target_generation')and cap.amount==action.get('amount'))


def primary_installed(commit,cap):
    if not commit.phase.facts.get('target_is_remote_image'):return False
    from native_career_image_transfer import Pending,_SEAL,_valid,_ack
    p=getattr(commit.phase.controller,'_remote_image_projection',None)
    if type(p)is not Pending or p.seal is not _SEAL:raise ValueError('Remote periodic source requires actual primary ACK projection')
    _valid(p);ack=_ack(p)
    if(ack is None or ack['accepted']is not True or p.owner is not commit.phase.owner
        or p.phase is not commit.phase.issued or cap.target!=p.offer['image']
        or cap.target_generation!=p.offer['subject_generation']or cap.phase is not commit.phase
        or any(cap.primary[k]!=ack['plan'][k]for k in('caster','target','expected_hp','new_hp','damage','killed'))):
        raise ValueError('Remote periodic Source primary HP is not the committed original receiver result')
    return True


def prepare(owner,e,action,context,target,state):
    if type(target)is not RemoteTarget or action['kind']!='owned_after_defense':return None
    plan=quote_periodic(e,owner,action,context,target,target.before)
    selection=target.selection;validate_selection(selection);source=selection.offer
    row=(e.state or{})['status']['career_periodic_sources'][action['periodic_slot']]
    cap=_cap(e,row,context)
    key='remote-periodic:'+_hash((e.actor,owner.c.session_nonce,context['event_id'],cap.key,selection.key,row['next']))
    offer=dict(key=key,transfer_kind='periodic',attacker=e.actor,attacker_scope=tuple(context['scope']),attacker_generation=id(e),
        attacker_profile=profile_fingerprint(e.profile),source_lease=source['source_lease'],source_scope=source['source_scope'],
        source_generation=source['source_generation'],image=source['actor'],image_identity=source['identity'],subject=source['subject'],
        subject_generation=source['subject_generation'],subject_identity=source['subject_identity'],combat_revision=source['combat_revision'],
        source_root=source['source_root'],root=cap.root,skill=plan['resolved_spell'],flow=cap.phase.issued['flow'],generation=cap.phase.generation,
        ordinal=cap.phase.issued['ordinal'],expected_hp=plan['expected_hp'],new_hp=plan['new_hp'],damage=plan['damage'],
        plan=copy.deepcopy(plan),origin=tuple(context['position']),created=context['now'],until=min(source['until'],cap.until),
        periodic_cap=cap.key,periodic_slot=action['periodic_slot'],amount=cap.amount,policy=POLICY)
    outbox=state.setdefault('status',{}).setdefault(KEY,{})
    if len(outbox)>=128 and key not in outbox:raise ValueError('Pending remote periodic requests exceed original bounded sources')
    outbox[key]=offer
    return dict(kind='remote_image_periodic_requested',key=key,source_root=cap.root,target=target.actor,amount=cap.amount,policy=POLICY)


def validate_proposal(p):
    before=(p.before_state or{}).get('status',{}).get(KEY,{})
    for key,row in p.state.get('status',{}).get(KEY,{}).items():
        if key in before:continue
        if row.get('transfer_kind')=='followup':
            from native_career_image_followup import validate_proposal as followup_proposal
            followup_proposal(p,row)
            continue
        current=select(p.owner,p.controller,row['image'])
        if(current is None or current.offer['identity']!=row['image_identity']or current.offer['source_lease']!=row['source_lease']
            or current.offer['combat_revision']!=row['combat_revision']or p.controller.clock()>=row['until']):
            raise ValueError('Remote periodic image changed before attacker Tick Store')
        saved=p.before_state['status']['career_periodic_sources'][row['periodic_slot']]
        cap=_cap(p.controller,saved,dict(scope=p.scope,now=p.controller.clock()))
        if cap.key!=row['periodic_cap']or cap.amount!=row['amount']:raise ValueError('Original periodic Source amount changed')


def installed_action(p):
    before=(p.before_state or{}).get('status',{}).get(KEY,{})
    added={k:v for k,v in p.state.get('status',{}).get(KEY,{}).items()if k not in before}
    if not added:return
    import native_career_action_owner as actions
    if(type(p)is not actions.ActionsProposal or p.seal is not actions._SEAL or actions._fingerprint(p)!=p.payload_sha256
        or p.token not in getattr(p.controller,'_career_action_installed',{})):
        raise ValueError('Remote periodic offer requires installed original ActionOwner')
    ledger=p.controller.__dict__.setdefault('_remote_periodic_committed',{})
    for key,row in added.items():ledger[key]=(p.owner,copy.deepcopy(row),p.token)
    while len(ledger)>256:ledger.pop(next(iter(ledger)))


def publish(c,e,value):
    if e.scope!=tuple(value['scope']):return value
    from native_career_image_transfer import OUT
    ledger=getattr(e,'_remote_periodic_committed',{})
    for key,row in (e.state or{}).get('status',{}).get(KEY,{}).items():
        proof=ledger.get(key)
        if(proof is None or proof[0].c is not c or proof[1]!=row or e.clock()>=row['until']
            or row['attacker_generation']!=id(e)or tuple(row['attacker_scope'])!=e.scope
            or row['attacker_profile']!=profile_fingerprint(e.profile)):continue
        value[OUT]=(*value.get(OUT,()),copy.deepcopy(row))
    return value


def receiver_plan(row,*,hp=None,hp_floor=0):
    plan=copy.deepcopy(row['plan'])
    if row.get('transfer_kind')=='mixed_area':
        from native_career_image_area import rebase
        return rebase(plan,tuple(row['current_hp']if hp is None else hp),hp_floor=hp_floor)
    if row.get('transfer_kind')!='periodic':return plan
    if(plan.get('historical_after_defense')is not True or plan.get('periodic_cap')!=row['periodic_cap']
        or row['amount']!=plan['incoming_damage']or len(plan['hits'])!=1 or plan['hits'][0]['rolls']):
        raise ValueError('Remote periodic receiver needs original defended fixed amount Source')
    hp=tuple(row['current_hp']if hp is None else hp);damage=min(max(0,hp[0]-hp_floor),row['amount']);newhp=(hp[0]-damage,hp[1])
    plan.update(expected_hp=hp,new_hp=newhp,damage=damage,killed=newhp[0]==0)
    plan['hits'][0].update(damage=damage,new_hp=newhp[0])
    plan['feedback']=dict(event37=[(row['image'],damage,newhp[0],0)],power_sync=dict(actor=row['image'],powers={0:newhp}),
                         unit_dead_actor=row['image']if newhp[0]==0 else None)
    return plan


def _receipt(owner,e,row):
    team=getattr(owner.c,'team',None)
    if type(team)is not RaidTeam or team.detached:return None
    with team.registry.lock:
        peer=team.registry._peer(team.lease,owner=True);ack=peer.image_receipts.get(row['key'])
        if(ack is not None and ack['source_lease']==row['source_lease']and ack['source_generation']==row['source_generation']
            and tuple(ack['source_scope'])==tuple(row['source_scope'])and ack['attacker_lease']==team.lease.token
            and ack['attacker_generation']==id(e)and tuple(ack['attacker_scope'])==tuple(row['attacker_scope'])
            and tuple(row['attacker_scope'])==e.scope and ack['image_identity']==row['image_identity']
            and peer.nonce==ack['recipient_nonce']==owner.c.session_nonce and e.clock()<ack['until']):return copy.deepcopy(ack)
    return None


def prepare_tick(owner,e,state,context,changed):
    outbox=state.get('status',{}).get(KEY,{})
    if not outbox:return state
    after=copy.deepcopy(state);rows=after['status'][KEY];received=[]
    for key,row in list(rows.items()):
        ack=_receipt(owner,e,row)
        if ack is not None:
            from native_career_image_followup import acknowledge
            acknowledge(e,row,ack,context,changed)
            after['status'].setdefault(RECEIVED,{})[key]=dict(accepted=ack['accepted'],damage=ack['plan']['damage']if ack['accepted']else 0,
                source_lease=ack['source_lease'],image=row['image'],at=context['now'])
            received.append((copy.deepcopy(row),ack));del rows[key]
        elif context['now']>=row['until']+5:del rows[key]
    done=after['status'].get(RECEIVED,{})
    while len(done)>256:done.pop(next(iter(done)))
    context['remote_periodic_received']=tuple(received)
    return after


def due(owner,e,now):
    return any(now>=row['until']+5 or _receipt(owner,e,row)is not None
               for row in (e.state or{}).get('status',{}).get(KEY,{}).values())


def validate_tick(owner,e,context):
    for row,ack in context.get('remote_periodic_received',()):
        if _receipt(owner,e,row)!=ack:raise ValueError('Remote periodic receipt changed before attacker Tick Store')


def installed_tick(p):
    received=p.context.get('remote_periodic_received',())
    if not received:return []
    if p.owner.store.state is not p.store or p.action.token not in p.controller._career_action_installed:
        raise ValueError('Remote periodic receipt requires installed attacker Tick')
    from native_item_effects import build_power_sync
    team=p.owner.c.team;packets=[]
    with team.registry.lock:
        peer=team.registry._peer(team.lease,owner=True)
        for row,ack in received:
            if peer.image_receipts.get(row['key'])!=ack:raise ValueError('Remote periodic consumed receipt changed')
            del peer.image_receipts[row['key']]
            p.controller._remote_periodic_committed.pop(row['key'],None)
            if ack['accepted']:
                packets.append(build_power_sync(row['image'],{0:tuple(ack['plan']['new_hp'])}))
                if row.get('transfer_kind')=='followup':
                    from npc_terrain import show_committed_damage
                    show_committed_damage(p.owner.terrain,p.context['scope'],(ack['plan'],))
    return packets
