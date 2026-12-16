"""三款待核礼包的静态证据复核；不读写角色存档、不执行原客户端。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
RESOURCE = ROOT / 'static/gifts/npc401_resources_20261112'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static/mall'))
sys.path.insert(0, str(RESOURCE))

from decode_common_reward_ptt_20261112 import Reader, parse as parse_rewards
from decode_npc_drop_client import node, compare_snapshot
from gift_decoded_cached_rules import compile_pool, PENDING_SPECIAL_OFFER_BOXES, ZANHUA_GIFT

SOURCE_HASHES = {
    'static/gifts/item_gift_rows.json': '3adb31ff46a573ebd31a2341408ae21130dd1ea571ea85e428a9730db9078499',
    'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json': 'e98448250de5a5c0d88446aa57678c65a316c835d015514f45f16603360b5a13',
    'static/gifts/npc401_resources_20261112/plain_NpcDrop_candidate_184287161.bin': '1a209de451556d9ca47f8dd52f77df8bba56852acdc950e75d7b10586589f68e',
    'static/gifts/npc401_resources_20261112/GiftDropControlCfgTable_plain.bin': 'e3d407493b7ea3efeee43db856ff0b56c79921f0e831c415deb5af3c96e85963',
    'static/gifts/npc401_resources_20261112/GiftDropControlCfgTable_rows.json': '1c013fbe2466696e377c0b2bde05cf311d44031a489bfa5ee154f296f9881758',
    'static/mall/original_resource_audit_20261111.json': '96a9e2296379bc2b0431f796479382e6cfa81643719ce198598b3f368cf94622',
    'static/mall/medal_resources/common_reward_ptt_plain_probe_20261112.bin': '513c899588ae365bda0fd7bfe834325a3288b076c18e43a777186b6da2a819d4',
    'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin': '00e5b022ad2592af2662991328883bd8fd2f9388c78d532d4ac9d3383dadee5a',
}


def read_json(name):
    return json.loads((ROOT / name).read_bytes())


class ThreePendingGiftEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = read_json('static/mall/original_resource_audit_20261111.json')
        cls.items = read_json('static/gifts/item_gift_rows.json')['items']
        cls.saved_pools = {p['m_nId']: p for p in json.loads((RESOURCE / 'NpcDropTableClient_Retail_rows.json').read_bytes())}

    def test_retained_source_hashes(self):
        for name, expected in SOURCE_HASHES.items():
            with self.subTest(source=name):
                self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), expected)

    def test_item_scripts_present_in_original_record_slices(self):
        policies = read_json('static/mall/general_item_resources_20261112/normal_item_policy_rows.json')
        raw = (ROOT / 'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        scripts = {
            2491252: 'LuaAddActorMoney(1,1000000*GetItemBatchUseCount(),true);AddGoods(3000383,2*GetItemBatchUseCount(),true);LuaActorUseRandomBox(30324,true,GetItemBatchUseCount())',
            2491253: 'LuaAddActorMoney(1,1500000*GetItemBatchUseCount(),true);AddGoods(1801578,1*GetItemBatchUseCount(),true);LuaActorUseRandomBox(30325,true,GetItemBatchUseCount())',
            1801419: 'ItemGiftDropReward(1010);LuaActorUseRandomBox(30288)',
        }
        for template, script in scripts.items():
            with self.subTest(template=template):
                key = str(template)
                self.assertEqual(self.items[key]['other_effect'], script)
                self.assertEqual(self.items[key]['batch_max'], 1 if template == 1801419 else 99)
                policy = policies[key]
                offset = policy['source_offset']
                self.assertIn(script.encode('utf-8'), raw[offset:offset + policy['source_size']])

    def test_npc_original_plaintext_and_selected_snapshots(self):
        reader = Reader((RESOURCE / 'plain_NpcDrop_candidate_184287161.bin').read_bytes())
        self.assertEqual((reader.qname(), reader.qname(), reader.number('<H')), ('NpcDropTable', 'NpcDropTable', 1))
        count = reader.number('<I')
        self.assertEqual(count, 1685)
        selected = {}
        offsets = {}
        for _ in range(count):
            offset = reader.pos
            row = node(reader, 'group')
            if row['m_nId'] in (30288, 30324, 30325):
                selected[row['m_nId']] = row
                offsets[row['m_nId']] = offset
        self.assertEqual(reader.qname(), 'QSSplitTableBase')
        self.assertEqual((reader.number('<H'), reader.number('<I')), (1, 0))
        self.assertEqual((reader.qname(), reader.number('<H')), ('GameObj', 2))
        self.assertEqual(reader.field('qstring'), 'Data.Table.NpcDropTable.NpcDropTableClient_Retail')
        reader.number('<I')
        self.assertEqual(reader.pos, len(reader.data))
        counts = dict(nodes=0, scalar_fields=0, activity_array_lengths=0, nested_array_lengths=0)
        snapshots = {p['id']: p for p in self.audit['npc_drop_client']['matches']}
        for pool_id in (30288, 30324, 30325):
            self.assertEqual(selected[pool_id], self.saved_pools[pool_id])
            compare_snapshot(selected[pool_id], snapshots[pool_id], 'group', counts)
        print('NPC_SELECTED_EVIDENCE ' + json.dumps(dict(plaintext_offsets=offsets, snapshot_comparisons=counts), sort_keys=True))

    def test_original_control_records_do_not_define_npc_independent_controls(self):
        reader = Reader((RESOURCE / 'GiftDropControlCfgTable_plain.bin').read_bytes())
        self.assertEqual((reader.qname(), reader.qname(), reader.number('<H')), ('GiftDropControlCfgTable', 'GiftDropControlCfgTable', 1))
        self.assertEqual(reader.number('<I'), 169)
        rows = []
        for _ in range(169):
            self.assertEqual(reader.number('<H'), 4)
            rows.append(dict(id=reader.field('i32'), type=reader.field('i32'),
                             drop_ids=reader.field('vector'), put_back_refresh=int(reader.field('bool'))))
        self.assertEqual(rows, json.loads((RESOURCE / 'GiftDropControlCfgTable_rows.json').read_bytes()))
        self.assertFalse(set(range(528, 539)) & {r['id'] for r in rows})
        control = next(r for r in rows if r['id'] == 1010)
        self.assertEqual(control, dict(id=1010, type=3, drop_ids=list(range(10155, 10162)), put_back_refresh=0))

    def test_zanhua_primary_fields_and_original_reward_records(self):
        drops = {r['id']: r for r in self.audit['drops']}
        expected = [
            (10155, 1803539, 1801417, 1, 1, (0, 60, 50, 199)),
            (10156, 1803541, 8103176, 1, 1, (0, 15, 10, 799)),
            (10157, 1803540, 1801424, 1, 1, (0, 70, 60, 99)),
            (10158, 1803542, 8103178, 1, 800, (0, 0, 0, 0)),
            (10159, 1803552, 1801418, 1, 75000, (0, 0, 0, 0)),
            (10160, 1803553, 1801418, 2, 19100, (0, 0, 0, 0)),
            (10161, 1803554, 1801418, 3, 4000, (0, 0, 0, 0)),
        ]
        original, _, _ = parse_rewards((ROOT / 'static/mall/medal_resources/common_reward_ptt_plain_probe_20261112.bin').read_bytes())
        self.assertEqual(len(original), 7685)
        rewards = {r['m_nId']: r for r in original}
        for drop_id, reward_id, item_id, count, weight, step in expected:
            with self.subTest(drop=drop_id):
                drop, reward = drops[drop_id], rewards[reward_id]
                self.assertEqual((drop['reward_id'], drop['prob']), (reward_id, weight))
                self.assertEqual(tuple(drop[k] for k in ('step_left', 'step_right', 'step_length', 'step_inc_prob')), step)
                self.assertEqual(drop['type'], 3 if drop_id <= 10157 else 0)
                self.assertEqual((reward['m_nItemIdArray'], reward['m_nItemNumArray'], reward['m_nItemBindArray']), ([item_id], [count], [1]))
                saved = self.audit['rewards'][str(reward_id)]
                self.assertEqual((saved['item_ids'], saved['item_counts'], saved['item_bind']), ([item_id], [count], [1]))

    def test_special_offer_pools_are_not_ordinary_pools(self):
        self.assertEqual(PENDING_SPECIAL_OFFER_BOXES, frozenset((2491252, 2491253)))
        for pool_id, total, independent in ((30324, 1550, list(range(528, 535))), (30325, 1252, list(range(535, 539)))):
            with self.subTest(pool=pool_id):
                pool = deepcopy(self.saved_pools[pool_id])
                nodes = pool['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_vecNpcDropItems']
                self.assertEqual(pool['is_limitplay'], 25)
                self.assertEqual(sum(n['m_nWeight'] for n in nodes), total)
                self.assertEqual([n['m_nIndepDropCtrlId'] for n in nodes if n['m_nIndepDropCtrlId']], independent)
                with self.assertRaisesRegex(ValueError, '^unrecovered_decoded_drop_group$'):
                    compile_pool(pool, {}, {})
                pool['is_limitplay'] = 0
                items = {str(n['m_nItemId']): dict(kind='normal') for n in nodes}
                with self.assertRaisesRegex(ValueError, '^unrecovered_decoded_item_control$'):
                    compile_pool(pool, items, self.audit['item_policies'])

    def test_zanhua_optional_pool_is_only_one_of_two_stages(self):
        self.assertEqual(ZANHUA_GIFT, 1801419)
        pool = self.saved_pools[30288]
        nodes = pool['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_vecNpcDropItems']
        items = {str(n['m_nItemId']): dict(kind='normal') for n in nodes}
        compiled = compile_pool(pool, items, self.audit['item_policies'])
        group, = compiled['groups']
        self.assertEqual(group['probability'], dict(numerator=2741397, denominator=16777216))
        self.assertEqual(group['total_weight'], 16340)
        self.assertEqual([c['weight'] for c in group['choices']], [100, 100, 100, 20, 20, 8000, 8000])
        self.assertTrue(all(c['grants'][0]['bound'] for c in group['choices']))
        self.assertEqual(self.items['1801419']['other_effect'], 'ItemGiftDropReward(1010);LuaActorUseRandomBox(30288)')


if __name__ == '__main__':
    unittest.main(verbosity=2)
