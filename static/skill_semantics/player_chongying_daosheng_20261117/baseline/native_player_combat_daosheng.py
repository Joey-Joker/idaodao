"""普通道生的原付款事实、趋近和真实玩家饮血回执。"""
import copy,hashlib,pickle
from native_player_combat_skills import DAOSHENG as ROOT

PROGRESS='daosheng_shenbing_progress'
RECEIPT='player_daosheng_drinking'
POLICY='LOCAL original drinking gate;positive original quote before defender absorbs;no player elite rewards'


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


def bind_request(relation,request):
    facts=request.payload['source']['facts']
    if(facts['root']!=ROOT or facts['phase']!=ROOT or facts['ordinal']!=1 or facts['last_phase']is not True
       or facts['flow']!=relation.flow or facts['generation']!=relation.source_snapshot.generation
       or facts['scope']!=tuple(relation.source_snapshot.context['scope'])or facts['target']!=relation.target.actor
       or request.key!=f'player:{ROOT}:{relation.flow}:{facts["generation"]}:1'):
        raise ValueError('道生Request必须对应原已付款唯一主击')
    from shenbing_state import validate_progress
    validate_progress(facts[PROGRESS])
    return _sha(facts)


def request_facts(relation,facts):
    if relation.root!=ROOT:return None
    if relation.daosheng is None or _sha(facts)!=relation.daosheng:
        raise ValueError('道生事实必须来自原已付款Request')
    return facts


def validate_drinking(projection,relation,now):
    from native_player_combat_drinking import validate_bound
    if relation.root!=ROOT or relation.request_token is None or relation.daosheng is None:
        raise ValueError('道生饮血需要已预约的受方关系')
    return validate_bound(projection,source_profile=relation.source_snapshot.profile,
        source_digest=relation.daosheng,request_digest=relation.daosheng,
        target_snapshot=relation.target_snapshot,now=now)


def prepare_phase(service,raw,phase,context):
    import native_career_motion_bridge as motion
    e=service.entry;owner=service.host
    prepared=phase.get('player_daosheng_prepared')
    if prepared is not None:return prepared
    moving=motion.begin_or_ready(owner,e,raw,phase,context,[])
    if isinstance(moving,motion.Pending):return None
    if moving is None:raise ValueError('道生已付款原阶段缺少趋近动作')
    state=motion.merge_state(moving,e.fresh_state(context['scope']))
    motion.validate_store_draft(moving,owner.store.state)
    motion.install(moving,committed_store=owner.store.state)
    e.state=state
    prepared=(moving.visual,())
    phase['player_daosheng_prepared']=prepared
    return prepared


def receipt(projection,relation,original):
    validate_drinking(projection,relation,original['quoted_at'])
    hit=original['hits'][0]
    return dict(policy=POLICY,source_digest=relation.daosheng,projection=projection.signature,
        target_snapshot=relation.target_snapshot.signature,root=ROOT,flow=relation.flow,
        expected_hp=tuple(original['expected_hp']),expected_dingli=tuple(original['expected_dingli']),
        hit=hit['hit'],critical=hit['critical'],qualified=projection.qualified,
        original_damage=original['damage'],triggered=bool(projection.qualified and hit['hit']and original['damage']>0))


def hit_facts(source,plan):
    value=plan[RECEIPT];hit=plan['hits'][0]
    if(value['policy']!=POLICY or value['source_digest']!=_sha(source.facts)
       or value['root']!=ROOT or value['flow']!=source.facts['flow']
       or value['expected_hp']!=tuple(plan['expected_hp'])or value['expected_dingli']!=tuple(plan['expected_dingli'])
       or value['hit']is not hit['hit']or value['critical']is not hit['critical']
       or type(value['qualified'])is not bool or type(value['original_damage'])is not int
       or value['original_damage']<0 or value['triggered']is not bool(value['qualified']and hit['hit']and value['original_damage']>0)):
        raise ValueError('道生饮血回执与已验证原主击不符')
    return dict(drinking_triggered=value['triggered'],target_is_elite=False,
        target_dingli_broken=bool(plan['new_dingli'][1]>0 and plan['new_dingli'][0]==0),
        now=source.entry.clock())
