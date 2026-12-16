"""复核家园风水和船帆染色原资源；不写角色存档、不放行商城。"""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static/mall'))
from decode_common_reward_ptt_20261112 import Reader

MALL = ROOT / 'static/mall'
ARCHIVE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
ITEMS = MALL / 'general_item_resources_20261112'


def original_chunk(source):
    with ARCHIVE.open('rb') as stream:
        stream.seek(source['offset'])
        data = stream.read(source.get('length', source.get('bytes')))
    if sha256(data).hexdigest() != source['sha256']:
        raise ValueError(f'原表片段哈希不符：{source["offset"]}')
    return data


def evidence():
    house = json.loads((MALL / 'house_construction_phase_wire_and_sources_20261120.json').read_bytes())
    chunks = {name: original_chunk(source) for name, source in house['sources'].items()}
    # 原表带有 XML 不接受的 [XlsProp] 属性，仅读取时移除该导出注记。
    material_xml = ET.fromstring(re.sub(rb' \[XlsProp\]="[^"]*"', b'', chunks['fs_material']))
    material_rules = {}
    for row in material_xml.findall('./m_Items/m_Items'):
        material_rules[row.attrib['iID']] = {
            'fields': dict(row.attrib),
            'arrays': {array.tag: [int(value.attrib['v']) for value in array] for array in row},
        }
    source = ITEMS / 'ItemTable_Retail_plain.bin'
    raw = source.read_bytes()
    crypto = json.loads((ITEMS / 'item_table_crypto_progress.json').read_bytes())
    if sha256(raw).hexdigest() != crypto['plain_sha256']:
        raise ValueError('普通道具原表哈希不符')
    offsets = json.loads((ITEMS / 'normal_item_policy_rows.json').read_bytes())
    fields = json.loads((ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json').read_bytes())
    item_rows = {}
    for tid in (575003, 575004, 9000101, 9000106, 9000107, 9000108, 9100501):
        index = offsets[str(tid)]
        reader = Reader(raw)
        reader.pos = index['source_offset']
        if reader.number('<H') != len(fields):
            raise ValueError(f'{tid} 道具字段数不符')
        row = {}
        for field in fields:
            name, kind = field['name'], field['kind']
            if name in ('ExpireCronArray', 'ExpireCron2Array'):
                value = [reader.field('qstring') for _ in range(reader.number('<I'))]
            elif kind == 'f32':
                value = reader.number('<f')
            elif kind == 'fvector':
                value = [reader.number('<f') for _ in range(reader.number('<I'))]
            else:
                value = reader.field(kind)
            row[name] = value
        if row['dwStringID'] != tid or reader.pos != index['source_offset'] + index['source_size']:
            raise ValueError(f'{tid} 道具记录边界或编号不符')
        item_rows[str(tid)] = dict(
            source_offset=index['source_offset'], source_size=index['source_size'],
            sha256=sha256(raw[index['source_offset']:reader.pos]).hexdigest(),
            name=row['szName'], quality_value=row['enumQuality'],
            categories=row['m_nCategoryArray'], description=row['szExplain'],
        )
    sail = json.loads((MALL / 'ship_sail_refit_original_contract_20261121.json').read_bytes())
    original_chunk(sail['dye_table'])
    original_chunk(sail['ship_part_table'])
    hulls = json.loads((MALL / 'original_ship_hulls_20261121.json').read_bytes())
    original_chunk(hulls['cfg'])
    original_chunk(hulls['equip_cfg'])
    prerequisites = json.loads((MALL / 'east_sea_sail_ability_prerequisites_original_20261121.json').read_bytes())
    quest = prerequisites['ancestor_quests']['43076']
    quest_xml = ET.fromstring(re.sub(rb' \[XlsProp\]="[^"]*"', b'', original_chunk(quest['source'])))
    payment_source = MALL / 'ship_sail_refit_payment_verified_20261121.json'
    unlock_source = json.loads(payment_source.read_bytes())['original_lock_and_training']['unlock_ability_table']
    unlock_expected = next(row for row in unlock_source['rows'] if row['ability'] == 5)
    unlock_reader = Reader(original_chunk(unlock_source))
    unlock_reader.pos = unlock_expected['offset']
    if unlock_reader.number('<H') != 6:
        raise ValueError('船帆改造术原记录字段数不符')
    unlock = dict(offset=unlock_reader.pos - 2, ability=unlock_reader.field('i32'),
                  hulls=unlock_reader.field('vector'), tips=unlock_reader.field('qstring'),
                  lock_prompt=unlock_reader.field('qstring'), name=unlock_reader.field('qstring'),
                  slots=unlock_reader.field('vector'))
    if unlock != unlock_expected:
        raise ValueError('船帆改造术导出与原记录不符')
    quality_sources = [
        dict(kind='historical_client_code', path=ROOT.parent / 'protect/out/client_text_nr2.bin',
             offset=74829240, length=228, address=0x4b5ddb8,
             sha256='9194fadf714e653087a9e9b47cb06c53c8428fbd22ee9d8d09505417b455bc59'),
        dict(kind='client_enum_names', path=ROOT.parent.parent / 'XVersion/WuXia_Client_dx12.exe',
             offset=82191096, length=192, address=0x5263af8,
             sha256='067306082dac4306740df09ca81d138708729981a152ef11e3a3c910b7fe978c'),
    ]
    quality_chunks = []
    for source in quality_sources:
        with source['path'].open('rb') as stream:
            stream.seek(source['offset'])
            chunk = stream.read(source['length'])
        if sha256(chunk).hexdigest() != source['sha256']:
            raise ValueError(f'品质枚举原始片段哈希不符：{source["kind"]}')
        quality_chunks.append(chunk)
    code, names = quality_chunks
    quality_names, quality_registration = {}, []
    for value in range(6):
        start = 0 if value == 0 else 33 + (value - 1) * 39
        second = start + (19 if value == 0 else 22)
        first_target = quality_sources[0]['address'] + start + 7 + struct.unpack_from('<i', code, start + 3)[0]
        second_target = quality_sources[0]['address'] + second + 7 + struct.unpack_from('<i', code, second + 3)[0]
        name = names[first_target - quality_sources[1]['address']:].split(bytes(1))[0].decode('ascii')
        second_name = names[second_target - quality_sources[1]['address']:].split(bytes(1))[0].decode('ascii')
        if (code[start:start + 3] != bytes.fromhex('4c8d05')
                or code[second:second + 3] != bytes.fromhex('488d15') or second_name != name):
            raise ValueError('品质枚举注册指令或双重名称不一致')
        if value == 0:
            if code[start + 7:start + 9] != bytes.fromhex('33d2') or code[second + 7:second + 9] != bytes.fromhex('33c9'):
                raise ValueError('零值品质枚举注册指令不符')
        elif (code[start + 7] != 0xba or code[second + 7] != 0xb9
              or struct.unpack_from('<I', code, start + 8)[0] != value
              or struct.unpack_from('<I', code, second + 8)[0] != value):
            raise ValueError('品质枚举注册值不一致')
        quality_names[value] = name
        quality_registration.append(dict(value=value, name=name,
            first_load=hex(quality_sources[0]['address'] + start),
            second_load=hex(quality_sources[0]['address'] + second),
            name_address=hex(first_target), second_name_address=hex(second_target)))
    quality_candidates = {tid: [int(rule_id) for rule_id, rule in material_rules.items()
                               if rule['fields']['iCategory'] == '40002'
                               and rule['fields']['enumItemQuality'] == quality_names[item_rows[tid]['quality_value']]]
                          for tid in ('575003', '575004')}
    from native_sailing_quests import CHAIN
    sources = [Path(__file__), payment_source,
               MALL / 'house_construction_phase_wire_and_sources_20261120.json',
               MALL / 'ship_sail_refit_original_contract_20261121.json',
               MALL / 'original_ship_hulls_20261121.json',
               MALL / 'east_sea_sail_ability_prerequisites_original_20261121.json',
               ROOT / 'housing_legacy_protocol.py', ROOT / 'housing_construction.py',
               ROOT / 'native_ship_refit.py', ROOT / 'native_ship_owner.py',
               ROOT / 'native_ship_parts.py', ROOT / 'native_sailing_quests.py']
    return dict(
        schema='housing-sail-original-evidence-20261127-v1',
        original_table_chunks_verified=10, item_table_sha256=sha256(raw).hexdigest(),
        item_rows=item_rows, fs_rules=material_rules,
        fs_export_matches_original=material_rules == house['fs_material_rules'],
        house_sources=house['sources'],
        sail_dyes=[row for row in sail['sail_dyes'] if row['cost_item'] == 9100501],
        hull_sail_slots={tid: [slot for slot in row['equips'] if slot[0] == 12]
                         for tid, row in hulls['hulls'].items()},
        quest_43076=quest,
        quest_43076_original_ability_values=[node.attrib['nShipAbilityId']
            for node in quest_xml.iter() if 'nShipAbilityId' in node.attrib],
        sail_unlock_ability=unlock, sail_unlock_ability_source=unlock_source,
        item_quality_registration=quality_registration,
        item_quality_sources=[dict(source, path=str(source['path'])) for source in quality_sources],
        item_quality_scope='历史客户端注册代码结合磁盘原枚举名称；不是当前运行内存或原服务端执行结果。',
        fs_quality_candidate_rules=quality_candidates,
        fs_candidate_scope='仅按已证实品质和40002分类筛选候选；不推定数量门槛、优先级、应用顺序和跨轮算法。',
        implemented_quest_chain=list(CHAIN),
        unknowns=[
            '原风水规则优先级的命中与累计算法、概率不足时的处理及最终等级抽取尚未重新证实。',
            '当前普通来源至自有可改装船体、43076能力5及12号槽实际解锁仍未闭环。',
        ],
        source_sha256={str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
                       for path in sources},
    )


class HousingSailOriginalEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = evidence()

    def test_fs_export_is_exactly_reproduced_from_original_table(self):
        self.assertTrue(self.facts['fs_export_matches_original'])
        self.assertEqual(len(self.facts['fs_rules']), 26)
        rules = [row['fields'] for row in self.facts['fs_rules'].values()
                 if row['fields']['iCategory'] == '40002']
        self.assertEqual(len(rules), 8)
        self.assertEqual({row['iHouseLevel'] for row in rules}, {'4'})
        self.assertEqual({row['iItemNum'] for row in rules}, {'1', '3'})

    def test_original_items_have_distinct_last_phase_promises(self):
        sword, mirror = (self.facts['item_rows'][str(tid)] for tid in (575003, 575004))
        self.assertEqual((sword['quality_value'], mirror['quality_value']), (3, 4))
        for row in (sword, mirror):
            self.assertIn(40002, row['categories'])
            self.assertIn('最后一轮', row['description'])
            self.assertIn('必定不会出现', row['description'])
        self.assertNotIn('石中隐玉', sword['description'])
        self.assertIn('石中隐玉', mirror['description'])

    def test_quality_symbols_are_zero_based_in_original_registration(self):
        registration = self.facts['item_quality_registration']
        self.assertEqual({row['name']: row['value'] for row in registration},
                         {f'ITEM_QUALITY_{value + 1}': value for value in range(6)})

    def test_fs_quality_candidates_match_actual_item_values(self):
        self.assertEqual(self.facts['fs_quality_candidate_rules'], {'575003': [23, 24], '575004': [25, 26]})
        self.assertEqual(self.facts['fs_rules']['23']['arrays']['iRatioPerThousandArray'], [400, 120, 45, 10])
        self.assertEqual(self.facts['fs_rules']['25']['arrays']['iRatioPerThousandArray'], [400, 700, 60, 15])

    def test_original_paint_costs_are_not_a_single_fifteen_item_rule(self):
        dyes = self.facts['sail_dyes']
        self.assertEqual({row['cost_quantity'] for row in dyes}, {15, 30, 50, 75, 100})
        self.assertEqual(next(row['cost_quantity'] for row in dyes if row['id'] == 20102), 15)
        self.assertEqual(next(row['cost_quantity'] for row in dyes if row['id'] == 20502), 100)

    def test_open_hulls_do_not_include_original_mall_gift_hull(self):
        slots = self.facts['hull_sail_slots']
        self.assertEqual({tid for tid, rows in slots.items() if not rows[0][1]}, {'9000101', '9000106'})
        self.assertEqual(slots['9000108'], [[12, 1, 4, 4]])

    def test_original_ability_reward_is_outside_current_quest_chain(self):
        self.assertEqual(self.facts['quest_43076']['fields']['nShipAbilityId'], '5')
        self.assertEqual(self.facts['quest_43076_original_ability_values'], ['5'])
        self.assertNotIn(43076, self.facts['implemented_quest_chain'])
        self.assertEqual(self.facts['implemented_quest_chain'][-1], 43046)
        self.assertEqual(self.facts['sail_unlock_ability']['ability'], 5)
        self.assertEqual(self.facts['sail_unlock_ability']['slots'], [12])
        self.assertIn(8, self.facts['sail_unlock_ability']['hulls'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--report']:
        print(json.dumps(evidence(), ensure_ascii=False, indent=2))
    else:
        unittest.main()
