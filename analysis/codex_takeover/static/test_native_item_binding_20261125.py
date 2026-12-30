from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_gameplay
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore

ACTOR = 0x10000034FA031


class NativeItemBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def check_use(self, flags, count):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(native_gameplay, 'HERE', Path(directory)):
                items = native_gameplay.Items(ACTOR, lambda *a, **k: None)
                mall = Mall(items, 'five-agents-binding', lambda *a, **k: None,
                            catalog=self.catalog)
                state = deepcopy(mall.store.state)
                source = next(i for i in state.items if i.position == 0)
                state.items[state.items.index(source)] = replace(source, flags=flags, count=count)
                state.powers[0] = (100, 280)
                mall.store._commit(state)
                mall._restore()
                body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77)
                request = struct.pack('>IIQQI', 28 + len(body), 0x3e80, 1, ACTOR, 0x3e80) + body
                packets = items.handle_request(0x3e80, request)
                used = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e84)
                self.assertEqual(struct.unpack_from('>iiB', used, 12), (source.template_id, 1, flags))
                result = packets[-1]
                self.assertEqual(struct.unpack_from('>BiIi', result, 12), (3, 0, source.template_id, 77))
                loaded = PurchaseStore(mall.store.path, ACTOR, self.catalog.policies,
                                       mono_clock=mall.store.mono_clock).state
                self.assertEqual(loaded.powers[0], (280, 280))
                remaining = next((i for i in loaded.items if i.guid == source.guid), None)
                if count == 1:
                    self.assertIsNone(remaining)
                else:
                    self.assertEqual((remaining.count, remaining.flags), (count - 1, flags))
                self.assertGreater(loaded.ready_at[source.template_id], mall.store.mono_clock())

    def test_bound_restore_notification_and_saved_consumption(self):
        for count in (1, 2):
            with self.subTest(count=count):
                self.check_use(1, count)

    def test_unbound_restore_notification_and_saved_consumption(self):
        for count in (1, 2):
            with self.subTest(count=count):
                self.check_use(0, count)


if __name__ == '__main__':
    unittest.main()
