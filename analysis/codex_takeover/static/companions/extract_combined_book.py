"""恢复原合击书、14门派学习分支及紫色技能书兑换；不运行游戏。"""
from pathlib import Path
from compression import zstd
from Crypto.Cipher import AES
import hashlib
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall.decode_common_reward_ptt_20261112 import Reader


def stamp(path):
    return dict(path=str(path.relative_to(ROOT)), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def main():
    prior = json.loads((ROOT/'static/mall/voucher_shopitem_original_rows_20261118.json').read_bytes())
    reflection = json.loads((ROOT/'static/fitting_lottery/shop_row_fields.json').read_bytes())
    calls = {row['name']: row['call'] for row in reflection['fields']}
    calls['dwID'] = '0x70bf50'
    kinds = {'0x70bf50':'i32', '0x70c600':'i32', '0x76bac0':'vector', '0x70c1c0':'bool',
             '0x70c4e0':'qstring', '0x70c440':'qstring', '0x70bb60':'float', '0x76aa70':'float_vector'}
    archive = ROOT.parents[1]/'SFC/TableBin.sfc'
    with archive.open('rb') as stream:
        stream.seek(prior['offset']-4)
        packed = stream.read(struct.unpack('<I', stream.read(4))[0])
    encoded = zstd.decompress(packed)
    prefix = b'\x08ShopItem'
    assert encoded.startswith(prefix)
    encrypted = encoded[len(prefix)+384:]
    key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
    # 原序列化器写入外层/内层同名类前缀；与历史完整明文哈希再次核对。
    first = AES.new(key, AES.MODE_ECB).decrypt(encrypted[:16])
    iv = bytes(a ^ b for a, b in zip(first, (prefix+prefix)[:16], strict=True))
    padded = AES.new(key, AES.MODE_CBC, iv).decrypt(encrypted)
    size = padded[-1]
    assert 1 <= size <= 16 and padded[-size:] == bytes([size])*size
    plain = padded[:-size]
    assert hashlib.sha256(plain).hexdigest() == prior['plain_sha256']
    reader = Reader(plain)
    assert reader.qname() == reader.qname() == 'ShopItem'
    assert reader.number('<H') == 1
    count = reader.number('<I')
    assert count == prior['rows']
    rows = {}
    for _ in range(count):
        start = reader.pos
        assert reader.number('<H') == len(prior['field_order'])
        row = {}
        for name in prior['field_order']:
            kind = kinds[calls[name]]
            if kind == 'float': value = reader.number('<f')
            elif kind == 'float_vector': value = [reader.number('<f') for _ in range(reader.number('<I'))]
            else: value = reader.field(kind)
            row[name] = value
        row.update(_offset=start, _size=reader.pos-start)
        rows[row['dwID']] = row
    assert len(rows) == count
    assert reader.qname() == 'QSSplitTableBase'
    assert reader.number('<H') == 1 and reader.number('<I') == 0
    assert reader.qname() == 'GameObj' and reader.number('<H') == 2
    assert reader.field('qstring') == prior['table'] and reader.number('<I') == prior['flags']
    assert reader.pos == len(plain)
    for old in prior['matched']:
        assert rows[old['dwID']] == old

    item_path = ROOT/'static/gifts/item_gift_rows.json'
    item = json.loads(item_path.read_bytes())['items']['1090132']
    mapping = re.findall(r'GetActorCareer\(\) == (\d+) then LearnChildSkill\((\d+)\)', item['other_effect'])
    assert len(mapping) == 14
    career_skills = {int(career): int(skill) for career, skill in mapping}
    assert set(career_skills) == set(range(14))
    rebuilt = 'if ' + ' elseif '.join(f'GetActorCareer() == {career} then LearnChildSkill({skill})'
                                     for career, skill in career_skills.items()) + ' end'
    assert item['other_effect'] == rebuilt
    from child_skill_books import combined_groups, SOURCE
    from child_skill_progression import rules
    assert set(career_skills.values()) == set(combined_groups())
    ranks = rules()[0]
    skill_rows = {str(skill): dict(first=skill, last=max(r[0] for r in ranks.values() if r[1] == skill),
                                  collection=ranks[skill][6]) for skill in career_skills.values()}
    binding_path = ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
    binding = None
    for line in binding_path.open(encoding='utf-8'):
        data = json.loads(line).get('payload', {})
        for row in data.get('rows', []):
            if row.get('template_id', row.get('id')) == 1090132:
                binding = row
    if binding is None: raise ValueError('原合击书绑定记录缺失')
    shop_path = ROOT/'static/mall/Data_Table_ShopTable_ShopTable.xml'
    shops = ET.fromstring(shop_path.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    attrs = next(dict(n.attrib) for n in shops.iter('mShops') if n.get('dwShopID') == '6002')
    selected = sorted((r for r in rows.values() if 6002 in r['dwShopIDArray']), key=lambda r:(r['nSortOrder'], r['dwID']))
    shelves = {}
    for row in selected:
        sid = row['dwID']
        blockers = [key for key in ('showCondition','buyCondition','timeLimitCondition','confirmCondition') if row[key]]
        shelves[str(sid)] = dict(shelf_id=sid, item_id=row['dwItemID'], item_name=row['szName'], quantity_per_unit=row['nPackNum'],
            costs=[dict(money_type=row[f'nMoneyType{i}'],cost_param1=row[f'nCost{i}Param1'],
                        price_param1=row[f'nPrice{i}Param1Array'],cost_range=row[f'nCost{i}Range'],
                        cost_param2=row[f'nCost{i}Param2Array']) for i in range(1,4)],
            condition_blockers=blockers, original_row_offset=row['_offset'],
            source=dict(shop_ids=row['dwShopIDArray'],bound=int(row['bBound']),limited=int(row['bLimit']),
                personal_limit=row['nPersonalLimit'],combine_limit=int(row['isCombineLimit']),reference_price=int(row['bReferencePrice']),
                suit_subitems=row['szSuitSubItemIDsArray'],time_limit_condition=int(row['timeLimitCondition']),
                teji=[row['nTeJi1'],row['nTeJi2']],max_buy_num=row['nMaxBuyNum'],buy_condition=row['buyCondition']))
    output = dict(schema='original-child-combined-book-v1', book=dict(item=item, binding_record=binding,
        career_skills=career_skills, ranks=skill_rows), shop=dict(shop_id=6002,attributes=attrs,shelf_ids=[r['dwID'] for r in selected]),
        shelves=shelves, original_shelves=selected,
        sources=dict(items=stamp(item_path),binding=stamp(binding_path),shops=stamp(shop_path),
                     skill_table=json.loads(SOURCE.read_bytes())['skill_table'],
                     shop_items=dict(archive=str(archive),offset=prior['offset'],plain_sha256=prior['plain_sha256'],
                                     rows=count,iv_hex=iv.hex(),previous_matched_rows=len(prior['matched']))),
        unavailable_legacy_books=dict(items=[1083303,1083306],missing_skill_groups=[30301,30601],
            reason='完整1120条ChildSkillTable没有这两个旧道具对应的等级记录，暂不授予无法装配/成长的技能。'))
    target = Path(__file__).with_name('child_combined_book_original_20261123.json')
    target.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(careers=len(mapping),binding=binding, shelves=shelves),ensure_ascii=False))


if __name__ == '__main__': main()
