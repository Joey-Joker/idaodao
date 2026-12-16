"""拜访成就只在成功 NPC 对话后累计并持久化。"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_catalog import event_requirements
from identity_core import initial_core
from native_achievements import Achievements
from native_purchase_store import PurchaseStore
import native_inventory_store


def service_for(path, actor, identity):
    store = PurchaseStore(path, actor, {}, wall_clock=lambda: 1000)
    draft = deepcopy(store.state)
    draft.identity['core'] = initial_core(50, 0, 1000)
    draft.identity['core']['identities'] = [dict(identity_index=1, identity_id=identity,
                                                identity_state=2, level=0, consume_exp=0, talents=[])]
    store._commit(draft)
    events = []
    service = Achievements(SimpleNamespace(active=[None, None, SimpleNamespace(store=store)]),
                           lambda *args, **kwargs: events.append((args, kwargs)))
    return store, service, events


class AchievementVisitTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(TemporaryDirectory())
        self.identity_requirement = next(row for row in event_requirements()[31]
                                         if (row['iAchvReqParam2'], row['iAchvReqParam3']) == (2, 1)
                                         and row['iAchvReqParam1'] not in
                                         {item['iAchvReqParam1'] for item in event_requirements()[29]})
        self.identity_template = self.identity_requirement['iAchvReqParam1']

    def test_identity_visit_requires_a_learned_original_identity_and_survives_reload(self):
        rid = str(self.identity_requirement['dwAchvReqId'])
        for actor, identity in ((73, 1), (74, 2)):
            with self.subTest(identity=identity):
                store, service, _ = service_for(Path(self.root) / f'{actor}.json', actor, 3)
                point = dict(template_id=self.identity_template)
                self.assertEqual(service.observe_talk(point), [])
                self.assertNotIn(rid, store.state.achievements.get('counters', {}))

                draft = deepcopy(store.state)
                draft.identity['core']['identities'][0]['identity_id'] = identity
                store._commit(draft)
                self.assertEqual(service.observe_talk(point), [])
                self.assertEqual(store.state.achievements['counters'][rid], 1)
                cold = PurchaseStore(store.path, actor, {})
                self.assertEqual(cold.state.achievements['counters'][rid], 1)

    def test_special_npc_visit_is_identity_independent_and_deduplicated(self):
        requirement = event_requirements()[29][0]
        store, service, _ = service_for(Path(self.root) / 'heart.json', 73, 3)
        point = dict(template_id=requirement['iAchvReqParam1'])
        self.assertEqual(service.observe_talk(point), [])
        rid = str(requirement['dwAchvReqId'])
        self.assertEqual(store.state.achievements['counters'][rid], 1)
        saved = store.path.read_bytes()
        self.assertEqual(service.observe_talk(point), [])
        self.assertEqual(store.path.read_bytes(), saved)

    def test_failed_visit_save_can_retry_without_losing_or_duplicating_progress(self):
        requirement = self.identity_requirement
        store, service, events = service_for(Path(self.root) / 'retry.json', 73, 2)
        point = dict(template_id=requirement['iAchvReqParam1'])
        rid = str(requirement['dwAchvReqId'])
        before = store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('disk failed')):
            packets = service.observe_talk(point)
        self.assertEqual(len(packets), 1)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertNotIn(rid, store.state.achievements.get('counters', {}))
        self.assertEqual(events[0][0][0], 'achievement_talk_save_failed')

        self.assertEqual(service.observe_talk(point), [])
        saved = store.path.read_bytes()
        self.assertEqual(store.state.achievements['counters'][rid], 1)
        self.assertEqual(service.observe_talk(point), [])
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(store.path, 73, {}).state.achievements['counters'][rid], 1)


if __name__ == '__main__':
    unittest.main()
