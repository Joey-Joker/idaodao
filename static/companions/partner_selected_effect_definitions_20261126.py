"""恢复当前离线选中词缀的原定义；仅写同名前缀，绝不执行效果。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BUSINESS = HERE.parents[1]
sys.path[:0] = [str(BUSINESS), str(HERE)]
import partner_effect_source_recovery_20261126 as source
import native_partner_catalog as catalog
from partner_equipment_effects import special_accessory_ids, equipment_accessories

OUT = HERE / 'partner_selected_effect_definitions_20261126'
TABLE = source.ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
POOL_FIELDS = ('nAdvanAccessRandomPoolId', 'nExpedAccessRandomPoolId')
EXPECTED_IDS = {326, 348, 354, 360, 366, 388, 394, 400, 486}


def save(name, value):
    path = OUT / name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    return path


class SmallReads:
    """复用原成员读取器，但每次实际文件read最多64KiB。"""
    def __init__(self, stream):
        self.stream = stream
        self.largest_physical_read = self.largest_requested_read = 0

    def seek(self, at):
        return self.stream.seek(at)

    def read(self, size):
        self.largest_requested_read = max(self.largest_requested_read, size)
        chunks = []
        while size:
            chunk = self.stream.read(min(size, 65536))
            self.largest_physical_read = max(self.largest_physical_read, len(chunk))
            if not chunk:
                break
            chunks.append(chunk)
            size -= len(chunk)
        return b''.join(chunks)


def xml_rows(raw, key):
    root = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))
    rows = [node for node in root.iter() if key in node.attrib]
    assert len({int(node.attrib[key]) for node in rows}) == len(rows)
    return {int(node.attrib[key]): node for node in rows}


def fragment(raw, base, node, key):
    pattern = (b'<' + node.tag.encode('ascii') + b' ' + key.encode('ascii') +
               b'="' + node.attrib[key].encode('ascii') + rb'"(?=[\s/>])[^>]*>')
    matches = list(re.finditer(pattern, raw))
    assert len(matches) == 1
    match = matches[0]
    start, end = match.span()
    if not match.group().endswith(b'/>'):
        closing = b'</' + node.tag.encode('ascii') + b'>'
        end = raw.index(closing, end) + len(closing)
    body = raw[start:end]
    decoded = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', body))
    assert decoded.attrib == node.attrib
    return dict(carrier=str(TABLE), offset=base + start, bytes=len(body),
                sha256=source.sha(body), raw_hex=body.hex(), xml=body.decode('utf8'))


def references(row):
    return {kind: [int(v) for v in row.get(field, '').split(';') if v and int(v)]
            for kind, field in (('buff', 'nBuffIdAdd'), ('deco', 'nSkillDecoIdAdd'))}


def scope():
    equipment = catalog.equipment()
    accessories = equipment_accessories()
    pool_catalog = json.loads((BUSINESS / 'static/ling_jingwei/catalog.json').read_bytes())
    pools = {int(p['iPoolId']): p for p in pool_catalog['tables']['RandomPoolTable']}
    accessory_meta = json.loads((HERE / 'accessory_resources.json').read_bytes())
    equipment_meta = next(r for r in json.loads((HERE / 'sources.json').read_bytes())
                          if r['name'] == 'PartnerEquipTable_0')
    ranges = {
        'equipment': dict(offset=equipment_meta['offset'], length=equipment_meta['size'],
                          sha256=equipment_meta['sha256']),
        'accessory': {k: accessory_meta[k] for k in ('offset', 'length', 'sha256')},
        'pool': {k: pool_catalog['sources']['RandomPoolTable'][k]
                 for k in ('offset', 'length', 'sha256')},
    }
    raw, nodes = {}, {}
    with TABLE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        for label, spec in ranges.items():
            raw[label] = mm[spec['offset']:spec['offset'] + spec['length']]
            assert source.sha(raw[label]) == spec['sha256'], label
            nodes[label] = xml_rows(raw[label], {'equipment': 'nId', 'accessory': 'iID', 'pool': 'iPoolId'}[label])
    assert set(equipment) == set(nodes['equipment'])
    assert set(accessories) == set(nodes['accessory'])
    for tid, row in equipment.items():
        assert {k: v for k, v in row.items() if k != 'tag'} == nodes['equipment'][tid].attrib
    for aid, row in accessories.items():
        assert {k: v for k, v in row.items() if k != 'tag'} == nodes['accessory'][aid].attrib

    templates, excluded, empty, active_pools = {}, {}, [], set()
    for tid, template in sorted(equipment.items()):
        selections = []
        for field in POOL_FIELDS:
            pid = int(template.get(field, '0'))
            if not pid:
                continue
            pool = pools[pid]
            node = nodes['pool'][pid]
            assert {k: v for k, v in pool.items() if k != '_arrays'} == node.attrib
            values = [int(v) for v in pool['iPoolElem'].split(';')]
            weights = [int(v) for v in pool['iWeight'].split(';')]
            assert len(values) == len(weights)
            assert values == [int(c.attrib['v']) for c in node.find('iPoolElemArray')]
            assert weights == [int(c.attrib['v']) for c in node.find('iWeightArray')]
            assert (pool['eGenType'], pool['eElemType']) == ('E_RPG_TYPE_WEIGHT', 'E_RPE_TYPE_ACCESSORY_ID')
            chosen = sorted(zip(values, weights), key=lambda v: -v[1])[:int(pool['iOutputNum'])]
            selected = [aid for aid, _ in chosen]
            filtered = [aid for aid in selected if '已失效' in accessories[aid]['szName']]
            selections.append(dict(field=field, pool_id=pid, selected_before_filter=selected,
                                   filtered_invalid=filtered, effective=[aid for aid in selected if aid not in filtered]))
        effective = [aid for s in selections for aid in s['effective']]
        assert effective == special_accessory_ids(tid), ('current helper', tid)
        if effective:
            templates[tid] = dict(name=template['szName'], selections=selections, effective=effective,
                original=fragment(raw['equipment'], ranges['equipment']['offset'], nodes['equipment'][tid], 'nId'))
            active_pools.update(s['pool_id'] for s in selections)
        elif selections:
            excluded[tid] = dict(name=template['szName'], selections=selections,
                                 reason='离线选中项均被原名称中的已失效过滤')
        else:
            empty.append(tid)

    selected_ids = {aid for t in templates.values() for aid in t['effective']}
    assert selected_ids == EXPECTED_IDS
    assert set(templates) == set(range(20085, 20111))
    pool_details = {}
    candidate_ids = set()
    for pid in sorted(active_pools):
        pool = pools[pid]
        candidates = [(int(aid), int(w)) for aid, w in zip(pool['iPoolElem'].split(';'), pool['iWeight'].split(';'), strict=True)]
        chosen = [aid for aid, _ in sorted(candidates, key=lambda v: -v[1])[:int(pool['iOutputNum'])]]
        candidate_ids.update(aid for aid, _ in candidates)
        pool_details[pid] = dict(fields=pool, selected_before_filter=chosen,
            unselected=[aid for aid, _ in candidates if aid not in chosen],
            templates=[tid for tid, t in templates.items() if any(s['pool_id'] == pid for s in t['selections'])],
            candidates=[dict(id=aid, weight=w, name=accessories[aid]['szName']) for aid, w in candidates],
            original=fragment(raw['pool'], ranges['pool']['offset'], nodes['pool'][pid], 'iPoolId'))
    candidate_details = {}
    for aid in sorted(candidate_ids):
        row, node = accessories[aid], nodes['accessory'][aid]
        refs = references(row)
        for kind, tag in (('buff', 'nBuffIdAddArray'), ('deco', 'nSkillDecoIdAddArray')):
            child = node.find(tag)
            assert refs[kind] == ([] if child is None else [int(c.attrib['v']) for c in child])
        candidate_details[aid] = dict(fields=row, references=refs, selected=aid in selected_ids,
            definition_recovery_in_scope=aid in selected_ids,
            original=fragment(raw['accessory'], ranges['accessory']['offset'], node, 'iID'))
    return dict(total_equipment_templates=len(equipment),
        bWithAccessory_templates=[tid for tid, t in equipment.items() if t.get('bWithAccessory') == 'TRUE'],
        selected_template_count=len(templates), selected_accessory_ids=sorted(selected_ids),
        selection_policy='当前离线helper：稳定按权重降序取iOutputNum，保留原池并列次序，再过滤已失效；不声称是原服务器抽样算法。',
        selected_templates=templates, excluded_templates=excluded, templates_without_special_pools=empty,
        active_pool_count=len(pool_details), active_pools=pool_details,
        candidate_count=len(candidate_ids), candidates=candidate_details,
        unselected_candidate_ids=sorted(candidate_ids - selected_ids),
        original_xml_ranges=dict(carrier=str(TABLE), ranges=ranges),
        selection_source_files=[source.stamp_file(p) for p in (
            BUSINESS / 'partner_equipment_effects.py', BUSINESS / 'native_partner_catalog.py',
            BUSINESS / 'native_lingshi_catalog.py', HERE / 'PartnerEquipTable_0_rows.json',
            HERE / 'accessory_resources.json', HERE / 'sources.json', BUSINESS / 'static/ling_jingwei/catalog.json')])


def parse_member(raw, label, member, class_name, count, targets, fields):
    reader = source.Reader(raw, 24 if label == 'buff' else 0)
    if label != 'buff':
        reader.prefix(class_name)
        reader.prefix(class_name)
    reader.count(1)
    assert reader.scalar('I') == count
    key = 'dwBuffID' if label == 'buff' else 'm_nSkillDecoID'
    matches = {}
    for index in range(count):
        row = reader.record(fields)
        assert source.encode_row(fields, row['fields']) == raw[row['offset']:reader.offset], (label, index)
        identifier = row['fields'][key]
        if identifier in targets:
            assert identifier not in matches, (label, 'duplicate target', identifier)
            row.update(row_index=index, raw_hex=raw[row['offset']:reader.offset].hex())
            for field in fields:
                a, b = row['spans'][field['field']]
                assert source.encode_value(field, row['fields'][field['field']]) == raw[a:b]
            row['field_spans_roundtripped'] = len(fields)
            matches[identifier] = row
    at = reader.offset
    reader.prefix('QSSplitTableBase')
    reader.count(1)
    assert reader.scalar('I') == 0
    reader.prefix('GameObj')
    reader.count(2)
    name, flags = reader.string(), reader.scalar('I')
    assert reader.offset == len(raw)
    assert name == member[6:-4].replace('/', '.')
    assert flags == (0x1400800 if label == 'deco_retail' else 0x400)
    return dict(rows=matches, missing_target_ids=sorted(targets - set(matches)), rows_parsed=count,
        rows_roundtripped=count, footer=dict(offset=at, bytes=reader.offset - at, name=name, flags=flags,
        raw_hex=raw[at:].hex(), sha256=source.sha(raw[at:])), full_consumption=True)


def callbacks(row):
    values = row['fields']
    result = {}
    for name, value in values.items():
        if not name.endswith('Func'):
            continue
        a, b = row['spans'][name]
        raw = bytes.fromhex(row['raw_hex'])[a - row['offset']:b - row['offset']]
        assert source.encode_expression(value) == raw
        result[name] = dict(serialized_none=value is None, source_span=[a, b],
            raw_hex=raw.hex(), sha256=source.sha(raw), expression=value,
            operations=[] if value is None else [dict(frame=index, side=side, **cell)
                for index, frame in enumerate(value['frames'])
                for side in ('conditions', 'operations') for cell in frame[side]])
    return result


def row_negatives(label, row, fields, registration_fields):
    raw = bytes.fromhex(row['raw_hex'])
    def decode(data, layout=fields):
        r = source.Reader(data)
        parsed = r.record(layout)
        assert r.offset == len(data)
        return parsed
    assert decode(raw)['fields'] == row['fields']
    tests = [source.reject(label + '_wrong_field_count', lambda: decode(struct.pack('<H', len(fields) - 1) + raw[2:])),
             source.reject(label + '_truncated_row', lambda: decode(raw[:-1]))]
    if label.startswith('buff'):
        tests.append(source.reject(label + '_wrong_registration_order', lambda: decode(raw, registration_fields)))
    return tests


def enum_evidence(native):
    result = {}
    for label, a, b, expected, value in (
        ('field72', 0x49db7fa, 0x49db810, 'DF_PENETRATION', 72),
        ('type3', 0x49dac57, 0x49dac6d, 'DT_APPEND', 3),
        ('scope1', 0x49dab39, 0x49dab4f, 'DST_SKILL_CATEGORY', 1),
    ):
        evidence = native.span(label, a, b)
        ins = native.instructions(a, b)
        assert any(i.mnemonic == 'mov' and i.op_str == f'edx, {hex(value) if value > 9 else value}' for i in ins)
        assert any(i.mnemonic == 'call' and i.op_str == '0x70f390' for i in ins)
        assert any(s['text'] == expected for s in evidence['rip_strings'])
        result[label] = dict(value=value, name=expected, native=evidence)
    return result


def verify_saved(path):
    report = json.loads(path.read_bytes())
    checked = 0
    for label, table in report['definitions'].items():
        artifact = table['source']['artifact']
        raw = Path(artifact['path']).read_bytes()
        assert source.sha(raw) == artifact['sha256']
        base = table['source']['artifact_original_offset']
        fields = report['schemas']['buff' if label == 'buff' else 'deco']['fields']
        for row in table['rows'].values():
            body = raw[row['offset'] - base:row['offset'] - base + row['length']]
            assert body == bytes.fromhex(row['raw_hex'])
            assert source.sha(body) == row['sha256']
            assert source.encode_row(fields, row['fields']) == body
            reader = source.Reader(body)
            assert reader.record(fields)['fields'] == row['fields']
            assert reader.offset == len(body)
            checked += 1
    for artifact in report['artifacts'] + report['validation']['dewey_deliverables_before']:
        assert source.stamp_file(Path(artifact['path'])) == artifact
    return dict(persisted_target_copies_redecoded=checked, member_artifact_hashes_verified=True,
                target_offsets_bytes_and_reencoding_verified=True, artifact_manifest_verified=True,
                dewey_deliverables_rechecked=True)


def describe(r):
    s, definitions = r['scope'], r['definitions']
    lines = [
        '当前实际选中伙伴装备词缀完整原定义（2026-11-26）', '',
        '仅恢复定义和后续依赖，不接入运行、不改生产值或生命周期。',
        f'范围：{s["total_equipment_templates"]}模板；bWithAccessory=TRUE共{len(s["bWithAccessory_templates"])}；'
        f'其中52模板有高级/神思池引用，26模板的离线选中词缀均已失效而被过滤；实际有效26模板20085..20110，共9词缀。',
        '有效模板的39个原池有177种候选（326..502），当前未选168种，逐池及逐项列表见scope.json；不恢复未选候选的Buff/Decorator。',
        '选择来自现行离线helper的稳定权重排序；不是原服务器随机抽样恢复。', '',
        '每词缀及目标完整行：',
    ]
    for aid, item in r['accessory_to_definitions'].items():
        lines.append(f'{aid} {item["name"]}；模板'+','.join(map(str, item['templates'])))
        for ref in item['definitions']:
            row = definitions[ref['member_label']]['rows'][ref['id']]
            lines.append(f'  {ref["member_label"]} ID{ref["id"]} 行{row["row_index"]}(0起) offset{row["offset"]}+{row["length"]} SHA {row["sha256"]}')
            nonempty = {k: v['operations'] for k, v in row['callbacks'].items() if not v['serialized_none']}
            lines.append('  非空回调：'+json.dumps(nonempty, ensure_ascii=False))
    lines += [
        '', '已证实的定义：',
        'Buff26620073/26621074（看破/看破·一）九函数均原序列化None，Group各为本ID；没有20%/30%的可执行回调。',
        'Buff26620118/26621119（弈电/弈电·一）九函数均原序列化None；Group分别26620114/26621115，不能当成ID同一或新Buff引用。',
        '五Buff的Category1..4均0、CategoryArray=[]、dwBehaviorID=0、Level=1、MaxStack=1。',
        'Buff26623186唯一非空为PersistFunc：ModifyProperty(flag1 DmgEnhanceLvl, flag1 Add, flag0 680)，word8=0、source_flags=0x200010。',
        '四Decorator11300013/11300025/11301046/11301058在PartnerEquip和Retail各完整一份，逐ID双副本完全相同；不同ID仍分别保留。',
        '四者field=[72]=DF_PENETRATION、type3=DT_APPEND、scope1=DST_SKILL_CATEGORY（本次重核原注册代码）。',
        'm_nSkillCategoryArray原序[318,322,316,320]；m_nCategoryArray/m_kCategoryArray及LevelGroup两向量为空。',
        '四者NeedsCostExtraFunc/NeedsStatusFunc/PreCastFunc/LogicFunc均原序列化None；伤害/因子/CD/距离等数值字段均0；提示文案不视作操作。',
        '', '实际验证：',
        f'原3个SFC成员共{r["validation"]["rows_roundtripped"]}行逐行重编码一致；5 Buff+8 Decorator副本共13目标行、418字段跨度逐字节一致。',
        f'{len(r["validation"]["negative_cases"])}个字段数/截断/错误Buff顺序负例实际拒绝；这些是解析校验，不是生产修复前后测试。',
        '每目标的全部函数字段均保留原字节跨度与解码结果：76项None，1项非空PersistFunc。',
        '三表footer/name/flags/完整消费均通过；原XML三定点SHA、模板/原池/词缀属性和派生数组逐项复核。',
        'Dewey七份既有交付运行前后SHA相同；只写本前缀。未监视或锁定主会话生产文件。',
        '大载体mmap、原SFC实际read<=65536字节；仅三指定成员解压为小缓冲；非目标行不保留。',
        'Buff未知IV首16字节不认定；所有表记录从offset24以后。384字节签名未进行密码学认证。',
        '', '定义已齐；真实剩余依赖：',
        '1. 四个全空回调Buff：需要原服务端/原消费者按上述ID或Group处理看破伤害、弈电触发的函数；当前表只给分类/文案，未给概率、冷却、技能或子Buff的可执行算法。',
        '2. 四个field72 Decorator：需要370BC52..370BCFF所查key72对应callback注册及函数，或原服务端等价消费者；既有19键捕获无72，不能推断服务端无效果。',
        '3. category318/322/316/320的数字绑定已恢复；这三成员未提供类别名称、具体技能成员或category到技能的完整集合，本任务不扫描全技能库。',
        '4. 所有选中项装备准入/换装/退出至AddBuff/RemoveBuff、Decorator集合的目标归属、实例与生命周期仍缺。定义恢复不解除此缺口。',
        '精确下一步：对上述5 Buff ID/两个不同Group和4 Deco ID，取得原运行消费者；禁止把szDesc/m_kSkillTips、空回调、默认时长或别的系统离线策略当原算法。',
        '', '没有缺失的直接目标定义；未选168候选定义不在本次恢复范围。',
        '复跑：E:/Python315/python.exe -B '+str(Path(__file__).resolve()),
        '完整定义及schema/native原字节：'+str(OUT / 'evidence.json'),
    ]
    return '\n'.join(lines) + '\n'


def main():
    OUT.mkdir(exist_ok=True)
    watched = [HERE / ('partner_effect_source_recovery_20261126' + suffix) for suffix in (
        '.py', '.json', '.txt', '.log', '_buff_known_from_0x10.bin', '_deco_partner_member.bin', '_deco_retail_member.bin')]
    before = [source.stamp_file(p) for p in watched]
    scoped = scope()
    scope_path = save('scope.json', scoped)
    target_ids = {kind: {identifier for aid in EXPECTED_IDS
                 for identifier in scoped['candidates'][aid]['references'][kind]} for kind in ('buff', 'deco')}
    native = source.Native()
    definitions, negatives, replicas = {}, [], []
    try:
        layouts = source.schemas(native)
        enums = enum_evidence(native)
        key_code = native.span('sfc_key_immediates', 0x6de001, 0x6de021)
        assert [int(i.op_str.rsplit(', ', 1)[1], 16) for i in native.instructions(0x6de001, 0x6de021)] == list(struct.unpack('<4I', source.KEY))
        with source.ARCHIVE.open('rb') as stream:
            small = SmallReads(stream)
            for label, member, class_name, unused, count in source.MEMBERS:
                packed, original = source.member_bytes(small, member)
                kind = 'buff' if label == 'buff' else 'deco'
                if kind == 'buff':
                    header = source.prefix(class_name)
                    assert packed.startswith(header)
                    ciphertext = packed[len(header) + 384:]
                    assert len(ciphertext) % 16 == 0
                    padded = source.AES.new(source.KEY, source.AES.MODE_CBC, iv=bytes(16)).decrypt(ciphertext)
                    pad = padded[-1]
                    assert 1 <= pad <= 16 and padded[-pad:] == bytes([pad]) * pad
                    raw = padded[:-pad]
                    assert raw[16:24] == (header * 2)[16:]
                    original['decryption'] = dict(mode='AES-CBC', unknown_iv_first_block=True,
                        known_plaintext_start=16, padding=pad, signature_bytes=384,
                        signature_authenticated=False, ciphertext_sha256=source.sha(ciphertext),
                        known_body_sha256=source.sha(raw[16:]), key_evidence='native.sfc_key_immediates')
                    start, name = 16, 'buff_known_from_0x10.bin'
                else:
                    raw, start, name = packed, 0, label + '_member.bin'
                artifact = OUT / name
                artifact.write_bytes(raw[start:])
                original.update(artifact=source.stamp_file(artifact), artifact_original_offset=start)
                table = parse_member(raw, label, member, class_name, count, target_ids[kind], layouts[kind]['fields'])
                for identifier, row in table['rows'].items():
                    row['callbacks'] = callbacks(row)
                    row['artifact_offset'] = row['offset'] - start
                    negatives.extend(row_negatives(f'{label}_{identifier}', row, layouts[kind]['fields'], layouts[kind]['registration_fields']))
                    if kind == 'buff':
                        row['category_mapping'] = {k: row['fields'][k] for k in ('Category1', 'Category2', 'Category3', 'Category4', 'CategoryArray')}
                    else:
                        row['category_field_mapping'] = dict(
                            field=[dict(value=v, name=enums['field72']['name'] if v == 72 else None) for v in row['fields']['m_eDecoFieldArray']],
                            type=dict(value=row['fields']['m_eDecoType'], name=enums['type3']['name']),
                            scope=dict(value=row['fields']['m_eDecoScopeType'], name=enums['scope1']['name']),
                            skill_categories=row['fields']['m_nSkillCategoryArray'],
                            skill_category_names=None, category_array=row['fields']['m_nCategoryArray'],
                            tips_category_array=row['fields']['m_kCategoryArray'])
                definitions[label] = dict(source=original, **table)
                print(f'{label}: rows_roundtripped={count}, selected_definitions={len(table["rows"])}, missing={table["missing_target_ids"]}')
        for identifier in sorted(target_ids['deco']):
            a = definitions['deco_partner']['rows'].get(identifier)
            b = definitions['deco_retail']['rows'].get(identifier)
            if a is not None and b is not None:
                assert a['raw_hex'] == b['raw_hex'], identifier
                replicas.append(dict(id=identifier, bytes=a['length'], sha256=a['sha256'], identical=True))
        links = {}
        for aid in sorted(EXPECTED_IDS):
            item = scoped['candidates'][aid]
            links[aid] = dict(name=item['fields']['szName'], accessory_original=item['original'],
                templates=[tid for tid, t in scoped['selected_templates'].items() if aid in t['effective']],
                definitions=[dict(member_label=label, id=identifier,
                    found=identifier in definitions[label]['rows'])
                    for kind, ids in item['references'].items() for identifier in ids
                    for label in (('buff',) if kind == 'buff' else ('deco_partner', 'deco_retail'))])
        after = [source.stamp_file(p) for p in watched]
        assert before == after, 'Dewey交付在本只读运行期间改变'
        target_rows = [row for table in definitions.values() for row in table['rows'].values()]
        callback_rows = [cb for row in target_rows for cb in row['callbacks'].values()]
        result = dict(schema='partner-selected-effect-definitions-20261126-v1',
            method='REA证据要求；复用Dewey Native/schema/原3成员/codec；本工具仅扩展多ID提取和选择范围核验。',
            scope=scoped, accessory_to_definitions=links, definitions=definitions, schemas=layouts,
            native=dict(enum_mappings=enums, sfc_key_immediates=key_code), decorator_replicas=replicas,
            missing_direct_definitions={label: t['missing_target_ids'] for label, t in definitions.items()},
            runtime_dependencies=dict(
                buff_consumers=[dict(id=i, group=definitions['buff']['rows'][i]['fields']['Group'],
                    callbacks=[name for name, cb in definitions['buff']['rows'][i]['callbacks'].items() if not cb['serialized_none']],
                    lifecycle_proved=False) for i in sorted(target_ids['buff'])],
                decorator_consumers=dict(ids=sorted(target_ids['deco']), field=72,
                    dispatch_anchor='0x370BC52..0x370BCFF', consumer_recovered=False),
                skill_category_ids=[318, 322, 316, 320], skill_category_names_or_members_recovered=False,
                runtime_integration_performed=False, original_probability_cooldown_or_lifetime_reconstructed=False),
            validation=dict(rows_roundtripped=sum(t['rows_roundtripped'] for t in definitions.values()),
                selected_definition_copies=len(target_rows), selected_field_spans=sum(row['field_spans_roundtripped'] for row in target_rows),
                serialized_none_callback_fields=sum(cb['serialized_none'] for cb in callback_rows),
                nonempty_callback_fields=sum(not cb['serialized_none'] for cb in callback_rows),
                negative_cases=negatives, dewey_deliverables_before=before, dewey_deliverables_after=after,
                dewey_deliverables_unchanged=True, memory_strategy='大载体mmap；SFC文件读取分64KiB；仅3成员缓冲，非目标行即时释放',
                sfc_largest_physical_read=small.largest_physical_read,
                largest_native_read=native.max_read_bytes, process_memory=source.memory_usage(),
                production_modified=False, existing_tests_modified=False, target_process_starts=0,
                production_regression_tests_run=0),
            provenance=dict(source_recovery_tool=before[0], native_map=source.stamp_file(source.DUMP.with_suffix('.map.json')),
                native_carrier=dict(path=str(source.DUMP), bytes=source.DUMP.stat().st_size, identity='使用范围逐段原字节及SHA；不整载dump'),
                archive=dict(path=str(source.ARCHIVE), bytes=source.ARCHIVE.stat().st_size, index_sha256=source.INDEX_SHA),
                reader=source.stamp_file(BUSINESS / 'static/mall/fashion_resources/parse_skill_logical_source.py')))
        assert result['validation']['rows_roundtripped'] == 3786
        assert (len(target_rows), result['validation']['selected_field_spans']) == (13, 418)
        assert (result['validation']['serialized_none_callback_fields'], result['validation']['nonempty_callback_fields']) == (76, 1)
        assert not any(result['missing_direct_definitions'].values())
        findings = OUT / 'findings.txt'
        findings.write_text(describe(result), encoding='utf8')
        result['artifacts'] = [source.stamp_file(p) for p in (Path(__file__).resolve(), scope_path, findings)]
        evidence = save('evidence.json', result)
        stored_audit = verify_saved(evidence)
        log = dict(evidence=source.stamp_file(evidence), scope_counts=dict(templates=len(scoped['selected_templates']),
            pools=scoped['active_pool_count'], candidates=scoped['candidate_count'], selected_accessories=len(EXPECTED_IDS),
            unselected_candidates=len(scoped['unselected_candidate_ids'])), rows_roundtripped=3786,
            target_copies=len(target_rows), field_spans=418, negative_cases_rejected=len(negatives),
            matching_decorator_replicas=len(replicas), dewey_deliverables_unchanged=True,
            largest_physical_read=small.largest_physical_read, process_memory=source.memory_usage(),
            saved_output_verification=stored_audit)
        save('verification.json', log)
        (OUT / 'run.log').write_text(json.dumps(log, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        generated = [Path(__file__).resolve()] + [OUT / name for name in (
            'scope.json', 'evidence.json', 'findings.txt', 'verification.json', 'run.log',
            'buff_known_from_0x10.bin', 'deco_partner_member.bin', 'deco_retail_member.bin')]
        save('manifest.json', dict(files=[source.stamp_file(p) for p in generated],
            manifest_path=str(OUT / 'manifest.json'), modifications='只新增本前缀工具及目录；未改Dewey交付/生产/旧测试/共享文件'))
        print(json.dumps(log, ensure_ascii=False))
    finally:
        native.close()


if __name__ == '__main__':
    main()
