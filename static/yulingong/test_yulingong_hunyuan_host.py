"""临时真实PurchaseStore/Travel/战斗，使用实际schema与共享hook。

无Coordinator、GUI、真实角色存档或备份。GM入口直接调用，未恢复的
native四opcode全部不分派，不造43CE或其他魂渊响应字节。
"""
import copy
from pathlib import Path
import random
import struct
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from career_profiles import load_profiles
from money_protocol import build_money_sync
from native_items import NormalItem, build_update
from native_item_effects import build_power_sync
from native_purchase_store import ItemPolicy, PurchaseStore
from native_travel import Travel
from native_dungeon_runtime import actor_id
from skill_protocol import build_cast_visual_probe
import native_yulingong_hunyuan as host
import yulingong_hunyuan as rules


ACTOR = 0x10000034FA033
NOW = 1782698400 + 56 * 86400


class Clock:
    def __init__(self):
        self.now = 100.

    def __call__(self):
        return self.now

    def advance(self, amount):
        self.now += amount


class Terrain:
    def __init__(self):
        self.point = (53500, 51000, 1000, 0)
        self.calls = []
        self.results = {}

    def activate(self, scene, actor, map_id):
        self.scope = (scene, actor, map_id)

    def player_sample(self, scene, actor, map_id):
        return dict(physical_position=self.point[:3],
                    position=(*self.point[:2], 10, self.point[3]))

    def request(self, scene, actor, map_id, points, z):
        ticket = len(self.calls) + 1
        self.calls.append(dict(id=ticket, scene=scene, map_id=map_id, points=points))
        return ticket

    def take(self, ticket):
        return self.results.pop(ticket, None)

    def cancel_height(self, ticket):
        self.results.pop(ticket, None)

    def complete(self, *, ok=True):
        call = self.calls[-1]
        self.results[call['id']] = dict(scene=call['scene'], points=[
            dict(call['points'][0], ok=ok, wire_z=10, physical_z=1000)])


class Mall:
    def __init__(self, store, effect):
        self.store = store
        self.actor = ACTOR
        self.effect = effect
        self.restores = 0

    def _restore(self):
        self.restores += 1
        self.effect.powers.update(self.store.state.powers)

    def money(self):
        # 复现Mall目前不投影26币的真实边界，宿主必须补齐该币种。
        values = [0] * 38
        for index, name in ((0, 'silver'), (27, 'native_money_27')):
            values[index] = self.store.state.wallets.get(name, 0)
        return build_money_sync(ACTOR, values)

    def snapshot_packets(self):
        return [build_update(self.store.state.items)]


def request(mid, *values, tick=0, actor=ACTOR):
    body = struct.pack('>' + 'i' * len(values), *values)
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body


def cast_request(flow, actor):
    spell = 17106001
    body = struct.pack('>IIHBffQB', spell, spell, flow, 3, 0., 0., actor, 0)
    return struct.pack('>IIIIQI', 28 + len(body), 0x172, 0, 0, ACTOR, 0x172) + body


def progress(state):
    return state.travel['yulingong']['local']['hunyuan']


class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_profiles(130)[5]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock = Clock()
        self.now = NOW
        self.terrain = Terrain()
        self.events = []
        self.policies = {19699: ItemPolicy('normal', 9999, allowed_flags=(0, 1)),
                         18031341: ItemPolicy('normal', 999, allowed_flags=(0, 1))}
        def travel_commit(travel, proposed, label):
            # 原Travel提交含backup_store；测试只保留实际Store原子落盘部分。
            travel.mall.store._commit(proposed)
            travel.mall._restore()

        commit_patch = patch.object(Travel, '_commit', travel_commit)
        commit_patch.start()
        self.addCleanup(commit_patch.stop)
        self.path = Path(self.tmp.name) / 'temporary.mall.json'
        self.profile = copy.deepcopy(type(self).profile)
        hp = self.profile['fight'][0]
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
            initial_powers={0: (hp, hp), 1: (1000, 1000)},
            mono_clock=self.clock, wall_clock=lambda: self.now)
        self.effect = NS(powers=dict(self.store.state.powers))
        self.effect.powers[3] = (self.profile['fight'][62],) * 2
        self.effect.sync = lambda: build_power_sync(ACTOR, self.effect.powers)
        self.mall = Mall(self.store, self.effect)
        self.skill = NS(pending=[], seen=set(), entry_skills=None, clear_wudu_state=lambda: [])
        self.c = NS(active=[self.skill, NS(bag=NS(effect_handler=self.effect)), self.mall],
            profile=self.profile, role=dict(actor_id=ACTOR, level=130),
            npcs=NS(scene=42, map_id=10011), scene_ready=True, session_nonce='host-test',
            team=NS(tongxin_partner_distance=lambda: None, has_friend_in_team=lambda: False))
        self.origin = dict(map_id=10011, x=12345, y=23456, z=10, layer=0, direction=0.)
        self.scene_calls = []

        def begin_scene(target, *, prepare, instance_id=0):
            self.scene_calls.append((dict(target), prepare, instance_id))
            return [self.effect.sync()] if prepare else []

        self.c.travel = Travel(self.mall, self.c.role, self.c.session_nonce,
            self.emit, begin_scene, self.origin, terrain=self.terrain, clock=self.clock)
        self.service = host.Hunyuan(self.c, self.terrain, self.emit,
            clock=self.clock, rng=random.Random(0))
        self.rt = self.service.dungeon

    def emit(self, event, **fields):
        self.events.append((event, fields))

    def send(self, mid, *values, tick=0):
        request_id = f'host-{mid:x}-' + '-'.join(map(str, values)) + f'-{tick}'
        if mid == host.QUERY:
            return self.service.query()
        if mid == host.CHALLENGE:
            return self.service.challenge(*values, request_id=request_id)
        if mid == host.QUIT:
            return self.service.quit(request_id=request_id)
        return self.service.claim(*values, request_id=request_id)

    def open(self, layer=1, drop_index=1):
        self.send(host.CHALLENGE, layer, drop_index)
        self.assertIsNotNone(self.store.state.travel['instance'])
        self.assertTrue(self.c.travel.loaded(20501, 42))
        self.c.npcs.map_id = 20501
        self.service.scene_loaded(20501)

    def spawn(self):
        self.rt.poll_replies()
        self.terrain.complete()
        packets = self.rt.poll_replies()
        self.assertIsNotNone(self.rt.boss)
        return packets

    def cast(self, flow):
        raw = cast_request(flow, self.rt.boss['actor'])
        pre = self.rt.preflight(0x172, raw)
        if pre is not None:
            return pre
        return self.rt.accepted([build_cast_visual_probe(17106001, ACTOR, flow, routine=0x101)])

    def kill(self, flow=1):
        # 从完整真实HP开始，反复走现有技能报价/accepted/伤害/Store路径。
        for attempt in range(100):
            if self.rt.boss['hp'][0] == 0:
                return flow
            self.clock.advance(20)
            self.cast(flow)
            flow += 1
        self.fail('真实技能100次仍未击败本波')

    def won_fixture(self, *, drop_index=1):
        """领奖测试的已完成存档夹具；十波真实战斗另有完整集成测试。"""
        proposed = copy.deepcopy(self.store.state)
        self.service._local(proposed)
        h = progress(proposed)
        h['highest_layer'] = 1
        h['pending_rewards']['1'] = dict(drop_index=drop_index, started_at=NOW, won_at=NOW)
        self.store._commit(proposed)

    def test_query_projects_optional_progress_without_writing_store(self):
        before = self.store.state
        values = copy.deepcopy(before)
        disk = self.path.read_bytes() if self.path.exists() else None
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            panel = self.send(host.QUERY, 0)
        self.assertEqual(panel['highest_layer'], 0)
        self.assertTrue(panel['challenge_enabled'])
        commit.assert_not_called()
        self.assertIs(self.store.state, before)
        self.assertEqual(self.store.state, values)
        self.assertEqual(self.path.read_bytes() if self.path.exists() else None, disk)
        self.assertNotIn('hunyuan', self.store.state.travel.get('yulingong', {}).get('local', {}))

    def test_native_four_opcodes_are_not_dispatched(self):
        before = copy.deepcopy(self.store.state)
        self.assertFalse(host.REQUESTS)
        for mid in (host.QUERY, host.CHALLENGE, host.QUIT, host.REWARD, 0x10000+host.CHALLENGE):
            self.assertIsNone(self.service.handle_request(mid, request(mid, 1)))
        self.assertEqual(self.store.state, before)

    def test_gm_request_id_cannot_be_reused_for_another_action(self):
        self.won_fixture()
        self.service.claim(1, request_id='same-id')
        with self.assertRaises(ValueError):
            self.service.challenge(1, 1, request_id='same-id')
        with self.assertRaises(ValueError):
            self.service.claim(1, request_id='')

    def test_enter_original_map_target_stamina_and_frozen_actor_plan(self):
        out = self.send(host.CHALLENGE, 1, 3)
        context = self.store.state.travel['instance']
        self.assertEqual(out[0]['layer'], 1)
        self.assertEqual(context['location'], host.ENTRY)
        self.assertEqual((context['map_id'], context['plane_id']), (20501, 20501))
        self.assertEqual(context['origin'], self.origin)
        self.assertAlmostEqual(context['location']['direction'], 200*3.141592653589793/180)
        self.assertEqual(self.store.state.travel['pending']['yulingong_stamina'], 75)
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 25)
        run = progress(self.store.state)['current_run']
        self.assertEqual(run['waves'], [[actor_id(context['id'], n)] for n in range(1, 11)])
        self.assertEqual(len(self.scene_calls), 2)
        self.assertEqual(self.send(host.CHALLENGE, 1, 3), (out[0], []))

    def test_invalid_admission_never_reserves_or_charges(self):
        for layer, mode in ((2, 1), (0, 1), (1000, 1), (1, -1), (1, 4)):
            with self.subTest(layer=layer, mode=mode):
                before = copy.deepcopy(self.store.state)
                with self.assertRaises(ValueError):
                    self.send(host.CHALLENGE, layer, mode)
                self.assertEqual(self.store.state, before)
                self.assertFalse(self.scene_calls)

    def test_28_and_56_day_mode_gates_enforced_at_host(self):
        for days, mode in ((27, 2), (55, 3)):
            self.now = 1782698400 + days * 86400
            with self.assertRaises(ValueError):
                self.send(host.CHALLENGE, 1, mode)
            self.assertIsNone(self.store.state.travel['instance'])

    def test_level_and_player_death_block_entry(self):
        self.c.role['level'] = 119
        with self.assertRaises(ValueError):
            self.send(host.CHALLENGE, 1, 1)
        self.c.role['level'] = 130
        proposed = copy.deepcopy(self.store.state)
        proposed.powers[0] = (0, proposed.powers[0][1])
        self.store._commit(proposed)
        with self.assertRaises(ValueError):
            self.send(host.CHALLENGE, 1, 1)

    def test_terrain_reply_required_and_template_base_is_playable(self):
        self.open()
        self.rt.poll_replies()
        self.assertIsNone(self.rt.boss)
        self.terrain.complete(ok=False)
        self.rt.poll_replies()
        self.assertIsNone(self.rt.boss)
        self.clock.advance(2)
        self.rt.poll_replies()
        self.terrain.complete()
        packets = self.rt.poll_replies()
        self.assertTrue(packets)
        self.assertEqual(self.rt.boss['hp'], (3000, 3000))
        self.assertEqual(self.rt.boss['wire'][2], 10)
        self.assertEqual(self.rt.boss['physical'][2], 1000)
        self.assertEqual(self.rt.boss['row']['template_id'], 2694222)
        self.assertEqual(self.rt.rows[-1]['original_definition']['attributes']['enumNpcType'], 'ET_BOSS')
        self.assertEqual(self.rt.rows[-1]['template_id'], 2698004)

    def test_ten_real_combat_waves_keep_all_dead_and_unlock_exactly_one_layer(self):
        self.open()
        self.spawn()
        flow = 1
        actors = []
        for wave in range(10):
            self.assertEqual(self.rt.index, wave)
            actors.append(self.rt.boss['actor'])
            self.assertEqual(len(self.rt.context['dead']), wave)
            self.assertEqual(self.rt.boss['hp'], (3000, 3000))
            flow = self.kill(flow)
            self.assertEqual(self.rt.context['dead'], actors)
            if wave < 9:
                self.assertEqual(progress(self.store.state)['current_run']['wave'], wave+1)
                self.assertEqual(progress(self.store.state)['highest_layer'], 0)
                self.clock.advance(3)
                self.spawn()
        self.assertEqual(self.rt.context['phase'], 'complete')
        self.assertEqual(self.rt.context['hunyuan']['result'], 'win')
        self.assertEqual(progress(self.store.state)['highest_layer'], 1)
        self.assertIsNone(progress(self.store.state)['current_run'])
        self.assertEqual(list(progress(self.store.state)['pending_rewards']), ['1'])
        self.assertEqual(self.store.state.travel['dungeons'], dict(
            version=1, records={}, runs={}, pending={}, delivered=[]))
        self.assertFalse(self.store.state.items)
        self.assertEqual(len(self.rt.context['hp']), 10)
        self.rt.poll_replies()
        self.assertFalse(self.rt.boss['visible'])
        reopened = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(progress(reopened.state)['highest_layer'], 1)
        result, packets = self.send(host.REWARD, 1)
        self.assertTrue(result['outcome']['claimed'])
        self.assertTrue(packets)
        self.assertEqual({item.template_id: item.count for item in self.store.state.items},
                         {19699: 13, 18031341: 3})

    def test_live_target_cannot_be_reported_dead(self):
        self.open()
        self.spawn()
        proposed = copy.deepcopy(self.store.state)
        with self.assertRaises(ValueError):
            host.prepare_death(self.rt, proposed, self.rt.boss)
        self.assertFalse(self.rt.context['dead'])

    def test_other_wave_actor_cannot_be_counted(self):
        self.open()
        self.spawn()
        proposed = copy.deepcopy(self.store.state)
        progress(proposed)['current_run']['wave'] = 1
        proposed.travel['instance']['hp'][str(self.rt.boss['actor'])][0] = 0
        with self.assertRaises(ValueError):
            host.prepare_death(self.rt, proposed, self.rt.boss)

    def test_spawn_store_failure_installs_no_actor_or_hp(self):
        self.open()
        before = copy.deepcopy(self.store.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                self.rt._spawn(self.rt.rows[0], dict(wire_z=10, physical_z=1000))
        self.assertEqual(self.store.state, before)
        self.assertIsNone(self.rt.boss)
        self.assertFalse(self.rt.dungeon_units)

    def test_stamina_entry_store_failure_has_no_success_or_runtime_effect(self):
        before = copy.deepcopy(self.store.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                self.send(host.CHALLENGE, 1, 1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.c.travel.location, self.origin)
        self.assertTrue(all(prepare for _, prepare, _ in self.scene_calls))

    def test_player_death_in_runtime_transaction_marks_failure_without_progress(self):
        self.open()
        self.spawn()
        proposed = copy.deepcopy(self.store.state)
        proposed.powers[0] = (0, proposed.powers[0][1])
        self.rt._commit(proposed)
        self.assertEqual(self.rt.context['hunyuan']['result'], 'loss')
        self.assertIsNone(progress(self.store.state)['current_run'])
        self.assertEqual(progress(self.store.state)['highest_layer'], 0)
        self.rt.poll_replies()
        self.assertFalse(self.rt.boss['visible'])
        self.clock.advance(60)
        self.rt.poll_replies()
        self.assertEqual(self.store.state.powers[0][0], 0)

    def test_poll_observes_death_from_other_actual_power_commit(self):
        self.open()
        self.spawn()
        proposed = copy.deepcopy(self.store.state)
        proposed.powers[0] = (0, proposed.powers[0][1])
        self.store._commit(proposed)
        self.rt.poll_replies()
        self.assertEqual(self.rt.context['phase'], 'complete')
        self.assertEqual(self.rt.context['hunyuan']['result'], 'loss')

    def test_failure_is_idempotent_and_no_stamina_refund(self):
        self.open()
        before = self.store.state.travel['yulingong']['stamina']
        self.rt.before_leave()
        self.rt.before_leave()
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], before)
        self.assertIsNone(progress(self.store.state)['current_run'])

    def test_voluntary_quit_clears_run_same_exit_store_and_returns_origin(self):
        self.open()
        self.spawn()
        out = self.send(host.QUIT, 0)
        self.assertTrue(out[0]['local_rules'])
        self.assertIsNone(progress(self.store.state)['current_run'])
        pending = self.store.state.travel['pending']
        self.assertEqual(pending['target'], self.origin)
        self.assertEqual(pending['previous_instance']['hunyuan']['result'], 'loss')
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 85)
        self.assertFalse(self.rt.boss['visible'])
        self.c.travel.loaded(10011, 43)
        self.assertIsNone(self.store.state.travel['instance'])

    def test_quit_store_failure_keeps_active_runtime_and_run(self):
        self.open()
        self.spawn()
        before = copy.deepcopy(self.store.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                self.send(host.QUIT, 0)
        self.assertEqual(self.store.state, before)
        self.assertTrue(self.rt.boss['visible'])
        self.assertIsNotNone(progress(self.store.state)['current_run'])

    def test_dead_player_can_exit_with_healing_in_same_store(self):
        self.open()
        self.spawn()
        proposed = copy.deepcopy(self.store.state)
        proposed.powers[0] = (0, proposed.powers[0][1])
        self.rt._commit(proposed)
        self.send(host.QUIT, 0)
        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
        self.assertIsNone(progress(self.store.state)['current_run'])

    def test_cancel_pending_refunds_stamina_and_clears_run_with_shared_hook(self):
        self.send(host.CHALLENGE, 1, 1)
        self.c.travel.cancel_pending()
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(progress(self.store.state)['current_run'])
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 100)

    def test_exit_rollback_restores_failed_scene_not_active_run(self):
        self.open()
        self.send(host.QUIT, 0)
        self.c.travel.cancel_pending()
        self.assertEqual(self.store.state.travel['instance']['hunyuan']['result'], 'loss')
        self.assertIsNone(progress(self.store.state)['current_run'])

    def test_reward_actual_items_money_sync_and_duplicate_receipt(self):
        self.won_fixture()
        before = copy.deepcopy(self.store.state.wallets)
        result, out = self.send(host.REWARD, 1)
        self.assertTrue(result['outcome']['claimed'])
        self.assertEqual({item.template_id: item.count for item in self.store.state.items},
                         {19699: 13, 18031341: 3})
        self.assertTrue(all(type(item) is NormalItem for item in self.store.state.items))
        self.assertEqual(struct.unpack_from('>Q', out[-1], 20+26*8)[0],
                         before.get('native_money_26', 0)+10500)
        saved = self.path.read_bytes()
        self.assertEqual(self.send(host.REWARD, 1), (result, out))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(progress(self.store.state)['claimed_layers'], [1])
        reopened = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(reopened.state.items, self.store.state.items)
        self.assertEqual(progress(reopened.state)['claimed_layers'], [1])

    def test_reward_new_request_cannot_regrant_claimed_layer(self):
        self.won_fixture()
        self.send(host.REWARD, 1)
        before = copy.deepcopy(self.store.state)
        with self.assertRaises(ValueError):
            self.send(host.REWARD, 1, tick=1)
        self.assertEqual(self.store.state, before)

    def test_no_victory_no_reward(self):
        self.service.query()
        before = copy.deepcopy(self.store.state)
        with self.assertRaises(ValueError):
            self.send(host.REWARD, 1)
        self.assertEqual(self.store.state, before)

    def test_reward_full_bag_preserves_entitlement_and_can_retry(self):
        self.won_fixture()
        proposed = copy.deepcopy(self.store.state)
        proposed.items = [NormalItem(19699, 1000+n, 9999, n, flags=1) for n in range(proposed.bag_slots)]
        self.store._commit(proposed)
        before = copy.deepcopy(self.store.state)
        with self.assertRaises(ValueError):
            self.send(host.REWARD, 1)
        self.assertEqual(self.store.state, before)
        proposed = copy.deepcopy(self.store.state)
        proposed.items = proposed.items[:-2]
        self.store._commit(proposed)
        self.assertTrue(self.send(host.REWARD, 1)[0]['outcome']['claimed'])

    def test_reward_os_replace_failure_keeps_entitlement_and_inventory(self):
        self.won_fixture()
        before = copy.deepcopy(self.store.state)
        raw = self.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('replace')):
            with self.assertRaises(OSError):
                self.send(host.REWARD, 1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertTrue(self.send(host.REWARD, 1)[0]['outcome']['claimed'])

    def test_context_validator_rejects_foreign_actor_and_false_success(self):
        self.open()
        context = copy.deepcopy(self.rt.context)
        context['dead'] = [123]
        with self.assertRaises(ValueError):
            host.validate_context(context['hunyuan'], context)
        context = copy.deepcopy(self.rt.context)
        context['phase'] = 'complete'
        context['hunyuan']['result'] = 'win'
        with self.assertRaises(ValueError):
            host.validate_context(context['hunyuan'], context)

    def test_training_ten_actual_waves_never_awards_layer_or_stamina_cost(self):
        self.open(drop_index=0)
        self.spawn()
        flow = 1
        for wave in range(10):
            flow = self.kill(flow)
            if wave < 9:
                self.clock.advance(3)
                self.spawn()
        self.assertEqual(self.rt.context['hunyuan']['result'], 'training')
        self.assertEqual(progress(self.store.state), rules.initial())
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 100)
        with self.assertRaises(ValueError):
            self.send(host.REWARD, 1)

    def test_actual_npc_attack_can_kill_player_and_ends_the_run(self):
        self.open()
        self.spawn()
        proposed = copy.deepcopy(self.store.state)
        proposed.powers[0] = (1, proposed.powers[0][1])
        self.store._commit(proposed)
        self.rt.boss['aggro'] = True
        for _ in range(20):
            self.rt.boss['next_attack'] = 0
            self.rt._attack(self.terrain.point)
            if self.store.state.powers[0][0] == 0:
                break
            self.clock.advance(3)
        self.assertEqual(self.store.state.powers[0][0], 0)
        self.assertEqual(self.rt.context['hunyuan']['result'], 'loss')
        self.assertIsNone(progress(self.store.state)['current_run'])

    def test_partial_run_scene_restore_uses_same_plan_and_preserves_previous_dead(self):
        self.open()
        self.spawn()
        self.kill()
        first = self.rt.context['dead'][0]
        self.service.scene_loaded(20501)
        self.assertEqual(self.rt.index, 1)
        self.spawn()
        self.assertEqual(self.rt.boss['actor'], progress(self.store.state)['current_run']['waves'][1][0])
        self.assertEqual(self.rt.context['dead'], [first])

    def test_local_formation_scales_both_hp_and_attack_without_touching_source(self):
        context = dict(hunyuan=dict(layer=999))
        rows = host.battle_rows(context)
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0]['max_hp'], 302400)
        self.assertEqual(rows[0]['original_definition']['attributes']['nWAIGONG_ATK_MIN'], '30240')
        self.assertEqual(host.resources()['maps']['1']['43001']['npcs']['2694222']['attributes']['nMAX_HP'], '100')

    def test_gm_query_buttons_follow_actual_transition_and_finished_scene(self):
        self.send(host.CHALLENGE, 1, 1)
        panel = self.service.query()
        self.assertFalse(panel['challenge_enabled'])
        self.assertFalse(panel['quit_enabled'])
        self.assertEqual(panel['battle']['phase'], 'loading')
        self.c.travel.loaded(20501, 42)
        self.service.scene_loaded(20501)
        self.rt.before_leave()
        panel = self.service.query()
        self.assertFalse(panel['challenge_enabled'])
        self.assertTrue(panel['quit_enabled'])
        self.assertEqual(panel['battle']['result'], 'loss')

    def test_gm_claim_while_scene_is_loading_does_not_change_eligibility(self):
        self.won_fixture()
        before = copy.deepcopy(self.store.state)
        self.c.scene_ready = False
        with self.assertRaises(ValueError):
            self.send(host.REWARD, 1)
        self.assertEqual(self.store.state, before)


if __name__ == '__main__':
    unittest.main()
