"""五韵五次实际输入的真人回执；首段不造伤害，第四段沿用已安装蓄劲。"""
from dataclasses import dataclass,replace
import copy,math

from native_player_combat_skills import YIHUA_WUYUN as ROOT,YIHUA_WUYUN_LEAVES as STAGES,check_wuyun_segment
from native_player_combat_transfer import Prepared,TransferRejected
from native_player_combat_phase import _sha,_phase_identity,_cast_identity

_SEAL=object()
MINGYU_PASSIVE=20010001
MINGYU_POOL=9
MINGYU_CHANCE=.2
MINGYU_POLICY='LOCAL yihua description v1:rank1 steals one target Custom0/power9 to source power9 at20percent on positive player damage'


def _range(row,start,end):
    from native_player_combat_phase import _selection_bounds
    from native_entry_skills import exceeds_selection_height
    low,high=_selection_bounds(row['selection'])
    if(start[3]!=end[3] or not low<=math.dist(start[:3],end[:3])<=high
       or exceeds_selection_height(row['selection'],start,end)):
        raise TransferRejected('五韵昭华目标超出当前原段范围、高差或物理层')


def preflight(player,relation,context):
    e=player.entry
    if(e.profile['id']!=9 or e.profile.get('_description_semantics_enabled')is not True
       or ROOT not in e.profile['skills'] or not e.handles(ROOT)):
        raise TransferRejected('五韵昭华需要当前移花已学技能')
    _range(e.row(ROOT),context['position'],context['target_position'])


def source_facts(e,phase,facts):
    from native_career_sequence import phase_context
    row,out=phase_context(e,phase,facts)
    # phase_context keeps the physical receipt ordinal; prose uses the real input.
    from native_career_manual_groups import phase_facts
    out=phase_facts(e._career_cast_owner,e,phase,row,out)
    check_wuyun_segment(row['id'],out['input_segment'])
    return out


def request_facts(relation,facts):
    if relation.request_token is not None:
        request=relation.service._reservation(relation).request
        if(request.payload['source']['facts']!=facts
           or request.payload['source_snapshot']!=relation.source_snapshot.signature):
            raise ValueError('五韵昭华阶段预约与签名来源不符')
    if(facts is None or relation.root!=ROOT or facts['root']!=ROOT or facts['flow']!=relation.flow
       or facts['generation']!=relation.source_snapshot.generation
       or facts['scope']!=tuple(relation.source_snapshot.context['scope'])
       or facts['target']!=relation.target.actor or facts['input_phase']!=1
       or facts['ordinal']!=facts['input_segment'] or facts['last_phase']!=(facts['input_segment']==5)):
        raise ValueError('五韵昭华效果必须绑定当前已签名的实际输入段')
    check_wuyun_segment(facts['phase'],facts['input_segment'])
    factor=facts['sequence_damage_multiplier']
    if facts['input_segment']==4:
        from native_yihua_wuyun_charge import tier_quote,POLICY
        marker=facts['wuyun_charge'];quote=tier_quote(marker['elapsed_ms'])
        if(marker['root']!=ROOT or marker['skill']!=STAGES[3] or marker['flow']!=facts['flow']
           or marker['generation']!=facts['generation'] or marker['tier']!=quote['tier']
           or marker['original_literal']!=quote['original_literal'] or marker['policy']!=POLICY
           or marker['damage_factor']!=quote['damage_factor'] or marker['native_buff_emitted'] is not False
           or facts['wuyun_charge_base_multiplier']!=1 or factor!=quote['damage_factor']):
            raise ValueError('五韵第四段蓄劲必须使用当前已安装的原十一档离线规则')
    elif factor!=1 or 'wuyun_charge' in facts:
        raise ValueError('五韵蓄劲只能属于实际第四次输入')
    return facts


def expected_node(profile,actor,clock,skill,facts):
    check_wuyun_segment(skill,facts['input_segment'])
    from native_player_combat_weiming import reader
    from native_career_phase_sources import catalog
    entry=reader(profile,actor,clock)
    return catalog(entry,entry.stage_row(ROOT,skill))[0]['nodes'][str(skill)]


def allowed(action,*,cast,facts):
    from native_yihua_mechanics import LOCAL_WUYUN_SUPPRESSION,LOCAL_WUYUN_SUPPRESSION_POLICY
    if action==dict(kind='delegate_mechanic',feature='wuyun.five_phases',
        owner='existing original basic phase/charge11 owner',stages=5,charge_buff=20003032,
        charge_elapsed_proof_required=True,not_mingyu=True,new_child_permission=False,source_root=ROOT):
        return cast
    if action==dict(kind='delegate_mechanic',feature='wuyun.charge_tiers',
        owner='existing native_skill_buff_layers/selected original phase quote owner',
        requires_actual_owned_charge_elapsed=True,charge_buff=20003032,not_mingyu=True,
        new_child_permission=False,source_root=ROOT):return not cast
    if (not cast and facts is not None and action==dict(kind='defer_mechanic',feature='mingyu.absorb',
        policy='offline-yihua-description-v1',reason='native level-dependent absorption receipt unavailable;not automatic',
        source_root=ROOT)):return True
    if (not cast and facts is not None and facts['phase'] in STAGES
        and type(action.get('layers'))is int and 1<=action['layers']<=10
        and action==dict(kind='career_layers',feature='mingyu.absorb_local_one',
            semantic='mingyu_internal_force',layers=action['layers'],maximum=10,buff_id=None,
            source_actor=facts['scope'][0],actual_buff_id_owner_required=True,source_root=ROOT)):
        return True
    return(not cast and facts is not None and facts['phase']==STAGES[-1]
        and facts['input_segment']==5 and facts['last_phase'] is True
        and action==dict(kind='control',feature='wuyun.suppression',target=facts['target'],
            control='suppression',seconds=LOCAL_WUYUN_SUPPRESSION,source_actor=facts['scope'][0],
            owner_must_revalidate=True,policy=LOCAL_WUYUN_SUPPRESSION_POLICY,source_root=ROOT))


def mingyu_rank_one(profile):
    if(profile['id']!=9 or profile.get('_description_semantics_enabled') is not True
       or MINGYU_PASSIVE not in profile['skills']):return False
    rows=[row for row in profile['resources']['rows'] if row['id']==MINGYU_PASSIVE]
    return len(rows)==1 and rows[0]['byte_at28']==1


def prepare_mingyu_absorption(relation,source_facts,target_powers,plan,rng,changes,request_token):
    """Quote one LOCAL rank-one transfer against this receiver's live session pool."""
    if relation.root!=ROOT or not mingyu_rank_one(relation.source_snapshot.profile):return None
    if(source_facts['root']!=ROOT or source_facts['phase'] not in STAGES
       or source_facts['target']!=relation.target.actor or source_facts['scope'][0]!=relation.source.actor):
        raise ValueError('天水明玉必须绑定当前移花真实技能与双方角色')
    if MINGYU_POOL not in source_facts['powers'] or MINGYU_POOL not in target_powers:return None
    source_before=tuple(source_facts['powers'][MINGYU_POOL])
    target_before=tuple(target_powers[MINGYU_POOL])
    if len(source_before)!=2 or len(target_before)!=2:
        raise ValueError('天水明玉 Custom0 资源对不完整')
    if (any(type(v)is not int for v in (*source_before,*target_before))
        or not 0<=source_before[0]<=source_before[1]<2**31
        or not 0<=target_before[0]<=target_before[1]<2**31):
        raise ValueError('天水明玉 Custom0 资源对越界')
    if MINGYU_POOL in changes or plan['hits'][0]['hit'] is not True or plan['damage']<=0:return None
    hit=plan['hits'][0]['hit'] is True
    reason='eligible'
    roll=None
    triggered=False
    target_after=target_before
    source_after=source_before
    if target_before[0]<=0:reason='target_custom0_empty'
    elif source_before[0]>=source_before[1]:reason='source_custom0_full'
    else:
        roll=float(rng.random())
        triggered=roll<MINGYU_CHANCE
        reason='triggered' if triggered else 'chance_failed'
        if triggered:
            target_after=(target_before[0]-1,target_before[1])
            source_after=(source_before[0]+1,source_before[1])
            changes[MINGYU_POOL]=target_after
    return dict(policy=MINGYU_POLICY,request=request_token,source=relation.source.actor,
        target=relation.target.actor,root=ROOT,skill=source_facts['phase'],passive=MINGYU_PASSIVE,
        rank=1,resource=MINGYU_POOL,amount=1,chance=MINGYU_CHANCE,hit=hit,
        damage=plan['damage'],roll=roll,triggered=triggered,reason=reason,
        target_before=target_before,target_after=target_after,
        source_before=source_before,source_after=source_after)


def source_mingyu_facts(source,plan,target_facts,receipt,request_token):
    if receipt is None:return {}
    f=source.facts
    if(not mingyu_rank_one(source.entry.profile) or f['root']!=ROOT
       or f['phase'] not in STAGES or f['target']!=receipt['target']
       or plan['caster']!=source.entry.actor or plan['target']!=receipt['target']
       or request_token!=receipt['request']):
        raise ValueError('天水明玉回执与当前第1重来源命中不符')
    expected_source=tuple(f['powers'][MINGYU_POOL])
    expected_target=tuple(target_facts['target_powers'][MINGYU_POOL])
    if(receipt!=dict(policy=MINGYU_POLICY,request=request_token,source=source.entry.actor,
        target=f['target'],root=ROOT,skill=f['phase'],passive=MINGYU_PASSIVE,rank=1,
        resource=MINGYU_POOL,amount=1,chance=MINGYU_CHANCE,hit=plan['hits'][0]['hit'],
        damage=plan['damage'],roll=receipt['roll'],triggered=receipt['triggered'],reason=receipt['reason'],
        target_before=receipt['target_before'],target_after=receipt['target_after'],
        source_before=receipt['source_before'],source_after=receipt['source_after'])
       or receipt['source_before']!=expected_source or receipt['target_before']!=expected_target
       or type(receipt['hit']) is not bool or type(receipt['damage']) is not int
       or not receipt['hit'] or receipt['damage']<=0):
        raise ValueError('天水明玉回执缺少真实正伤命中或原始资源快照')
    target_before=tuple(receipt['target_before']);source_before=tuple(receipt['source_before'])
    if receipt['triggered'] is True:
        if(not 0<=receipt['roll']<MINGYU_CHANCE or target_before[0]<=0
           or source_before[0]>=source_before[1]
           or tuple(receipt['target_after'])!=(target_before[0]-1,target_before[1])
           or tuple(receipt['source_after'])!=(source_before[0]+1,source_before[1])
           or receipt['reason']!='triggered'):
            raise ValueError('天水明玉成功回执的资源转移或概率不符')
        return dict(absorption_proven=True,absorption_owner_verified=True,
            absorption_event_token=request_token,absorption_source_actor=f['target'],
            absorption_decision=copy.deepcopy(receipt))
    if(receipt['triggered'] is not False or receipt['target_after']!=target_before
       or receipt['source_after']!=source_before
       or receipt['reason'] not in('chance_failed','target_custom0_empty','source_custom0_full')
       or receipt['reason']=='chance_failed' and not MINGYU_CHANCE<=receipt['roll']<1
       or receipt['reason']!='chance_failed' and receipt['roll'] is not None):
        raise ValueError('天水明玉未触发回执错误扣减资源')
    return dict(absorption_proven=True,absorption_owner_verified=True,
        absorption_event_token=request_token,absorption_source_actor=f['target'],
        absorption_decision=copy.deepcopy(receipt))


@dataclass(frozen=True)
class FirstSource:
    seal:object;owner:object;entry:object;phase:object;cast:object;store:object
    facts:dict;row:dict;before_state:dict;serial:int;profile:str;phase_identity:tuple;cast_identity:tuple;signature:str
    def __deepcopy__(self,memo):return self


def _signature(source):
    return _sha((id(source.owner),id(source.entry),id(source.phase),id(source.cast),id(source.store),
        source.facts,source.row,source.before_state,source.serial,source.profile,source.phase_identity,source.cast_identity))


def _validate_source(source):
    from native_player_combat_phase import _issued
    from native_career_sequence import resolve_phase_row
    e=source.entry
    if(type(source)is not FirstSource or source.seal is not _SEAL or source.signature!=_signature(source)
       or source.owner.store.state is not source.store or e.state!=source.before_state
       or e.serial!=source.serial or _sha(e.profile)!=source.profile
       or _phase_identity(source.phase)!=source.phase_identity or _cast_identity(source.cast)!=source.cast_identity
       or _issued(source.owner,e,source.phase,source.facts,stage='settle')is not source.cast
       or resolve_phase_row(e,source.phase,source.facts)!=source.row):
        raise ValueError('五韵首段已付款来源在回执前改变')


def submit_first(player,packet,phase,cast,relation,context):
    from native_player_combat_phase import _issued
    from native_career_sequence import resolve_phase_row
    from native_career_phase_sources import can_damage
    e=player.entry
    if _issued(player.host,e,phase,context)is not cast:raise ValueError('五韵首段需要原独立付款')
    row=resolve_phase_row(e,phase,context);facts=source_facts(e,phase,context)
    if facts['input_segment']!=1 or can_damage(e,row):raise ValueError('五韵首段必须保留原零伤害')
    _range(row,facts['position'],facts['target_position'])
    source=FirstSource(_SEAL,player.host,e,phase,cast,player.host.store.state,copy.deepcopy(facts),
        copy.deepcopy(row),copy.deepcopy(e.state),e.serial,_sha(e.profile),_phase_identity(phase),_cast_identity(cast),'')
    source=replace(source,signature=_signature(source))
    key=f"player:{ROOT}:{phase['flow']}:{phase['generation']}:1"
    payload=dict(relation=relation.token,source_snapshot=relation.source_snapshot.signature,
        source=dict(facts=copy.deepcopy(facts)),key=key)
    player.sources[key]=source;player.raw[key]=packet
    try:player.tx.submit(key,relation.target,payload,deadline=phase['expires'])
    except ValueError:
        player.sources.pop(key);player.raw.pop(key);raise
    return []


def validate_first(player,relation,request):
    facts=request_facts(relation,request.payload['source']['facts'])
    if(request.payload['relation']!=relation.token or request.payload['source_snapshot']!=relation.source_snapshot.signature
       or facts['input_segment']!=1 or request.key!=f"player:{ROOT}:{facts['flow']}:{facts['generation']}:1"):
        raise TransferRejected('五韵首段回执身份改变')
    if player.lease is relation.source:
        source=player.sources[request.key];_validate_source(source)
        if source.facts!=facts or source.phase['expires']!=request.deadline:
            raise ValueError('五韵首段原请求改变')


def prepare_first_target(player,relation,request):
    from native_player_combat_weiming import reader
    facts=request_facts(relation,request.payload['source']['facts'])
    e=reader(relation.source_snapshot.profile,relation.source.actor,player.entry.clock)
    _range(e.stage_row(ROOT,STAGES[0]),facts['position'],relation.target_snapshot.context['position'])
    retained=player.host.store.state;proposed=copy.deepcopy(retained)
    def validate():
        relation.service.validate(relation,player.lease)
        if player.host.store.state is not retained:raise TransferRejected('五韵首段受方存档已改变')
    def install():
        if player.host.store.state is not proposed:raise ValueError('五韵首段须在受方存档成功后确认')
        player.c.fashion_youyu.publish_current()
    return Prepared(proposed,validate,install,dict(request=request.token,damage=0,hit=False))


def settle_first(player,request,ack):
    from native_player_combat_weiming import record
    from skill_support import build_cast_failure
    source=player.sources[request.key]
    def validate():
        player.tx.validate_ack(request,ack);_validate_source(source)
        if ack.accepted and ack.value!=dict(request=request.token,damage=0,hit=False):
            raise ValueError('五韵首段受方零伤害回执改变')
    def install():
        source.phase['done']=True;source.cast['hit']=True
        record(player,source,request,ack)
        player.sources.pop(request.key);player.raw.pop(request.key)
        player.manager.relations.grants.pop(request.payload['relation'],None)
        player.c.fashion_youyu.publish_current()
    packets=(player.raw[request.key],)if ack.accepted else(build_cast_failure(ROOT,source.phase['flow']),)
    return Prepared(None,validate,install,{},packets,{})
