"""临时真实离火会话：active冷恢复、通关后冷重连返城与重新挑战退出。"""
from collections import Counter
from pathlib import Path
import copy
import json
import struct
import sys
import uuid
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static')]
from dungeon_journal import reward_key
from native_growth_profile import apply_sources
from native_items import NormalItem
from yulingong_affixes import node_info
from yulingong_catalog import node_at, resources
from yulingong_gear import apply_multipliers as gear_multipliers
from yulingong_growth import sources as growth_sources, combat_bonuses as growth_bonuses
from yulingong_imprints import combat_bonuses
from yulingong_plans import sources as plan_sources, rating as plan_rating
from yulingong_smelter import CURRENCY, LOCAL_COSTS
from yulingong_state import INITIAL_STAMINA, RECOVER_INTERVAL, local_progress
import yulingong_protocol as wire


def item_counts(state):
    counts = Counter()
    for item in (*state.items, *state.equipped):
        counts[item.template_id] += item.count if isinstance(item, NormalItem) else 1
    return counts


def profile_values(profile):
    return {key: copy.deepcopy(profile[key]) for key in ('primary', 'fight', 'powers')}


def enter_loaded(fixture):
    loading, packets = fixture.game.enter(fixture.c)
    context = fixture.store.state.travel['instance']
    assert context['id'] == loading['id'] and context['phase'] == 'active'
    return context, packets


def cold_relog(fixture):
    old, old_store = fixture.c, fixture.store
    old_state, old_nonce = old_store.state, old.session_nonce
    scene = fixture.relog()
    assert fixture.c is not old, 'cold reconnect reused Coordinator'
    assert fixture.store is not old_store, 'cold reconnect reused Store'
    assert fixture.store.state is not old_state, 'cold reconnect reused State'
    assert fixture.c.session_nonce != old_nonce, 'cold reconnect reused nonce'
    assert fixture.store.path == old_store.path, 'cold reconnect changed save path'
    return scene


def assert_recovery_scene(scene, context):
    expected = {'active': (context['map_id'], context['id']),
                'complete': (context['origin']['map_id'], 0)}[context['phase']]
    actual = (scene['map_id'], scene['instance'])
    assert actual == expected, f'{context["phase"]} fire recovery: {actual=} {expected=}'


def expected_local_profile(outside, state, context):
    """从世界基线与真实规则源独立计算，不调用Coordinator的compose。"""
    loadout = plan_sources(state, context)
    sources = [*growth_sources(state, context), *loadout['sources']]
    expected = gear_multipliers(apply_sources(outside, sources), loadout['multipliers'])
    raw_fight = expected['fight'][:]
    challenge = context['yulingong']
    imprint = combat_bonuses(state.travel, challenge['level'], challenge['camp_pos'] - 1)
    growth = growth_bonuses(state, context)
    maximum = int(expected['powers'][0] * imprint['max_hp_multiplier'] * growth['max_hp_multiplier'])
    expected['powers'][0] = expected['fight'][0] = maximum
    expected['_yulingong_local'] = dict(instance=context['id'], imprints=imprint, growth=growth,
        loadout=loadout, sources=sources, raw_fight=raw_fight,
        fight_delta=[value - base for value, base in zip(raw_fight, outside['fight'])],
        smelter_guids=[int(guid) for guid in loadout['card_guids']
                      if guid in local_progress(state.travel)['forge']['items']],
        multipliers={key: imprint[key] * growth[key] for key in imprint})
    return expected


def assert_profile(fixture, expected, instance_id=None, card_guid=None):
    c, state = fixture.c, fixture.store.state
    expected_rating = plan_rating(expected)
    expected_values = profile_values(expected)
    profiles = (c.profile, c.compose_live_profile(state), c.active[0].entry_skills.profile,
                c.active[1].profile, c.gm.profile)
    for index, profile in enumerate(profiles):
        actual_values = profile_values(profile)
        assert actual_values == expected_values, f'profile owner {index}: ' + repr({
            key: [(i, actual, wanted) for i, (actual, wanted) in
                  enumerate(zip(actual_values[key], expected_values[key])) if actual != wanted]
            for key in expected_values if actual_values[key] != expected_values[key]})
        assert plan_rating(profile) == expected_rating, f'local rating owner {index}'
        if instance_id is not None:
            for key, value in expected['_yulingong_local'].items():
                assert profile['_yulingong_local'][key] == value, f'local marker owner {index}: {key}'
    for index in (0, 1):
        assert state.powers[index][1] == expected['powers'][index], (index, state.powers)
        assert 0 <= state.powers[index][0] <= state.powers[index][1]
    if instance_id is None:
        assert '_yulingong_local' not in c.profile
    else:
        marker = c.profile['_yulingong_local']
        assert marker['instance'] == instance_id, marker
        if card_guid is not None:
            assert marker['smelter_guids'] == [card_guid], marker
    return expected_rating


def gm(fixture, command, report, packets):
    from gm_core import validate_command
    c = fixture.c
    validate_command(command, c.active[2].catalog.policies)
    request_id = uuid.uuid4().hex
    c.gm.bus.submit(fixture.actor, command, request_id)
    c.gm.next_poll = 0
    updates = c.gm.poll()
    row = c.gm.bus.get(request_id)
    report['commands'].append(dict(id=request_id, command=command, state=row['state'],
                                   result=row['result']))
    assert row['state'] == 'applied', row
    assert request_id in fixture.store.state.gm_history, row
    errors = [event for event in fixture.game.fixture.events
              if event[0] and event[0][0] == 'gm_bridge_error']
    assert not errors, errors
    assert updates, (command, row)
    packets.extend(updates)
    fixture.assert_saved()


def main():
    from static.yulingong.check_local_playable_flow_20261128 import kill_three
    from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture, opcode
    from native_yulingong import random_reward_items
    fixture = LocalCoordinatorFixture()
    report = dict(status='running', stage='setup', commands=[], checkpoints=[], reconnects=[],
                  seed_policy='permanent materials, currency and one real card only',
                  production_writes=False, client_started=False,
                  rating_source='plans.rating(composed-primary-fight)',
                  recovery_contract='active: same instance; completed fire: return to origin')
    packets = []
    try:
        # 只屏蔽备份文件复制；保留真实业务执行器与Store提交。
        with patch('gm_core.backup_store') as backup:
            fixture.setUp()
            game, c = fixture.game, fixture.c
            root = game.fixture.f.root.resolve()
            assert fixture.store.path.resolve().is_relative_to(root)
            assert c.gm.bus.path.resolve().is_relative_to(root)
            fixture.seed_materials({19211: 2}, balance=5000)
            card = fixture.seed_smelter(balance=5000)
            state = fixture.store.state
            assert state.travel['yulingong']['cleared_nodes'] == []
            assert state.travel['yulingong']['forge_total_score'] == 0
            assert state.travel['yulingong']['stamina'] == INITIAL_STAMINA
            assert state.travel['yulingong']['local']['nodes'] == {}
            origin = copy.deepcopy(c.travel.location)
            packets.extend(game.load(c, origin['map_id']))
            outside = copy.deepcopy(c.compose_live_profile(fixture.store.state))
            fixture.query()  # 只初始化正常体力恢复时钟，不seed体力/次数/通关。
            started_at = fixture.store.state.travel['yulingong']['stamina_at']
            node = node_at(1, 1, 1)
            node_id, cost = int(node['Id']), int(node['Tili'])
            reward = resources()['common_rewards'][node['RewardId']]
            fixed_money = sum(amount for kind, amount in
                              zip(reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray'])
                              if kind == 27)
            assert node_info(fixture.store.state.travel, node_id)['attempts'] == 0
            report.update(temporary_root=str(root), card_guid=str(card.guid),
                          card_template=card.template_id, node_id=node_id, stamina_cost=cost)

            report['stage'] = 'real_imprint_and_first_entry'
            response = fixture.send(wire.IMPRINT_GET, struct.pack('>2i', 1, 0))
            fixture.reply(response, wire.IMPRINT_GET + 1)
            response = fixture.send(wire.IMPRINT_SELECT, struct.pack('>3i', 1, 0, 0))
            selected = fixture.reply(response, wire.IMPRINT_SELECT + 1)
            assert struct.unpack_from('>i', selected, 24)[0] == 0
            imprints = copy.deepcopy(fixture.store.state.travel['yulingong']['local']['camps'])
            assert combat_bonuses(fixture.store.state.travel, 1, 0)['max_hp_multiplier'] > 1
            before_entry_money = fixture.store.state.wallets[CURRENCY]
            context, loaded = enter_loaded(fixture)
            packets.extend(loaded)
            first_id = context['id']
            assert fixture.store.state.travel['yulingong']['stamina'] == INITIAL_STAMINA - cost
            assert node_info(fixture.store.state.travel, node_id)['attempts'] == 1
            assert fixture.store.state.wallets[CURRENCY] == before_entry_money + fixed_money
            expected = expected_local_profile(outside, fixture.store.state, context)
            assert_profile(fixture, expected, first_id)

            report['stage'] = 'real_card_smelt_and_keep'
            before_smelt_money = fixture.store.state.wallets[CURRENCY]
            gm(fixture, dict(action='yulingong_smelter', operation='smelt',
                             item_guid=str(card.guid), bag_pos=card.position,
                             forge_type=1, target_attr=0), report, packets)
            gm(fixture, dict(action='yulingong_smelter', operation='keep',
                             item_guid=str(card.guid), bag_pos=card.position), report, packets)
            assert fixture.store.state.wallets[CURRENCY] == before_smelt_money - LOCAL_COSTS[1]
            saved_card = copy.deepcopy(fixture.store.state.travel['yulingong']['local']['forge'])
            assert saved_card['pending'] is None and saved_card['items'][str(card.guid)]
            expected = expected_local_profile(outside, fixture.store.state, context)
            assert profile_values(expected) != profile_values(outside)
            first_rating = assert_profile(fixture, expected, first_id, card.guid)
            report['checkpoints'].append(dict(phase='first_entry', instance=str(first_id),
                stamina=fixture.store.state.travel['yulingong']['stamina'], attempts=1,
                hp_max=fixture.store.state.powers[0][1], card=saved_card['items'], imprints=imprints,
                rating=first_rating))

            report['stage'] = 'cold_new_coordinator_while_active'
            state = fixture.store.state
            active_saved = dict(items=item_counts(state), wallets=copy.deepcopy(state.wallets),
                journal=copy.deepcopy(state.travel.get('dungeons')),
                progress=copy.deepcopy(state.travel['yulingong']), powers=copy.deepcopy(state.powers),
                context=copy.deepcopy(state.travel['instance']))
            assert active_saved['context']['phase'] == 'active'
            resumed_scene = cold_relog(fixture)
            c = fixture.c
            report['reconnects'].append(dict(phase='active', map_id=resumed_scene['map_id'],
                instance=str(resumed_scene['instance'])))
            assert_recovery_scene(resumed_scene, active_saved['context'])
            packets.extend(game.load(c, resumed_scene['map_id']))
            state = fixture.store.state
            context = state.travel['instance']
            assert context['id'] == first_id and context['phase'] == 'active'
            assert context['session'] == c.session_nonce
            assert context['yulingong'] == active_saved['context']['yulingong']
            assert state.travel['pending'] is None
            assert item_counts(state) == active_saved['items']
            assert state.wallets == active_saved['wallets']
            assert state.travel.get('dungeons') == active_saved['journal']
            assert state.travel['yulingong'] == active_saved['progress']
            assert state.powers == active_saved['powers']
            resumed_expected = expected_local_profile(outside, state, context)
            assert profile_values(resumed_expected) == profile_values(expected)
            resumed_rating = assert_profile(fixture, resumed_expected, first_id, card.guid)
            assert resumed_rating == first_rating
            assert fixture.query()['camps'][0]['nodes'][0]['attempts'] == 1
            fixture.assert_saved()
            report['checkpoints'].append(dict(phase='active_cold_resume', instance=str(first_id),
                new_coordinator=True, new_store=True, new_state=True, same_save=True,
                same_reward_journal=True, same_powers=True, no_attribute_stacking=True,
                no_repeat_fixed_reward=True, rating=resumed_rating))

            report['stage'] = 'real_skill_and_gm_finish'
            before_loot = item_counts(fixture.store.state)
            before_fight_money = fixture.store.state.wallets[CURRENCY]
            report['casts'] = kill_three(fixture, packets)
            fire_command = dict(action='yulingong_fire', operation='start', instance_id=str(first_id))
            gm(fixture, fire_command, report, packets)
            runtime = c.yulingong_dungeon
            for _ in range(5):
                for _ in range(4):
                    if runtime.context['yulingong']['fire']['temp'] >= 830:
                        break
                    gm(fixture, dict(fire_command, operation='heat'), report, packets)
                assert runtime.context['yulingong']['fire']['temp'] >= 830
                gm(fixture, dict(fire_command, operation='forge'), report, packets)
            context = runtime.context
            assert context['phase'] == 'complete'
            assert context['yulingong']['fire']['phase'] == 'complete'
            assert context['yulingong']['fire']['quality'] == 100
            assert len(context['yulingong']['fire']['kills']) >= 3
            assert wire.FINISH in [opcode(packet) for packet in packets]
            # 只由Coordinator正常poll投递随机奖励，不调用claim或直接写奖励。
            for _ in range(3):
                game.clock.advance(2)
                game.wall_clock.advance(2)
                packets.extend(c.poll_replies())
                if not fixture.store.state.travel['dungeons']['pending']:
                    break
            state = fixture.store.state
            expected_loot = Counter()
            for item in random_reward_items(context):
                expected_loot[item['template']] += item['count']
            assert item_counts(state) - before_loot == expected_loot
            assert not before_loot - item_counts(state)
            assert state.wallets[CURRENCY] == before_fight_money
            reward_id = reward_key(f'yulingong:{first_id}:{node_id}')
            assert state.travel['dungeons']['delivered'].count(reward_id) == 1
            assert not state.travel['dungeons']['pending']
            assert state.travel['yulingong']['cleared_nodes'] == [node_id]
            assert state.travel['yulingong']['forge_total_score'] == int(node['FirstPassForgeScore'])
            expected = expected_local_profile(outside, state, context)
            settled_rating = assert_profile(fixture, expected, first_id, card.guid)
            settled = dict(items=item_counts(state), wallets=copy.deepcopy(state.wallets),
                journal=copy.deepcopy(state.travel['dungeons']),
                progress=copy.deepcopy(state.travel['yulingong']), powers=copy.deepcopy(state.powers))
            fixture.assert_saved()
            report['checkpoints'].append(dict(phase='reward_poll', reward_key=reward_id,
                rewards=dict(expected_loot), quality=100, powers=state.powers, rating=settled_rating))

            report['stage'] = 'completed_fire_cold_reconnect_returns_to_origin'
            returned_scene = cold_relog(fixture)
            c = fixture.c
            report['reconnects'].append(dict(phase='complete', map_id=returned_scene['map_id'],
                instance=str(returned_scene['instance'])))
            assert_recovery_scene(returned_scene, context)
            packets.extend(game.load(c, returned_scene['map_id']))
            for _ in range(2):
                packets.extend(c.poll_replies())
            state = fixture.store.state
            assert state.travel['instance'] is None
            assert state.travel['pending'] is None
            assert state.travel['location']['map_id'] == context['origin']['map_id']
            assert item_counts(state) == settled['items']
            assert state.wallets == settled['wallets']
            assert state.travel['dungeons'] == settled['journal']
            assert state.travel['dungeons']['delivered'].count(reward_id) == 1
            assert not state.travel['dungeons']['pending']
            assert state.travel['yulingong'] == settled['progress']
            outside_rating = assert_profile(fixture, outside)
            assert fixture.store.state.travel['yulingong']['local']['forge'] == saved_card
            assert fixture.store.state.travel['yulingong']['local']['camps'] == imprints
            assert fixture.query()['camps'][0]['nodes'][0]['attempts'] == 1
            fixture.assert_saved()
            report['checkpoints'].append(dict(phase='complete_cold_return',
                completed_instance=str(first_id), returned_map=returned_scene['map_id'],
                returned_instance=str(returned_scene['instance']),
                new_coordinator=True, new_store=True, new_state=True, same_save=True,
                same_reward_journal=True, no_repeat_reward=True, local_marker_removed=True,
                hp_max=state.powers[0][1], baseline_hp_max=outside['powers'][0],
                powers_before=settled['powers'], powers_after=copy.deepcopy(state.powers),
                rating=outside_rating))

            report['stage'] = 'new_challenge_and_active_exit'
            second, loaded = enter_loaded(fixture)
            packets.extend(loaded)
            second_id = second['id']
            state = fixture.store.state
            assert second_id != first_id
            assert second['phase'] == 'active'
            fire = second['yulingong']['fire']
            assert (fire['phase'], fire['temp'], fire['quality'], fire['iron'], fire['kills']) == (
                'waiting', 0, 0, 0, [])
            assert game.wall_clock() - started_at < RECOVER_INTERVAL
            assert state.travel['yulingong']['stamina'] == INITIAL_STAMINA - 2 * cost
            assert node_info(state.travel, node_id)['attempts'] == 2
            assert fixture.query()['camps'][0]['nodes'][0]['attempts'] == 2
            assert state.wallets[CURRENCY] == settled['wallets'][CURRENCY] + fixed_money
            assert item_counts(state) == settled['items']
            assert state.travel['dungeons'] == settled['journal']
            assert state.travel['yulingong']['cleared_nodes'] == [node_id]
            assert state.travel['yulingong']['forge_total_score'] == int(node['FirstPassForgeScore'])
            second_expected = expected_local_profile(outside, state, second)
            second_rating = assert_profile(fixture, second_expected, second_id, card.guid)
            assert second_rating['zhanli'] == settled_rating['zhanli']
            fixture.quit(second)
            assert_profile(fixture, outside)
            state = fixture.store.state
            assert state.travel['yulingong']['stamina'] == INITIAL_STAMINA - 2 * cost
            assert node_info(state.travel, node_id)['attempts'] == 2
            assert state.travel['dungeons'] == settled['journal']
            assert item_counts(state) == settled['items']
            assert state.wallets[CURRENCY] == settled['wallets'][CURRENCY] + fixed_money
            assert state.travel['pending'] is None
            assert state.travel['location']['map_id'] == second['origin']['map_id']
            fixture.assert_saved()
            assert all(call.args[0].path.resolve().is_relative_to(root)
                       for call in backup.call_args_list)
            assert not (fixture.store.path.parent / 'gm_backups').exists()
            report['backup_calls_suppressed'] = backup.call_count
            report['checkpoints'].append(dict(phase='second_entry_and_exit',
                first_instance=str(first_id), second_instance=str(second_id),
                stamina=state.travel['yulingong']['stamina'], attempts=2,
                first_pass_score=state.travel['yulingong']['forge_total_score'],
                no_repeat_reward=True, no_exit_refund=True, profile_cleared=True,
                entry_rating=second_rating, exit_rating=outside_rating))
            report.update(status='passed', stage='done',
                          resume_kind='two cold Coordinator/Store/State rebuilds from the same temporary save: active resume then completed fire return')
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        fixture.doCleanups()
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
