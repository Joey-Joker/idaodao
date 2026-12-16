"""关注地皮的原编解码、隔离持久化和失败重试。"""
from copy import deepcopy
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_directory as directory
import housing_villa_protocol as wire
from housing_furniture import HousingFurniture
from native_purchase_store import PurchaseError, PurchaseStore, _replace_purchase_bytes
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU, STREAM
from static.mall.test_housing_placement_protocol import request


class VillaAttentionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.actor = 0x10000034fa031
        self.now = 1795840000
        self.store = PurchaseStore(store_path(self.root, self.actor), self.actor, {}, wall_clock=lambda: self.now)
        self.housing = HousingFurniture.__new__(HousingFurniture)
        self.housing.store = self.store
        self.housing.mall = SimpleNamespace(emit=lambda *args, **kwargs: None)
        self.lands = list(catalog.local_lands())

    def call(self, mid, value):
        body = struct.pack('>i' if mid == wire.ATTENTION_QUERY else '>Q', value)
        packet, = self.housing.handle_request(mid, request(mid, body, actor=self.actor))
        cpu = CPU(packet[12:])
        cpu.reg.update(rdx=int.from_bytes(packet[4:8], 'big'), r8=STREAM, r9=1)
        self.assertEqual(cpu.run(0x3bac610), (0, len(packet)-12))
        return packet

    def test_add_remove_replay_and_native_decoder(self):
        land = self.lands[0]
        for mid, reply in ((wire.ATTENTION_ADD, wire.ATTENTION_ADD_REPLY),
                           (wire.ATTENTION_REMOVE, wire.ATTENTION_REMOVE_REPLY)):
            packet = self.call(mid, land)
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), reply)
            self.assertEqual(struct.unpack_from('>Qi', packet, 12), (land, 0))
            saved = (self.root / auction.WORLD_FILE).read_bytes()
            self.call(mid, land)
            self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), saved)
        self.assertEqual(auction.world_state(self.store)['attentions'], {})

    def test_queries_page_at_fifteen_and_survive_restart_without_cross_actor_flags(self):
        for land in self.lands[:16]:
            self.call(wire.ATTENTION_ADD, land)
        first = self.call(wire.ATTENTION_QUERY, 1)
        second = self.call(wire.ATTENTION_QUERY, 2)
        empty = self.call(wire.ATTENTION_QUERY, 3)
        self.assertEqual(struct.unpack_from('>3i', first, 12), (16, 1, 15))
        self.assertEqual(struct.unpack_from('>3iQ', second, 12), (16, 2, 1, self.lands[15]))
        self.assertEqual(second[24+52], 1)
        self.assertEqual(struct.unpack_from('>3i', empty, 12), (16, 3, 0))
        reopened = PurchaseStore(self.store.path, self.actor, {}, wall_clock=lambda: self.now)
        state = auction.world_state(reopened)
        self.assertEqual(state['attentions'][str(self.actor)], self.lands[:16])
        self.assertEqual(directory.land_row(state, self.lands[0], self.now, self.actor)[52], 1)
        self.assertEqual(directory.land_row(state, self.lands[0], self.now, self.actor+1)[52], 0)

    def test_list_uses_current_price_owner_and_transfer_status(self):
        land = self.lands[0]
        self.call(wire.ATTENTION_ADD, land)
        state = auction.world_state(self.store)
        begin = state['epoch'] + catalog.bid_terms()['iShowTime']*60
        state['lots'][str(land)] = [self.actor+1, 500_000, begin, begin+catalog.bid_terms()['iFreeBidTime']*60, True]
        state['transfers'][str(land)] = [self.actor+1, 550_000, '', self.now]
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        packet = self.call(wire.ATTENTION_QUERY, 1)
        self.assertEqual(packet[24:], directory.land_row(state, land, self.now, self.actor))
        self.assertEqual(struct.unpack_from('>Q', packet, 32)[0], self.actor+1)
        self.assertEqual(struct.unpack_from('>i', packet, 24+32)[0], 5)

    def test_failed_save_and_invalid_requests_preserve_the_saved_list(self):
        self.call(wire.ATTENTION_ADD, self.lands[0])
        before = (self.root / auction.WORLD_FILE).read_bytes()
        with patch('housing_villa_attention._replace_purchase_bytes', side_effect=OSError('isolated attention save failure')):
            packet = self.call(wire.ATTENTION_REMOVE, self.lands[0])
        self.assertEqual(struct.unpack_from('>Qi', packet, 12), (self.lands[0], auction.SAVE_FAILED))
        for mid, body, actor in ((wire.ATTENTION_ADD, bytes(7), self.actor),
                                 (wire.ATTENTION_REMOVE, bytes(9), self.actor),
                                 (wire.ATTENTION_QUERY, bytes(4), self.actor),
                                 (wire.ATTENTION_ADD, struct.pack('>Q', self.lands[0]), self.actor+1)):
            self.assertEqual(self.housing.handle_request(mid, request(mid, body, actor=actor)), [])
        invalid = self.call(wire.ATTENTION_ADD, 1)
        self.assertEqual(struct.unpack_from('>Qi', invalid, 12), (1, auction.LAND_NOT_FOUND))
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), before)
        self.call(wire.ATTENTION_REMOVE, self.lands[0])
        self.assertEqual(auction.world_state(self.store)['attentions'], {})

    def test_legacy_ledger_migration_and_invalid_attention_records(self):
        state = auction.world_state(self.store, open_today=True)
        state.pop('attentions')
        _replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        migrated = auction.world_state(self.store)
        self.assertEqual(migrated['attentions'], {})
        for key, lands in ((str(self.actor), [self.lands[0]]*2), ('01', [self.lands[0]]),
                           (str(self.actor), [1]), (str(self.actor), [])):
            proposed = deepcopy(migrated)
            proposed['attentions'] = {key: lands}
            with self.assertRaises(PurchaseError):
                auction.encode_world(proposed)


if __name__ == '__main__':
    unittest.main()
