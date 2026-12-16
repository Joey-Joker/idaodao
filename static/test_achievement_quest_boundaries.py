from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_progress import Conditions, quest_completion_counts
from achievement_state import ensure
import native_purchase_store as purchase
from native_purchase_store import (FamilySavePending, PurchaseStore, State,
                                   commit_family_saves, purchase_save_guard)
from role_appearance_store import store_path
import story_opening as story


ACTOR = (1 << 48) | 74
NOW = 1900000000


class QuestAchievementBoundaryTests(unittest.TestCase):
    def checkpoint(self, quest, career, *, bits=0, late_pool=False):
        path = story.story_path(quest, career, late_pool=late_pool)
        progress = dict(quest=quest, since=NOW, bits=bits, receipt=[
            f"{'a' * 32}.{qid:064x}"
            for qid in path[:path.index(quest)] if qid in story.PAID])
        if str(quest) in story.SHARED_STAGES:
            progress['route'] = career
        if late_pool:
            progress['late_pool'] = True
        story.validate(progress)
        return progress

    def legacy(self, quest, career=1, *, bits=0, late_pool=False, counters=None):
        temporary = TemporaryDirectory(prefix='achievement_quest_boundary_')
        self.addCleanup(temporary.cleanup)
        path = store_path(Path(temporary.name), ACTOR)
        store = PurchaseStore(path, ACTOR, {}, wall_clock=lambda: NOW)
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        state.story_opening = self.checkpoint(quest, career, bits=bits, late_pool=late_pool)
        ensure(state)['login_days'] = 2
        if counters is not None:
            state.achievements['counters'] = dict(counters)
        document = json.loads(store._serialize(state))
        if late_pool:
            # 旧版没有此标志；冷加载必须从实际奖励回执恢复原来的任务顺序。
            del document['story_opening']['late_pool']
        path.write_bytes(json.dumps(document, ensure_ascii=False).encode('utf8'))
        saved = path.read_bytes()
        loaded = self.cold(store)
        self.assertEqual(path.read_bytes(), saved)
        return loaded

    def cold(self, store):
        return PurchaseStore(store.path, ACTOR, {}, wall_clock=lambda: NOW)

    def conditions(self, state, career):
        return Conditions(state, dict(actor_id=ACTOR, career=career, level=150, model='00000000'))

    def test_qinglong_pool_old_order_is_restored_without_delivering_current_objective(self):
        for quest, bits in ((9527, 0), (9015, 0), (9015, 1541)):
            for late_pool in (False, True):
                with self.subTest(quest=quest, bits=bits, late_pool=late_pool):
                    store = self.legacy(quest, bits=bits, late_pool=late_pool)
                    progress = store.state.story_opening
                    self.assertEqual(progress.get('late_pool', False), late_pool)
                    saved = store.path.read_bytes()
                    before = deepcopy(store.state)
                    status = story.quest_status(progress, 150, NOW)
                    self.assertIn(quest, status['accepted'])
                    self.assertNotIn(quest, status['committed'])
                    self.assertEqual(9015 in status['committed'], quest == 9527 and not late_pool)
                    self.assertEqual(9014 in status['committed'], quest == 9015 and late_pool)
                    conditions = self.conditions(store.state, 1)
                    self.assertEqual(conditions.value(catalog()['requirements']['401']), 1)
                    self.assertEqual(conditions.value(catalog()['requirements']['148']), 0)
                    self.assertEqual(conditions.value(catalog()['requirements']['162']), 0)
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    store._commit(deepcopy(store.state))
                    loaded = self.cold(store)
                    self.assertEqual(loaded.state.story_opening.get('late_pool', False), late_pool)
                    self.assertEqual(loaded.state.achievements['counters']['401'], 1)
                    self.assertNotIn('148', loaded.state.achievements['counters'])
                    self.assertNotIn('162', loaded.state.achievements['counters'])

    def test_done_school_objective_counts_only_after_delivered_checkpoint_is_committed(self):
        for bits in (0, 1):
            with self.subTest(bits=bits):
                store = self.legacy(1928, 2, bits=bits)
                row = catalog()['definitions']['672']
                self.assertEqual(row['terms'], ((148, 1),))
                self.assertEqual(catalog()['requirements']['148']['iAchvReqParam1'], 1928)
                held, committed = story.rows(store.state.story_opening, 150, NOW)
                current = next(quest for quest in held if quest.quest_id == 1928)
                self.assertEqual(current.counters[0], bits)
                self.assertNotIn(1928, committed)
                store._commit(deepcopy(store.state))
                loaded = self.cold(store)
                conditions = self.conditions(loaded.state, 2)
                self.assertEqual(conditions.value(catalog()['requirements']['148']), 0)
                self.assertFalse(conditions.eligible(row, NOW))
                proposed = deepcopy(loaded.state)
                proposed.story_opening = self.checkpoint(1929, 2)
                loaded._commit(proposed)
                restored = self.cold(loaded)
                self.assertEqual(restored.state.achievements['counters']['148'], 1)
                self.assertTrue(self.conditions(restored.state, 2).eligible(row, NOW))

    def test_school_checkpoints_neither_restore_other_school_nor_bypass_career_gate(self):
        for career, quest, own, other, achievement in ((1, 3628, 401, 148, 673),
                                                     (2, 1929, 148, 401, 672)):
            with self.subTest(career=career):
                store = self.legacy(quest, career)
                own_req = catalog()['requirements'][str(own)]
                other_req = catalog()['requirements'][str(other)]
                row = catalog()['definitions'][str(achievement)]
                conditions = self.conditions(store.state, career)
                self.assertEqual(conditions.value(own_req), 1)
                self.assertEqual(conditions.value(other_req), 0)
                self.assertTrue(conditions.eligible(row, NOW))
                other_career = 2 if career == 1 else 1
                self.assertFalse(self.conditions(store.state, other_career).eligible(row, NOW))
                proposed = deepcopy(store.state)
                proposed.story_opening = {}
                store._commit(proposed)
                loaded = self.cold(store)
                self.assertEqual(loaded.state.achievements['counters'][str(own)], 1)
                self.assertNotIn(str(other), loaded.state.achievements['counters'])
                self.assertFalse(self.conditions(loaded.state, other_career).eligible(row, NOW))

    def test_one_saved_daily_completion_is_not_inflated_by_story_restoration_or_replay(self):
        cases = ((2439, 2728, 57050, 5), (2442, 2739, 50692, 3),
                 (17017, 3884, 50857, 7), (17023, 4001, 32154, 7))
        store = self.legacy(3628, counters={str(rid): 1 for _, rid, _, _ in cases})
        recovered = quest_completion_counts(store.state)
        self.assertEqual(recovered['401'], 1)
        for achievement, rid, quest, target in cases:
            self.assertEqual(catalog()['requirements'][str(rid)]['iAchvReqParam1'], quest)
            self.assertEqual(catalog()['definitions'][str(achievement)]['terms'], ((rid, target),))
            self.assertNotIn(str(rid), recovered)
        for progress in (deepcopy(store.state.story_opening), {}, {}):
            proposed = deepcopy(store.state)
            proposed.story_opening = progress
            store._commit(proposed)
            store = self.cold(store)
            conditions = self.conditions(store.state, 1)
            self.assertEqual(conditions.value(catalog()['requirements']['401']), 1)
            for achievement, rid, _, target in cases:
                with self.subTest(achievement=achievement, has_story=bool(progress)):
                    self.assertEqual(conditions.value(catalog()['requirements'][str(rid)]), 1)
                    self.assertTrue(conditions.term(rid, 1))
                    self.assertFalse(conditions.term(rid, target))
                    self.assertFalse(conditions.eligible(catalog()['definitions'][str(achievement)], NOW))

    def test_durable_family_txn_restores_quest_floor_after_role_write_failure_and_replay(self):
        store = self.legacy(3628)
        peer = self.cold(store)
        saved = store.path.read_bytes()
        journal = store.path.parent / purchase._FAMILY_JOURNAL
        replace_bytes = purchase._replace_purchase_bytes

        def fail_role_write(path, data):
            if path == store.path:
                raise OSError('quest role file failed after txn commit')
            replace_bytes(path, data)

        with purchase_save_guard, patch('native_purchase_store._replace_purchase_bytes',
                                        side_effect=fail_role_write):
            with self.assertRaises(FamilySavePending):
                commit_family_saves(store.path.parent, [(store, store.state)])
        durable = journal.read_bytes()
        self.assertEqual(store.path.read_bytes(), saved)
        for live in (store, peer):
            self.assertEqual(live.state.achievements['counters']['401'], 1)
        loaded = self.cold(store)
        self.assertFalse(journal.exists())
        self.assertEqual(loaded.state.achievements['counters']['401'], 1)
        self.assertTrue(self.conditions(loaded.state, 1).eligible(catalog()['definitions']['673'], NOW))
        committed = loaded.path.read_bytes()
        self.assertNotEqual(committed, saved)
        journal.write_bytes(durable)
        replayed = self.cold(loaded)
        self.assertFalse(journal.exists())
        self.assertEqual(replayed.path.read_bytes(), committed)
        self.assertEqual(replayed.state.achievements['counters']['401'], 1)
        replayed._commit(deepcopy(replayed.state))
        self.assertEqual(replayed.path.read_bytes(), committed)


if __name__ == '__main__':
    unittest.main()
