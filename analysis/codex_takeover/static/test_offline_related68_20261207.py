"""核对历史关联表及已接入的奖励，未接入的道具仍不消耗。"""
from collections import Counter
from copy import copy, deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RESOURCE = ROOT / 'static/gifts/offline_related68_20261207.json'
RESOURCE_SHA256 = '51bfc89cde367f3715bd4e3f354362bc836cf6864aee47d161ae8c3b86665eec'
ACTOR = 281475032260659
ENABLED = {'1002332':'native_simple_rewards', '2410139':'native_simple_rewards', '88102':'native_cached_random'}


class RelatedTableBatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from gift_catalog import load_catalog
        from native_mall_catalog import MallCatalog

        raw = RESOURCE.read_bytes()
        if sha256(raw).hexdigest() != RESOURCE_SHA256:
            raise ValueError('Frozen related-table68 evidence changed')
        cls.data = json.loads(raw)
        cls.public = load_catalog()
        cls.mall_catalog = MallCatalog()

    def test_exact_approved_scope_and_all_original_rows_policies(self):
        from static.gifts.build_offline_related68_20261207 import POLICY

        text = POLICY.read_text(encoding='utf-8-sig')
        approved, end = json.JSONDecoder().raw_decode(text)
        self.assertEqual(text[end:], '\\n')
        scope = {key: row for key, row in approved['items'].items() if row['primary_mode'] == 'related_table_resolver'}
        self.assertEqual(len(scope), 68)
        self.assertEqual(set(self.data['sources']), set(scope))
        original = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
        for key, frozen in self.data['sources'].items():
            with self.subTest(source=key):
                self.assertEqual(frozen['approval'], scope[key])
                self.assertEqual(frozen['row'], original[key])
                self.assertEqual(frozen['policy'], policies[key])
                self.assertEqual(frozen['item'], items[key])

    def test_all_68_native_records_from_original_exact_offsets(self):
        from static.gifts.build_offline_related68_20261207 import native_rows

        policies = {key: entry['policy'] for key, entry in self.data['sources'].items()}
        actual = native_rows(self.data['sources'], policies)
        for key, row in actual.items():
            with self.subTest(source=key):
                self.assertEqual(row, self.data['sources'][key]['native_record'])

    def test_exact_reward_relation_retains_return_lifetime_and_binding(self):
        from native_item_lifetime import initial_fields, rules
        from career_transfer_rules import original_tables

        relation = self.data['exact_relations']['1002332']
        rewards = json.loads((ROOT / 'static/mall/medal_resources/common_reward_ptt_decoded_20261112.json').read_bytes())
        reward, = (row for row in rewards if row['m_nId'] == 1906377)
        self.assertEqual(reward, relation['reward'])
        self.assertEqual(self.data['sources']['1002332']['row']['reward_id'], reward['m_nId'])
        self.assertEqual((reward['m_nItemIdArray'], reward['m_nItemNumArray'], reward['m_nItemBindArray']),
                         ([180958, 180956], [1, 1], [1, 1]))
        now = 1796688000
        self.assertEqual(rules()['180956'], relation['original_lifetimes']['180956'])
        self.assertEqual(initial_fields(180956, now), (now + 30 * 86400, 0))
        basic = original_tables()['basic']['rows'][0]
        self.assertEqual(set(basic['ForwardItemIdsArray']), {180958})
        self.assertEqual(set(basic['BackwardItemIdsArray']), {180956})
        self.assertFalse(relation['consumer_complete'])
        current = self.public['items']['1002332']
        self.assertEqual(current['common_reward_id'], 1906377)
        self.assertEqual([(grant['template_id'],grant['count'],grant['bound']) for grant in current['grants']],
                         [(180958,1,True),(180956,1,True)])

    def test_disjoint_pending_groups_and_original_zero_consumption_preserved(self):
        self.assertEqual(self.data['reason_counts'], dict(Counter(entry['reason'] for entry in self.data['sources'].values())))
        self.assertEqual(sorted(self.data['reason_counts'].values()), [1, 11, 19, 37])
        zero = {key for key, entry in self.data['sources'].items() if entry['row']['use_num'] == 0}
        self.assertEqual(len(zero), 37)
        extent = {key for key, entry in self.data['sources'].items() if entry['item']['ext_param_type'] == 33}
        self.assertEqual(extent, set(map(str, range(19725, 19736))))
        for key in extent:
            self.assertEqual(self.data['sources'][key]['item']['type_param'], 0)
        self.assertEqual(self.data['enabled_sources'], [])
        self.assertEqual(self.data['new_usable_sources'], 0)
        self.assertEqual({key:self.public['items'][key]['mode'] for key in
                          self.data['sources'].keys() & self.public['items'].keys()}, ENABLED)

    def test_existing_index_and_keybox_table_do_not_supply_a_missing_link(self):
        index = json.loads((ROOT / self.data['bounded_xml_lookup']['index_path']).read_bytes())
        self.assertEqual(len(index), 83)
        self.assertEqual(sum(row['end'] + 9 - row['start'] for row in index), 10388438)
        pattern = re.compile(rb'(?<![0-9])(' + b'|'.join(key.encode() for key in self.data['sources']) + rb')(?![0-9])')
        with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as source:
            for entry in index:
                source.seek(entry['start'])
                block = source.read(entry['end'] + 9 - entry['start'])
                self.assertIsNone(pattern.search(block), entry['name'])
        audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
        self.assertEqual([row['box_id'] for row in audit['key_boxes']], self.data['key_box_table']['box_ids'])
        self.assertFalse(set(map(int, self.data['sources'])).intersection(self.data['key_box_table']['box_ids']))

    def test_remaining_gift_requests_reject_without_goods_wallet_or_disk_changes(self):
        from native_gifts import Gifts
        from native_items import NormalItem
        from native_mall import Mall
        from native_purchase_store import PurchaseStore

        now = 1796688000
        with TemporaryDirectory(prefix='offline_related68_') as folder:
            for key in self.data['sources'].keys() - ENABLED.keys():
                with self.subTest(source=key):
                    tid = int(key)
                    self.assertNotIn(key, self.public['items'])
                    self.assertIn(key, self.public['unsupported'])
                    catalog = copy(self.mall_catalog)
                    catalog.policies = {tid: self.mall_catalog.policies[tid]}
                    item = NormalItem(tid, 5, 1, 7)
                    bag = NS(items={(item.container, item.position): item},
                             effect_handler=NS(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.0))
                    owner = NS(actor=ACTOR, save_path=Path(folder) / (key + '.json'),
                               bag=bag, transfers=NS(stack_limits={}))
                    events = []
                    emit = lambda name, **fields: events.append((name, fields))
                    with patch('native_mall.PurchaseStore', side_effect=lambda *args, **kwargs:
                               PurchaseStore(*args, wall_clock=lambda: now, **kwargs)):
                        mall = Mall(owner, 'related68', emit, catalog=catalog)
                    role = dict(actor_id=ACTOR, career=5, level=200, model=bytes(4).hex())
                    gifts = Gifts(mall, role, 'related68', emit, catalog=self.public, clock=lambda: 100.0)
                    mall.persist()
                    before, disk = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    body = struct.pack('>BBHB', 3, 2, 7, 0) + bytes(4) + struct.pack('>HHHi', 1, 0, 0, 77)
                    raw = struct.pack('>IIIIQI', 28 + len(body), 0x3E80, 0, 1, ACTOR, 0x3E80) + body
                    packets = gifts.handle_request(0x3E80, raw)
                    ack = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x3E81)
                    self.assertLess(struct.unpack_from('>i', ack, 13)[0], 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), disk)


if __name__ == '__main__':
    unittest.main()
