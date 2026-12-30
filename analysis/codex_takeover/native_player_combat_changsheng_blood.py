"""祭仙风真人阶段、破军回执与武曲受方真气紊乱。"""

ROOT = 11151401
FIRST = 11151402
SECOND = 11151403
POJUN = 11311100
WUQU = 11311300
DISORDER_SECONDS = 4
DISORDER_POLICY = 'Description: ChangSheng blood second Wuqu hit denies receiver lightness for 4 seconds'
POLICY = 'LOCAL ChangSheng Fengling second blood phase maps to Po branch'
CONTROL_POLICY = 'LOCAL ChangSheng Fengling blood control uses the existing one-second receiver control lease'


def expected_node(profile, actor, clock, facts):
    from native_player_combat_weiming import reader
    from native_career_phase_sources import catalog
    entry = reader(profile, actor, clock)
    row = entry.stage_row(ROOT, facts['phase'])
    if facts['changsheng_blood_fengling']:
        selection = row['selection']
        if selection['range'] > 0:
            selection['range'] += 700
        if selection['distanceMax'] > 0:
            selection['distanceMax'] += 700
    return catalog(entry, row)[0]['nodes'][str(facts['phase'])]


def source_facts(entry, phase, facts):
    if (entry.profile.get('_description_semantics_enabled') is not True
            or entry.profile['id'] != 12 or facts['root'] != ROOT):
        return facts
    owners = dict(facts.get('effect_owners', {}), changsheng_blood_control='receiver',
                  changsheng_blood_disorder='receiver')
    if phase is None:
        return dict(facts, effect_owners=owners)
    if (phase['root'] != ROOT or phase['skill'] not in (FIRST, SECOND)
            or facts['phase'] != phase['skill'] or facts['flow'] != phase['flow']
            or facts['generation'] != phase['generation']):
        raise ValueError('祭仙风真人魄分支必须绑定原已签发血雨阶段')

    service = entry._career_cast_owner.c.player_combat
    cast = service.host.casts.get((ROOT, phase['flow']))
    statuses = entry.state['career_semantics']['12']['statuses']
    paid_cast = statuses[f'cast:{ROOT}:{phase["flow"]}:{phase["generation"]}']
    if (cast is None or cast.get('charged') is not True
            or cast.get('entry_controller') != id(entry)
            or cast.get('entry_generation') != phase['generation']
            or cast.get('hit') is True):
        raise ValueError('祭仙风真人魄分支必须绑定当前未结算的已付款cast')
    fengling = paid_cast.get('fengling') is True
    result = dict(facts, effect_owners=owners, changsheng_blood_fengling=fengling,
                  changsheng_blood_control_policy=CONTROL_POLICY)
    from native_career_mechanic_state import selected_knack
    if selected_knack(entry.profile, POJUN) and phase['skill'] == SECOND and fengling:
        # Original PvP leaf rows preserve only the prose branch; LOCAL maps Fengling's
        # paid second leaf to Po. The existing ACK-based mechanic supplies the +50.
        result.update(branch='po', changsheng_blood_pojun_policy=POLICY)
    return result


def request_facts(relation, facts):
    request = relation.service._reservation(relation).request
    if (facts is None or request.payload['source']['facts'] != facts
            or relation.root != ROOT or facts['root'] != ROOT
            or facts['phase'] not in (FIRST, SECOND) or facts['flow'] != relation.flow
            or facts['target'] != relation.target.actor
            or facts.get('changsheng_blood_control_policy') != CONTROL_POLICY
            or type(facts.get('changsheng_blood_fengling')) is not bool
            or facts.get('effect_owners', {}).get('changsheng_blood_control') != 'receiver'
            or facts.get('effect_owners', {}).get('changsheng_blood_disorder') != 'receiver'):
        raise ValueError('血雨真人效果必须绑定当前已付款阶段Request')
    if facts.get('branch') == 'po' and (facts['phase'] != SECOND
            or facts['changsheng_blood_fengling'] is not True
            or facts.get('changsheng_blood_pojun_policy') != POLICY):
        raise ValueError('祭仙风真人魄分支请求身份不符')
    return facts


def disorder_tag(actor):
    return f'{actor}:{ROOT}:blood.true_qi_disorder'


def update_receiver_state(source, context, state, at):
    relation = source.relation
    request = relation.service._reservation(relation).request
    facts = request_facts(relation, request.payload['source']['facts'])
    from native_career_mechanic_state import selected_knack
    if not context['hit'] or facts['phase'] != SECOND or not selected_knack(relation.source_snapshot.profile, WUQU):
        return
    actor = relation.target.actor
    state.setdefault('status', {}).setdefault('career_effect_leases', {})[disorder_tag(actor)] = dict(
        target=actor, until=at+DISORDER_SECONDS, source=ROOT, scope=context['scope'], generation=None,
        modifiers={}, kind='stats', policy=DISORDER_POLICY, disable_qinggong=True,
        source_actor=relation.source.actor, source_request=request.key,
        source_snapshot=relation.source_snapshot.signature)


def denies_lightness(state, actor, scope, at):
    row = (state or {}).get('status', {}).get('career_effect_leases', {}).get(disorder_tag(actor))
    return (row is not None and row['target'] == actor and row['source'] == ROOT
            and tuple(row['scope']) == tuple(scope) and at < row['until']
            and row['generation'] is None and row['kind'] == 'stats' and row['modifiers'] == {}
            and row['policy'] == DISORDER_POLICY and row['disable_qinggong'] is True
            and row['source_actor'] != actor and row['source_request'].startswith(f'player:{ROOT}:')
            and bool(row['source_snapshot']))
