from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import housing_construction as construction
import housing_land_auction as auction
import housing_land_directory as directory
from native_purchase_store import PurchaseStore
from role_appearance_store import store_path


class HousingSettlementConsistencyTests(unittest.TestCase):
    def test_due_phase_and_completion_keep_same_tick_land_ownership_changes(self):
        for level, on_land in ((0, False), (4, False), (4, True)):
            with self.subTest(level=level, on_land=on_land), TemporaryDirectory() as temp:
                root, actor, now = Path(temp), 123, 1795250000
                store = PurchaseStore(store_path(root, actor), actor, {}, wall_clock=lambda: now)
                parcel = next(key for key, row in directory.parcels().items() if row == (10010, 0, 1))
                project = dict(rid=456, house=1003, level=level, started=now, speedup=0)
                if on_land:
                    project['land'] = parcel
                project['started'] -= construction.phase_seconds(project)
                draft = deepcopy(store.state)
                draft.legacy_house['active'] = project
                store._commit(draft)
                price, _, duration = auction.terms()[0][parcel]
                estate = dict(epoch=now-180000, lots={
                    str(parcel): [actor, price, now-duration, now, False]}, refunds={}, houses={})
                (root/auction.WORLD_FILE).write_bytes(auction.encode_world(estate))
                events = []
                mall = SimpleNamespace(store=store, emit=lambda *args, **kwargs: events.append((args, kwargs)))

                packets = construction.poll(mall)

                self.assertTrue(packets)
                self.assertEqual(events, [])
                self.assertEqual(store.state.achievements['counters']['6650'], 1)
                estate = auction.world_state(store)
                self.assertTrue(estate['lots'][str(parcel)][4])
                if level == 0:
                    self.assertEqual(store.state.legacy_house['active']['level'], 1)
                else:
                    self.assertIsNone(store.state.legacy_house['active'])
                    self.assertEqual(len(store.state.legacy_house['mail']), int(not on_land))
                    self.assertEqual(str(parcel) in estate['houses'], on_land)
                loaded = PurchaseStore(store.path, actor, {}, wall_clock=lambda: now)
                self.assertEqual(loaded.state.legacy_house, store.state.legacy_house)
                self.assertEqual(loaded.state.achievements['counters']['6650'], 1)
                self.assertEqual(construction.poll(mall), [])


if __name__ == '__main__':
    unittest.main()
