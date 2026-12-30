"""已付款墨演四象格反：受击 Store 后排队，真人接触与伤害逐个提交。

LOCAL 沿用飞墨首普攻数值、强格反 1.5 倍、25 米单体及破军 5 米周围；
破军每多命中一名真人增加 10%，上限 50%。归真沿实际付款或第四格反回执触发。
"""
from dataclasses import asdict, dataclass, field, replace
import copy
import math

from native_dungeon_damage import damage_row
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_state import profile_fingerprint
from native_player_combat_relation import Rejected
from native_player_combat_transfer import Prepared, TransferRejected
from native_player_combat_wanxiang_pojun import ROOT, LEAF, KEY, scaled_source, settled_player_hits
from native_raid_team import TeamRejected
from native_wanxiang_guard_counter import BASIC, POJUN, PJ, STAMP, guard, forms

ACK_KEY = 'wanxiang_counter'
POLICY = 'LOCAL paid Wanxiang flying-ink player counter; serial contact/apply; no recursive counter'


def preflight_guard(player):
    from native_wanxiang_guard_counter import enabled, QISHA
    e = player.entry
    if (not enabled(e) or e._career_cast_owner is not player.host
        or QISHA in forms(e)):
        raise ValueError('万象真人守势须使用当前普通或破军守势；七杀独立来源尚未接入')


def accept_guard(player, packet, phase, cast):
    if phase.get('done'):return []
    from native_career_sequence import resolve_phase_row
    context = player.c.fashion_youyu.tx.context()
    resolve_phase_row(player.entry, phase, context)
    sequence = phase['career_sequence'].sequence
    proof = sequence.plan.get('_owned_wanxiang_fifth')
    if proof is not None:
        return _accept_fifth(player, packet, phase, cast, proof)
    active = guard(player.host, player.entry, player.c.fashion_youyu.tx.context())
    if (active is None or active.cast is not cast or active.stamp['flow'] != phase['flow']
        or active.stamp['generation'] != phase['generation'] or phase['skill'] != ROOT):
        raise ValueError('万象真人守势默认段须属于本次已付款原守势')
    phase['done'] = True
    return [packet]


def _accept_fifth(player, packet, phase, cast, proof):
    e = player.entry
    current = e.state['career_semantics']['13']['statuses']['owned_wanxiang_fifth']
    if (cast.get('charged') is not True or cast.get('entry_controller') != id(e)
        or cast.get('entry_generation') != phase['generation'] or phase['skill'] != ROOT
        or proof['flow'] != phase['flow'] or proof['generation'] != e.generation
        or proof['profile'] != profile_fingerprint(e.profile)
        or any(current[k] != v for k, v in proof.items()) or e.clock() >= current['until']):
        raise ValueError('万象第五式须来自实际四神韵或手动归真的原付款施放')
    event = f'paid-wanxiang-fifth:{e.actor}:{phase["flow"]}:{phase["generation"]}'
    reaction = dict(event=event, flow=phase['flow'], generation=phase['generation'],
        profile=proof['profile'], stamp=copy.deepcopy(proof), receipt=event, attacker=0,
        origin=tuple(player.c.fashion_youyu.tx.context()['position']), hit_at=e.clock(),
        damage=2, determination=1, radius=500, area=True, leaf=POJUN, ordinal=phase['ordinal'],
        automatic_fifth=False, origin_kind='paid_fifth', policy=POLICY)
    player.wanxiang_counters.append(_new_wave(player, reaction, cast))
    phase['done'] = True
    return [packet]


def split_actions(calc, actions, facts):
    requested = [a for a in actions if a['kind'] == 'counter_attack' and a.get('source_root') == ROOT]
    if not requested:
        return actions
    active = guard(calc.owner, calc.entry, facts, state=calc._base_state)
    if (len(requested) != 1 or active is None or facts['hit'] is not True
        or facts['block_success'] is not True or facts['counterable'] is not True
        or requested[0]['target'] != calc.attacker.actor
        or requested[0]['coefficient_from_root'] != BASIC
        or requested[0]['trigger_recursive'] is not False):
        raise ValueError('万象真人格反须有已付款守势与本次真实成功格挡')
    calc.wanxiang_counter = (active, copy.deepcopy(requested[0]))
    return [a for a in actions if a not in requested
            and not (a['kind'] == 'followup_damage' and a.get('source_root') == ROOT)]


def continuation(calc, state):
    active, _ = calc.wanxiang_counter
    current = state['career_semantics']['13']['statuses'].get('guard')
    if current is not None:
        current.update(source=ROOT, **{STAMP: copy.deepcopy(active.stamp)})


def intent(transition, relation, plan):
    calc = transition.controller
    pending = getattr(calc, 'wanxiang_counter', None)
    if pending is None:
        return None
    active, action = pending
    if (transition.event_id != relation.request_token
        or not any(h['hit'] and h['blocked'] for h in plan['hits'])):
        raise ValueError('万象格反须绑定本次原真人成功格挡回执')
    return dict(event=transition.event_id, flow=active.stamp['flow'],
        generation=active.stamp['generation'], profile=active.profile, stamp=active.stamp,
        receipt=action['counter_receipt'], attacker=relation.source.actor,
        origin=tuple(calc.position), hit_at=plan['quoted_at'],
        damage=action['multiplier'], determination=action['determination_multiplier'],
        radius=500 if PJ in forms(calc.entry) else 2500, area=PJ in forms(calc.entry),
        leaf=LEAF, ordinal=1, automatic_fifth=active.lease['stage']==4, origin_kind='block', policy=POLICY)


@dataclass
class Wave:
    reaction: dict
    binding: object
    paid_cast: object
    targets: list
    until: float
    rng: object
    contacts: list = field(default_factory=list)
    outcomes: list = field(default_factory=list)
    applying: bool = False
    hits: frozenset = frozenset()

def _contains(reaction, position):
    origin = reaction['origin']
    return position[3] == origin[3] and math.dist(position[:3], origin[:3]) <= reaction['radius']


def register(player, relation, reaction):
    job = player.manager.transfers.jobs[reaction['event']]
    if (not job.target_committed or job.request.target is not player.tx.binding
        or relation.target is not player.lease):
        raise ValueError('万象格反只能在原受方准确 Store 提交后注册')
    previous = next((w for w in player.wanxiang_counters if w.reaction['event'] == reaction['event']), None)
    if previous is not None:
        if previous.reaction != reaction:
            raise ValueError('万象同一格挡回执内容改变')
        return
    cast = player.host.casts[(ROOT, reaction['flow'])]
    player.wanxiang_counters.append(_new_wave(player, reaction, cast))


def _new_wave(player, reaction, cast):
    relations = player.manager.relations
    targets = []
    for other, duel, sides in relations.combat_opponents(player.lease):
        if not reaction['area'] and other.actor != reaction['attacker']:
            continue
        try:
            _, view = relations._pair(player.lease, other, battlefield=sides is not None)
        except (Rejected, TeamRejected):
            continue
        if _contains(reaction, view.physical):
            targets.append((other, view.key(other), duel, sides))
    targets.sort(key=lambda row: (row[0].actor != reaction['attacker'], row[0].actor))
    return Wave(copy.deepcopy(reaction), player.tx.binding, cast, targets,
        player.entry.clock() + 3, player.host.rng.getstate())


def _origin(relations, source, reaction):
    if reaction['origin_kind'] == 'paid_fifth':
        snapshot = relations._snapshot(source)
        proof = snapshot.state['career_semantics']['13']['statuses'].get('owned_wanxiang_fifth')
        if (proof is None or snapshot.generation != reaction['generation']
            or snapshot.profile['id'] != 13 or profile_fingerprint(snapshot.profile) != reaction['profile']
            or any(proof[k] != v for k, v in reaction['stamp'].items())
            or relations.registry.clock() >= proof['until']):
            raise TransferRejected('万象第五式原付款状态已失效')
        return
    original = reaction['parent'] if reaction['origin_kind']=='automatic_fifth' else reaction
    job = relations.transfers.jobs.get(original['event'])
    if job is None:
        raise TransferRejected('万象原格挡事务已退休')
    relations.transfers._check(job)
    if (job.status != 'settled' or not job.target_committed or job.ack is None
        or not job.ack.accepted or job.ack.value.get(ACK_KEY) != original
        or job.request.target.lease_token != source.token
        or job.request.source.actor != original['attacker']
        or job.request.target.entry_id != relations.transfers.bindings[source.token].entry_id):
        raise TransferRejected('万象反击缺少本次已提交并结算的原格挡')
    return job


def expected_catalog(profile, actor, clock, radius, leaf=LEAF):
    from native_player_combat_weiming import reader
    from native_wanxiang_guard_counter import _catalog
    from native_dungeon_damage import _raw_node
    entry = reader(profile, actor, clock)
    catalog, _ = _catalog(entry, leaf)
    node = _raw_node(entry.stage_row(BASIC, LEAF) if leaf==LEAF else entry.row(POJUN))
    node.update(has_logic=False, functions={}, declared_subskills=[])
    node['selection'].update(distanceMin=0, distanceMax=radius, range=radius)
    catalog['nodes'][str(leaf)] = node
    return catalog


def modifiers(profile, state, facts):
    from native_career_damage_modifiers import bind
    from native_wanxiang_player_guard import counter_multiplier
    builder = Builder(profile, state, facts)
    builder.add('before_damage')
    values = dict(builder.finish().modifiers)
    factor = facts['wanxiang_damage']
    if facts['wanxiang_area'] and facts['phase']==LEAF:
        factor *= counter_multiplier(facts['target_player_count'])
    values['damage_multiplier'] = values.get('damage_multiplier', 1) * factor
    values['dingli_multiplier'] = values.get('dingli_multiplier', 1) * facts['wanxiang_determination']
    return bind(values, actor=facts['scope'][0], target=facts['target'], root=ROOT, skill=facts['phase'],
        scope=facts['scope'], flow=facts['flow'], generation=facts['generation'], phase='default:'+str(facts['ordinal']))


def request_facts(relation, facts):
    request = relation.service._reservation(relation).request
    reaction = relation.wanxiang_counter
    _origin(relation.service, relation.source, reaction)
    if (facts != request.payload['source']['facts'] or facts['root'] != ROOT
        or facts['phase'] != reaction['leaf'] or facts['flow'] != reaction['flow']
        or facts['generation'] != reaction['generation'] or facts['ordinal'] != reaction['ordinal']
        or facts['target'] != relation.target.actor or facts['position'] != reaction['origin']
        or facts['wanxiang_guard_receipt'] != reaction['receipt']
        or facts['wanxiang_wave_id'] != reaction['event']
        or (facts['wanxiang_damage'], facts['wanxiang_determination'], facts['wanxiang_area'])
        != (reaction['damage'], reaction['determination'], reaction['area'])
        or not _contains(reaction, relation.target_snapshot.context['position'])):
        raise ValueError('万象反击事实须绑定原付款守势、格挡回执与当前范围')
    return facts


def validate_request(player, relation, request):
    r = relation.wanxiang_counter
    _origin(relation.service, relation.source, r)
    facts = request.payload['source']['facts']
    stage = request.payload['wanxiang_player_stage']
    key = f'{KEY}{r["event"]}:{stage}:{relation.target.actor}' + (':contact' if stage == 'contact' else '')
    if (request.key != key or stage not in ('contact', 'apply')
        or request.payload['source_snapshot'] != relation.source_snapshot.signature
        or relation.root != ROOT or relation.flow != r['flow']
        or relation.source_snapshot.generation != r['generation']
        or profile_fingerprint(relation.source_snapshot.profile) != r['profile']
        or facts['wanxiang_guard_receipt'] != r['receipt']
        or request.payload['wanxiang_guard_receipt'] != r['receipt']
        or request.payload['wanxiang_wave_id'] != r['event']):
        raise ValueError('万象真人反击请求来源改变')
    if stage == 'apply':
        token = request.payload['pojun_apply']
        contact = player.manager.transfers.jobs[token]
        player.manager.transfers._check(contact)
        if (contact.status != 'settled' or not contact.contact_verified or not contact.ack.accepted
            or not contact.ack.value['hit'] or contact.request.source is not request.source
            or contact.request.target is not request.target
            or contact.request.payload['wanxiang_wave_id'] != r['event']
            or request.payload['rng'] != contact.request.payload['rng']):
            raise ValueError('万象真人反击缺少同源原受方已确认接触')
    if player.lease is relation.source:
        wave = player.wanxiang_counters[0]
        if (wave.reaction != r or wave.binding is not player.tx.binding
            or player.host.casts.get((ROOT, r['flow'])) is not wave.paid_cast
            or wave.paid_cast.get('charged') is not True
            or player.entry.generation != r['generation']
            or request.payload['source'] != player.wanxiang_sources[request.key]):
            raise ValueError('万象真人反击付款来源或封存数值改变')


def _submit(player, wave, selected):
    from native_dungeon_damage import player_from_profile
    from native_player_combat_phase import rebase_target
    r = wave.reaction
    other, key, duel, sides = selected[:4]
    relations = player.manager.relations
    player.c.fashion_youyu.publish_current()
    grant = relations.authorize(player.lease, other.actor, root=ROOT, flow=r['flow'])
    submitted = False
    try:
        if (grant.target_snapshot.view_key, grant.duel, grant.battlefield) != (key, duel, sides):
            raise TransferRejected('万象反击原敌对真人身份已改变')
        if tuple(grant.source_snapshot.context['position']) != r['origin']:
            raise TransferRejected('万象反击本体已离开原格挡位置')
        grant = replace(grant, wanxiang_counter=copy.deepcopy(r))
        relations.grants[grant.token] = grant
        context = copy.deepcopy(grant.source_snapshot.context)
        context.update(root=ROOT, spell=ROOT, flow=r['flow'], generation=r['generation'], ordinal=r['ordinal'],
            phase=r['leaf'], target=other.actor, now=player.entry.clock(), event_id=r['event'],
            last_phase=True, target_is_player=True, target_is_enemy=True, target_is_boss=False,
            target_is_elite=False, target_is_head=False, target_count=1, target_player_count=1,
            player_target_count=1, is_counterattack=True, derived_event=True, career_derived_event=True,
            wanxiang_guard_receipt=r['receipt'], wanxiang_wave_id=r['event'],
            wanxiang_damage=r['damage'], wanxiang_determination=r['determination'], wanxiang_area=r['area'],
            guard_fifth_stage=r['leaf']==POJUN)
        context = rebase_target(context, grant.target_snapshot)
        caster = player_from_profile(player.entry.profile, player.entry.actor, hp=context['powers'][0],
            dingli=context['powers'][3], position=context['position'])
        caster = replace(player.entry.modify_combatant(caster, context=context),
            skill_catalog=expected_catalog(player.entry.profile, player.entry.actor, player.entry.clock, r['radius'],r['leaf']),
            learned_skills=tuple(sorted(set(caster.learned_skills) | {r['leaf']})))
        career = modifiers(player.entry.profile, player.entry.state, context)
        source = dict(caster=asdict(caster), career=asdict(career), event=None, facts=context)
        stage = 'apply' if wave.applying else 'contact'
        request_key = f'{KEY}{r["event"]}:{stage}:{other.actor}' + (':contact' if not wave.applying else '')
        extra = dict(pojun_probe=True)
        rng = wave.rng
        if wave.applying:
            token = selected[4]
            rng = player.manager.transfers.jobs[token].request.payload['rng']
            extra = dict(pojun_apply=token)
            if r['area'] and r['leaf']==LEAF:
                source = scaled_source(source, [row[0].actor for row in wave.contacts],
                    target=other.actor, guard_receipt=r['receipt'], wave_id=r['event'])
        payload = dict(relation=grant.token, source_snapshot=grant.source_snapshot.signature, source=source,
            rng=rng, key=request_key, wanxiang_guard_receipt=r['receipt'], wanxiang_wave_id=r['event'],
            wanxiang_player_stage=stage, **extra)
        player.wanxiang_sources[request_key] = source
        player.tx.submit(request_key, grant.target, payload, deadline=wave.until)
        submitted = True
    finally:
        if not submitted:
            if 'request_key' in locals():
                player.wanxiang_sources.pop(request_key, None)
            relations.grants.pop(grant.token, None)


def _credit(player, wave):
    from native_career_mechanic_state import Draft
    hits = settled_player_hits(player, wave.outcomes, owner_scope=wave.binding.scope,
        guard_receipt=wave.reaction['receipt'], wave_id=wave.reaction['event'],
        flow=wave.reaction['flow'], generation=wave.reaction['generation'], ordinal=wave.reaction['ordinal'],
        skill_id=wave.reaction['leaf'])
    wave.hits = hits
    player.wanxiang_last_hits = hits
    if not hits:
        return ()
    context = player.c.fashion_youyu.tx.context()
    context.update(root=ROOT, flow=wave.reaction['flow'], generation=wave.reaction['generation'],
        ordinal=wave.reaction['ordinal'], phase=wave.reaction['leaf'],
        event_id=wave.reaction['event'] + ':settled-hit', now=player.entry.clock())
    if wave.reaction['leaf']==POJUN:
        from native_wanxiang_player_guard import _fifth_stage_buff_for_player_hits
        context['guard_fifth_stage']=True
        plan=_fifth_stage_buff_for_player_hits(player.entry.profile,player.entry.state,context,len(hits),wave.reaction['receipt'])
        if plan is not None:
            plan.validate(player.entry.profile,player.entry.state,context)
            player.entry.state=plan.install(player.entry.state)
        return ()
    draft = Draft('wanxiang.player_counter_hit', player.entry.profile, player.entry.state, context)
    tag = 'counter_issued:' + wave.reaction['receipt']
    status = draft.status(tag)
    if status is None:
        return ()
    if status['receipt'] != wave.reaction['receipt'] or status['target'] != wave.reaction['attacker']:
        raise ValueError('万象真人反击神韵须来自本次原守势回执')
    draft.change(10, 1)
    draft.remove_status(tag)
    plan = draft.finish()
    plan.validate(player.entry.profile, player.entry.state, context)
    player.entry.state = plan.install(player.entry.state)
    changes = plan.power_changes()
    player.c.active[1].bag.effect_handler.powers.update(changes)
    from native_dungeon_packets import build_unit_powers
    return (build_unit_powers(player.entry.actor, powers=changes),) if changes else ()


def poll(player):
    if not player.wanxiang_counters or player.tx.blocked:
        return ()
    wave = player.wanxiang_counters[0]
    r = wave.reaction
    try:
        _origin(player.manager.relations, player.lease, r)
    except TransferRejected:
        job = player.manager.transfers.jobs.get(r['event'])
        if job is not None and job.target_committed and job.status != 'settled':
            return ()
        player.wanxiang_counters.pop(0)
        return ()
    if (wave.binding is not player.tx.binding or player.entry.generation != r['generation']
        or profile_fingerprint(player.entry.profile) != r['profile']):
        player.wanxiang_counters.pop(0)
        return ()
    while player.entry.clock() < wave.until:
        if not wave.targets and not wave.applying and wave.contacts:
            wave.applying = True
            wave.targets = list(wave.contacts)
        if not wave.targets:
            break
        try:
            _submit(player, wave, wave.targets[0])
        except (Rejected, TeamRejected, TransferRejected):
            wave.targets.pop(0)
        else:
            return ()
    packets = _credit(player, wave)
    player.host.rng.setstate(wave.rng)
    player.wanxiang_counters.pop(0)
    if r['automatic_fifth']:
        reaction=dict(r,event=r['event']+':guizhen',receipt=r['receipt']+':guizhen',leaf=POJUN,
            damage=2,determination=1,radius=500,area=True,automatic_fifth=False,
            origin_kind='automatic_fifth',parent=copy.deepcopy(r))
        player.wanxiang_counters.insert(0,_new_wave(player,reaction,wave.paid_cast))
    elif r['origin_kind']=='paid_fifth':
        wave.paid_cast['hit']=True
    player.c.fashion_youyu.publish_current()
    return packets


def settle(player, request, ack):
    player.tx.validate_ack(request, ack)
    wave = player.wanxiang_counters[0]
    selected = wave.targets[0]
    if selected[0].actor != request.target.actor:
        raise ValueError('万象真人反击回执不是当前串行目标')
    packets = []
    if ack.accepted and wave.applying:
        from native_dungeon_packets import append_damage_feedback, build_unit_powers, build_unit_dead
        from skill_protocol import build_cast_visual_probe
        plan = ack.value['plan']
        quotation = ack.value['quotation']
        if (quotation['request'] != request.token or quotation['relation'] != request.payload['relation']
            or quotation['source'] != vars(request.source) or quotation['target'] != vars(request.target)
            or plan['caster'] != player.entry.actor or plan['target'] != request.target.actor
            or plan['skill_id'] != wave.reaction['leaf'] or not ack.value['hit']):
            raise ValueError('万象真人反击受方提交回执改变')
        raw = build_cast_visual_probe(ROOT, player.entry.actor, wave.reaction['flow'], routine=0x101)
        if plan['damage']:
            raw = append_damage_feedback(raw, [damage_row(plan['target'], plan)])
        packets = [raw, build_unit_powers(plan['target'], hp=plan['new_hp'], dingli=plan['new_dingli'])]
        if plan['killed']:
            packets.append(build_unit_dead(plan['target'], timestamp=int(player.host.store.wall_clock())))

    def validate():
        player.tx.validate_ack(request, ack)
        if player.wanxiang_counters[0] is not wave or wave.targets[0] is not selected:
            raise ValueError('万象真人反击串行队列已改变')

    def install():
        if wave.applying:
            wave.outcomes.append((request, ack))
        elif ack.accepted:
            wave.rng = ack.value['after_rng']
            if ack.value['hit']:
                wave.contacts.append((*selected, request.token))
        wave.targets.pop(0)
        player.wanxiang_sources.pop(request.key)
        player.manager.relations.grants.pop(request.payload['relation'], None)
        if ack.accepted and wave.applying and ack.value['plan']['duel_defeat']:
            player.manager.relations.finish(player.lease, 'LOCAL_duel_defeat')

    return Prepared(None, validate, install, {}, tuple(packets), {})
