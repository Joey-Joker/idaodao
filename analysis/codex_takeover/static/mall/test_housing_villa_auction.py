"""别业真实临时存档、跨角色托管及原客户端解码验证。"""

from copy import deepcopy
from hashlib import sha256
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
import native_purchase_store as saves
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU, STREAM
from static.mall.test_housing_placement_protocol import request


def native(mid, payload):
    cpu = CPU(payload)
    cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
    return cpu.run(0x3BAC610)


class VillaAuctionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = [1795840000]
        self.events = []
        self.left = self.mall(0x10000034fa031)
        self.right = self.mall(0x10000034fa032)
        self.land, self.other = tuple(catalog.local_lands())[:2]

    def mall(self, actor):
        store = saves.PurchaseStore(store_path(self.root, actor), actor, {},
                                    initial_wallets={'silver': 10_000_000}, wall_clock=lambda: self.now[0])
        if store.persisted_sha256 is None:
            store._commit(deepcopy(store.state))
        return SimpleNamespace(store=store, actor=actor, emit=lambda *a, **kw: self.events.append((a, kw)),
                               role={'level':100}, money=lambda: b'wallet')

    def open(self):
        world = auction.world_state(self.left.store, open_today=True)
        self.now[0] += catalog.bid_terms()['iShowTime']*60
        return world

    def bid(self, mall, amount=500_000, land=None, level=100):
        return auction.bid(mall, self.land if land is None else land, amount, level=level)

    def test_bid_refund_settlement_and_reload_keep_currency_and_title(self):
        self.assertEqual(self.bid(self.left), auction.NOT_OPEN)
        self.assertFalse((self.root/auction.WORLD_FILE).exists())
        self.open()
        self.assertEqual(self.bid(self.left), 0)
        first_save = self.left.store.path.read_bytes()
        first_world = (self.root/auction.WORLD_FILE).read_bytes()
        self.assertEqual(self.bid(self.left), 0)
        self.assertEqual(self.left.store.path.read_bytes(), first_save)
        self.assertEqual((self.root/auction.WORLD_FILE).read_bytes(), first_world)
        self.assertEqual(self.bid(self.left, land=self.other), auction.BID_LIMIT)
        self.assertEqual(self.bid(self.right, 999_999), auction.PRICE_INCREMENT)
        self.assertEqual(self.bid(self.right, 1_000_000), 0)
        refund, = auction.refund_rows(self.left.store)
        self.assertEqual(refund['money_attachments'], ((0, 500_000),))
        self.assertEqual(list(auction.refund_rows(self.right.store)), [])
        mailbox = SimpleNamespace(store=self.left.store, mall=self.left, emit=self.left.emit, role={'name': '临时甲'})
        auction.update_refund(mailbox, refund, self.now[0], claim=True)
        after_claim = self.left.store.path.read_bytes()
        auction.update_refund(mailbox, refund, self.now[0], claim=True)
        self.assertEqual(self.left.store.path.read_bytes(), after_claim)
        self.assertEqual(self.left.store.state.wallets['silver'], 10_000_000)
        self.assertEqual(self.right.store.state.wallets['silver'], 9_000_000)
        self.assertEqual(auction.owned(self.right.store), {})
        end = auction.world_state(self.right.store)['lots'][str(self.land)][3]
        self.now[0] = end
        self.assertEqual(set(auction.owned(self.right.store)), {self.land})
        self.assertEqual(auction.owned(self.left.store), {})
        self.assertEqual(self.bid(self.right, land=self.other), auction.NOT_OPEN)
        self.now[0] += 600
        self.assertEqual(self.bid(self.right, land=self.other), auction.LAND_LIMIT)
        reopened = self.mall(self.right.actor)
        self.assertEqual(reopened.store.state.wallets['silver'], 9_000_000)
        self.assertEqual(auction.owned(reopened.store), auction.owned(self.right.store))
        packet = auction.owned_info(reopened.store)
        self.assertEqual(native(wire.OWNED_REPLY, packet[12:]), (0, len(packet)-12))
        self.assertEqual(struct.unpack_from('>iQiii', packet, 12), (0, self.right.actor, 0, 0, 1))
        self.assertEqual(struct.unpack_from('>QQ', packet, 36), (self.land, self.right.actor))

    def test_legacy_world_ledger_migrates_once(self):
        state = self.open()
        state.pop('rebates')
        path = self.root/auction.WORLD_FILE
        saves._replace_purchase_bytes(path, auction.encode_world(state))
        legacy = path.read_bytes()
        migrated = auction.world_state(self.left.store)
        self.assertEqual(migrated['rebates'], {})
        current = path.read_bytes()
        self.assertNotEqual(current, legacy)
        self.assertEqual(auction.world_state(self.left.store), migrated)
        self.assertEqual(path.read_bytes(), current)

    def test_first_release_line_rebate_waits_for_last_lot_and_is_claimable_once(self):
        self.open()
        line_lands = [rid for rid, address in catalog.local_lands().items() if address[0] == 0]
        self.assertEqual(self.bid(self.left, 500_000, line_lands[0]), 0)
        self.assertEqual(self.bid(self.right, 1_000_000, line_lands[1]), 0)
        third = self.mall(0x10000034fa033)
        base_close = auction.world_state(self.left.store)['lots'][str(line_lands[1])][3]
        self.now[0] = base_close - 1
        self.assertEqual(self.bid(third, 1_500_000, line_lands[1]), 0)
        self.now[0] = base_close
        state = auction.world_state(self.left.store)
        self.assertNotIn('0', state['rebates'])
        self.assertEqual(list(auction.refund_rows(self.left.store)), [])

        self.now[0] = base_close + 300
        state = auction.world_state(third.store)
        rebate = state['rebates']['0']
        self.assertEqual(rebate['pool'], 2_000_000)
        self.assertEqual({row[0]: row[1] for row in rebate['recipients']},
                         {self.left.actor: 500_000, third.actor: 500_000})
        left_mail, = [row for row in auction.refund_rows(self.left.store) if row['villa_rebate']]
        third_mail, = [row for row in auction.refund_rows(third.store) if row['villa_rebate']]
        self.assertEqual(left_mail['money_attachments'], ((0, 500_000),))
        self.assertEqual(third_mail['money_attachments'], ((0, 500_000),))
        world_before = (self.root/auction.WORLD_FILE).read_bytes()
        self.assertEqual(auction.world_state(self.left.store)['rebates']['0'], rebate)
        self.assertEqual((self.root/auction.WORLD_FILE).read_bytes(), world_before)

        mailbox = SimpleNamespace(store=self.left.store, mall=self.left, emit=self.left.emit,
                                  role={'name': '临时甲'})
        auction.update_refund(mailbox, left_mail, self.now[0], claim=True)
        claimed_save = self.left.store.path.read_bytes()
        self.assertEqual(self.left.store.state.wallets['silver'], 10_000_000)
        auction.update_refund(mailbox, left_mail, self.now[0], claim=True)
        self.assertEqual(self.left.store.path.read_bytes(), claimed_save)
        self.assertEqual(self.left.store.state.wallets['silver'], 10_000_000)

    def test_failed_save_before_journal_preserves_escrow_and_world(self):
        self.open()
        before = self.left.store.path.read_bytes()
        path = self.root/auction.WORLD_FILE
        original = path.read_bytes()
        replace = saves._replace_purchase_bytes

        def fail_journal(dst, raw):
            if dst.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated journal write failure')
            return replace(dst, raw)

        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_journal):
            self.assertEqual(self.bid(self.left), auction.SAVE_FAILED)
        self.assertEqual(self.left.store.path.read_bytes(), before)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.left.store.state.wallets['silver'], 10_000_000)

    def test_committed_journal_recovers_after_interrupted_world_write(self):
        self.open()
        replace = saves._replace_purchase_bytes
        path = self.root/auction.WORLD_FILE

        def fail_world(dst, raw):
            if dst == path:
                raise OSError('isolated post-commit failure')
            return replace(dst, raw)

        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_world):
            self.assertEqual(self.bid(self.left), 0)
            self.assertTrue((self.root/saves._FAMILY_JOURNAL).is_file())
        reopened = self.mall(self.left.actor)
        self.assertFalse((self.root/saves._FAMILY_JOURNAL).exists())
        self.assertEqual(reopened.store.state.wallets['silver'], 9_500_000)
        self.assertEqual(auction.world_state(reopened.store)['lots'][str(self.land)][0:2], [self.left.actor, 500_000])
        self.assertEqual(self.bid(reopened), 0)
        self.assertEqual(reopened.store.state.wallets['silver'], 9_500_000)

    def test_boundary_and_stale_save_rejections_do_not_change_world(self):
        world = auction.world_state(self.left.store, open_today=True)
        self.assertEqual(auction.view(world, self.land, self.now[0])[0], 'show')
        self.assertEqual(self.bid(self.left), auction.NOT_OPEN)
        self.now[0] += 600
        path = self.root/auction.WORLD_FILE
        initial = path.read_bytes()
        for amount, level, land, result in ((500_000, 75, self.land, auction.LEVEL_LOW),
                                           (499_999, 100, self.land, auction.PRICE_INCREMENT),
                                           (10_000_001, 100, self.land, auction.BAD_MONEY),
                                           (500_000, 100, 0, auction.LAND_NOT_FOUND)):
            self.assertEqual(self.bid(self.left, amount, land=land, level=level), result)
            self.assertEqual(path.read_bytes(), initial)
        stale = self.mall(self.left.actor)
        draft = deepcopy(self.left.store.state)
        draft.wallets['silver'] -= 1
        self.left.store._commit(draft)
        self.assertEqual(self.bid(stale), auction.SAVE_FAILED)
        self.assertEqual(path.read_bytes(), initial)

    def test_late_competing_bid_extends_deadline_once_and_never_exceeds_cap(self):
        self.open()
        self.assertEqual(self.bid(self.left), 0)
        state = auction.world_state(self.left.store)
        entry = state['lots'][str(self.land)]
        end = entry[3]
        self.now[0] = end-1
        self.assertEqual(self.bid(self.right, 1_000_000), 0)
        state = auction.world_state(self.left.store)
        self.assertEqual(state['lots'][str(self.land)][3], end+300)
        entry = state['lots'][str(self.land)]
        entry[3] = end+72*300
        saves._replace_purchase_bytes(self.root/auction.WORLD_FILE, auction.encode_world(state))
        self.now[0] = entry[3]-1
        self.assertEqual(self.bid(self.left, 1_500_000), 0)
        self.assertEqual(auction.world_state(self.left.store)['lots'][str(self.land)][3], end+72*300)

    def test_price_header_accepts_both_directions_and_sorts_before_paging(self):
        self.open()
        state = auction.world_state(self.left.store)
        lands = list(catalog.local_lands())
        for index, land in enumerate(lands[:16]):
            _, begin, end, _ = auction.view(state, land, self.now[0])
            state['lots'][str(land)] = [1000+index, (index+1)*500_000, begin, end, False]
        path = self.root/auction.WORLD_FILE
        saves._replace_purchase_bytes(path, auction.encode_world(state))
        saved = path.read_bytes()
        housing = SimpleNamespace(store=self.left.store, mall=self.left)
        orders = (lands, lands[16:]+lands[:16], list(reversed(lands[:16]))+lands[16:])
        for order, expected in enumerate(orders):
            for page in (1, 2, 9, 10):
                with self.subTest(order=order, page=page):
                    body = bytes(30)+struct.pack('>BBi', 0, order, page)
                    self.assertEqual(native(wire.BROWSE, body), (0, 36))
                    packet, = directory.handle(housing, wire.BROWSE, request(wire.BROWSE, body, actor=self.left.actor))
                    ids = expected[(page-1)*13:page*13]
                    self.assertEqual(packet, wire.browse_reply(128, page,
                        [directory.land_row(state, rid, self.now[0], self.left.actor) for rid in ids]))
                    self.assertEqual(native(wire.BROWSE_REPLY, packet[12:]), (0, len(packet)-12))
        invalid = bytes(30)+struct.pack('>BBi', 0, 3, 1)
        self.assertEqual(directory.handle(housing, wire.BROWSE, request(wire.BROWSE, invalid, actor=self.left.actor)), [])
        self.assertEqual(path.read_bytes(), saved)

    def test_wire_directory_filters_and_bids_use_same_authoritative_world(self):
        housing = SimpleNamespace(store=self.left.store, mall=self.left)

        def call(mid, body):
            packets = directory.handle(housing, mid, request(mid, body, actor=self.left.actor))
            for packet in packets:
                if packet != b'wallet':
                    opcode = int.from_bytes(packet[4:8], 'big')
                    self.assertEqual(native(opcode, packet[12:]), (0, len(packet)-12))
            return packets

        filters = bytes(30)
        page = lambda number: filters + struct.pack('>BBi', 0, 1, number)
        first, = call(wire.BROWSE, page(1))
        self.assertEqual(struct.unpack_from('>iii', first, 12), (128, 1, 13))
        self.assertEqual(struct.unpack_from('>Q', first, 24)[0], self.land)
        second, = call(wire.BROWSE, page(2))
        self.assertEqual(struct.unpack_from('>Q', second, 24)[0], tuple(catalog.local_lands())[13])
        response, = call(wire.BROWSE, struct.pack('>Bi', 1, 0)+bytes(25)+struct.pack('>BBi', 0, 0, 1))
        self.assertEqual(struct.unpack_from('>iii', response, 12), (32, 1, 13))
        response, = call(wire.BROWSE, filters+struct.pack('>BBi', 1, 0, 1))
        self.assertEqual(struct.unpack_from('>iii', response, 12), (0, 1, 0))
        response, = call(wire.PLANE_QUERY, struct.pack('>Biii', 1, 0, 1, 0))
        self.assertEqual(struct.unpack_from('>iBi', response, 12), (0, 1, 32))
        response, = call(wire.RECOMMEND_QUERY, bytes(4))
        self.assertEqual(struct.unpack_from('>i', response, 12)[0], 10)
        response, = call(wire.DETAIL, struct.pack('>BQ', 1, self.land))
        self.assertEqual(struct.unpack_from('>iBQQ', response, 12), (0, 1, self.land, 0))
        response, = call(wire.BID, struct.pack('>QQ', self.land, 500_000))
        self.assertEqual(struct.unpack_from('>QiQ', response, 12), (self.land, auction.NOT_OPEN, self.left.actor))
        self.now[0] += 600
        bid_frame = struct.pack('>QQ', self.land, 500_000)
        for _ in range(2):
            response, wallet, notice = call(wire.BID, bid_frame)
            self.assertEqual(struct.unpack_from('>QiQ', response, 12), (self.land, 0, self.left.actor))
            self.assertEqual(self.left.store.state.wallets['silver'], 9_500_000)
            self.assertEqual(int.from_bytes(notice[4:8], 'big'), wire.BID_NOTICE)
        self.now[0] = auction.world_state(self.left.store)['lots'][str(self.land)][3]
        response, = call(wire.DETAIL, struct.pack('>BQ', 1, self.land))
        self.assertEqual(struct.unpack_from('>QQ', response, 17), (self.land, self.left.actor))

    def test_invalid_wire_requests_do_not_open_auction_or_debit_wallet(self):
        housing = SimpleNamespace(store=self.left.store, mall=self.left)
        before = self.left.store.path.read_bytes()
        for mid, body in ((wire.BROWSE, bytes(35)), (wire.BROWSE, bytes(36)), (wire.BID, bytes(15)),
                          (wire.DETAIL, bytes(8)), (wire.PLANE_QUERY, bytes(12)),
                          (wire.RECOMMEND_QUERY, bytes(3))):
            self.assertEqual(directory.handle(housing, mid, request(mid, body, actor=self.left.actor)), [])
        self.assertEqual(directory.handle(housing, wire.RECOMMEND_QUERY,
                         request(wire.RECOMMEND_QUERY, bytes(4), actor=self.right.actor)), [])
        self.assertEqual(self.left.store.path.read_bytes(), before)
        self.assertFalse((self.root/auction.WORLD_FILE).exists())


class VillaProtocolTests(unittest.TestCase):
    def test_original_catalog_excludes_common_land_from_auction(self):
        self.assertEqual(len(catalog.private_lands()), 32)
        self.assertEqual(len(catalog.local_lands()), 128)
        self.assertTrue(all(1 <= land <= 32 for _, _, land in catalog.local_lands().values()))
        raw_path = Path(__file__).resolve().parents[3]/'server_build/out/tablebin_decomp.bin'
        with raw_path.open('rb') as stream:
            for row in catalog.original().values():
                stream.seek(row['offset'])
                self.assertEqual(sha256(stream.read(row['length'])).hexdigest(), row['sha256'])

    def test_full_pages_recommendations_and_owned_rows_pass_native_decoder(self):
        row = wire.auction_row(rid=0x7300000100000001, owner=0x10000034fa031, grand=1, sub=1,
                               server=0, land=1, status=3, begin=1795840600, end=1796013400,
                               price=500_000, bidder=0x10000034fa031, name='临时别业', self_highest=True)
        for packet in (wire.browse_reply(128, 1, [row]*13), wire.recommend([row]*10),
                       wire.bid_reply(0x7300000100000001, 0x10000034fa031, 0, row),
                       wire.detail_reply(1, 0, row), wire.scene(0, 1, 1, [(0x7300000100000001, 1, 0, 23000.)])):
            mid = int.from_bytes(packet[4:8], 'big')
            self.assertEqual(native(mid, packet[12:]), (0, len(packet)-12))
            self.assertNotEqual(native(mid, packet[12:-1])[0], 0)
        with self.assertRaises(ValueError):
            wire.browse_reply(128, 1, [row]*14)
        payload = b''.join(struct.pack('>Bi', 1, value) for value in (1, 1, 3, 1, 1, 3)) + struct.pack('>BBi', 0, 1, 1)
        decoded = wire.decode_browse(0x10000034fa031, request(wire.BROWSE, payload, actor=0x10000034fa031))
        self.assertEqual(decoded.filters[2], (1, 3))
        self.assertEqual(native(wire.BROWSE, payload), (0, 36))
        with self.assertRaises(ValueError):
            wire.decode_browse(0x10000034fa032, request(wire.BROWSE, payload, actor=0x10000034fa031))
