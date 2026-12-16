"""震木截止事务：真实临时Store，命中/阶段提案与写盘前边界。"""
import copy
import random
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from native_dungeon_damage import DamageRejected
from native_dungeon_runtime import actor_id
from native_dungeon_units import prepare_death
from native_purchase_store import PurchaseStore
from native_yulingong import battle_rows, wood_cast
from static.tianbofu.test_tianbofu import ACTOR, TestMall
from story_dungeon import StoryDungeon
from tianbofu_dungeon import TianbofuDungeon
from yulingong_catalog import campaign_nodes
from yulingong_cycles import ensure_cycle
from yulingong_state import ensure_campaign, initial


class WoodDeadlineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.mall = TestMall(self.path)
        self.now = 299.99
        self.events = []
        origin = dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0.)
        ctx = dict(id=123, map_id=41001, plane_id=41001, created=1000,
            origin=origin, location=dict(origin, map_id=41001), session='wood-deadline',
            phase='active', dead=[], hp={}, casts=[],
            yulingong=dict(level=1, node_id=17, camp_pos=5, node_pos=1,
                training=False, double_drop=0, wave=1,
                wood=dict(phase='boss', score=0, rings=0, captured=[],
                    baby_buffs=0, reward_tier=None)))
        state = copy.deepcopy(self.mall.store.state)
        state.travel['instance'] = ctx
        state.travel['yulingong'] = initial(1000)
        ensure_campaign(state.travel)
        nodes, _, _ = campaign_nodes(1)
        ensure_cycle(NS(travel=state.travel), 1, now=1000,
                     node_ids=nodes, can_reset=True)
        state.powers[0] = (100, 100)
        self.rt = object.__new__(TianbofuDungeon)
        r = self.rt
        r.c = NS(active=(NS(entry_skills=None), None, self.mall),
                 scene_ready=True, npcs=NS(scene=1))
        r.instance = 123
        r.shared_npc = None
        r.document_mechanics = None
        r.rows = battle_rows(ctx)
        boss = next(row for row in r.rows if row['template_id'] == 2692003)
        aid = actor_id(123, boss['boss_id'])
        ctx['hp'][str(aid)] = [1, boss['max_hp']]
        self.mall.store._commit(state)
        self.mall.store.wall_clock = lambda: 1000 + self.now
        r.clock = lambda: self.now
        r.reference_run_started = 0.
        r.active = lambda: True
        r.maps = {41001}
        r.regular_maps = set()
        r.scene = 1
        r.dungeon_units = {aid: dict(actor=aid, row=boss, hp=(1, boss['max_hp']),
            visible=True, step=None, physical=(300, 0, 0, 0), wire=(300, 0, 0, 0))}
        r.boss = r.dungeon_units[aid]
        r.tianbofu_walks = {}
        r.tianbofu_wave = NS(ground_query=None)
        r.dead_at = None
        r.checkpoint = (1, 2, 3, 0)
        r.tianbofu_notified = False
        r.yulingong_phase_notice = 'boss'
        r.yulingong_event_status = None
        r.yulingong_reward_spawned = True
        r._reward_poll = lambda: []
        r._poll_wave = lambda: []
        r._clear_casts = lambda: []
        r._notice = lambda *_: []
        r._sample = lambda: ((0, 0, 0, 0), (0, 0, 0, 0))
        r.emit = lambda *_args, **_kwargs: None
        original = r._wood_event_packets
        r._wood_event_packets = lambda *names: self.events.extend(names) or original(*names)

    def assert_clean_failure(self, before):
        after = self.mall.store.state
        expected = copy.deepcopy(before)
        expected.travel['instance']['phase'] = 'complete'
        expected.travel['instance']['yulingong']['wood']['phase'] = 'failed'
        expected.travel['instance']['yulingong']['cycle_result'] = (
            'training' if expected.travel['instance']['yulingong']['training'] else 'loss')
        self.assertEqual(after, expected)
        self.assertEqual(self.events, ['time_expired', 'leave'])
        self.assertFalse(any(k in after.travel['instance']['yulingong']['wood']
                             for k in ('boss_actor', 'reward_until')))
        restored = PurchaseStore(self.path, ACTOR, self.mall.store.policies)
        self.assertEqual(restored.state.travel, after.travel)
        self.assertEqual(restored.state.wallets, before.wallets)

    def death_proposal(self):
        proposed = copy.deepcopy(self.mall.store.state)
        node = next(iter(self.rt.dungeon_units.values()))
        proposed.travel['instance']['hp'][str(node['actor'])][0] = 0
        prepare_death(self.rt, proposed, node, random.Random(0))
        return proposed

    def accepted_death(self):
        def feedback(_owner, _packets, _request=None):
            proposed = self.death_proposal()
            self.rt._commit(proposed)
            next(iter(self.rt.dungeon_units.values()))['hp'] = (0, 1)
            return [b'committed-hit']
        with patch.object(StoryDungeon, 'accepted', feedback):
            return self.rt.accepted([b'already-accepted-delayed-hit'])

    def real_runtime(self):
        from career_profiles import load_profiles

        old = self.rt
        c = old.c
        c.profile = load_profiles(130)[5]
        c.active = (NS(pending=[], seen=set(), entry_skills=None, clear_wudu_state=lambda: []),
                    NS(bag=NS(effect_handler=NS(powers={3: (100, 100)}))), self.mall)
        c.world_mobs = None
        c.team = NS(tongxin_partner_distance=lambda: None, has_friend_in_team=lambda: False)
        state = copy.deepcopy(self.mall.store.state)
        state.powers[0] = (c.profile['fight'][0],) * 2
        state.powers[1] = (1000, 1000)
        self.mall.store._commit(state)
        terrain = NS(player_sample=lambda *_: dict(physical_position=(0, 0, 0),
                                                   position=(0, 0, 0, 0)))
        r = TianbofuDungeon(c, terrain, old.emit, clock=lambda: self.now, rng=random.Random(0))
        r.instance, r.scene, r.maps, r.reference_run_started = 123, 1, {41001}, 0.
        r.rows, r.dungeon_units, r.boss = old.rows, old.dungeon_units, old.boss
        r.boss.update(dingli=(0, 0), aggro=False)
        r._poll_wave = r._reward_poll = lambda: []
        r.yulingong_reward_spawned = True
        r.yulingong_phase_notice = 'boss'
        original = r._wood_event_packets
        r._wood_event_packets = lambda *names: self.events.extend(names) or original(*names)
        self.rt = r
        return r

    def test_real_preflight_then_feedback_at_299_99_300_and_301(self):
        from skill_protocol import build_cast_visual_probe
        from static.dungeons.test_dungeon_runtime import request

        for now in (299.99, 300., 301.):
            with self.subTest(now=now):
                self.setUp()
                r = self.real_runtime()
                raw = request(17106001, 77, r.boss['actor'], actor=ACTOR)
                self.assertIsNone(r.preflight(0x172, raw))
                before = copy.deepcopy(self.mall.store.state)
                boss = r.boss
                self.now = now
                r.accepted([build_cast_visual_probe(17106001, ACTOR, 77, routine=0x101)])
                if now < 300:
                    self.assertEqual(r.context['yulingong']['wood']['phase'], 'complete')
                    self.assertEqual(r.context['hp'][str(boss['actor'])][0], 0)
                    self.assertEqual(boss['hp'][0], 0)
                    self.assertEqual(r.context['yulingong']['wood']['reward_until'], 1899)
                    self.assertEqual(self.mall.store.state.wallets['native_money_27'],
                                     before.wallets.get('native_money_27', 0) + 200)
                    reopened = PurchaseStore(self.path, ACTOR, self.mall.store.policies)
                    self.assertEqual(reopened.state.travel['instance'], self.mall.store.state.travel['instance'])
                    self.assertEqual(reopened.state.wallets, self.mall.store.state.wallets)
                else:
                    self.assert_clean_failure(before)
                    self.assertEqual(r.boss['hp'][0], 1)

    def test_real_already_accepted_skill_crossing_at_lethal_commit_has_no_partial_victory(self):
        from skill_protocol import build_cast_visual_probe
        from static.dungeons.test_dungeon_runtime import request

        r = self.real_runtime()
        self.assertIsNone(r.preflight(0x172, request(17106001, 78, r.boss['actor'], actor=ACTOR)))
        r.accepted([build_cast_visual_probe(17106001, ACTOR, 78, routine=1)])
        self.assertTrue(r.casts[(17106001, 78)]['charged'])
        before = copy.deepcopy(self.mall.store.state)
        original = r._commit
        def cross(proposed, **kwargs):
            if proposed.travel['instance']['yulingong']['wood']['phase'] == 'complete':
                self.now = 300.
            return original(proposed, **kwargs)
        with patch.object(r, '_commit', side_effect=cross):
            r.accepted([build_cast_visual_probe(17106001, ACTOR, 78, routine=0x101)])
        self.assert_clean_failure(before)
        self.assertEqual(r.boss['hp'][0], 1)

    def test_real_accepted_timeout_save_error_can_retry_without_partial_state(self):
        from skill_protocol import build_cast_visual_probe
        from static.dungeons.test_dungeon_runtime import request

        r = self.real_runtime()
        self.assertIsNone(r.preflight(0x172, request(17106001, 79, r.boss['actor'], actor=ACTOR)))
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        self.now = 300.
        packet = build_cast_visual_probe(17106001, ACTOR, 79, routine=0x101)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                r.accepted([packet])
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.events, [])
        self.assertEqual(r.boss['hp'][0], 1)
        self.now = 301.
        r.accepted([packet])
        self.assert_clean_failure(before)

    def test_late_prepared_victory_cannot_overwrite_persisted_failure(self):
        proposed = self.death_proposal()
        self.now = 300.
        self.rt.poll_replies()
        failed = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(DamageRejected, 'yulingong_wood_expired'):
            self.rt._commit(proposed)
        self.assertEqual(self.mall.store.state, failed)
        self.assertEqual(self.path.read_bytes(), saved)
        self.rt.poll_replies()
        self.assertEqual(self.events, ['time_expired', 'leave'])

    def test_face_battle_at_299_99_and_commit_crossing_300(self):
        self.capture_setup()
        req = dict(spell_id=341009, request_flow=9, caster_direction=0.)
        cast = dict(hit=False)
        self.assertIn(b'accepted', wood_cast(self.rt, req, b'accepted', cast))
        self.assertTrue(cast['hit'])
        self.assertEqual(self.rt.context['yulingong']['wood']['phase'], 'boss')
        self.assertEqual(self.rt.context['yulingong']['wave'], 1)
        self.assertEqual(self.rt.dungeon_units, {})
        self.setUp()
        self.capture_setup()
        before = copy.deepcopy(self.mall.store.state)
        original = self.rt._commit
        def cross(proposed, **kwargs):
            self.now = 300.
            return original(proposed, **kwargs)
        with patch.object(self.rt, '_commit', side_effect=cross):
            with self.assertRaises(DamageRejected):
                wood_cast(self.rt, req, b'accepted', dict(hit=False))
        self.rt.poll_replies()
        self.assert_clean_failure(before)
        self.assertEqual(len(self.rt.dungeon_units), 1)

    def test_boss_transition_cleanup_crossing_deadline_keeps_live_capture_unit(self):
        self.capture_setup()
        proposed = copy.deepcopy(self.mall.store.state)
        proposed.travel['instance']['yulingong']['wave'] = 1
        proposed.travel['instance']['yulingong']['wood']['phase'] = 'boss'
        self.mall.store._commit(proposed)
        before = copy.deepcopy(self.mall.store.state)
        original = self.rt._commit
        def cross(proposed, **kwargs):
            self.now = 300.
            return original(proposed, **kwargs)
        with patch.object(self.rt, '_commit', side_effect=cross):
            self.rt.poll_replies()
        self.assert_clean_failure(before)
        node = next(iter(self.rt.dungeon_units.values()))
        self.assertTrue(node['visible'])
        self.assertEqual(node['hp'][0], 1)
        self.assertIn(str(node['actor']), self.rt.context['hp'])

    def test_expired_dead_player_can_leave_via_existing_failure_then_revive(self):
        r = self.real_runtime()
        r.checkpoint = (1, 2, 3, 0)
        state = copy.deepcopy(self.mall.store.state)
        state.powers[0] = (0, state.powers[0][1])
        self.mall.store._commit(state)
        before = copy.deepcopy(self.mall.store.state)
        self.now = 300.
        self.assertTrue(r.before_leave())
        expected = copy.deepcopy(before)
        expected.travel['instance']['phase'] = 'complete'
        expected.travel['instance']['yulingong']['wood']['phase'] = 'failed'
        expected.travel['instance']['yulingong']['cycle_result'] = 'loss'
        for index in (0, 1):
            expected.powers[index] = (expected.powers[index][1],) * 2
        self.assertEqual(self.mall.store.state, expected)
        self.assertEqual(self.events, ['time_expired', 'leave'])
        reopened = PurchaseStore(self.path, ACTOR, self.mall.store.policies)
        self.assertEqual(reopened.state.travel, expected.travel)
        self.assertEqual(reopened.state.powers, expected.powers)

    def capture_setup(self):
        proposed = copy.deepcopy(self.mall.store.state)
        ctx = proposed.travel['instance']
        ctx['yulingong']['wave'] = 0
        ctx['yulingong']['wood'].update(phase='capture', score=0, rings=5)
        row = next(row for row in self.rt.rows if row['template_id'] == 2692001)
        aid = actor_id(123, row['boss_id'])
        ctx['hp'] = {str(aid): [1, row['max_hp']]}
        self.mall.store._commit(proposed)
        unit = dict(actor=aid, row=row, hp=(1, row['max_hp']), visible=True,
                    physical=(300, 0, 0, 0), wire=(300, 0, 0, 0), step=None)
        self.rt.dungeon_units = {aid: unit}
        self.rt.boss = unit
        self.rt.yulingong_phase_notice = 'capture'

    def test_accepted_boss_death_at_299_99_commits_victory_and_reward_deadline(self):
        before = copy.deepcopy(self.mall.store.state)
        self.assertEqual(self.accepted_death(), [b'committed-hit'])
        ctx = self.mall.store.state.travel['instance']
        self.assertEqual(ctx['yulingong']['wood']['reward_until'], 1899)
        self.assertEqual(self.mall.store.state.wallets.get('native_money_27', 0),
                         before.wallets.get('native_money_27', 0) + 200)
        self.rt._poll_yulingong()
        self.assertEqual(self.events, ['boss_reveal', 'reward_panel'])

    def test_accepted_delayed_death_at_300_and_301_uses_failure_chain(self):
        for now in (300., 301.):
            with self.subTest(now=now):
                self.setUp()
                self.now = now
                before = copy.deepcopy(self.mall.store.state)
                self.accepted_death()
                self.assert_clean_failure(before)
                self.assertEqual(next(iter(self.rt.dungeon_units.values()))['hp'][0], 1)

    def test_death_proposal_crossing_deadline_is_rejected_before_store(self):
        proposed = self.death_proposal()
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        self.now = 300.
        with self.assertRaises(DamageRejected):
            self.rt._commit(proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.mall.store.state, before)
        self.rt.poll_replies()
        self.assert_clean_failure(before)

    def test_deadline_advancing_after_proposal_inside_commit_is_rechecked(self):
        proposed = self.death_proposal()
        before = copy.deepcopy(self.mall.store.state)
        with patch.object(self.rt, 'clock', side_effect=(299.99, 300., 300.)):
            # The proposal was prepared before the boundary; Store admission is later.
            self.assertLess(self.rt.clock(), 300)
            with self.assertRaises(DamageRejected):
                self.rt._commit(proposed)
        self.now = 300.
        self.rt.poll_replies()
        self.assert_clean_failure(before)

    def test_direct_wood_cast_cannot_capture_or_start_boss_after_deadline(self):
        for spell in (341015, 341009):
            for now in (300., 301.):
                with self.subTest(spell=spell, now=now):
                    self.setUp()
                    self.capture_setup()
                    self.now = now
                    before = copy.deepcopy(self.mall.store.state)
                    cast = dict(hit=False)
                    req = dict(spell_id=spell, request_flow=9, caster_direction=0.)
                    with self.assertRaises(DamageRejected):
                        wood_cast(self.rt, req, b'accepted', cast)
                    self.assertEqual(self.mall.store.state, before)
                    self.assertFalse(cast['hit'])
                    self.rt.poll_replies()
                    self.assert_clean_failure(before)

    def test_wood_cast_at_299_99_captures_and_commit_crossing_300_discards_capture(self):
        self.capture_setup()
        cast = dict(hit=False)
        req = dict(spell_id=341015, request_flow=9, caster_direction=0.)
        packets = wood_cast(self.rt, req, b'accepted', cast)
        self.assertTrue(cast['hit'])
        self.assertIn(b'accepted', packets)
        self.assertEqual(self.rt.context['yulingong']['wood']['score'], 3)
        self.setUp()
        self.capture_setup()
        before = copy.deepcopy(self.mall.store.state)
        original = self.rt._commit
        def cross(proposed, **kwargs):
            self.now = 300.
            return original(proposed, **kwargs)
        with patch.object(self.rt, '_commit', side_effect=cross):
            with self.assertRaises(DamageRejected):
                wood_cast(self.rt, req, b'accepted', dict(hit=False))
        self.rt.poll_replies()
        self.assert_clean_failure(before)

    def test_training_late_death_does_not_unlock_or_pay(self):
        proposed = copy.deepcopy(self.mall.store.state)
        proposed.travel['instance']['yulingong']['training'] = True
        self.mall.store._commit(proposed)
        before = copy.deepcopy(self.mall.store.state)
        self.now = 300.
        self.accepted_death()
        self.assert_clean_failure(before)

    def test_training_on_time_death_does_not_pay(self):
        proposed = copy.deepcopy(self.mall.store.state)
        proposed.travel['instance']['yulingong']['training'] = True
        self.mall.store._commit(proposed)
        before = copy.deepcopy(self.mall.store.state)
        self.accepted_death()
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.travel['yulingong'], before.travel['yulingong'])
        self.assertEqual(self.rt.context['yulingong']['wood']['phase'], 'complete')

    def test_timeout_save_error_keeps_state_disk_and_callbacks_unmodified(self):
        self.now = 300.
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                self.rt.poll_replies()
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.events, [])
        self.assertFalse(self.rt.tianbofu_notified)
        self.rt.poll_replies()
        self.assert_clean_failure(before)

    def test_victory_save_error_keeps_hp_dead_wallet_clear_and_reward_window(self):
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                self.accepted_death()
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.events, [])
        self.assertEqual(next(iter(self.rt.dungeon_units.values()))['hp'][0], 1)

    def test_expiry_during_poll_wave_uses_same_failure_chain(self):
        before = copy.deepcopy(self.mall.store.state)
        def wave():
            proposed = self.death_proposal()
            self.now = 300.
            self.rt._commit(proposed)
            return [b'stale-spawn']
        self.rt._poll_wave = wave
        self.rt.poll_replies()
        self.assert_clean_failure(before)

    def test_reloaded_timer_retains_fractional_remaining_boundary(self):
        self.rt.active = lambda: False
        self.rt.reset = lambda: None
        self.rt.clock = lambda: 500.
        self.now = 150.
        with patch('tianbofu_dungeon.SceneWave', return_value=NS(ground_query=None)):
            self.rt.scene_loaded(41001)
        self.assertEqual(self.rt.reference_run_started, 350.)
        self.events.clear()
        self.rt.active = lambda: True
        self.rt.clock = lambda: 649.99
        proposed = self.death_proposal()
        self.rt.clock = lambda: 650.
        before = copy.deepcopy(self.mall.store.state)
        with self.assertRaises(DamageRejected):
            self.rt._commit(proposed)
        self.rt.poll_replies()
        self.assert_clean_failure(before)

    def test_completed_reward_window_survives_battle_deadline(self):
        self.accepted_death()
        self.now = 301.
        before = copy.deepcopy(self.mall.store.state)
        self.rt.poll_replies()
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.events, ['boss_reveal', 'reward_panel'])


if __name__ == '__main__':
    unittest.main()
