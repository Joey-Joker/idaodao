from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from threading import RLock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_state import initial as initial_achievements
import child_fashion
import child_protocol
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore


class ChildFashionProgressTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'child-fashion.json'
        self.policies = {6200001: ItemPolicy('normal', 2)}
        self.store = PurchaseStore(self.path, 73, self.policies, wall_clock=lambda: 1000)
        self.requirement = catalog()['requirements']['2652']
        self.role = dict(career=5, level=150)

    def value(self, store=None):
        return Conditions((store or self.store).state, self.role).value(self.requirement)

    def legacy(self, owned, counter=None):
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned.update(owned)
        self.store._commit(proposed)
        document = json.loads(self.path.read_bytes())
        document.pop('achievements', None)
        if counter is not None:
            document['achievements'] = initial_achievements()
            document['achievements']['counters']['2652'] = counter
        self.path.write_text(json.dumps(document), encoding='utf8')
        self.store = PurchaseStore(self.path, 73, self.policies, wall_clock=lambda: 1000)

    def cold(self):
        return PurchaseStore(self.path, 73, self.policies, wall_clock=lambda: 1000)

    def service(self):
        mall = SimpleNamespace(store=self.store, _restore=lambda: None, snapshot_packets=lambda: [])
        return SimpleNamespace(mall=mall, lock=RLock(), actor=73, _current_save=lambda: None,
                               initial=lambda: child_protocol.build_full(child_fashion.project(self.store.state, 1000)),
                               emit=lambda *args, **kwargs: None)

    def collection(self, service, source, token):
        packets = child_fashion.handle(service, child_protocol.FASHION_COLLECT_REQ,
                                      dict(container=source.container, position=source.position), token)
        reply = next(packet for packet in packets
                     if int.from_bytes(packet[4:8], 'big') == child_protocol.FASHION_COLLECT_RSP)
        return struct.unpack_from('>ii', reply, 12)

    def test_original_requirement_recovers_only_permanent_child_fashions(self):
        self.assertEqual((self.requirement['eAchvReqType'], self.requirement['strDesc']),
                         (270, '收集师妹时装'))
        self.assertEqual(tuple(catalog()['definitions']['7306']['terms']), ((2652, 1),))
        self.legacy({3801: 0, 3802: 2000, 3803: 999, 5102: 0})
        self.assertEqual(self.value(), 1)
        self.assertTrue(Conditions(self.store.state, self.role).eligible(catalog()['definitions']['7306'], 1000))
        self.assertEqual(self.value(self.cold()), 1)

    def test_legacy_permanent_count_is_persisted_by_successful_commit(self):
        self.legacy({3801: 0, 3802: 0, 3803: 2000, 5102: 0})
        self.store._commit(deepcopy(self.store.state))
        self.assertEqual(self.store.state.achievements.get('counters', {}).get('2652'), 2)
        self.assertEqual(self.value(self.cold()), 2)

    def test_legacy_collection_is_preserved_before_consumption_or_expiry(self):
        for counter in (None, 1, 5):
            for owned in ({}, {3801: 999, 3802: 2000}):
                with self.subTest(counter=counter, owned=owned):
                    self.legacy({3801: 0, 3802: 0}, counter)
                    proposed = deepcopy(self.store.state)
                    proposed.fashion_owned = dict(owned)
                    self.store._commit(proposed)
                    self.assertEqual(self.value(), max(counter or 0, 2))
                    self.assertEqual(self.value(self.cold()), max(counter or 0, 2))

    def test_new_collection_adds_to_recovered_history_once(self):
        self.legacy({3801: 0, 3802: 0, 3803: 999, 5102: 0})
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned[3803] = 0
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('child fashion save failed')):
            with self.assertRaisesRegex(OSError, 'child fashion save failed'):
                self.store._commit(proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(), 2)
        self.assertNotIn('2652', proposed.achievements.get('counters', {}))
        self.store._commit(proposed)
        self.assertEqual(self.value(), 3)
        self.assertEqual(self.store.state.achievements.get('counters', {}).get('2652'), 3)
        saved = self.path.read_bytes()
        self.store._commit(proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(self.cold()), 3)

    def test_existing_higher_history_survives_new_collection_and_removal(self):
        self.legacy({3801: 0, 3802: 2000}, 5)
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned[3802] = 0
        self.store._commit(proposed)
        self.assertEqual(self.value(), 6)
        saved = self.path.read_bytes()
        self.store._commit(proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned.clear()
        self.store._commit(proposed)
        self.assertEqual(self.value(self.cold()), 6)

    def test_temporary_collection_expiry_and_nonchild_do_not_advance_counter(self):
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned.update({3801: 2000, 3802: 999, 5102: 0})
        self.store._commit(proposed)
        self.assertEqual(self.value(), 0)
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned.clear()
        self.store._commit(proposed)
        self.assertEqual(self.value(self.cold()), 0)

    def test_child_collection_commits_consumption_and_replays_once(self):
        proposed = deepcopy(self.store.state)
        proposed.items.append(NormalItem(6200001, 100, 2, 0))
        self.store._commit(proposed)
        source = next(item for item in self.store.state.items if item.template_id == 6200001)
        service = self.service()
        self.assertEqual(self.collection(service, source, b'child-fashion-success'), (0, 3801))
        self.assertEqual(self.store.state.fashion_owned[3801], 0)
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 6200001), 1)
        self.assertEqual(self.value(), 1)
        saved = self.path.read_bytes()
        self.assertEqual(self.collection(service, source, b'child-fashion-success'), (0, 3801))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertNotEqual(self.collection(service, source, b'child-fashion-duplicate')[0], 0)
        self.assertEqual(self.path.read_bytes(), saved)
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned.clear()
        self.store._commit(proposed)
        saved = self.path.read_bytes()
        self.assertEqual(self.collection(service, source, b'child-fashion-success'), (0, 3801))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertNotIn(3801, self.store.state.fashion_owned)
        self.assertEqual(self.value(self.cold()), 1)

    def test_child_collection_write_failure_keeps_item_and_history(self):
        proposed = deepcopy(self.store.state)
        proposed.items.append(NormalItem(6200001, 100, 1, 0))
        self.store._commit(proposed)
        source = next(item for item in self.store.state.items if item.template_id == 6200001)
        service = self.service()
        saved = self.path.read_bytes()
        before = deepcopy(self.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('child fashion save failed')):
            self.assertNotEqual(self.collection(service, source, b'child-fashion-failure')[0], 0)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.collection(service, source, b'child-fashion-failure'), (0, 3801))
        self.assertEqual(self.value(self.cold()), 1)

    def test_child_collection_rejects_timed_sources_without_consumption(self):
        proposed = deepcopy(self.store.state)
        proposed.items.append(NormalItem(6200001, 100, 1, 0))
        self.store._commit(proposed)
        original = next(item for item in self.store.state.items if item.template_id == 6200001)
        service = self.service()
        for timed in (dict(expire_time=2000), dict(expire_time=999), dict(expire_duration=3600)):
            with self.subTest(timed=timed):
                proposed = deepcopy(self.store.state)
                proposed.items = [replace(original, **timed)]
                self.store._commit(proposed)
                saved = self.path.read_bytes()
                self.assertNotEqual(self.collection(service, original, b'child-fashion-timed')[0], 0)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.value(), 0)

    def test_expired_ownership_can_be_collected_but_active_ownership_is_rejected(self):
        for expiry in (999, 2000):
            with self.subTest(expiry=expiry):
                self.legacy({3801: expiry})
                proposed = deepcopy(self.store.state)
                source = NormalItem(6200001, 100, 1, 0)
                proposed.items = [source]
                self.store._commit(proposed)
                saved = self.path.read_bytes()
                result, fid = self.collection(self.service(), source, f'child-fashion-{expiry}'.encode())
                if expiry == 999:
                    self.assertEqual((result, fid), (0, 3801))
                    self.assertEqual(self.store.state.fashion_owned[3801], 0)
                    self.assertFalse(self.store.state.items)
                    self.assertEqual(self.value(self.cold()), 1)
                else:
                    self.assertNotEqual(result, 0)
                    self.assertEqual(self.path.read_bytes(), saved)
                    self.assertEqual(self.value(self.cold()), 0)


if __name__ == '__main__':
    unittest.main()
