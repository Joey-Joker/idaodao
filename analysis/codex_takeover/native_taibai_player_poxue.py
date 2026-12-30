"""破穴指诀真人减防与封穴：只消费已付款原主击凭据。"""
ROOT=16109001
DEFENSE=.9
DURATION=15
SEAL='seal_move_and_skills'
SEAL_SECONDS=4
POLICY='Description: Taibai Poxue player external defense x0.90 for 15 seconds'


def tag(actor):return f'{actor}:{ROOT}:poxue.external_defense'


def request_facts(relation,source_facts,*,root=ROOT):
    request=relation.service._reservation(relation).request
    if root==16107001 and request.key.startswith('fenglei-area:'):
        from native_player_combat_fenglei_area import request_facts as area_facts
        return area_facts(relation,source_facts)
    snapshot=relation.source_snapshot
    if (relation.root!=root or snapshot.profile['id']!=1 or root not in snapshot.profile['skills']
        or source_facts is None or request.payload['source']['facts']!=source_facts
        or request.payload['source_snapshot']!=snapshot.signature
        or source_facts['root']!=root or source_facts['phase']!=root
        or source_facts['ordinal']!=1 or source_facts['last_phase']is not True
        or source_facts['flow']!=relation.flow or source_facts['generation']!=snapshot.generation
        or source_facts['scope']!=tuple(snapshot.context['scope'])
        or source_facts['target']!=relation.target.actor
        or request.key!=f'player:{root}:{relation.flow}:{snapshot.generation}:1'):
        raise ValueError('太白单体控制必须来自原已付款且签名的唯一主击请求')
    return source_facts


def seal_requested(relation,source_facts):
    from native_taibai_mechanics import evaluate
    facts=dict(request_facts(relation,source_facts),hit=True,damage=0,killed=False)
    snapshot=relation.source_snapshot
    result=evaluate('hit',snapshot.profile,snapshot.state,facts)
    action=dict(kind='control_request',target=relation.target.actor,control=SEAL,seconds=SEAL_SECONDS,
        immunity_and_boss_check_required=True,source_root=ROOT)
    return action in result.actions


def modifiers(profile,state,facts):
    from native_taibai_mechanics import PASSIVE,evaluate
    from native_career_damage_modifiers import bind
    result=evaluate('before_damage',profile,state,facts)
    values=dict(result.modifiers)
    for action in result.actions:
        if (action['kind']=='combat_stat_modifier' and action.get('exact_component_only')is True
            and action.get('passive_skill')==PASSIVE
            and type(action.get('external_attack_multiplier'))is float
            and 1<=action['external_attack_multiplier']<=1.6):
            values['external_attack_multiplier']=action['external_attack_multiplier']
    return bind(values,actor=facts['scope'][0],target=facts['target'],root=ROOT,skill=ROOT,
        scope=facts['scope'],flow=facts['flow'],generation=facts['generation'],phase='default:1')


def update_receiver_state(source,context,state,at):
    relation=source.relation
    if (relation.root!=ROOT or source.skill!=ROOT
        or relation.source_snapshot.profile['id']!=1
        or ROOT not in relation.source_snapshot.profile['skills']):
        raise ValueError('破穴减防必须来自已授权的太白原技能')
    if not context['hit']:return ()
    actor=relation.target.actor
    leases=state.setdefault('status',{}).setdefault('career_effect_leases',{})
    leases[tag(actor)]=dict(target=actor,until=at+DURATION,source=ROOT,scope=context['scope'],generation=None,
        modifiers={'external_defense_multiplier':DEFENSE},kind='stats',policy=POLICY)
    from native_taibai_player_poxue_effects import update_receiver_state as update_conditions
    condition=update_conditions(source,context,state,at)
    starts=[dict(kind='taibai_debuff_start',ledger='career_effect_leases',
        tag=tag(actor),seconds=DURATION,source_root=ROOT)]
    if condition is not None:starts.append(condition)
    for start in starts:
        start.update(poxue_buff=160031 if start['tag']==tag(actor) else 160030,source_actor=relation.source.actor)
    return tuple(starts)
