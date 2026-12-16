"""真实临时Store及Yulingong事务；仅省略商城显示包，不启动session或客户端。"""
import copy
import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from native_growth_profile import apply_sources, resources
from native_items import EquipmentItem
from native_purchase_store import ItemPolicy, PurchaseStore, transaction_lock
from native_yulingong import Yulingong, prepare_cycle
from progression_state import clamped_powers
from static.yulingong.test_yulingong_forge_protocol import (
    decode_forge_data, decode_forge_notification, query_forge_offset)
from yulingong_state import ensure, ensure_local
import yulingong_protocol as wire
import yulingong_smelter as forge


class LocalSmelterStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='ylg-smelter-')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'role.json'
        self.policies = {4030111: ItemPolicy('equipment')}
        self.item = EquipmentItem(4030111, 101, 3, 0)
        self.saved = {'21011': 2, '21211': 5, '21051': 3}
        self.tick = self.session = 0
        self.events, self.profiles = [], []
        self.store = PurchaseStore(
            self.path, 1001, self.policies, initial_items=[self.item],
            initial_wallets={forge.CURRENCY: 10000},
            initial_powers={0: (1000, 1000), 1: (500, 500)},
            wall_clock=lambda: 1000, mono_clock=lambda: 1000)
        draft = copy.deepcopy(self.store.state)
        ensure(draft.travel).update(stamina_at=1000, forge_total_score=1890)
        ensure_local(draft.travel)['forge']['items']['101'] = dict(self.saved)
        origin = dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0.)
        draft.travel['instance'] = dict(
            id=123, plane_id=43001, map_id=43001, origin=origin,
            location=dict(origin, map_id=43001), created=1000, phase='active',
            session='smelter-store-test', hp={}, dead=[], casts=[],
            yulingong=dict(level=1, camp_pos=1, node_pos=1, node_id=1,
                           training=False, double_drop=0, wave=0))
        draft.travel['location'] = draft.travel['instance']['location'].copy()
        prepare_cycle(draft, 1, now=1000, can_reset=True)
        _, draft.powers = self.prepare_profile(draft)
        with transaction_lock(self.store):
            self.store._commit(draft)
        self.attach()

    def prepare_profile(self, draft):
        base = dict(id=next(iter(resources()[-1])), primary=[0] * 6,
                    fight=[1000, 500] + [0] * 167, powers={0: 1000, 1: 500})
        profile = apply_sources(base, [forge.bonus(draft, draft.travel['instance'])])
        return profile, clamped_powers(draft.powers, profile)

    def attach(self):
        self.session += 1
        self.nonce = f'smelter-store-{self.session}'
        # 真实Store、锁、业务、回执及编码器；只替代无关的商城显示适配器。
        mall = SimpleNamespace(store=self.store, _restore=lambda: None,
                               money=lambda: b'', snapshot_packets=lambda: [])
        coordinator = SimpleNamespace(active=(None, None, mall),
                                      role={'actor_id': 1001}, session_nonce=self.nonce,
                                      profile=self.prepare_profile(self.store.state)[0])

        def post_commit(profile):
            self.profiles.append(profile)
            return []

        self.yulingong = Yulingong(
            coordinator, lambda event, **fields: self.events.append((event, fields)),
            wall_clock=lambda: 1000, prepare_profile=self.prepare_profile,
            post_commit=post_commit)

    def reconnect(self):
        self.store = PurchaseStore(self.path, 1001, self.policies,
                                   wall_clock=lambda: 1000, mono_clock=lambda: 1000)
        self.attach()

    def data(self):
        return self.store.state.travel['yulingong']['local']['forge']

    def source(self):
        state = self.store.state
        return forge.bonus(state, state.travel['instance'])

    def request(self, mid, body):
        self.tick += 1
        return struct.pack('>IIIIQI', 28 + len(body), mid, 0, self.tick, 1001, mid) + body

    def packet(self, packets, mid):
        found = [p for p in packets if len(p) >= 12 and struct.unpack_from('>I', p, 4)[0] == mid]
        self.assertEqual(len(found), 1, self.events)
        self.assertEqual(struct.unpack_from('>III', found[0]), (len(found[0]), mid, mid))
        return found[0]

    def smelt(self, mode=3, target=0):
        inner = self.request(wire.FORGE_DO, struct.pack('>iiBi', 0x30, 3, mode, target))
        packets = self.yulingong.handle_request(wire.FORGE_DO, inner)
        result = struct.unpack('>iBQii', self.packet(packets, wire.FORGE_DO + 1)[12:])
        self.assertEqual((result[0], *result[2:]), (0, 101, 0x30, 3), self.events)
        return inner, packets

    def save(self, keep):
        # 别名0x30产生的候选允许以规范container2保留或放弃。
        inner = self.request(wire.FORGE_SAVE, struct.pack('>iiB', 2, 3, keep))
        packets = self.yulingong.handle_request(wire.FORGE_SAVE, inner)
        self.assertEqual(struct.unpack('>iQii', self.packet(packets, wire.FORGE_SAVE + 1)[12:]),
                         (0, 101, 2, 3), self.events)
        return packets

    def query(self):
        inner = self.request(wire.QUERY, struct.pack('>i', 1))
        packet = self.packet(self.yulingong.handle_request(wire.QUERY, inner), wire.QUERY_REPLY)
        return decode_forge_data(packet[query_forge_offset(packet):])

    def assert_candidate_wire(self, data, candidate):
        attrs = sorted(candidate['attributes'], key=int)
        self.assertEqual((data['iLevel'], data['iTotal_score']), (4, 1890))
        self.assertEqual((data['bForge_type'], data['ullForging_item'],
                          data['iTarget_attr'], data['iResult_value']), (3, 101, 0, 0))
        self.assertEqual(data['bLevel_cnt'], len(attrs))
        self.assertEqual(data['level_attr'], tuple(map(int, attrs)))
        self.assertEqual(data['level_rate'], tuple(candidate['attributes'][a] for a in attrs))

    def test_balance_candidate_survives_reconnect_and_both_wire_snapshots(self):
        before_source, before_powers = self.source(), copy.deepcopy(self.store.state.powers)
        inner, packets = self.smelt()
        candidate = copy.deepcopy(self.data()['pending'])
        self.assertEqual(candidate['attributes'].keys(), self.saved.keys())
        self.assertEqual(sum(candidate['attributes'].values()), sum(self.saved.values()))
        self.assertTrue(all(1 <= v <= 7 for v in candidate['attributes'].values()))
        self.assertEqual(candidate['bag_type'], 0x30)
        token = hashlib.sha256(self.nonce.encode() + inner).hexdigest()
        persisted = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertGreaterEqual(persisted['version'], 256)
        self.reconnect()
        self.assertEqual(self.data()['pending'], candidate)
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 9800)
        self.assertIn(token, self.store.state.travel['yulingong']['local']['receipts'])
        self.assertEqual(self.source(), before_source)
        self.assertEqual(self.store.state.powers, before_powers)
        self.assert_candidate_wire(decode_forge_notification(self.packet(packets, wire.FORGE_DATA)), candidate)
        before_query = self.path.read_bytes()
        self.assert_candidate_wire(self.query(), candidate)
        self.assertEqual(self.path.read_bytes(), before_query)

    def test_keep_full_candidate_persists_real_attribute_source_and_power_maxima(self):
        before_source = self.source()
        self.smelt()
        candidate = copy.deepcopy(self.data()['pending'])
        self.assertNotEqual(candidate['attributes'], self.saved)
        self.reconnect()
        packets = self.save(1)
        self.assertEqual(self.data()['items']['101'], candidate['attributes'])
        self.assertIsNone(self.data()['pending'])
        self.assertNotEqual(self.source()['fight'], before_source['fight'])
        self.assertEqual(self.source()['active_guids'], [101])
        profile, expected_powers = self.prepare_profile(self.store.state)
        self.assertEqual(self.profiles[-1], profile)
        self.assertEqual(self.store.state.powers, expected_powers)
        self.assertEqual(self.store.state.powers[0], (1000, profile['fight'][0]))
        self.assertEqual(decode_forge_notification(self.packet(packets, wire.FORGE_DATA))['bLevel_cnt'], 0)
        source = self.source()
        self.reconnect()
        self.assertEqual(self.data()['items']['101'], candidate['attributes'])
        self.assertEqual(self.source(), source)
        self.assertEqual(self.store.state.powers, expected_powers)
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 9800)
        self.assertEqual((self.query()['ullForging_item'], self.query()['bLevel_cnt']), (0, 0))
        self.assertEqual(self.store.state.items, [self.item])

    def test_discard_after_reconnect_preserves_retained_bonus_and_paid_cost(self):
        before_source, before_powers = self.source(), copy.deepcopy(self.store.state.powers)
        self.smelt()
        self.reconnect()
        self.assert_candidate_wire(self.query(), self.data()['pending'])
        packets = self.save(0)
        self.reconnect()
        self.assertIsNone(self.data()['pending'])
        self.assertEqual(self.data()['items']['101'], self.saved)
        self.assertEqual(self.source(), before_source)
        self.assertEqual(self.store.state.powers, before_powers)
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 9800)
        self.assertEqual(self.profiles, [])
        self.assertEqual(self.query()['ullForging_item'], 0)
        self.assertEqual(decode_forge_notification(self.packet(packets, wire.FORGE_DATA))['bLevel_cnt'], 0)

    def test_duplicate_smelt_and_keep_replay_receipts_without_spending_or_reroll(self):
        inner, packets = self.smelt()
        before = self.path.read_bytes()
        replay = self.yulingong.handle_request(wire.FORGE_DO, inner)
        self.assertEqual(replay, packets)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.data()['roll'], 1)
        keep = self.request(wire.FORGE_SAVE, struct.pack('>iiB', 0x30, 3, 1))
        packets = self.yulingong.handle_request(wire.FORGE_SAVE, keep)
        self.assertEqual(struct.unpack_from('>i', self.packet(packets, wire.FORGE_SAVE + 1), 12)[0], 0)
        before = self.path.read_bytes()
        self.assertEqual(self.yulingong.handle_request(wire.FORGE_SAVE, keep), packets)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 9800)

    def test_all_five_native_modes_execute_through_store_transactions(self):
        spent = 0
        for mode in (1, 2, 3, 4, 5):
            with self.subTest(mode=mode):
                self.smelt(mode, 21011 if mode == 4 else 0)
                spent += forge.LOCAL_COSTS[mode]
                self.reconnect()
                self.assertEqual(self.store.state.wallets[forge.CURRENCY], 10000 - spent)
                self.assertEqual(self.data()['roll'], mode)
                # 淬炼的随机失败仍是成功执行的收费事务，不要求它必出候选。
                if self.data()['pending'] is not None:
                    self.assertEqual(self.data()['pending']['forge_type'], mode)
                    self.save(0)
                self.assertEqual(self.data()['items']['101'], self.saved)
        self.assertFalse(any(event == 'yulingong_action_rejected' for event, _ in self.events))

    def test_two_and_four_attributes_round_trip_in_real_query(self):
        for attrs in ({'21011': 1, '21211': 7},
                      {'21011': 1, '21211': 7, '21051': 2, '21091': 5}):
            with self.subTest(count=len(attrs)):
                draft = copy.deepcopy(self.store.state)
                draft.travel['yulingong']['local']['forge']['items']['101'] = attrs.copy()
                with transaction_lock(self.store):
                    self.store._commit(draft)
                self.smelt()
                candidate = copy.deepcopy(self.data()['pending'])
                self.reconnect()
                self.assert_candidate_wire(self.query(), candidate)
                self.save(0)

    def test_options_supply_ui_attribute_ids_without_mutating_store(self):
        before = self.path.read_bytes()
        data = forge.options(self.store.state, dict(bag_type=0x30, bag_pos=3))
        self.assertEqual(data['SmeltType'], 3)
        selected = next(a for a in data['CommonAttrArray'] if a['AttrID'] == 21011)
        self.assertEqual((selected['AttrValue'], selected['AttrValueMin'], selected['AttrValueMax']), (2, 1, 7))
        self.assertEqual(self.path.read_bytes(), before)
        self.smelt(4, selected['AttrID'])
        self.reconnect()
        self.assertEqual(self.query()['iTarget_attr'], 21011)


if __name__ == '__main__':
    unittest.main()
