"""原生返场60货架：价格、限购、绑定、重送和失败事务。"""
import copy
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fashion_encore_shop import EncoreShop
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_items import NormalItem

ACTOR = 281475032260659


def packet(action, body, sequence=1):
    return struct.pack('>IIIIQI', 29+len(body), 0x37de, 0, sequence, ACTOR, 0x37de) + bytes([action]) + body


class Mall:
    def __init__(self, store):
        self.store = store
        self.actor = store.actor

    def snapshot_packets(self):
        return []

    def _restore(self):
        pass


class Shops(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'save.json'
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
            initial_items=[NormalItem(3000780, 100, 5000, 0, flags=1)], initial_wallets={'points': 5000})
        self.shop = EncoreShop(Mall(self.store), 'b'*32, lambda *a, **kw: None)

    def tearDown(self):
        self.temp.cleanup()

    def open(self):
        return self.shop.handle_request(0x37de, packet(9, struct.pack('>iI', 1, 4415)))

    def buy(self, shelf, count=1, sequence=2):
        return self.shop.handle_request(0x37de, packet(2, struct.pack('>QIiI', 0, 4415, shelf, count), sequence))

    def amount(self, item_id):
        return sum(i.count if isinstance(i, NormalItem) else 1 for i in self.store.state.items if i.template_id == item_id)

    def test_all_sixty_original_shelves(self):
        self.assertEqual(len(self.shop.stocks(4415)), 60)
        original = copy.deepcopy(self.store.state)
        for index, (key, row) in enumerate(self.shop.catalog['shelves'].items()):
            with self.subTest(shelf=key):
                self.store.state = copy.deepcopy(original)
                self.open()
                self.buy(int(key), sequence=index+2)
                self.assertEqual(self.amount(row['item_id']), row['quantity_per_unit'])
                self.assertEqual(self.amount(3000780), 5000-row['costs'][0]['cost_param1'])
                self.assertEqual(self.store.state.wallets['points'], 5000)
                self.assertEqual(next(i.flags for i in self.store.state.items if i.template_id == row['item_id']), 1)

    def test_permanent_limit_replay_and_reload(self):
        self.open()
        self.buy(50009)
        saved = self.path.read_bytes()
        self.buy(50009)
        self.assertEqual(saved, self.path.read_bytes())
        self.buy(50009, sequence=3)
        self.assertEqual(saved, self.path.read_bytes())
        self.assertEqual(self.shop.counts(self.store.wall_clock())[50009], 1)
        reloaded = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(reloaded.state.receipts, self.store.state.receipts)
        self.assertEqual(self.amount(3000780), 4970)

    def test_personal_limit_query_uses_durable_counts(self):
        self.open()
        self.buy(50009)
        reply = self.shop.handle_request(0x37de, packet(7, struct.pack('>i', 5086)))[0]
        rows = {r[0]: r[1:] for r in struct.iter_unpack('>iIiii', reply[17:])}
        self.assertEqual(len(rows), 60)
        self.assertEqual(rows[50009], (1, 0, 0, 1))

    def test_closed_shop_save_failure_and_missing_currency_do_not_grant(self):
        self.store._commit(self.store.state)
        saved = self.path.read_bytes()
        self.buy(50009)
        self.assertEqual(saved, self.path.read_bytes())
        self.open()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('test disk error')):
            self.buy(50009, sequence=3)
        self.assertEqual(saved, self.path.read_bytes())
        self.store.state.items = []
        self.store._commit(self.store.state)
        saved = self.path.read_bytes()
        self.buy(50009, sequence=4)
        self.assertEqual(saved, self.path.read_bytes())


if __name__ == '__main__':
    unittest.main()
