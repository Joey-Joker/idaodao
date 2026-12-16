"""从已解密原资源提取料理口味、等级和伙伴锻造保底。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / 'static/mall')]
from decode_common_reward_ptt_20261112 import Reader
from native_child_catalog import food_trust


def main():
    source = ROOT / 'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin'
    raw = source.read_bytes()
    policies = json.loads((source.parent / 'normal_item_policy_rows.json').read_bytes())
    field_path = ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json'
    fields = json.loads(field_path.read_bytes())
    foods = {}
    for tid in food_trust():
        reader = Reader(raw)
        reader.pos = start = policies[str(tid)]['source_offset']
        assert reader.number('<H') == len(fields)
        row = {}
        for field in fields:
            if field['name'] in ('ExpireCronArray', 'ExpireCron2Array'):
                value = [reader.field('qstring') for _ in range(reader.number('<I'))]
            elif field['kind'] == 'f32':
                value = reader.number('<f')
            elif field['kind'] == 'fvector':
                value = [reader.number('<f') for _ in range(reader.number('<I'))]
            else:
                value = reader.field(field['kind'])
            row[field['name']] = value
        assert row['dwStringID'] == tid
        foods[str(tid)] = dict(name=row['szName'], level=row['nFoodLevel'], flavors=row['eFoodFlavorArray'],
                              offset=start, bytes=reader.pos - start)
    table_source = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
    with table_source.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        at = data.find(b'<PartnerEquipBaoDiTable>')
        assert at >= 0
        start = data.rfind(b'<NewObj', 0, at)
        end = data.find(b'</NewObj>', at) + len(b'</NewObj>')
        document = data[start:end]
    rows = [dict(tag='m_vecPartnerEquipBaoDiRes', **dict(re.findall(r'(\w+)="([^"]*)"', text)))
            for text in re.findall(r'<m_vecPartnerEquipBaoDiRes ([^>]*nId=[^>]*)/>', document.decode())]
    assert len(rows) == 3
    (HERE / 'PartnerEquipBaoDiTable_0_rows.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf8')
    evidence = dict(sources=dict(
        items=dict(path=str(source.relative_to(ROOT)), sha256=hashlib.sha256(raw).hexdigest()),
        fields=dict(path=str(field_path.relative_to(ROOT)), sha256=hashlib.sha256(field_path.read_bytes()).hexdigest()),
        guarantees=dict(path='analysis/server_build/out/tablebin_decomp.bin', offset=start,
                        bytes=len(document), sha256=hashlib.sha256(document).hexdigest())),
        native=dict(flavor_formatter='0x3aad440', food_level_registration='0x4b51328',
                    food_flavor_registration='0x4b51461', flavor_enum='0x4b5aff0'), foods=foods)
    (HERE / 'companion_care_original_20261123.json').write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(dict(foods=len(foods), examples=list(foods.items())[:2], guarantees=rows,
               levels=sorted({r['level'] for r in foods.values()}),
               flavors=sorted({f for r in foods.values() for f in r['flavors']})))


if __name__ == '__main__':
    main()
