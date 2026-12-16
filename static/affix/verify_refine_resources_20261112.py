"""核对保留的原洗练资源；不启用洗练、不访问角色或运行游戏。"""
from pathlib import Path
import collections, hashlib, json, struct, sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import additional_attributes

TABLES = ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_tables.json'
CARDS = ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_item_rules.json'
SCALARS = ROOT/'static/affix/affix_item_cfg_scalars_20261111.json'
BASE = ROOT/'static/affix/b2b2d469b48241db822b6f408d4bb77e_item_rules.json'
POOLS = ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_pools.json'


def main():
    tables = json.loads(TABLES.read_bytes())
    cards = json.loads(CARDS.read_bytes())
    scalars = json.loads(SCALARS.read_bytes())['items']
    base = json.loads(BASE.read_bytes())
    for source in (tables, cards, base):
        assert source['read_only'] and source['stable'] and source['capture_complete']
    assert len({s['exe_sha256'] for s in (tables, cards, base)}) == 1
    assert cards['missing_items'] == []
    assert set(cards['items']) == {k for k, r in scalars.items() if r['iType'] == 0}
    matched = 0
    attributes = additional_attributes.rows()
    levels = collections.Counter()
    priorities = collections.Counter()
    attribute_ids = set()
    for key, row in cards['items'].items():
        assert all(row[k] == v for k, v in scalars[key].items())
        if key in base['items']:
            assert row == base['items'][key]
            matched += 1
        raw = bytes.fromhex(attributes[row['iAffixAttrId']]['raw'])
        level, group, priority = struct.unpack_from('<iii', raw, 0x18)
        assert level == row['QualityLv'] and group > 0 and priority in (1, 2)
        normalized = additional_attributes.normalize(row['iAffixAttrId'])
        assert not normalized['unresolved_nonzero'] and not any(normalized['effects'].values())
        levels[level] += 1
        priorities[priority] += 1
        attribute_ids.add(row['iAffixAttrId'])
    material_rows = tables['tables']['ResetAffixItemTable']['rows']
    materials = {struct.unpack_from('<i', bytes.fromhex(r['raw_hex']))[0]: r['integer_vectors']['0x8'] for r in material_rows}
    stages = []
    for row in tables['tables']['ResetAffixLevelTable']['rows']:
        raw = bytes.fromhex(row['raw_hex'])
        level, priority = struct.unpack_from('<ii', raw)
        vectors = row['integer_vectors']
        candidates, weights, luck = (vectors[x] for x in ('0x8', '0x20', '0x38'))
        assert len(candidates) == len(weights) == len(luck) > 0
        assert all(v > 0 for v in candidates + weights)
        assert priority in materials and len(vectors['0x58']) == len(materials[priority])
        assert all(v > 0 for v in vectors['0x58'])
        stages.append(dict(level=level, material_priority=priority,
                           material_ids=materials[priority], material_counts=vectors['0x58'],
                           candidate_levels=candidates, configured_weights=weights,
                           configured_luck_additions=luck, configured_luck_limit=struct.unpack_from('<i', raw, 0x50)[0],
                           configured_item_card_level=struct.unpack_from('<i', raw, 0x70)[0],
                           configured_item_card_quality=struct.unpack_from('<i', raw, 0x74)[0],
                           configured_player_level=struct.unpack_from('<i', raw, 0x78)[0]))
    assert [r['level'] for r in stages] == list(range(1, 13))
    pools = json.loads(POOLS.read_bytes())
    assert pools['read_only'] and pools['stable'] and pools['capture_complete']
    assert pools['exe_sha256'] == cards['exe_sha256']
    candidate_attributes = set()
    first_slot_attributes = set()
    first_slot_rows = 0
    for row in pools['rows']:
        raw = bytes.fromhex(row['raw_hex'])
        ids, weights = row['iEquipAdditionIDArray'], row['nResetWeightArray']
        assert len(ids) == len(weights) == len(row['fEquipAdditionWeightArray'])
        assert all(w >= 0 for w in weights) and sum(weights) > 0
        candidate_attributes.update(ids)
        # Native235C880 permits only enum0/2/4: 刃/衬/配. These are slot kinds,
        # not PVE/PVP domains. The other eligibility gates remain separate.
        if raw[0x104] == 0 and struct.unpack_from('<i', raw, 0x5c)[0] in (0, 2, 4):
            first_slot_attributes.update(ids)
            first_slot_rows += 1
    assert attribute_ids <= candidate_attributes
    # Native4811580 returns the first matching attr ID in the original vector.
    # Preserve scalar-capture order; never sort duplicate templates to guess it.
    by_attribute = {}
    for row in scalars.values():
        by_attribute.setdefault(row['iAffixAttrId'], str(row['ItemId']))
    assert first_slot_attributes <= by_attribute.keys()
    seed = {by_attribute[x] for x in first_slot_attributes}
    closure = set(seed)
    pending = list(seed)
    while pending:
        target = str(scalars[pending.pop()]['OutputItem'])
        if target != '0' and target not in closure:
            assert target in scalars
            closure.add(target)
            pending.append(target)
    out = dict(schema='original-affix-refine-resource-verification-v1',
               verified_ordinary_cards=len(cards['items']), matched_existing_mall_cards=matched,
               attribute_ids=len(attribute_ids), card_level_counts=dict(sorted(levels.items())),
               attribute_priority_counts=dict(sorted(priorities.items())), stages=stages,
               native_candidate_configuration=dict(rows=len(pools['rows']), candidate_attribute_ids=len(candidate_attributes),
                    matching_ordinary_attributes=len(attribute_ids & candidate_attributes),
                    first_slot_non_fybattle_rows=first_slot_rows, first_slot_template_ids=sorted(map(int, seed)),
                    subsequent_upgrade_template_ids=sorted(map(int, closure)),
                    boundary='模板集合是原静态配置覆盖范围上界，包含零权重变体；不是所有角色和等级均可抽到。还须应用235C880/235CA10的等级、品质和角色等级筛选。'),
               request_evidence={'single_draw': '0x4342', 'single_result': '0x4343',
                                 'keep_or_replace': '0x4344', 'keep_or_replace_result': '0x4345',
                                 'luck_query': '0x4346', 'luck_result': '0x4347',
                                 'repeated_draw': '0x4377', 'repeated_result': '0x4378',
                                 'select_repeated_result': '0x4379', 'select_repeated_ack': '0x437a',
                                 'query_repeated_results': '0x437b', 'repeated_results': '0x437c'},
               unresolved=['原客户端候选过滤和前缀/变体权重已定位；服务端抽取顺序及概率归一化函数尚未核实。',
                           '幸运值增加、达到上限后的抽取和归零时机尚未核实。',
                           '需要覆盖随机产物及其后续定向升级闭包的物品政策，再实现事务。',
                           '批量候选、保留/替换、断线重连及重放仍需实际事务验证。'],
               runtime_mutations=False, production_refine_enabled=False,
               historical_code_boundary='协议与字段定位来自保留历史代码；未宣称与当前运行代码逐字节一致。',
               source_hashes={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in
                              (Path(__file__), TABLES, CARDS, SCALARS, BASE, POOLS,
                               ROOT/'static/attributes/field_metadata.json', ROOT/'static/xinfa/additional_attribute_rows.json',
                               ROOT/'static/affix/random_refine_responses_native_20261112.txt',
                               ROOT/'static/affix/random_refine_registration_native_20261112.txt',
                               ROOT/'static/affix/random_refine_exact_functions_20261112.txt',
                               ROOT/'static/affix/random_refine_source_filter_native_20261112.txt',
                               ROOT/'static/affix/random_refine_library_filter_native_20261112.txt',
                               ROOT/'static/affix/random_refine_attribute_to_card_native_20261112.txt')})
    path = ROOT/'static/affix/refine_resource_verification_20261112.json'
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print('verified_cards', out['verified_ordinary_cards'], 'matched_mall', matched,
          'attribute_ids', len(attribute_ids), 'stages', len(stages), 'production_refine_enabled', False)


if __name__ == '__main__':
    main()
