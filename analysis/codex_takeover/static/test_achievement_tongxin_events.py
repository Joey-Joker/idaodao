import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions
from fashion_youyu_cast import Owner
from native_purchase_store import PurchaseStore
from role_appearance_store import store_path


class TongxinActionCommitTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = PurchaseStore(store_path(Path(directory.name), 1), 1, {})
        draft = deepcopy(self.store.state)
        draft.social['tongxin'] = dict(partner=2, id=91, created_at=1)
        self.store._commit(draft)

    def owner(self, skill, *, target=2, flow=1):
        owner = Owner.__new__(Owner)
        owner.entry = SimpleNamespace(actor=1, clock=lambda: 10, pending=None, issued={}, seen=set())
        owner.host = SimpleNamespace(store=self.store, cooldowns={})
        summons = SimpleNamespace(clock=lambda: 10, cooldowns={},
                                  _install_shared_groups=lambda *args: [])
        owner.host.c = SimpleNamespace(world_mobs=owner.host, fashion_summons=summons)
        owner.manager = SimpleNamespace(delivery=SimpleNamespace(blocked=lambda current: False))
        owner._host_current = lambda scope: scope == (1, 10100, 'tongxin-test', 0)
        effects = SimpleNamespace(skill=skill, target=SimpleNamespace(lease=SimpleNamespace(actor=target)),
                                  continuation=None)
        pending, issued, seen = owner.entry.pending, owner.entry.issued, owner.entry.seen
        owner.root = dict(effects=effects,
                          plan=dict(scope=(1, 10100, 'tongxin-test', 0), spell=skill, flow=flow, generation=1),
                          cd=dict(cd_id=skill, native_cd_ms=1000, groups=[]), pending=pending, pending_value=None,
                          issued=issued, issued_value=deepcopy(issued), seen=deepcopy(seen), reply=[])
        return owner, effects

    def test_five_successful_actions_persist_the_exact_native_requirements(self):
        for flow, (skill, requirement) in enumerate(((20163001, 6629), (331120, 6630),
                                                    (331018, 6631), (20162756, 6632),
                                                    (20200881, 6633)), 1):
            with self.subTest(skill=skill):
                owner, effects = self.owner(skill, flow=flow)
                owner._charge(effects)
                reloaded = PurchaseStore(self.store.path, self.store.actor, {})
                self.assertEqual(reloaded.state.achievements['counters'][str(requirement)], 1)
                self.assertEqual(Conditions(reloaded.state, {}).value(
                    catalog()['requirements'][str(requirement)]), 1)
                self.assertEqual(owner.host.cooldowns[skill], 11)
        self.assertEqual(set(self.store.state.achievements['counters']),
                         {'6629', '6630', '6631', '6632', '6633'})

    def test_write_failure_keeps_save_and_cooldown_then_retry_counts_once(self):
        owner, effects = self.owner(20163001)
        before = self.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('fixture write failed')):
            with self.assertRaisesRegex(OSError, 'fixture write failed'):
                owner._charge(effects)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertNotIn('6629', self.store.state.achievements.get('counters', {}))
        self.assertEqual(owner.host.cooldowns, {})
        self.assertNotIn('binding', owner.root)
        owner._charge(effects)
        reloaded = PurchaseStore(self.store.path, self.store.actor, {})
        self.assertEqual(reloaded.state.achievements['counters']['6629'], 1)
        self.assertEqual(owner.host.cooldowns[effects.skill], 11)

    def test_non_partner_target_and_missing_relation_do_not_write_achievement(self):
        for relation, target in ((dict(partner=2, id=91, created_at=1), 3), (None, 2)):
            with self.subTest(relation=relation, target=target):
                draft = deepcopy(self.store.state)
                draft.social['tongxin'] = relation
                self.store._commit(draft)
                before = self.store.path.read_bytes()
                owner, effects = self.owner(331120, target=target)
                with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
                    owner._charge(effects)
                commit.assert_not_called()
                self.assertEqual(self.store.path.read_bytes(), before)
                self.assertNotIn('6630', self.store.state.achievements.get('counters', {}))

    def test_cooldown_rejects_before_any_achievement_write(self):
        owner, effects = self.owner(20162756)
        owner.host.cooldowns[effects.skill] = 12
        before = self.store.path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'cooldown'):
            owner._charge(effects)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertNotIn('6632', self.store.state.achievements.get('counters', {}))


if __name__ == '__main__':
    unittest.main()
