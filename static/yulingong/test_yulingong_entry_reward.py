"""必得奖励随成功入场结算，使用临时存档核验加载事务。"""
import copy
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_protocol import BATCH_COMPLETE_REQ
from static.yulingong.test_yulingong import ACTOR, POLICIES, ROLE, TestMall, request
from native_achievements import handle_completion
from native_instances import Instances
from native_dungeon_runtime import actor_id
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_travel import Travel
from native_yulingong import Yulingong, battle_rows, prepare_death, prepare_victory
from travel_state import instance as validate_instance
from yulingong_catalog import master_node_ids, node_at
from yulingong_state import FORGE_SAVE_VERSION, LOCAL_SAVE_VERSION
import yulingong_protocol as wire


class YulingongEntryRewardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.mall = TestMall(self.path, policies=dict(POLICIES))
        self.mall.store.wall_clock = lambda: 1000
        self.role = dict(ROLE, level=130)
        self.c = NS(role=self.role, active=(None, None, self.mall), session_nonce='entry-reward',
                    scene_ready=True, dungeon=object(), npcs=NS(scene=1, map_id=10012))
        self.c.travel = Travel(self.mall, self.role, self.c.session_nonce, lambda *a, **k: None,
            lambda location, *, prepare, instance_id=0: [b'scene'] if prepare else [],
            dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0))
        self.c.instances = Instances(self.mall, self.role, self.c.travel, self.c.npcs,
                                     self.c.session_nonce, lambda *a, **k: None)
        self.service = Yulingong(self.c, lambda *a, **k: None, wall_clock=lambda: 1000)
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))

    def enter(self, *, training=False, camp=1):
        raw = request(wire.CHALLENGE, struct.pack('>4iB', 1, camp - 1, 0, 0, int(training)))
        packets = self.service.handle_request(wire.CHALLENGE, raw)
        self.assertEqual(packets[0], wire.challenge_reply(1, camp, 1, 0, ACTOR))
        return raw

    def finish_fire(self, proposed):
        from yulingong_fire import action
        context = proposed.travel['instance']
        rows = battle_rows(context)
        for row in rows:
            prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']), now=1000)
        self.assertEqual(context['phase'], 'active')
        action(proposed, 'start', 1000)
        for _ in range(5):
            while context['yulingong']['fire']['temp'] < 830:
                action(proposed, 'heat', 1000)
            action(proposed, 'forge', 1000)
        prepare_victory(proposed, rows, now=1000)
        self.assertEqual(context['phase'], 'complete')

    def test_confirmed_entry_grants_reward_once_before_combat_and_persists(self):
        before = copy.deepcopy(self.mall.store.state)
        raw = self.enter()
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.travel['yulingong']['stamina'], 80)
        self.assertTrue(self.c.travel.loaded(43001, 2))
        state = self.mall.store.state
        self.assertEqual(state.wallets.get('native_money_27', 0),
                         before.wallets.get('native_money_27', 0) + 200)
        self.assertEqual(state.travel['instance']['dead'], [])
        self.assertEqual(state.travel['yulingong']['cleared_nodes'], [])
        persisted = TestMall(self.path, policies=dict(POLICIES)).store.state
        self.assertEqual(persisted.wallets, state.wallets)
        self.assertEqual(persisted.travel, state.travel)
        snapshot = copy.deepcopy(state)
        self.assertTrue(self.c.travel.loaded(43001, 3))
        self.assertEqual(self.service.handle_request(wire.CHALLENGE, raw), [])
        self.assertEqual(self.mall.store.state, snapshot)

    def test_cancelled_or_wrong_map_entry_never_grants_reward(self):
        before = copy.deepcopy(self.mall.store.state)
        self.enter()
        self.assertFalse(self.c.travel.loaded(43002, 2))
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.c.travel.cancel_pending()
        state = self.mall.store.state
        self.assertEqual(state.wallets, before.wallets)
        self.assertEqual(state.travel['yulingong']['stamina'], 100)
        self.assertIsNone(state.travel['instance'])

    def test_training_entry_and_victory_grant_no_fixed_reward(self):
        before = copy.deepcopy(self.mall.store.state)
        self.enter(training=True)
        self.assertTrue(self.c.travel.loaded(43001, 2))
        proposed = copy.deepcopy(self.mall.store.state)
        self.finish_fire(proposed)
        self.mall.store._commit(proposed)
        self.assertEqual(proposed.wallets, before.wallets)
        self.assertEqual(proposed.travel['yulingong']['stamina'], 100)
        self.assertEqual(proposed.travel['yulingong']['cleared_nodes'], [])
        self.assertEqual(proposed.travel['instance']['yulingong']['cycle_result'], 'training')
        self.assertTrue({'19102', '19103', '19107', '19118'}.isdisjoint(
            proposed.achievements.get('counters', {})))

    def test_gold_outpost_achievements_follow_arrival_and_victory_snapshot(self):
        policies = {**MallCatalog().policies, **POLICIES}

        def open_store():
            return PurchaseStore(self.path, ACTOR, policies, wall_clock=lambda: 1000,
                                 mono_clock=lambda: 100)

        self.mall.store = open_store()
        route, camp, slot = 8, 2, 2
        node_id = node_at(route, camp, slot)['Id']
        previous_node = int(node_at(route, camp, slot - 1)['Id'])
        draft = copy.deepcopy(self.mall.store.state)
        draft.equipped.clear()
        draft.items.append(NormalItem(19201, 12345, 1, 0, flags=1))
        draft.travel['yulingong'] = dict(stamina=100, stamina_at=1000,
                                         cleared_nodes=sorted(master_node_ids(route - 1) + [previous_node]),
                                         forge_total_score=0)
        self.mall.store._commit(draft)

        recon = request(wire.RECON, struct.pack('>3i', route, camp - 1, slot - 1))
        self.service.handle_request(wire.RECON, recon)
        rolled = self.mall.store.state.travel['yulingong']['local']['nodes'][node_id]
        self.assertEqual((rolled['quality'], len(rolled['affixes'])), (4, 6))
        raw = request(wire.CHALLENGE, struct.pack('>4iB', route, camp - 1, slot - 1, 0, 0), tick=2)
        self.service.handle_request(wire.CHALLENGE, raw)
        reserved = self.mall.store.state
        context = reserved.travel['instance']
        self.assertEqual(context['phase'], 'loading')
        self.assertNotIn('19102', reserved.achievements.get('counters', {}))
        map_id = context['map_id']
        self.assertFalse(self.c.travel.loaded(map_id + 1, 2))
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('outpost arrival disk failure')):
            with self.assertRaisesRegex(OSError, 'outpost arrival disk failure'):
                self.c.travel.loaded(map_id, 2)
        self.assertEqual(open_store().state, reserved)
        self.assertTrue(self.c.travel.loaded(map_id, 2))
        self.assertTrue(self.c.travel.loaded(map_id, 3))

        won = copy.deepcopy(self.mall.store.state)
        context = won.travel['instance']
        self.assertEqual(context['yulingong']['affixes'], rolled['affixes'])
        self.assertEqual(won.achievements['counters']['19102'], 2)
        self.assertTrue({'19103', '19107', '19118'}.isdisjoint(won.achievements['counters']))
        rows = battle_rows(context)
        for row in rows:
            prepare_death(won, rows, actor_id(context['id'], row['boss_id']), now=1000)
        self.assertEqual(context['yulingong']['cycle_result'], 'win')
        self.mall.store._commit(won)
        live = open_store().state
        requirement_ids = ('19102', '19103', '19107', '19118')
        self.assertEqual([live.achievements['counters'][key] for key in requirement_ids], [2, 2, 1, 1])

        legacy = copy.deepcopy(live)
        for key in requirement_ids:
            del legacy.achievements['counters'][key]
        del legacy.travel['instance']['yulingong']['cycle_result']
        legacy.travel['yulingong']['local']['nodes'][node_id].update(quality=0, affixes=[])
        self.path.write_bytes(self.mall.store._serialize(legacy))
        self.mall.store = open_store()
        progress = Conditions(self.mall.store.state, self.role)
        requirements = catalog()['requirements']
        self.assertEqual([progress.value(requirements[key]) for key in requirement_ids], [2, 2, 1, 1])
        exited = copy.deepcopy(self.mall.store.state)
        exited.travel['instance'] = None
        self.mall.store._commit(exited)
        self.assertEqual([open_store().state.achievements['counters'][key]
                          for key in requirement_ids[1:]], [1] * 3)

        claims = (29002, 29003, 29007, 29018)
        raw = request(BATCH_COMPLETE_REQ, struct.pack('>5I', len(claims), *claims))
        packets = handle_completion(self.mall, self.role, lambda *a, **k: None,
                                    BATCH_COMPLETE_REQ, raw)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12), (len(claims),))
        self.assertEqual([struct.unpack_from('>IiI', packets[0], 16 + 12 * index)
                          for index in range(len(claims))], [(aid, 0, 1000) for aid in claims])
        self.assertEqual(open_store().state.achievements['completed'],
                         {str(aid): 1000 for aid in claims})

    def test_victory_preserves_fixed_reward_already_paid_on_arrival(self):
        self.enter()
        self.assertTrue(self.c.travel.loaded(43001, 2))
        proposed = copy.deepcopy(self.mall.store.state)
        self.assertEqual(proposed.wallets.get('native_money_27', 0), 200)
        self.finish_fire(proposed)
        self.mall.store._commit(proposed)
        self.assertEqual(proposed.wallets.get('native_money_27', 0), 200)
        self.assertEqual(proposed.travel['yulingong']['cleared_nodes'], [1])

    def test_failed_arrival_write_preserves_reservation_and_retry_pays_once(self):
        self.enter(camp=5)
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('entry reward disk failure')):
            with self.assertRaisesRegex(OSError, 'entry reward disk failure'):
                self.c.travel.loaded(41001, 2)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertTrue(self.c.travel.loaded(41001, 2))
        self.assertEqual(self.mall.store.state.wallets.get('native_money_27', 0), 200)
        self.assertTrue(self.c.travel.loaded(41001, 3))
        self.assertEqual(self.mall.store.state.wallets.get('native_money_27', 0), 200)

    def test_arrival_records_actual_instance_rating_in_the_same_commit(self):
        self.enter(camp=5)
        before = copy.deepcopy(self.mall.store.state)
        context = before.travel['instance']
        map_id = context['map_id']
        requirements = [row for row in catalog()['requirements'].values()
                        if row['eAchvReqType'] == 398]

        def compose_profile(draft):
            active = draft.travel['instance']
            self.assertEqual((active['id'], active['phase']), (context['id'], 'active'))
            profile = dict(primary=[0] * 6, fight=[2_100_000] + [0] * 168,
                           _yulingong_local={'instance': active['id']})
            return profile, draft.powers

        def saved_values():
            cold = TestMall(self.path, policies=dict(POLICIES)).store.state
            conditions = Conditions(cold, self.role)
            return [conditions.value(row) for row in requirements]

        self.service.prepare_profile = compose_profile
        prepare = self.service.prepare_arrival
        self.assertEqual(saved_values(), [None] * 4)
        self.assertFalse(self.c.travel.loaded(map_id + 1, 2, prepare_arrival=prepare))
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('arrival disk failure')):
            with self.assertRaisesRegex(OSError, 'arrival disk failure'):
                self.c.travel.loaded(map_id, 2, prepare_arrival=prepare)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(saved_values(), [None] * 4)

        self.assertTrue(self.c.travel.loaded(map_id, 2, prepare_arrival=prepare))
        self.assertEqual(self.mall.store.state.powers, before.powers)
        self.assertEqual(saved_values(), [210_000] * 4)
        saved = self.path.read_bytes()
        self.assertTrue(self.c.travel.loaded(map_id, 3, prepare_arrival=prepare))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_wallet_overflow_rejects_arrival_atomically(self):
        proposed = copy.deepcopy(self.mall.store.state)
        proposed.wallets['native_money_27'] = 2**63 - 100
        self.mall.store._commit(proposed)
        self.enter()
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, '固定奖励超出存档范围'):
            self.c.travel.loaded(43001, 2)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.c.travel.cancel_pending()
        self.assertEqual(self.mall.store.state.travel['yulingong']['stamina'], 100)

    def test_reward_receipt_rejects_invalid_saved_types(self):
        self.enter()
        self.assertTrue(self.c.travel.loaded(43001, 2))
        context = self.mall.store.state.travel['instance']
        for value in (0, 1, None, 'true'):
            with self.subTest(value=value):
                bad = copy.deepcopy(context)
                bad['yulingong']['fixed_reward_claimed'] = value
                with self.assertRaisesRegex(ValueError, '挑战位面或节点状态错误'):
                    validate_instance(bad, source_version=LOCAL_SAVE_VERSION)

    def test_reward_receipt_obeys_mode_phase_and_save_version(self):
        self.enter()
        self.assertTrue(self.c.travel.loaded(43001, 2))
        context = self.mall.store.state.travel['instance']
        self.assertTrue(context['yulingong']['fixed_reward_claimed'])
        self.assertIn('fire', context['yulingong'])
        validate_instance(context, source_version=LOCAL_SAVE_VERSION)
        with self.assertRaisesRegex(ValueError, '旧版本不能预带羽林宫本地离火'):
            validate_instance(context, source_version=FORGE_SAVE_VERSION)
        legacy = copy.deepcopy(context)
        del legacy['yulingong']['fire']
        validate_instance(legacy, source_version=FORGE_SAVE_VERSION)
        for saved, version in ((legacy, FORGE_SAVE_VERSION), (context, LOCAL_SAVE_VERSION)):
            for mode, phase in ((True, 'active'), (False, 'loading')):
                with self.subTest(training=mode, phase=phase, version=version):
                    bad = copy.deepcopy(saved)
                    bad['phase'] = phase
                    bad['yulingong']['training'] = mode
                    with self.assertRaisesRegex(ValueError, '挑战位面或节点状态错误'):
                        validate_instance(bad, source_version=version)
        with self.assertRaisesRegex(ValueError, '挑战位面或节点状态错误'):
            validate_instance(legacy, source_version=FORGE_SAVE_VERSION - 1)
        del legacy['yulingong']['fixed_reward_claimed']
        validate_instance(legacy, source_version=FORGE_SAVE_VERSION - 1)

    def test_legacy_active_resume_grants_unpaid_reward_once(self):
        self.enter()
        self.assertTrue(self.c.travel.loaded(43001, 2))
        legacy = copy.deepcopy(self.mall.store.state)
        del legacy.travel['instance']['yulingong']['fixed_reward_claimed']
        legacy.wallets['native_money_27'] = 0
        self.mall.store._commit(legacy)
        origin = legacy.travel['instance']['origin']
        for nonce in ('legacy-resume', 'legacy-resume-again'):
            with self.subTest(nonce=nonce):
                Travel(self.mall, self.role, nonce, lambda *a, **k: None,
                       lambda *a, **k: [], origin)
                self.assertEqual(self.mall.store.state.wallets.get('native_money_27', 0), 200)
                self.assertTrue(self.mall.store.state.travel['instance']['yulingong']['fixed_reward_claimed'])
                restored = TestMall(self.path, policies=dict(POLICIES)).store.state
                self.assertEqual(restored.wallets, self.mall.store.state.wallets)

    def test_legacy_completed_wood_resume_keeps_previous_fixed_reward(self):
        self.enter(camp=5)
        self.assertTrue(self.c.travel.loaded(41001, 2))
        legacy = copy.deepcopy(self.mall.store.state)
        context = legacy.travel['instance']
        context['yulingong']['wood']['phase'] = 'boss'
        context['yulingong']['wave'] = 1
        rows = battle_rows(context)
        boss = next(row for row in rows if row['template_id'] == 2692003)
        prepare_death(legacy, rows, actor_id(context['id'], boss['boss_id']), now=1000)
        del context['yulingong']['fixed_reward_claimed']
        self.mall.store._commit(legacy)
        Travel(self.mall, self.role, 'legacy-complete', lambda *a, **k: None,
               lambda *a, **k: [], context['origin'])
        self.assertEqual(self.mall.store.state.wallets.get('native_money_27', 0), 200)
        self.assertNotIn('fixed_reward_claimed', self.mall.store.state.travel['instance']['yulingong'])


if __name__ == '__main__':
    unittest.main()
