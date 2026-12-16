"""Read-only audit for condition 410 (同心人拥有共建的别业)."""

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
from achievement_state import ensure
from native_purchase_store import (
    PurchaseStore, _replace_purchase_bytes, purchase_save_guard, transaction_lock,
)
from role_appearance_store import store_path


class AchievementCondition410AuditTests(unittest.TestCase):
    def test_original_condition_has_one_exact_achievement_reference(self):
        requirements = [row for row in catalog()['requirements'].values()
                        if row['eAchvReqType'] == 410]
        self.assertEqual(
            [(row['dwAchvReqId'], row['iAchvReqParam1'], row['iAchvReqParam2'],
              row['iAchvReqParam3'], row['eCountType'], row['strDesc']) for row in requirements],
            [(6628, 0, 0, 0, 2, '同心人拥有共建的别业')],
        )
        refs = [
            (row['dwAchvId'], row['strAchvName'], slot, row[slot])
            for row in catalog()['definitions'].values()
            for slot in (f'dwAchvReqId{i}' for i in range(1, 17))
            if row[slot] == 6628
        ]
        self.assertEqual(refs, [(7763, '共建桃源', 'dwAchvReqId1', 6628)])

    def test_tongxin_relation_does_not_substitute_for_shared_villa_receipt(self):
        requirement = catalog()['requirements']['6628']
        with TemporaryDirectory() as root:
            store = PurchaseStore(store_path(Path(root), 1), 1, {})
            store._commit(deepcopy(store.state))
            draft = deepcopy(store.state)
            draft.social['tongxin'] = dict(partner=2, id=91, created_at=1)
            store._commit(draft)

            self.assertIsNone(Conditions(store.state, {}).value(requirement))
            self.assertFalse(Conditions(store.state, dict(career=5, level=150)).eligible(
                catalog()['definitions']['7763'], 1))

            explicit = deepcopy(store.state)
            ensure(explicit)['counters']['6628'] = 1
            store._commit(explicit)
            cold = PurchaseStore(store.path, store.actor, {})
            self.assertEqual(Conditions(cold.state, {}).value(requirement), 1)

    def test_land_house_completion_persists_owner_but_no_common_builder(self):
        import housing_construction as construction
        import housing_land_auction as auction
        from housing_deed_placement import HOUSE_SIZE
        from housing_land_directory import parcels

        actor = 73
        with TemporaryDirectory() as root:
            store = PurchaseStore(store_path(Path(root), actor), actor, {})
            draft = deepcopy(store.state)
            draft.social['tongxin'] = dict(partner=actor + 1, id=91, created_at=1)
            store._commit(draft)
            peer = PurchaseStore(store_path(Path(root), actor + 1), actor + 1, {})
            peer_draft = deepcopy(peer.state)
            peer_draft.social['tongxin'] = dict(partner=actor, id=91, created_at=1)
            peer._commit(peer_draft)
            terms = auction.terms()[0]
            land = next(parcel for parcel in terms if parcels()[parcel][2] == 1)
            minimum, delay, duration = terms[land]
            template = next(tid for tid, row in construction.rows().items()
                            if HOUSE_SIZE[row['house_kind']] == parcels()[land][2])
            epoch = 1
            begin = epoch + delay
            estate = dict(
                epoch=epoch,
                lots={str(land): [actor, minimum, begin, begin + duration, True]},
                refunds={},
                houses={},
            )
            _replace_purchase_bytes(Path(root) / auction.WORLD_FILE, auction.encode_world(estate))

            rid = (0x6C << 56) + 1
            project = dict(rid=rid, house=template, level=construction.PHASES,
                           started=0, speedup=0, land=land)
            proposed = deepcopy(store.state)
            mall = SimpleNamespace(store=store)
            with patch('housing_construction._actor_house_list', return_value=bytes(4)), \
                    patch('housing_legacy_scene.placement_packets', return_value=[]):
                with transaction_lock(store), purchase_save_guard:
                    construction._finish_on_land(mall, proposed, estate, project, 6, None, None)

            world = auction.world_state(store)
            self.assertEqual(world['lots'][str(land)][0], actor)
            self.assertEqual(world['houses'][str(land)], [rid, template, 6])
            self.assertEqual(store.state.achievements['counters']['1643'], 1)
            peer_before = peer.path.read_bytes()
            auction.world_state(peer)
            self.assertEqual(peer.path.read_bytes(), peer_before)
            requirement = catalog()['requirements']['6628']
            for current in (store, peer):
                cold = PurchaseStore(current.path, current.actor, {})
                self.assertIsNone(Conditions(cold.state, {}).value(requirement))
                self.assertFalse(Conditions(cold.state, dict(career=5, level=150)).eligible(
                    catalog()['definitions']['7763'], 1))

    def test_current_state_and_transaction_shapes_have_no_builder_identity(self):
        from housing_construction import new_project
        from native_purchase_store import State

        self.assertNotIn('villa', State.__dataclass_fields__)
        self.assertNotIn('villa_builder', State.__dataclass_fields__)
        self.assertNotIn('builder', State.__dataclass_fields__)
        self.assertNotIn('co_builders', State.__dataclass_fields__)

        with TemporaryDirectory() as root:
            store = PurchaseStore(store_path(Path(root), 1), 1, {})
            proposed = deepcopy(store.state)
            project = new_project(store, proposed, 1001, land=7)
            self.assertEqual(set(project), {'rid', 'house', 'level', 'started', 'speedup', 'land'})


if __name__ == '__main__':
    unittest.main()
