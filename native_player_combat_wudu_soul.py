"""真人噬魂：原主击ACK签发能力，受方独立Store爆裂，来源ACK恢复蜃气。"""
from dataclasses import asdict,dataclass,replace
import copy

from native_dungeon_damage import damage_row
from native_player_combat_transfer import Prepared,TransferRejected
from native_player_combat_relation import Rejected
from native_raid_team import TeamRejected

SOUL=17131101
KEY='wudu-soul:'
BURST='wudu_soul_burst'
READY='player_wudu_soul_ready'
POLICY='Original Soul Gu KNIFE4/.216 and 10s; LOCAL player reward 30% maximum Custom0, 3800cm same-layer envelope'
RETRY=.25
REQUEST_SECONDS=2. # LOCAL mailbox attempt; failed attempts retain the original mark.


@dataclass(frozen=True)
class Pending:
    mark:dict
    origin:object
    facts:dict
    duel:object
    battlefield:object
    due:float
    cause:str='expiry'
    attempt:int=0
    retry_at:float=0.


def owned_mark(mark,relation):
    return (mark['source_actor']==relation.source.actor
        and mark['source_entry_id']==relation.source_snapshot.entry_id
        and mark['source_lease']==relation.source.token
        and tuple(mark['source_scope'])==tuple(relation.source_snapshot.context['scope'])
        and mark['target_actor']==relation.target.actor
        and mark['target_entry_id']==relation.target_snapshot.entry_id
        and mark['target_lease']==relation.target.token
        and tuple(mark['scope'])==tuple(relation.target_snapshot.context['scope'])
        and mark['duel']==relation.duel
        and mark['battlefield']==relation.battlefield_facts)


def schedule(service,request,ack):
    if not ack.accepted:return
    mark=ack.value.get('wudu_soul_planted')
    if mark is None:return
    service.tx.validate_ack(request,ack)
    relation=service.manager.relations.grants[request.payload['relation']]
    if mark['id']!=request.token or not owned_mark(mark,relation):
        raise ValueError('真人噬魂种植回执与原主击身份不符')
    displaced=ack.value['wudu_soul_ready']
    if displaced is not None:
        previous=service.wudu_souls[displaced['mark']['id']]
        if previous.mark!=displaced['mark']:raise ValueError('真人噬魂重植不能替换原标记')
        service.wudu_souls[previous.mark['id']]=replace(previous,
            due=displaced['due'],cause=displaced['cause'])
    service.wudu_souls[mark['id']]=Pending(copy.deepcopy(mark),request,copy.deepcopy(request.payload['source']['facts']),
        relation.duel,relation.battlefield,mark['until'])


def expected_node(relation):
    """供真人伤害目录窄口复核；保留原root/phase的付款来源身份。"""
    request=relation.service._reservation(relation).request
    request_facts(relation,request.payload['source']['facts'])
    return _project_node(relation.source_snapshot.profile)


def _project_node(profile):
    from native_dungeon_damage import node_from_profile
    node=node_from_profile(profile,SOUL)
    node.update(has_logic=False,functions={},declared_subskills=[],
        fields=dict(m_eLifeDamageType=1,m_nLifeDamageValue=4,m_fLifeDamageFactor=.216,
            m_fLifeDamageParam=0.,m_fGongLiDamageFactor=0.),
        selection=dict(distanceMin=0,distanceMax=3800,range=0),source=POLICY)
    return node


def modifiers(profile,before,facts):
    from native_career_damage_modifiers import bind
    return bind({},actor=facts['scope'][0],target=facts['target'],root=facts['root'],
        skill=facts['phase'],scope=tuple(facts['scope']),flow=facts['flow'],
        generation=facts['generation'],phase='default:1')


def _payload(service,key,pending,relation):
    from native_dungeon_damage import player_from_profile,catalog_from_profile
    from native_player_combat_phase import rebase_target
    snapshot=relation.source_snapshot;context=snapshot.context
    facts=dict(copy.deepcopy(pending.facts),position=tuple(context['position']),
        scope=tuple(context['scope']),powers=copy.deepcopy(context['powers']),
        now=snapshot.observed_at,generation=snapshot.generation,event_id=key,last_phase=False,
        effect_owners={},**{BURST:dict(mark=copy.deepcopy(pending.mark),
            cause=pending.cause,due=pending.due,attempt=pending.attempt,policy=POLICY)})
    facts=rebase_target(facts,relation.target_snapshot);facts.pop('target_state')
    caster=player_from_profile(snapshot.profile,service.entry.actor,hp=context['powers'][0],
        dingli=context['powers'][3],position=context['position'])
    caster=service.entry.modify_combatant(caster,context=facts)
    catalog=catalog_from_profile(snapshot.profile)
    catalog['nodes'][str(facts['phase'])]=_project_node(snapshot.profile)
    caster=replace(caster,skill_catalog=catalog,
        learned_skills=tuple(sorted(set(caster.learned_skills)|{facts['phase']})))
    return dict(relation=relation.token,source_snapshot=snapshot.signature,
        source=dict(caster=asdict(caster),career=asdict(modifiers(snapshot.profile,snapshot.before,facts)),
            event=None,facts=facts),rng=service.host.rng.getstate(),key=key)


def poll(service):
    if not service.wudu_souls or service.blocked:return
    now=service.entry.clock()
    ready=[p for p in service.wudu_souls.values()if max(p.due,p.retry_at)<=now]
    if not ready:return
    pending=min(ready,key=lambda p:max(p.due,p.retry_at));mark=pending.mark
    if (mark['source_entry_id']!=id(service.entry)
        or mark['source_lease']!=service.lease.token
        or tuple(mark['source_scope'])!=tuple(service.entry.scope)):
        service.wudu_souls.pop(mark['id']);return
    relations=service.manager.relations
    with relations.registry.lock:
        if pending.duel is not None and relations.members.get(service.lease.token)!=pending.duel:
            service.wudu_souls.pop(mark['id']);return
        try:service.manager.transfers._live(pending.origin.target)
        except (TransferRejected,TeamRejected):
            service.wudu_souls.pop(mark['id']);return
        if not service.c.fashion_youyu.publish_current():return
        try:
            relation=relations.authorize(service.lease,mark['target_actor'],
                root=mark['root'],flow=pending.facts['flow'], requires_selection=False)
        except (Rejected,TeamRejected):
            service.wudu_souls[mark['id']]=replace(pending,retry_at=now+RETRY)
            return
        if not owned_mark(mark,relation) or (relation.duel,relation.battlefield)!=(pending.duel,pending.battlefield):
            relations.grants.pop(relation.token);service.wudu_souls.pop(mark['id']);return
        key=f'{KEY}{mark["id"]}:{pending.attempt}'
        try:
            payload=_payload(service,key,pending,relation)
            service.tx.submit(key,relation.target,payload,deadline=now+REQUEST_SECONDS)
        except (TransferRejected,Rejected,TeamRejected):
            relations.grants.pop(relation.token,None)
            service.wudu_souls[mark['id']]=replace(pending,retry_at=now+RETRY)


def validate_request(service,relation,request):
    from native_player_combat_wudu import plants_soul
    facts=request.payload['source']['facts'];data=facts[BURST];mark=data['mark']
    snapshot=relation.source_snapshot
    if (not request.key.startswith(KEY) or snapshot.profile['id']!=5
        or snapshot.profile.get('_description_semantics_enabled')is not True
        or SOUL not in snapshot.profile['skills'] or not owned_mark(mark,relation)
        or request.payload['source_snapshot']!=snapshot.signature
        or facts['root']!=relation.root or relation.root!=mark['root']
        or facts['phase']!=mark['phase']or not plants_soul(mark['root'],mark['phase'])
        or facts['flow']!=relation.flow or facts['generation']!=snapshot.generation
        or facts['scope']!=tuple(snapshot.context['scope'])
        or facts['target']!=relation.target.actor or data['policy']!=POLICY
        or data['cause']not in('expiry','reimplant') or data['due']>request.created
        or data['cause']=='expiry'and data['due']<mark['until']
        or request.key!=f'{KEY}{mark["id"]}:{data["attempt"]}'):
        raise ValueError('真人噬魂爆裂须绑定原种植能力与当前签名来源')
    if service.lease is relation.source:
        pending=service.wudu_souls[mark['id']]
        # Pending由原种植的唯一ACK安装；不依赖最多512条的事务历史继续保留父job。
        if (pending.origin.token!=mark['id']
            or pending.origin.source!=request.source or pending.origin.target!=request.target
            or pending.origin.payload['source_snapshot']!=mark['source_snapshot']):
            raise ValueError('真人噬魂爆裂缺少原种植唯一提交ACK')
        if pending.mark!=mark or request.payload!=_payload(service,request.key,pending,relation):
            raise ValueError('真人噬魂爆裂不能更换原标记、当前资源或RNG')


def request_facts(relation,facts):
    request=relation.service._reservation(relation).request
    if (facts!=request.payload['source']['facts'] or not request.key.startswith(KEY)
        or request.payload['source_snapshot']!=relation.source_snapshot.signature
        or not owned_mark(facts[BURST]['mark'],relation)):
        raise ValueError('真人噬魂爆裂事实必须来自本次保留请求')
    return facts


def prepare_consume(entry,relation,request,draft):
    from native_player_combat_wudu import MARKS,KEY as VULNERABILITY
    data=request_facts(relation,request.payload['source']['facts'])[BURST];mark=data['mark']
    before=copy.deepcopy(entry.state['status']);actor=str(relation.source.actor)
    active=before.get(MARKS,{}).get(actor)
    queued=before.get(READY,{}).get(mark['id'])
    if data['cause']=='expiry'and active==mark and entry.clock()>=mark['until']:
        location=MARKS
    elif queued==dict(mark=mark,cause=data['cause'],due=data['due']):
        location=READY
    else:raise TransferRejected('真人噬魂原标记已消费或受方没有该到期/重植回执')
    original_validate=draft.validate;original_install=draft.install
    receipt=dict(mark=copy.deepcopy(mark),cause=data['cause'],consumed=True,
        flat=4,attack_factor=.216,attack_type='KNIFE',policy=POLICY)
    def validate():
        original_validate()
        if entry.state['status']!=before:raise TransferRejected('真人噬魂标记在受方提交前改变')
    def install():
        original_install()
        status=entry.state['status']
        if location==MARKS:
            status[MARKS].pop(actor)
            status.get(VULNERABILITY,{}).pop(actor,None)
        else:status[READY].pop(mark['id'])
    plan=dict(draft.value['plan'],original_numeric_leaf=SOUL,wudu_soul_policy=POLICY)
    return replace(draft,validate=validate,install=install,
        value=dict(draft.value,plan=plan,wudu_soul_consumed=receipt))


def settle(service,request,ack):
    service.tx.validate_ack(request,ack)
    data=request.payload['source']['facts'][BURST];mark=data['mark']
    pending=service.wudu_souls[mark['id']];changes={};packets=[]
    if ack.accepted:
        from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
        from skill_protocol import build_cast_visual_probe
        receipt=ack.value['wudu_soul_consumed'];quotation=ack.value['quotation'];plan=ack.value['plan']
        if (receipt!=dict(mark=mark,cause=data['cause'],consumed=True,flat=4,attack_factor=.216,attack_type='KNIFE',policy=POLICY)
            or quotation['request']!=request.token or quotation['key']!=request.key
            or quotation['relation']!=request.payload['relation']
            or quotation['source']!=vars(request.source)or quotation['target']!=vars(request.target)
            or quotation['source_snapshot']!=request.payload['source_snapshot']
            or quotation['target_entry']!=mark['target_entry_id']
            or quotation['target_scope']!=request.target.scope
            or plan['original_numeric_leaf']!=SOUL
            or (plan['caster'],plan['target'])!=(mark['source_actor'],mark['target_actor'])):
            raise ValueError('真人噬魂爆裂回执与本次原标记/事务不符')
        powers=dict(service.c.active[1].bag.effect_handler.powers);powers.update(service.host.store.state.powers)
        current,maximum=powers[9]
        changes[9]=(min(maximum,current+int(maximum*.30)),maximum)
        raw=build_cast_visual_probe(SOUL,service.entry.actor,request.payload['source']['facts']['flow'],
            routine=0x101,target=mark['target_actor'])
        if plan['damage']:
            raw=append_damage_feedback(raw,[damage_row(mark['target_actor'],plan)])
        packets=[raw,build_unit_powers(mark['target_actor'],hp=plan['new_hp'],dingli=plan['new_dingli']),
            build_unit_powers(service.entry.actor,powers=changes)]
        if plan['killed']:
            packets.append(build_unit_dead(mark['target_actor'],timestamp=int(service.host.store.wall_clock())))
    def validate():
        if service.wudu_souls.get(mark['id'])is not pending:
            raise ValueError('真人噬魂来源待结算能力已改变')
    def install():
        if ack.accepted:
            service.c.active[1].bag.effect_handler.powers.update(changes)
            service.host.rng.setstate(ack.value['after_rng'])
            service.wudu_souls.pop(mark['id'])
            if ack.value['plan']['duel_defeat']:
                service.manager.relations.finish(service.lease,'LOCAL_duel_defeat')
        else:
            service.wudu_souls[mark['id']]=replace(pending,attempt=pending.attempt+1,
                retry_at=service.entry.clock()+RETRY)
        service.manager.relations.grants.pop(request.payload['relation'],None)
        service.c.fashion_youyu.publish_current()
    return Prepared(None,validate,install,{},tuple(packets),changes)
