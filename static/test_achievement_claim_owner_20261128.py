"""成就领奖在真实临时存档中拒绝旧会话，并保持当前会话重放只读。"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from types import SimpleNamespace
import struct
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import achievement_protocol as wire
from achievement_catalog import catalog
from achievement_progress import Conditions, levels, totals
from achievement_state import ensure
import native_achievements as achievements
from native_purchase_store import PurchaseStore


class AchievementClaimOwnerTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'role.json'
        self.store = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
        self.store._commit(deepcopy(self.store.state))
        self.mall = SimpleNamespace(
            actor=73, store=self.store, _restore=Mock(),
            snapshot_packets=Mock(return_value=[]), money=Mock(return_value=b'wallet'))
        self.context = SimpleNamespace(
            active=[None, None, self.mall], role=dict(actor_id=73, career=5, level=150),
            scene_ready=False, profile={'_ratings': {'gongli': 0, 'zhanli': 0}, 'fight': [0] * 169},
            social=SimpleNamespace(lock=RLock(), achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda: {})),
            prepare_identity_profile=Mock(), sync_shenbing_profile=Mock(), experience=None)
        self.emit = Mock()
        self.service = achievements.Achievements(self.context, self.emit)

    def send(self, mid, *ids):
        body = (struct.pack(f'>i{len(ids)}I', len(ids), *ids)
                if mid == wire.BATCH_COMPLETE_REQ else struct.pack('>i', ids[0]))
        inner = struct.pack('>IIQQI', 28 + len(body), mid, 1, 73, mid) + body
        return self.service.handle(mid, inner)

    def external_update(self):
        owner = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
        draft = deepcopy(owner.state)
        draft.wallets['silver'] = draft.wallets.get('silver', 0) + 1
        owner._commit(draft)
        return owner

    def query(self, mid, body):
        inner = struct.pack('>IIQQI', 28 + len(body), mid, 1, 73, mid) + body
        return self.service.handle(mid, inner)

    def test_stale_single_and_batch_cached_completions_return_only_failure(self):
        draft = deepcopy(self.store.state)
        ensure(draft)['completed'].update({'101': 1800000000, '102': 1800000000})
        self.store._commit(draft)
        owner = self.external_update()
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        points, score = totals(self.store.state)
        ranks = levels(self.store.state)
        with (patch.object(self.store, '_commit', side_effect=AssertionError('旧会话不得写盘')),
              patch('native_achievements.grant', side_effect=AssertionError('旧会话不得发奖'))):
            self.assertEqual(self.send(wire.COMPLETE_REQ, 101), [wire.build_achievement_complete(
                101, 0, error=achievements.REJECTED, total_points=points, total_score=score, levels=ranks)])
            self.assertEqual(self.send(wire.BATCH_COMPLETE_REQ, 102, 101, 102), [wire.build_batch_complete(
                [(102, achievements.REJECTED, 0), (101, achievements.REJECTED, 0),
                 (102, achievements.REJECTED, 0)], levels=ranks, total_points=points, total_score=score)])
        self.assertEqual((self.path.read_bytes(), self.store.state, owner.state), before)
        self.mall.snapshot_packets.assert_not_called()
        self.mall.money.assert_not_called()
        self.mall._restore.assert_not_called()

    def test_stale_new_claims_fail_before_eligibility_or_reward_preparation(self):
        owner = self.external_update()
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        with (patch('native_achievements.Conditions', side_effect=AssertionError('旧会话不得计算资格')),
              patch('native_achievements.grant', side_effect=AssertionError('旧会话不得发奖')),
              patch.object(self.store, '_commit', side_effect=AssertionError('旧会话不得写盘'))):
            for mid, ids in ((wire.COMPLETE_REQ, (101,)), (wire.BATCH_COMPLETE_REQ, (101, 102))):
                with self.subTest(mid=hex(mid)):
                    packets = self.send(mid, *ids)
                    self.assertEqual(len(packets), 1)
                    if mid == wire.COMPLETE_REQ:
                        self.assertEqual(struct.unpack_from('>IiI', packets[0], 12),
                                         (101, achievements.REJECTED, 0))
                    else:
                        self.assertEqual(list(struct.iter_unpack('>IiI', packets[0][16:40])),
                                         [(101, achievements.REJECTED, 0), (102, achievements.REJECTED, 0)])
        self.assertEqual((self.path.read_bytes(), self.store.state, owner.state), before)

    def test_current_single_batch_replay_and_ineligible_claim_are_read_only(self):
        with patch('native_achievements.grant', wraps=achievements.grant) as grant:
            self.assertEqual(struct.unpack_from('>i', self.send(wire.COMPLETE_REQ, 101)[0], 16)[0], 0)
            packet = self.send(wire.BATCH_COMPLETE_REQ, 101, 102, 102, 21220)[0]
            self.assertEqual(list(struct.iter_unpack('>IiI', packet[16:64])),
                             [(101, 0, 1800000000), (102, 0, 1800000000),
                              (102, 0, 1800000000), (21220, achievements.REJECTED, 0)])
            self.assertEqual(grant.call_count, 2)
        before = self.path.read_bytes(), deepcopy(self.store.state)
        loaded = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
        for store in (self.store, loaded):
            with self.subTest(reloaded=store is loaded):
                self.mall.store = store
                with (patch.object(store, '_commit', side_effect=AssertionError('重放不得写盘')),
                      patch('native_achievements.grant', side_effect=AssertionError('重放不得重复奖励'))):
                    self.assertEqual(struct.unpack_from('>i', self.send(wire.COMPLETE_REQ, 101)[0], 16)[0], 0)
                    self.assertEqual(self.send(wire.BATCH_COMPLETE_REQ, 101, 102, 102, 21220)[0], packet)
                    self.assertEqual(struct.unpack_from('>i', self.send(wire.COMPLETE_REQ, 21220)[0], 16)[0],
                                     achievements.REJECTED)
                self.assertEqual((self.path.read_bytes(), store.state), before)

    def prepare_palette_achievement(self):
        from native_hair_palette import unlock
        from wardrobe_achievements import role_charm

        draft = deepcopy(self.store.state)
        unlock(self.store, draft, 1195)
        self.store._commit(draft)
        return role_charm(self.store.state) + 120

    def assert_palette_claim_replays_read_only(self, mid, ids, confirmation, charm):
        from wardrobe_achievements import role_charm

        written = self.path.read_bytes()
        self.mall.store = cold = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000001)
        self.assertEqual(cold.state.achievements['completed']['37769'], 1800000000)
        self.assertEqual(role_charm(cold.state), charm)
        with (patch.object(cold, '_commit') as commit,
              patch('native_achievements.grant', wraps=achievements.grant) as grant):
            self.assertEqual(self.send(mid, *ids), [confirmation, wire.build_charm_sync(0, charm)])
            commit.assert_not_called()
            grant.assert_not_called()
        self.assertEqual(self.path.read_bytes(), written)

    def test_single_completion_confirms_even_if_title_resource_read_fails(self):
        import title_item_catalog

        charm = self.prepare_palette_achievement()
        missing = self.path.with_name('missing-title-resource.json')
        with (patch.object(title_item_catalog, 'SOURCE', missing),
              patch.object(title_item_catalog, 'resources', title_item_catalog.resources.__wrapped__)):
            packets = self.send(wire.COMPLETE_REQ, 37769)
        points, score = totals(self.store.state)
        confirmation = wire.build_achievement_complete(
            37769, 1800000000, total_points=points, total_score=score, levels=levels(self.store.state))
        self.assertEqual(packets[:2], [confirmation, wire.build_charm_sync(120, charm)])
        self.assertEqual(self.emit.call_args.args, ('achievement_completion_sync_failed',))
        self.assertIn(missing.name, self.emit.call_args.kwargs['reason'])
        self.assert_palette_claim_replays_read_only(wire.COMPLETE_REQ, (37769,), confirmation, charm)

    def test_batch_completion_keeps_confirmation_when_progress_refresh_fails(self):
        charm = self.prepare_palette_achievement()
        reason = 'fixture progress refresh failure'
        ids = 37769, 21220
        with patch.object(self.service, 'sync', side_effect=OSError(reason)) as sync:
            packets = self.send(wire.BATCH_COMPLETE_REQ, *ids)
            sync.assert_called_once_with(force=True)
        points, score = totals(self.store.state)
        confirmation = wire.build_batch_complete(
            [(37769, 0, 1800000000), (21220, achievements.REJECTED, 0)],
            total_points=points, total_score=score, levels=levels(self.store.state))
        self.assertEqual(packets[:2], [confirmation, wire.build_charm_sync(120, charm)])
        self.assertIn(b'wallet', packets)
        self.emit.assert_any_call('achievement_completion_sync_failed', actor=73, reason=reason)
        self.assert_palette_claim_replays_read_only(wire.BATCH_COMPLETE_REQ, ids, confirmation, charm)

    def prepare_level_two_reward(self):
        draft = deepcopy(self.store.state)
        ensure(draft)['completed'].update(
            (str(aid), 1800000000) for aid in (*range(101, 111), 21220, 21225))
        self.store._commit(draft)
        self.assertEqual(levels(self.store.state)[0][:2], (2, 0))

    def test_level_reward_grants_once_and_stale_replay_returns_failure(self):
        self.prepare_level_two_reward()
        with patch('native_achievements.grant', wraps=achievements.grant) as grant:
            packets = self.send(0x1D75, 0)
            self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
            grant.assert_called_once()
        self.assertEqual(levels(self.store.state)[0][:2], (2, 2))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1000000)
        before = self.path.read_bytes(), deepcopy(self.store.state)
        with (patch.object(self.store, '_commit', side_effect=AssertionError('等级重放不得写盘')),
              patch('native_achievements.grant', side_effect=AssertionError('等级重放不得发奖'))):
            self.assertEqual(self.send(0x1D75, 0), packets)
        self.assertEqual((self.path.read_bytes(), self.store.state), before)
        owner = self.external_update()
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        with (patch.object(self.store, '_commit', side_effect=AssertionError('旧会话不得写盘')),
              patch('native_achievements.grant', side_effect=AssertionError('旧会话不得发奖'))):
            self.assertEqual(self.send(0x1D75, 0),
                             [wire.build_level_reward(achievements.REJECTED, levels(self.store.state))])
        self.assertEqual((self.path.read_bytes(), self.store.state, owner.state), before)

    def assert_level_reward_survives_sync_failure(self, reason):
        self.prepare_level_two_reward()
        with patch('native_achievements.grant', wraps=achievements.grant) as grant:
            packets = self.send(0x1D75, 0)
            grant.assert_called_once()
            saved = self.path.read_bytes()
            self.mall.store = cold = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
            self.assertEqual(levels(cold.state)[0][:2], (2, 2))
            self.assertEqual(cold.state.wallets['bound_silver'], 1000000)
            success = wire.build_level_reward(0, levels(cold.state))
            self.assertEqual(packets[0], success)
            self.emit.assert_called_once()
            self.assertEqual(self.emit.call_args.args, ('achievement_level_reward_sync_failed',))
            self.assertEqual(self.emit.call_args.kwargs['actor'], 73)
            self.assertIn(reason, self.emit.call_args.kwargs['reason'])
            with patch.object(cold, '_commit', side_effect=AssertionError('等级重放不得写盘')):
                self.assertEqual(self.send(0x1D75, 0)[0], success)
            grant.assert_called_once()
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(cold.state.wallets['bound_silver'], 1000000)

    def test_level_reward_survives_restore_failure_after_commit(self):
        reason = 'fixture restore failure'
        with patch.object(self.mall, '_restore', side_effect=OSError(reason)):
            self.assert_level_reward_survives_sync_failure(reason)

    def test_level_reward_survives_bag_snapshot_failure_after_commit(self):
        reason = 'fixture bag snapshot failure'
        with patch.object(self.mall, 'snapshot_packets', side_effect=OSError(reason)):
            self.assert_level_reward_survives_sync_failure(reason)

    def test_level_reward_survives_title_resource_read_failure_after_commit(self):
        import title_item_catalog

        missing = self.path.with_name('missing-title-resource.json')
        with (patch.object(title_item_catalog, 'SOURCE', missing),
              patch.object(title_item_catalog, 'resources', title_item_catalog.resources.__wrapped__)):
            self.assert_level_reward_survives_sync_failure(missing.name)

    def test_level_reward_replace_failure_leaves_reward_unclaimed(self):
        self.prepare_level_two_reward()
        before = self.path.read_bytes(), deepcopy(self.store.state)
        reason = 'fixture replace failure'
        with patch('native_inventory_store.atomic_replace', side_effect=OSError(reason)) as replace:
            self.assertEqual(self.send(0x1D75, 0),
                             [wire.build_level_reward(achievements.REJECTED, levels(self.store.state))])
        replace.assert_called_once()
        self.emit.assert_called_once_with('achievement_level_reward_rejected', actor=73, reason=reason)
        self.mall._restore.assert_not_called()
        self.mall.snapshot_packets.assert_not_called()
        cold = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
        self.assertEqual((self.path.read_bytes(), self.store.state), before)
        self.assertEqual(cold.state, before[1])

    def test_level_reward_unexpected_sync_exception_propagates(self):
        self.prepare_level_two_reward()
        reason = 'fixture unexpected snapshot error'
        with (patch.object(self.mall, 'snapshot_packets', side_effect=RuntimeError(reason)),
              self.assertRaisesRegex(RuntimeError, reason)):
            self.send(0x1D75, 0)
        cold = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
        self.assertEqual(levels(cold.state)[0][:2], (2, 2))
        self.assertEqual(cold.state.wallets['bound_silver'], 1000000)

    def test_old_dungeon_journal_restores_claimable_progress(self):
        from dungeon_journal import death

        draft = deepcopy(self.store.state)
        self.assertTrue(death(draft, 101, 10906, 3, [], final=True, started_at=1000, now=1500))
        self.assertTrue(death(draft, 102, 10906, 1, [], now=1600))
        draft.achievements = {}
        self.path.write_bytes(self.store._serialize(draft))
        self.mall.store = cold = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)

        before = self.path.read_bytes()
        requirements = catalog()['requirements']
        conditions = Conditions(cold.state, self.context.role)
        self.assertEqual(conditions.value(requirements['146']), 1)
        self.assertIn(146, conditions.ready(1800000000))
        for rid in ('6574', '21843'):
            self.assertIsNone(conditions.value(requirements[rid]))
        self.assertEqual(cold.state.achievements, {})
        self.assertEqual(self.path.read_bytes(), before)

        packet = self.send(wire.COMPLETE_REQ, 607)[0]
        self.assertEqual(struct.unpack_from('>IiI', packet, 12), (607, 0, 1800000000))
        reopened = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
        self.assertEqual(reopened.state.achievements['completed']['607'], 1800000000)
        self.assertEqual(reopened.state.achievements['counters']['146'], 1)
        for rid in ('260', '6574', '21843'):
            self.assertNotIn(rid, reopened.state.achievements['counters'])
        self.mall.store = reopened
        saved = self.path.read_bytes()
        self.assertEqual(self.send(wire.COMPLETE_REQ, 607)[0], packet)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_self_compare_query_rejects_stale_snapshot_and_reads_current_owner(self):
        self.context.fitting_lottery.shop.completed_achievements = lambda state: {}
        draft = deepcopy(self.store.state)
        ensure(draft)['completed']['8'] = 1800000000
        self.store._commit(draft)
        body = struct.pack('>Q', 73)
        self.assertEqual(self.query(0x1D6F, body),
                         [wire.build_compare(73, {8: 1800000000}, totals(self.store.state)[0])])
        owner = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
        draft = deepcopy(owner.state)
        ensure(draft)['completed'] = {'101': 1800000000}
        owner._commit(draft)
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        with (patch.object(self.store, '_commit', side_effect=AssertionError('查询不得写盘')),
              patch.object(owner, '_commit', side_effect=AssertionError('查询不得写盘'))):
            self.assertEqual(self.query(0x1D6F, body), [])
            self.emit.assert_called_once_with('achievement_rejected', actor=73,
                                             reason='角色存档已在其他会话更新，请重新登录。')
            self.mall.store = owner
            self.assertEqual(self.query(0x1D6F, body),
                             [wire.build_compare(73, {101: 1800000000}, totals(owner.state)[0])])
        self.assertEqual((self.path.read_bytes(), self.store.state, owner.state), before)

    def test_worldwide_query_rejects_stale_snapshot_and_preserves_other_role_winners(self):
        from role_appearance_store import store_path
        self.context.roles = SimpleNamespace(roles=[
            dict(actor_id=73, name='本人'), dict(actor_id=74, name='另一角色')])
        draft = deepcopy(self.store.state)
        ensure(draft)['completed']['8'] = 1800000000
        self.store._commit(draft)
        foreign = PurchaseStore(store_path(self.path.parent, 74), 74, {}, wall_clock=lambda: 1800000000)
        draft = deepcopy(foreign.state)
        ensure(draft)['completed']['8'] = 1799999950
        foreign._commit(draft)
        self.assertEqual(self.query(0x1D72, b'\0'),
                         [wire.build_worldwide([(2, 1799999950, 74, '另一角色')])])
        owner = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1800000000)
        draft = deepcopy(owner.state)
        ensure(draft)['completed']['8'] = 1799999900
        owner._commit(draft)
        before = (self.path.read_bytes(), foreign.path.read_bytes(), deepcopy(self.store.state),
                  deepcopy(owner.state), deepcopy(foreign.state))
        with (patch.object(self.store, '_commit', side_effect=AssertionError('查询不得写盘')),
              patch.object(owner, '_commit', side_effect=AssertionError('查询不得写盘')),
              patch.object(foreign, '_commit', side_effect=AssertionError('查询不得写盘'))):
            self.assertEqual(self.query(0x1D72, b'\0'), [])
            self.emit.assert_called_once_with('achievement_rejected', actor=73,
                                             reason='角色存档已在其他会话更新，请重新登录。')
            self.mall.store = owner
            self.assertEqual(self.query(0x1D72, b'\0'),
                             [wire.build_worldwide([(2, 1799999900, 73, '本人')])])
        self.assertEqual((self.path.read_bytes(), foreign.path.read_bytes(), self.store.state,
                          owner.state, foreign.state), before)

    def test_other_compare_query_keeps_saved_role_contract_with_stale_caller(self):
        from role_appearance_store import store_path
        self.context.fitting_lottery.shop.completed_achievements = lambda state: {}
        foreign = PurchaseStore(store_path(self.path.parent, 74), 74, {}, wall_clock=lambda: 1800000000)
        draft = deepcopy(foreign.state)
        ensure(draft)['completed']['101'] = 1800000000
        foreign._commit(draft)
        owner = self.external_update()
        before = (self.path.read_bytes(), foreign.path.read_bytes(), deepcopy(self.store.state),
                  deepcopy(owner.state), deepcopy(foreign.state))
        with (patch.object(self.store, '_commit', side_effect=AssertionError('查询不得写盘')),
              patch.object(foreign, '_commit', side_effect=AssertionError('查询不得写盘'))):
            self.assertEqual(self.query(0x1D6F, struct.pack('>Q', 74)),
                             [wire.build_compare(74, {101: 1800000000}, totals(foreign.state)[0])])
            self.assertEqual(self.query(0x1D6F, struct.pack('>Q', 75)),
                             [wire.build_compare(75, {}, 0, error=achievements.REJECTED)])
        self.assertEqual((self.path.read_bytes(), foreign.path.read_bytes(), self.store.state,
                          owner.state, foreign.state), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
