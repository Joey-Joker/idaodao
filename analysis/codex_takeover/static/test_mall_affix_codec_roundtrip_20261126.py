"""真实商城铸神宝箱的词缀卡往返；装备双词缀缺口仅作边界证据。"""
from copy import deepcopy
from dataclasses import asdict, fields
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'static'))

from affix_catalog import resources
from gift_catalog import load_catalog
from native_cultivation import Cultivation
from native_gifts import Gifts
from native_items import EquipmentItem, item_wire
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseError, PurchaseStore
import native_affix
import native_inventory_store
from static.test_affix_assembly import load, snapshot
from static.test_affix_refine import Tickets
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only
from static.test_native_mall import request as buy_request
from static.test_simple_gift_rewards import request as use_request
from static.test_simple_gift_rewards import ACTOR

OBSERVATIONS = {}
KINDS = ((1, 105, 500010010, 500011010, 0),
         (3, 779, 503020010, 503021010, 3),
         (5, 2095, 509010010, 509011010, 9))


class AffixCodecRoundtripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.addaudithook(temp_writes_only)
        cls.catalog = MallCatalog()
        cls.gifts = load_catalog()
        cls.cards = resources()
        cls.original = {r['iID']: r for r in json.loads(
            (ROOT/'static/mall/tiger_affix_resources_20261126/AffixTable_Retail.decoded.json').read_bytes())}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='mall_affix_codec_')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)/'role.json'
        self.now = 1795646400.
        writer = native_inventory_store.atomic_replace
        temp_root = Path(tempfile.gettempdir()).resolve()

        def guarded(source, target):
            self.assertTrue(Path(source).resolve().is_relative_to(temp_root))
            self.assertTrue(Path(target).resolve().is_relative_to(temp_root))
            return writer(source, target)

        self.guard = patch('native_inventory_store.atomic_replace', side_effect=guarded)
        self.guard.start()
        self.addCleanup(self.guard.stop)
        self.role = dict(actor_id=ACTOR, career=5, level=130)
        self.open()

    def open(self):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)},
                                 ready_at={}, clock=lambda: self.now)
        owner = SimpleNamespace(actor=ACTOR, save_path=self.path,
            bag=SimpleNamespace(items={}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        factory = lambda *a, **kw: PurchaseStore(*a, **kw, wall_clock=lambda: self.now)
        with patch('native_mall.PurchaseStore', side_effect=factory):
            self.mall = Mall(owner, 'affix-codec', lambda *a, **kw: None, catalog=self.catalog)
        self.handler = Gifts(self.mall, self.role, 'affix-codec', lambda *a, **kw: None,
                             catalog=self.gifts, clock=lambda: self.now)
        self.engine = Cultivation(self.mall, self.role, 'affix-codec', lambda *a, **kw: None,
                                  adapters={'affix': native_affix.adapter(self.role)})

    def buy(self, product, tick):
        row = self.catalog.products[product]
        packet = buy_request([(product, 1, row['price'], row['currency_id'])], tick=tick, actor=ACTOR)
        reply = self.mall.handle_request(0x3a6b, packet)
        result = next(p for p in reply if int.from_bytes(p[4:8], 'big') == 0x3a6c)
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)
        return packet

    def card_wire(self, item):
        wire = item_wire(item)
        common = struct.unpack_from('>BBIQIIBBiHiiB', wire)
        base = struct.unpack_from('>HBQiBii', wire, 39)
        self.assertEqual(common[:6], (2, item.flags, item.template_id, item.guid,
                                      item.expire_time, item.expire_duration))
        self.assertEqual(common[9], item.use_count)
        self.assertEqual(base[:2], (item.count, item.subtype))
        self.assertEqual(base[-1], item.fish_weight)
        rebuilt = struct.pack('>BBIQIIBBiHiiB', *common)+struct.pack('>HBQiBii', *base)
        if item.subtype == 15:
            reward, cost = struct.unpack_from('>ii', wire, 63)
            self.assertEqual((reward, cost), (item.affix_card['reward_tid'], item.affix_card['cost_tid']))
            rebuilt += struct.pack('>ii', reward, cost)
        self.assertEqual(rebuilt, wire)
        return wire

    def box(self, primary, secondary, tick):
        self.now += 1.
        self.buy(10094, tick)
        row = self.gifts['items']['1410003']
        selected = []
        for pool, target in zip(row['cached_pools'], (primary, secondary)):
            group, = pool['groups']
            self.assertEqual(group['probability'], dict(numerator=1, denominator=1))
            self.assertEqual(group['rounds'], 1)
            offset = 0
            for choice in group['choices']:
                if any(g['template_id'] == target for g in choice['grants']):
                    selected.append((offset, group['total_weight']))
                    break
                offset += choice['weight']
            else:
                self.fail(f'原现有开箱池没有模板 {target}')
        draws = iter(selected)

        def randbelow(limit):
            value, expected = next(draws)
            self.assertEqual(limit, expected)
            return value

        self.handler.randbelow = randbelow
        box = next(i for i in self.mall.store.state.items if i.template_id == 1410003)
        packet = use_request(tick=tick+1, slot=box.position)
        reply = self.handler.handle_request(0x3e80, packet)
        self.assertEqual(struct.unpack_from('>i', reply[-1], 13)[0], 0)
        self.assertEqual(list(draws), [])
        return [next(i for i in self.mall.store.state.items if i.template_id == tid)
                for tid in (primary, secondary)]

    def test_real_box_kind_1_3_5_cards_preserve_item_wire_and_cold_reload(self):
        evidence = []
        for index, (kind, row_id, primary, secondary, part) in enumerate(KINDS):
            with self.subTest(kind=kind):
                items = self.box(primary, secondary, 10+index*10)
                original = self.original[row_id]
                self.assertEqual(original['enPartType'], kind)
                self.assertIn(self.cards['items'][str(secondary)]['iAffixAttrId'],
                              original['iEquipAdditionIDArray'])
                before = deepcopy(self.mall.store.state)
                wires = [self.card_wire(i) for i in items]
                self.open()
                self.assertEqual(self.mall.store.state, before)
                cold = [next(i for i in self.mall.store.state.items if i.guid == old.guid) for old in items]
                self.assertEqual(cold, items)
                self.assertEqual([self.card_wire(i) for i in cold], wires)
                self.assertTrue(all(len(w) == 63 and w[41] == 0 for w in wires))
                evidence.append(dict(kind=kind, original_row=row_id, part=part,
                    items=[asdict(i) for i in cold], wire_hex=[w.hex() for w in wires]))
        OBSERVATIONS['real_box_cards'] = evidence

    def test_two_real_box_cards_mount_same_part_then_cold_snapshot_retains_both(self):
        evidence = []
        for index, (kind, row_id, primary, secondary, part) in enumerate(KINDS):
            with self.subTest(kind=kind):
                items = self.box(primary, secondary, 100+index*10)
                for slot, item in enumerate(items):
                    packet = load(item.position, part, slot, tick=1000+index*10+slot, actor=ACTOR)
                    result = self.engine.handle_request(0x45dd, packet)
                    self.assertEqual(struct.unpack_from('>i', result[-1], 12)[0], 0)
                packets = native_affix.initial(ACTOR, self.mall.store.state.cultivation['affix'])
                wire = packets[0]
                self.assertEqual(snapshot(packets)[1][part], [primary, secondary, 0])
                state = deepcopy(self.mall.store.state)
                self.open()
                self.assertEqual(self.mall.store.state, state)
                cold = native_affix.initial(ACTOR, self.mall.store.state.cultivation['affix'])
                self.assertEqual(cold, packets)
                evidence.append(dict(kind=kind, part=part, templates=[primary, secondary],
                    message='45E2', wire_sha256=hashlib.sha256(wire).hexdigest()))
        OBSERVATIONS['two_card_assembly'] = evidence

    def test_real_refine_pending_selector15_cold_reload_and_confirm_preserve_payload(self):
        source, _ = self.box(500010020, 500011010, 201)
        self.buy(10013, 203)
        from static.test_affix_assembly import request
        packet = request(0x4342, struct.pack('>BH', 2, source.position), tick=204, actor=ACTOR)
        with patch('native_affix_refine.random.Random', return_value=Tickets(0, 0, 0)):
            reply = self.engine.handle_request(0x4342, packet)
        result = next(p for p in reply if int.from_bytes(p[4:8], 'big') == 0x4343)
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)
        pending = next(i for i in self.mall.store.state.items if i.guid == source.guid)
        self.assertEqual(pending.subtype, 15)
        wire = self.card_wire(pending)
        payload = pending.affix_card
        self.assertEqual(struct.unpack_from('>ii', wire, 63), (payload['reward_tid'], payload['cost_tid']))
        self.assertEqual(len(wire), 71)
        before = deepcopy(self.mall.store.state)
        self.open()
        self.assertEqual(self.mall.store.state, before)
        loaded = next(i for i in self.mall.store.state.items if i.guid == pending.guid)
        self.assertEqual(self.card_wire(loaded), wire)
        packet = request(0x4344, struct.pack('>BHB', 2, loaded.position, 1), tick=205, actor=ACTOR)
        reply = self.engine.handle_request(0x4344, packet)
        result = next(p for p in reply if int.from_bytes(p[4:8], 'big') == 0x4345)
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)
        confirmed = next(i for i in self.mall.store.state.items if i.guid == pending.guid)
        self.assertEqual((confirmed.template_id, confirmed.subtype, confirmed.affix_card),
                         (payload['reward_tid'], 0, None))
        OBSERVATIONS['pending_candidate'] = dict(item=asdict(pending), wire_hex=wire.hex(),
            confirmed=asdict(confirmed))

    def test_per_instance_equipment_affixes_are_an_explicit_unsupported_contract(self):
        self.buy(10094, 301)
        self.assertNotIn('affixes', {f.name for f in fields(EquipmentItem)})
        # 仅是原表支持的描述输入，用于证明契约缺口；不是已roll出的装备。
        rows = [next(r for r in self.original.values()
                     if r['enSkillType'] == 7 and r['enPartType'] == kind) for kind in (2, 3)]
        sample = [dict(row_id=r['iID'], kind=r['enPartType'], affix_id=r['iAffixID'],
                       level=r['iLevel'], attribute_id=r['iEquipAdditionIDArray'][0]) for r in rows]
        policy = self.catalog.policies[6106003]
        self.assertEqual(policy.kind, 'equipment')
        plain = dict(template_id=6106003, guid=1, position=0, durability=policy.durability)
        base = EquipmentItem(**plain)
        self.assertEqual(self.mall.store._items([dict(kind='equipment', **plain)]), [base])
        self.assertEqual(item_wire(base)[57:62], bytes(5))
        values = dict(plain, affixes=sample)
        before = deepcopy(self.mall.store.state)
        raw = self.mall.store.path.read_bytes()
        with self.assertRaises(TypeError) as constructor:
            EquipmentItem(**values)
        with self.assertRaisesRegex(PurchaseError, 'Malformed item row') as decoder:
            self.mall.store._items([dict(kind='equipment', **values)])
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), raw)
        OBSERVATIONS['unsupported_equipment_contract'] = dict(input=values,
            constructor_error=str(constructor.exception), store_error=str(decoder.exception),
            actual_generated_item=False, confirmed_lossless_codec_defect=False)

    def test_original_part_kind_cannot_be_recovered_from_card_attribute_alone(self):
        evidence = []
        for odd_id in (105, 779, 2095):
            odd = self.original[odd_id]
            # 查同一真实属性/部位家族的偶数kind；资源iID不采用名称猜映射。
            even = next(r for r in self.original.values()
                if r['enPartType'] == odd['enPartType']-1
                and r['iEquipType'] == odd['iEquipType']
                and r['iEquipAdditionIDArray'] == odd['iEquipAdditionIDArray'])
            self.assertNotEqual(even['iAffixID'], odd['iAffixID'])
            self.assertEqual(even['iEquipAdditionIDArray'], odd['iEquipAdditionIDArray'])
            evidence.append(dict(even_row=even['iID'], odd_row=odd_id,
                even_affix_id=even['iAffixID'], odd_affix_id=odd['iAffixID'],
                attribute_ids=odd['iEquipAdditionIDArray']))
        OBSERVATIONS['attribute_identity_ambiguity'] = evidence

    def test_retained_native_leaf_has_three_attr_capacity_and_no_kind_field(self):
        dump = Path('D:/天涯明月刀/analysis/protect/out/client_text_nr2.bin')
        proofs = ((0x3928610, 0x3928699, '3952eeaf3443aaf071eb9e651255f659f6831b20cf53f82839f87c0c66a70eb4'),
                  (0x39286a0, 0x39287b0, '927bebc2edbd339c74829ddbf8277c23edf4825f769ccdfbde9171a4f0d91dc9'),
                  (0x39287b0, 0x39288de, '9da7cb336fe80f9b3357dc9022302c369601b0dbc724c66cd2e8ca4af7174e04'))
        native = []
        with dump.open('rb') as stream:
            for start, end, digest in proofs:
                stream.seek(start-0x401000)
                raw = stream.read(end-start)
                self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
                native.append(dict(start=hex(start), end_exclusive=hex(end), sha256=digest, raw_hex=raw.hex()))
        vectors = []
        for kind, row_id, *_ in KINDS:
            attrs = self.original[row_id]['iEquipAdditionIDArray']
            self.assertEqual(len(attrs), 2)
            # 原叶布局的独立结构向量；不是生产制造roll，也未执行原客户端。
            wire = struct.pack('>B3I', 2, *attrs, 0x80000001)
            count = wire[0]
            decoded = list(struct.unpack_from('>'+str(count)+'I', wire, 1))
            reset, = struct.unpack_from('>I', wire, 1+4*count)
            self.assertEqual(decoded, attrs)
            self.assertEqual(reset, 0x80000001)
            self.assertEqual(struct.pack('>B', count)+struct.pack('>'+str(count)+'I', *decoded)
                             +struct.pack('>I', reset), wire)
            vectors.append(dict(source_kind=kind, row_id=row_id, attr_ids=attrs,
                                dwReset_id=reset, wire_hex=wire.hex(), production_generated=False))
        OBSERVATIONS['native_leaf_layout'] = dict(dump=str(dump), va_at_offset_zero='0x401000',
            records=native, capacity=3, serialized_fields=['bNum', 'attr_ids[bNum]', 'dwReset_id'],
            kind_serialized=False, vectors=vectors, native_executed=False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
