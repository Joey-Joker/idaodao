"""别业转让协议、权属成交和邮件结算。"""
from copy import deepcopy
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import struct
import tempfile
from threading import Barrier
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_protocol as wire
import housing_villa_transfer as transfer
import native_purchase_store as saves
from housing_furniture import HousingFurniture
from housing_placement_protocol import EntityCreate, pack_create_entity
from native_items import NormalItem
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU, STREAM
from static.mall.test_housing_placement_protocol import request


def native(mid, payload):
    cpu = CPU(payload)
    cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
    return cpu.run(0x3BAC610)


def listing_body(land, target, price):
    name = target.encode('utf-8') + b'\0'
    return struct.pack('>QI', land, len(name)) + name + struct.pack('>Q', price)


class VillaTransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = [1795840000]
        self.left = self.mall(0x10000034fa031, '临时甲')
        self.right = self.mall(0x10000034fa032, '临时乙')
        self.land = next(iter(catalog.local_lands()))

    def mall(self, actor, name):
        store = saves.PurchaseStore(store_path(self.root, actor), actor, {},
                                    initial_wallets={'silver': 10_000_000, 'bound_silver': 5_000_000},
                                    wall_clock=lambda: self.now[0])
        if store.persisted_sha256 is None:
            store._commit(deepcopy(store.state))
        return SimpleNamespace(store=store, actor=actor, role={'level': 100, 'name': name},
                               emit=lambda *a, **kw: None, money=lambda: b'wallet')

    def housing(self, mall):
        housing = HousingFurniture.__new__(HousingFurniture)
        housing.mall = mall
        housing.store = mall.store
        return housing

    def save_seller_identity(self):
        from build_create_role_probe import Reader, records_from_file
        from native_role_protocol import read_actor_info
        from native_role_store import save_roles

        records = records_from_file(Path(__file__).resolve().parents[2] / 'player_speed_candidate.dat')
        packet = next(raw for mid, direction, raw in records if mid == 0x303 and direction == 0)
        reader = Reader(packet[16:-8])
        role = read_actor_info(reader)
        reader.end()
        role.update(actor_id=self.left.actor, name=self.left.role['name'], model=role['model'].hex())
        save_roles(self.root / 'offline_roles.json', [role])

    def call(self, mall, mid, body):
        packet = request(mid, body, actor=mall.actor)
        return self.housing(mall).handle_request(mid, packet)

    def own_land(self):
        auction.world_state(self.left.store, open_today=True)
        self.now[0] += catalog.bid_terms()['iShowTime'] * 60
        self.assertEqual(auction.bid(self.left, self.land, 500_000, level=100), 0)
        self.now[0] = auction.world_state(self.left.store)['lots'][str(self.land)][3]
        auction.world_state(self.left.store)

    def assert_result(self, packets, mid, land, result=0):
        packet = packets[0]
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), mid)
        self.assertEqual(native(mid, packet[12:]), (0, 12))
        self.assertEqual(struct.unpack_from('>Qi', packet, 12), (land, result))

    def test_private_transfer_buyer_guard_title_payout_and_replay(self):
        self.own_land()
        payload = listing_body(self.land, '临时乙', 550_000)
        self.assertEqual(native(wire.TRANSFER_LIST, payload), (0, len(payload)))
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, payload),
                           wire.TRANSFER_LIST_REPLY, self.land)

        state_reply, = self.call(self.left, wire.TRANSFER_STATE, bytes(5))
        self.assertEqual(int.from_bytes(state_reply[4:8], 'big'), wire.TRANSFER_STATE_REPLY)
        self.assertEqual(native(wire.TRANSFER_STATE_REPLY, state_reply[12:]), (0, len(state_reply)-12))
        self.assertEqual(struct.unpack_from('>Bi', state_reply, 12), (0, 1))
        self.assertEqual(struct.unpack_from('>i', state_reply, 12+5+32)[0], 6)
        self.assertIn('临时乙'.encode(), state_reply)

        self.right.role['name'] = '临时丙'
        before = self.right.store.state.wallets['silver']
        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land, transfer.PRIVATE_BUYER)
        self.assertEqual(self.right.store.state.wallets['silver'], before)

        self.right.role['name'] = '临时乙'
        packets = self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land))
        self.assert_result(packets, wire.TRANSFER_BUY_REPLY, self.land)
        self.assertEqual(packets[1], b'wallet')
        self.assertEqual(self.right.store.state.wallets['silver'], before-550_000)
        self.assertEqual(set(auction.owned(self.right.store)), {self.land})
        self.assertEqual(auction.owned(self.left.store), {})
        self.assertNotIn(str(self.land), auction.world_state(self.left.store)['transfers'])

        payout, = [row for row in auction.refund_rows(self.left.store) if row['villa_transfer_payout']]
        self.assertEqual(payout['money_attachments'], ((0, 522_500),))
        mailbox = SimpleNamespace(store=self.left.store, mall=self.left, emit=self.left.emit,
                                  role={'name': self.left.role['name']})
        auction.update_refund(mailbox, payout, self.now[0], claim=True)
        claimed_save = self.left.store.path.read_bytes()
        auction.update_refund(mailbox, payout, self.now[0], claim=True)
        self.assertEqual(self.left.store.path.read_bytes(), claimed_save)
        self.assertEqual(self.left.store.state.wallets['silver'], 10_022_500)
        self.assertEqual(self.left.store.state.wallets['bound_silver'], 4_500_000)

        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        self.assertEqual(self.right.store.state.wallets['silver'], before-550_000)

    def test_cancel_public_transfer_preserves_owner(self):
        self.own_land()
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        packets = self.call(self.left, wire.TRANSFER_CANCEL, struct.pack('>Q', self.land))
        self.assert_result(packets, wire.TRANSFER_CANCEL_REPLY, self.land)
        state = auction.world_state(self.left.store)
        self.assertNotIn(str(self.land), state['transfers'])
        self.assertEqual(set(auction.owned(self.left.store)), {self.land})
        self.assertEqual(native(wire.TRANSFER_CANCEL, struct.pack('>Q', self.land)), (0, 8))

    def test_transfer_management_shows_owned_land_before_listing_and_echoes_biz(self):
        self.own_land()
        for biz in (0, 1):
            payload = struct.pack('>iB', -2147483648, biz)
            self.assertEqual(native(wire.TRANSFER_STATE, payload), (0, 5))
            packet, = self.call(self.left, wire.TRANSFER_STATE, payload)
            self.assertEqual(native(wire.TRANSFER_STATE_REPLY, packet[12:]), (0, len(packet)-12))
            self.assertEqual(struct.unpack_from('>BiQQ', packet, 12), (biz, 1, self.land, self.left.actor))
            self.assertEqual(struct.unpack_from('>i', packet, 49)[0], 4)
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        packet, = self.call(self.right, wire.TRANSFER_STATE, bytes(4)+b'\x01')
        self.assertEqual(packet, wire.transfer_state_reply(1, []))
        self.assertEqual(self.call(self.left, wire.TRANSFER_STATE, bytes(4)+b'\x02'), [])
        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        left, = self.call(self.left, wire.TRANSFER_STATE, bytes(5))
        right, = self.call(self.right, wire.TRANSFER_STATE, bytes(5))
        self.assertEqual(left, wire.transfer_state_reply(0, []))
        self.assertEqual(struct.unpack_from('>BiQQ', right, 12), (0, 1, self.land, self.right.actor))

    def test_failed_purchase_commit_keeps_money_listing_and_title(self):
        self.own_land()
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        before = self.right.store.state.wallets['silver']
        replace = saves._replace_purchase_bytes

        def fail_journal(path, raw):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated transfer journal failure')
            return replace(path, raw)

        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_journal):
            self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                               wire.TRANSFER_BUY_REPLY, self.land, auction.SAVE_FAILED)

        state = auction.world_state(self.right.store)
        self.assertEqual(self.right.store.state.wallets['silver'], before)
        self.assertEqual(state['transfers'][str(self.land)][0], self.left.actor)
        self.assertEqual(auction.owned(self.left.store)[self.land][0], self.left.actor)
        self.assertFalse(any(row['villa_transfer_payout'] for row in auction.refund_rows(self.left.store)))
        self.assertEqual(state['sales'], [])

    def test_sale_clears_both_union_memberships_only_after_commit(self):
        self.own_land()
        self.save_seller_identity()
        seller_peer = self.mall(self.left.actor + 2, '卖家邻居')
        buyer_peer = self.mall(self.left.actor + 3, '买家队友')
        state = auction.world_state(self.left.store)
        adjacent = list(catalog.local_lands())[2]
        old = state['lots'][str(self.land)]
        state['lots'][str(adjacent)] = [seller_peer.actor, *old[1:]]
        state['formal_unions'] = [dict(members=[self.left.actor, seller_peer.actor], created=self.now[0])]
        state['pre_unions'] = [dict(members=[self.right.actor, buyer_peer.actor], created=self.now[0])]
        saves._replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        before = (self.root / auction.WORLD_FILE).read_bytes()
        replace = saves._replace_purchase_bytes
        def fail_journal(path, raw):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated union transfer journal failure')
            return replace(path, raw)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_journal):
            self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                               wire.TRANSFER_BUY_REPLY, self.land, auction.SAVE_FAILED)
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), before)
        def fail_world(path, raw):
            if path.name == auction.WORLD_FILE:
                raise OSError('isolated union sale after journal commit')
            return replace(path, raw)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_world):
            self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                               wire.TRANSFER_BUY_REPLY, self.land)
            self.assertTrue((self.root / saves._FAMILY_JOURNAL).is_file())
        world = auction.world_state(self.right.store)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(world['formal_unions'], [])
        self.assertEqual(world['pre_unions'], [])
        from housing_villa_union_mail import rows
        row, = rows(buyer_peer.store)
        self.assertIn(self.right.role['name'], row['text'])
        self.assertIn('预共建关系已解除', row['text'])
        row, = rows(seller_peer.store)
        self.assertIn(self.left.role['name'], row['text'])
        self.assertEqual(row['title'], '邻里共建成员退出通知')
        self.assertIn('邻里共建关系已解除', row['text'])
        self.assertEqual(list(rows(self.left.store)), [])
        self.assertEqual(list(rows(self.right.store)), [])
        self.assertEqual(len(world['union_mail']), 2)
        saved = (self.root / auction.WORLD_FILE).read_bytes()
        self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land))
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), saved)

    def test_sale_retains_adjacent_neighbors_and_mails_the_persisted_seller_name(self):
        from housing_villa_union_mail import rows

        self.own_land()
        self.left.role['name'] = '临时甲新名'
        self.save_seller_identity()
        self.left.role['name'] = '临时甲'
        peers = [self.mall(self.left.actor + offset, f'邻居{offset}') for offset in (2, 3)]
        state = auction.world_state(self.left.store)
        old = state['lots'][str(self.land)]
        for peer, index in zip(peers, (2, 1), strict=True):
            state['lots'][str(list(catalog.local_lands())[index])] = [peer.actor, *old[1:]]
        group = dict(members=[self.left.actor, *(peer.actor for peer in peers)], created=self.now[0])
        state['formal_unions'] = [group]
        saves._replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000))
        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        world = auction.world_state(self.right.store)
        self.assertEqual(world['formal_unions'], [dict(group, members=[peer.actor for peer in peers])])
        for peer in peers:
            reopened = self.mall(peer.actor, peer.role['name'])
            row, = rows(reopened.store)
            self.assertIn('临时甲新名', row['text'])
            self.assertIn('其余成员的邻里共建关系保留', row['text'])
        self.assertEqual(len(world['union_mail']), 2)
        saved = (self.root / auction.WORLD_FILE).read_bytes()
        self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land))
        self.assertEqual((self.root / auction.WORLD_FILE).read_bytes(), saved)

    def test_formal_sale_without_a_valid_seller_identity_does_not_partially_commit(self):
        self.own_land()
        peer = self.mall(self.left.actor + 2, '原邻居')
        state = auction.world_state(self.left.store)
        state['lots'][str(list(catalog.local_lands())[2])] = [peer.actor, *state['lots'][str(self.land)][1:]]
        state['formal_unions'] = [dict(members=[self.left.actor, peer.actor], created=self.now[0])]
        saves._replace_purchase_bytes(self.root / auction.WORLD_FILE, auction.encode_world(state))
        self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000))
        paths = (self.left.store.path, self.right.store.path, self.root / auction.WORLD_FILE)
        saved = [path.read_bytes() for path in paths]
        for identities in (None, b'{}', b'{invalid'):
            with self.subTest(identities=identities):
                if identities is not None:
                    (self.root / 'offline_roles.json').write_bytes(identities)
                self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                                   wire.TRANSFER_BUY_REPLY, self.land, auction.SAVE_FAILED)
                self.assertEqual([path.read_bytes() for path in paths], saved)
                self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())

    def test_listing_fee_replay_cancel_expiry_and_price_bounds(self):
        self.own_land()
        before = self.left.store.path.read_bytes()
        for price in (349_999, 575_001):
            self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', price)),
                               wire.TRANSFER_LIST_REPLY, self.land, transfer.PRICE_INVALID)
            self.assertEqual(self.left.store.path.read_bytes(), before)
        listing = listing_body(self.land, '', 575_000)
        packets = self.call(self.left, wire.TRANSFER_LIST, listing)
        self.assert_result(packets, wire.TRANSFER_LIST_REPLY, self.land)
        self.assertEqual(packets[1], b'wallet')
        saved = self.left.store.path.read_bytes()
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing), wire.TRANSFER_LIST_REPLY, self.land)
        self.assertEqual(self.left.store.path.read_bytes(), saved)
        self.assertEqual(self.left.store.state.wallets['bound_silver'], 4_500_000)
        self.assert_result(self.call(self.left, wire.TRANSFER_CANCEL, struct.pack('>Q', self.land)),
                           wire.TRANSFER_CANCEL_REPLY, self.land)
        self.assertEqual(self.left.store.state.wallets['bound_silver'], 4_500_000)
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 350_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        listed_at = self.now[0]
        self.now[0] += 7*86400-1
        state = auction.world_state(self.left.store)
        self.assertIn(str(self.land), state['transfers'])
        phase, begin, end, _ = auction.view(state, self.land, self.now[0])
        self.assertEqual((phase, begin, end), ('public_transfer', listed_at, listed_at+7*86400))
        self.now[0] += 1
        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land, auction.NOT_OPEN)
        self.assertEqual(set(auction.owned(self.left.store)), {self.land})
        self.assertEqual(self.left.store.state.wallets['bound_silver'], 4_000_000)

    def test_listing_fee_and_own_name_guards_leave_world_unchanged(self):
        self.own_land()
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '临时甲', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land, transfer.TRANSFER_TO_SELF)
        draft = deepcopy(self.left.store.state)
        draft.wallets['bound_silver'] = 499_999
        self.left.store._commit(draft)
        saved = self.left.store.path.read_bytes()
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land, auction.BAD_MONEY)
        self.assertEqual(self.left.store.path.read_bytes(), saved)
        self.assertEqual(auction.world_state(self.left.store)['transfers'], {})

    def test_failed_listing_commit_does_not_charge_fee(self):
        self.own_land()
        saved = self.left.store.path.read_bytes()
        replace = saves._replace_purchase_bytes
        def fail_journal(path, raw):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated listing journal failure')
            return replace(path, raw)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_journal):
            self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                               wire.TRANSFER_LIST_REPLY, self.land, auction.SAVE_FAILED)
        self.assertEqual(self.left.store.path.read_bytes(), saved)
        self.assertEqual(self.left.store.state.wallets['bound_silver'], 5_000_000)
        self.assertEqual(auction.world_state(self.left.store)['transfers'], {})

    def test_furnished_sale_recovers_seller_stock_and_clears_old_layouts_once(self):
        self.own_land()
        draft = deepcopy(self.left.store.state)
        row = EntityCreate(0x7000000000000099, 3021, self.land, (87000., 317000., 23000.),
                           (0., 0., 0., 1.), 0, 10, 0, 0, 0, bytes(4))
        draft.furniture = {3021: 2}
        draft.villa_furniture = dict(land=self.land, version=1,
                                    entities=[pack_create_entity(row).hex()], receipts={})
        self.left.store._commit(draft)
        seller_live = self.mall(self.left.actor, '临时甲')
        stale = deepcopy(self.right.store.state)
        stale.furniture = {3021: 4}
        stale.villa_furniture = dict(draft.villa_furniture)
        self.right.store._commit(stale)
        buyer_live = self.mall(self.right.actor, '临时乙')
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        before_seller = self.left.store.path.read_bytes()
        before_buyer = self.right.store.path.read_bytes()
        before_world = (self.root/auction.WORLD_FILE).read_bytes()
        replace = saves._replace_purchase_bytes
        def fail_journal(path, raw):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated furnished-sale journal failure')
            return replace(path, raw)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_journal):
            self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                               wire.TRANSFER_BUY_REPLY, self.land, auction.SAVE_FAILED)
        self.assertEqual(self.left.store.path.read_bytes(), before_seller)
        self.assertEqual(self.right.store.path.read_bytes(), before_buyer)
        self.assertEqual((self.root/auction.WORLD_FILE).read_bytes(), before_world)
        self.assertEqual(self.left.store.state.furniture[3021], 2)
        self.assertEqual(self.right.store.state.furniture[3021], 4)
        def fail_seller(path, raw):
            if path == self.left.store.path:
                raise OSError('isolated post-commit seller write failure')
            return replace(path, raw)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_seller):
            self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                               wire.TRANSFER_BUY_REPLY, self.land)
            self.assertTrue((self.root/saves._FAMILY_JOURNAL).is_file())
        self.mall(self.right.actor, '临时乙')
        self.assertFalse((self.root/saves._FAMILY_JOURNAL).exists())
        for seller in (self.left, seller_live, self.mall(self.left.actor, '临时甲')):
            self.assertEqual(seller.store.state.furniture[3021], 3)
            self.assertEqual(seller.store.state.villa_furniture, {})
        for buyer in (self.right, buyer_live, self.mall(self.right.actor, '临时乙')):
            self.assertEqual(buyer.store.state.villa_furniture, {})
            self.assertEqual(buyer.store.state.furniture[3021], 5)
        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        self.assertEqual(self.left.store.state.furniture[3021], 3)
        self.assertEqual(self.right.store.state.furniture[3021], 5)

    def bag_layouts(self, *, bases=(0, 0)):
        self.own_land()
        for (mall, flags), base_fs in zip(((self.left, 1), (self.right, 0)), bases):
            fengshui = 70 if flags else 90
            mall.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            mall.store.policies[2002018] = saves.ItemPolicy('normal', 9999)
            draft = deepcopy(mall.store.state)
            row = EntityCreate(0x7000000000000099, 151, self.land, (87000., 317000., 23000.),
                               (0., 0., 0., 1.), 0, 10, 0, fengshui, 0, bytes(4))
            warehouse = replace(row, rid=row.rid+1, template=3021)
            draft.furniture = {3021: 2}
            draft.villa_furniture = dict(land=self.land, version=1, receipts={},
                entities=[pack_create_entity(item).hex() for item in (row, warehouse)],
                bag_sources={str(row.rid): ([183001, flags, fengshui, base_fs] if base_fs
                                          else [183001, flags, fengshui])})
            mall.store._commit(draft)
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        self.right._restore = Mock()
        from native_mall import Mall
        self.right.snapshot_packets = lambda: Mall.snapshot_packets(self.right)

    def test_bag_furnished_sale_returns_each_source_and_refreshes_buyer_once(self):
        self.bag_layouts()
        packets = self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land))
        self.assert_result(packets, wire.TRANSFER_BUY_REPLY, self.land)
        self.right._restore.assert_called_once_with()
        self.assertIn(0x3e82, [int.from_bytes(packet[4:8], 'big') for packet in packets[2:]])
        for mall, flags in ((self.left, 1), (self.right, 0)):
            self.assertEqual(mall.store.state.villa_furniture, {})
            self.assertEqual(mall.store.state.furniture, {3021: 3})
            self.assertEqual([(item.template_id, item.count, item.flags) for item in mall.store.state.items],
                             [(183001, 1, flags)])
            self.assertEqual([(item.subtype, item.villa_furniture) for item in mall.store.state.items],
                             [(14, {'fs_value': 70 if flags else 90})])
            reopened = saves.PurchaseStore(mall.store.path, mall.actor, mall.store.policies,
                                            wall_clock=lambda: self.now[0])
            self.assertEqual(reopened.state.items, mall.store.state.items)
        saved = [mall.store.path.read_bytes() for mall in (self.left, self.right)]
        packets = self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land))
        self.assertEqual(len(packets), 1)
        self.right._restore.assert_called_once_with()
        self.assertEqual([mall.store.path.read_bytes() for mall in (self.left, self.right)], saved)

    def test_bag_furnished_sale_with_either_bag_full_does_not_partially_commit(self):
        self.bag_layouts()
        for mall in (self.left, self.right):
            with self.subTest(actor=mall.actor):
                draft = deepcopy(mall.store.state)
                draft.items = [NormalItem(2002018, draft.next_guid+i, 1, i)
                               for i in range(draft.bag_slots)]
                draft.next_guid += draft.bag_slots
                mall.store._commit(draft)
                paths = (self.left.store.path, self.right.store.path, self.root / auction.WORLD_FILE)
                saved = [path.read_bytes() for path in paths]
                self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                                   wire.TRANSFER_BUY_REPLY, self.land, auction.SAVE_FAILED)
                self.assertEqual([path.read_bytes() for path in paths], saved)
                self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
                draft = deepcopy(mall.store.state)
                draft.items = []
                mall.store._commit(draft)
        self.right._restore.assert_not_called()
        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        self.assertEqual([item.template_id for item in self.left.store.state.items], [183001])
        self.assertEqual([item.template_id for item in self.right.store.state.items], [183001])
        self.assertEqual([item.villa_furniture['fs_value'] for item in self.left.store.state.items], [70])
        self.assertEqual([item.villa_furniture['fs_value'] for item in self.right.store.state.items], [90])

    def test_bag_furnished_sale_recovers_after_durable_journal_without_duplication(self):
        self.bag_layouts()
        live = saves.PurchaseStore(self.left.store.path, self.left.actor, self.left.store.policies,
                                   wall_clock=lambda: self.now[0])
        write = saves._replace_purchase_bytes
        def fail_seller(path, raw):
            if path == self.left.store.path:
                raise OSError('isolated bag-source sale after durable commit')
            return write(path, raw)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_seller):
            packets = self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land))
            self.assert_result(packets, wire.TRANSFER_BUY_REPLY, self.land)
            self.assertTrue((self.root / saves._FAMILY_JOURNAL).exists())
            self.assertEqual(live.state.items, self.left.store.state.items)
        world = auction.world_state(self.right.store)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(world['lots'][str(self.land)][0], self.right.actor)
        saved = [mall.store.path.read_bytes() for mall in (self.left, self.right)]
        self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land))
        self.assertEqual([mall.store.path.read_bytes() for mall in (self.left, self.right)], saved)
        self.assertEqual([(item.template_id, item.count, item.flags, item.villa_furniture)
                          for item in live.state.items], [(183001, 1, 1, {'fs_value': 70})])

    def test_online_seller_refreshes_before_old_bag_can_overwrite_returned_items(self):
        from native_mall import Mall

        self.bag_layouts()
        live = []
        for source in (self.left, self.right):
            draft = deepcopy(source.store.state)
            draft.wallets.update(bound_points=0, score=0)
            source.store._commit(draft)
        for source in (self.left, self.left, self.right):
            effect = SimpleNamespace(powers={0: (100, 100), 1: (100, 100)},
                                     ready_at={}, clock=lambda: 100.)
            owner = SimpleNamespace(actor=source.actor,
                save_path=source.store.path.with_name(source.store.path.name.replace('.mall.json', '.json')),
                bag=SimpleNamespace(items={}, effect_handler=effect),
                transfers=SimpleNamespace(stack_limits={}))
            online = Mall(owner, 'online-villa-transfer', lambda *args, **kwargs: None, role=source.role,
                          catalog=SimpleNamespace(policies=source.store.policies, products={}))
            online.store.wall_clock = lambda: self.now[0]
            self.assertEqual(online.poll_replies(), [])
            live.append(online)
        self.assert_result(self.call(live[2], wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        self.assertEqual(live[2].poll_replies(), [])
        saved = self.left.store.path.read_bytes()
        for online in live[:2]:
            self.assertEqual(online.items.bag.items, {})
            with self.assertRaisesRegex(saves.PurchaseError, '背包已在其他会话更新'):
                online.persist()
            self.assertEqual(self.left.store.path.read_bytes(), saved)
            packets = online.poll_replies()
            self.assertIn(0x3e82, [int.from_bytes(packet[4:8], 'big') for packet in packets])
            self.assertEqual([(item.template_id, item.count, item.flags, item.villa_furniture)
                              for item in online.items.bag.items.values()],
                             [(183001, 1, 1, {'fs_value': 70})])
            self.assertEqual(online.poll_replies(), [])
        seller = live[0]
        item, = seller.items.bag.items.values()
        seller.items.bag.items = {(2, 1): replace(item, position=1)}
        seller.persist()
        self.assertEqual(seller.store.state.items, [replace(item, position=1)])
        self.assertEqual(seller.poll_replies(), [])
        reopened = saves.PurchaseStore(seller.store.path, seller.actor, seller.store.policies)
        self.assertEqual(reopened.state.items, seller.store.state.items)

    def test_competing_buyers_charge_only_one_and_pay_seller_once(self):
        self.own_land()
        third = self.mall(self.right.actor+1, '临时丙')
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        gate = Barrier(2)
        def buy(mall):
            gate.wait(timeout=10)
            return self.call(mall, wire.TRANSFER_BUY, struct.pack('>Q', self.land))
        buyers = (self.right, third)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(buy, mall) for mall in buyers]
            replies = [future.result(timeout=10) for future in futures]
        results = [struct.unpack_from('>i', packets[0], 20)[0] for packets in replies]
        self.assertEqual(sorted(results), [auction.NOT_OPEN, 0])
        winner = buyers[results.index(0)]
        loser = buyers[results.index(auction.NOT_OPEN)]
        self.assertEqual(winner.store.state.wallets['silver'], 9_500_000)
        self.assertEqual(loser.store.state.wallets['silver'], 10_000_000)
        state = auction.world_state(winner.store)
        self.assertEqual(state['lots'][str(self.land)][0], winner.actor)
        self.assertEqual(state['sales'], [[self.land, self.left.actor, winner.actor, 500_000, self.now[0]]])
        payout, = [row for row in auction.refund_rows(self.left.store) if row['villa_transfer_payout']]
        self.assertEqual(payout['money_attachments'], ((0, 475_000),))
        self.assertEqual(auction.world_state(self.mall(winner.actor, winner.role['name']).store), state)

    def test_resale_price_basis_and_seller_cooldown_survive_reload(self):
        self.own_land()
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 550_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        self.assert_result(self.call(self.right, wire.TRANSFER_LIST, listing_body(self.land, '', 385_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        self.assert_result(self.call(self.left, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        self.left = self.mall(self.left.actor, '临时甲')
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 385_000)),
                           wire.TRANSFER_LIST_REPLY, self.land, transfer.INTERVAL_INVALID)
        self.now[0] += 30*86400
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 442_751)),
                           wire.TRANSFER_LIST_REPLY, self.land, transfer.PRICE_INVALID)
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 442_750)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        state = auction.world_state(self.left.store)
        self.assertEqual(state['lots'][str(self.land)][1], 500_000)
        self.assertEqual([row[3] for row in state['sales']], [550_000, 385_000])

    def test_minimum_tax_uses_gold_units_after_lower_price_resales(self):
        self.own_land()
        third = self.mall(self.right.actor+1, '临时丙')
        fourth = self.mall(self.right.actor+2, '临时丁')
        for seller, buyer, price in ((self.left, self.right, 350_000),
                                     (self.right, third, 245_000), (third, fourth, 171_500)):
            self.assert_result(self.call(seller, wire.TRANSFER_LIST, listing_body(self.land, '', price)),
                               wire.TRANSFER_LIST_REPLY, self.land)
            self.assert_result(self.call(buyer, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                               wire.TRANSFER_BUY_REPLY, self.land)
        payout, = [row for row in auction.refund_rows(third.store) if row['villa_transfer_payout']]
        self.assertEqual(payout['money_attachments'], ((0, 161_500),))

    def test_legacy_transfer_ledger_migrates_without_charging_fees(self):
        self.own_land()
        state = auction.world_state(self.left.store)
        del state['sales']
        del state['transfers']
        path = self.root/auction.WORLD_FILE
        saves._replace_purchase_bytes(path, auction.encode_world(state))
        saved = self.left.store.path.read_bytes()
        migrated = auction.world_state(self.left.store)
        self.assertEqual(migrated['sales'], [])
        self.assertEqual(migrated['transfers'], {})
        self.assertEqual(self.left.store.path.read_bytes(), saved)
        current = path.read_bytes()
        auction.world_state(self.left.store)
        self.assertEqual(path.read_bytes(), current)

    def test_seller_can_receive_later_line_rebate_after_selling_first_land(self):
        auction.world_state(self.left.store, open_today=True)
        self.now[0] += 600
        other_land = next(rid for rid, address in catalog.local_lands().items() if address[0] == 1)
        third = self.mall(self.right.actor+1, '临时丙')
        self.assertEqual(auction.bid(self.left, self.land, 500_000, level=100), 0)
        self.assertEqual(auction.bid(self.right, other_land, 500_000, level=100), 0)
        close = auction.world_state(self.left.store)['lots'][str(self.land)][3]
        self.now[0] = close-1
        self.assertEqual(auction.bid(third, other_land, 1_000_000, level=100), 0)
        self.now[0] = close
        self.assert_result(self.call(self.left, wire.TRANSFER_LIST, listing_body(self.land, '', 500_000)),
                           wire.TRANSFER_LIST_REPLY, self.land)
        self.assert_result(self.call(self.right, wire.TRANSFER_BUY, struct.pack('>Q', self.land)),
                           wire.TRANSFER_BUY_REPLY, self.land)
        self.assertEqual(auction.bid(self.left, other_land, 1_500_000, level=100), 0)
        self.now[0] = auction.world_state(self.left.store)['lots'][str(other_land)][3]
        state = auction.world_state(self.left.store)
        self.assertEqual(state['rebates']['0']['recipients'][0][:2], [self.left.actor, 250_000])
        self.assertEqual(state['rebates']['1']['recipients'][0][:2], [self.left.actor, 750_000])
        self.assertEqual(len([row for row in auction.refund_rows(self.left.store) if row['villa_rebate']]), 2)

    def test_malformed_transfer_name_and_request_lengths_are_rejected(self):
        self.own_land()
        malformed = struct.pack('>QI', self.land, 4) + b'a\0b\0' + struct.pack('>Q', 1000)
        self.assertEqual(self.call(self.left, wire.TRANSFER_LIST, malformed), [])
        self.assertEqual(self.call(self.left, wire.TRANSFER_STATE, bytes(4)), [])
        self.assertNotIn(str(self.land), auction.world_state(self.left.store)['transfers'])


if __name__ == '__main__':
    unittest.main()
