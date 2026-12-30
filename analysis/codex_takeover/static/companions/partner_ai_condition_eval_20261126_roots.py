"""追既有条件指针出口的三个上层根；只写本文件同名前缀。"""
from pathlib import Path
import ast
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import partner_ai_condition_eval_20261126 as previous

p = previous.prior
n = p.native
STEM = Path(__file__).with_suffix('')
DATA = {}
ANCHORS = []


def data(va, size, role):
    key = f'data:{va:#x}+{size:#x}'
    if key not in DATA:
        raw = n.rd(va, size)
        assert len(raw) == size, key
        DATA[key] = dict(evidence_id=key, va=hex(va), length=size, role=role,
                         **p.location(va, size), raw_hex=raw.hex(),
                         sha256=hashlib.sha256(raw).hexdigest())
    return DATA[key]


def text(va, expected):
    raw = expected.encode('ascii') + b'\0'
    item = data(va, len(raw), expected)
    assert bytes.fromhex(item['raw_hex']) == raw, (hex(va), expected)
    return item


def anchor(entry, site, mnemonic, operands):
    code = p.span(entry)
    row = next(i for i in code['instructions'] if int(i['va'], 16) == site)
    assert (row['mnemonic'], row['operands']) == (mnemonic, operands), hex(site)
    ANCHORS.append(dict(evidence_id=code['evidence_id'], **row))


def qs_binding(raw):
    ins = {i.address: i for i in n.MD.disasm(raw, 0x2246C05)}
    assert sum(i.size for i in ins.values()) == len(raw)
    callback = ins[0x2246E09]
    name = ins[0x2246E16]
    target = callback.address + callback.size + callback.operands[1].mem.disp
    name_va = name.address + name.size + name.operands[1].mem.disp
    assert callback.mnemonic == 'lea' and callback.reg_name(callback.operands[0].reg) == 'rcx'
    assert callback.reg_name(callback.operands[1].mem.base) == 'rip'
    assert target == 0x2101E40, 'QSObjectGetValue callback mismatch'
    assert name_va == 0x5575B18, 'QSObjectGetValue name source mismatch'
    assert n.rd(name_va, 17) == b'QSObjectGetValue\0', 'QSObjectGetValue literal mismatch'
    assert (ins[0x2246E1D].mnemonic, ins[0x2246E1D].op_str) == ('mov', 'qword ptr [rax + 0x20], rcx')
    assert (ins[0x2246E37].mnemonic, ins[0x2246E37].op_str) == ('call', '0x3798430')
    assert (ins[0x2246E5D].mnemonic, ins[0x2246E5D].op_str) == ('call', '0x3791cb0')
    return dict(name='QSObjectGetValue', callback=hex(target), name_va=hex(name_va),
                callback_source='0x2246e09', callback_store='0x2246e1d [rax+0x20]',
                name_source='0x2246e16', name_build_call='0x2246e37 -> 0x3798430',
                registration_call='0x2246e5d -> 0x3791cb0')


def object_binding(raw):
    name_va, callback = struct.unpack('<QQ', raw)
    assert name_va == 0x55F2348, 'GetObjectValue name pointer mismatch'
    assert callback == 0x25AC620, 'GetObjectValue callback mismatch'
    assert n.rd(name_va, 15) == b'GetObjectValue\0', 'GetObjectValue literal mismatch'
    return dict(name='GetObjectValue', callback=hex(callback), name_va=hex(name_va),
                pair_va='0x64201c0', callback_slot='0x64201c8',
                table_base='0x641f420', table_count=0x37F, zero_based_index=218,
                table_end_exclusive=hex(0x641F420 + 0x37F * 16),
                registration_entry='0x2587060',
                delivery='0x25877c0 calls host virtual +0x100 with collected pair pointers')


def negative_control(label, raw, offset, replacement, check):
    changed = bytearray(raw)
    changed[offset:offset + len(replacement)] = replacement
    try:
        check(bytes(changed))
    except AssertionError as error:
        reason = str(error)
    else:
        raise AssertionError('Wrong binding accepted: ' + label)
    check(raw)
    return dict(case=label, input='in-memory parser byte copy only', rejected=True,
                rejection=reason, original_passed_after_restore=True,
                offset=offset, original_hex=raw[offset:offset + len(replacement)].hex(),
                changed_hex=replacement.hex())


def main():
    before = previous.watched()
    old_files = sorted(HERE.glob('partner_ai_condition_eval_20261126.*'))
    before.update({str(path): p.digest(path) for path in old_files})
    for path in (Path(__file__), Path(p.__file__), Path(previous.__file__),
                 HERE / 'partner_ai_condition_consumer_20261126.json',
                 HERE / 'partner_ai_condition_eval_20261126.json',
                 n.DUMP_PATH, n.MAP_PATH, n.EXE_PATH, previous.CORE / 'static/current_listen_static.py'):
        p.identity(path)
    parent = json.loads((HERE / 'partner_ai_condition_eval_20261126.json').read_bytes())
    for identity in parent['sources']:
        path = Path(identity['path'])
        assert path.stat().st_size == identity['bytes'] and p.digest(path) == identity['sha256'], str(path)
    assert [row['site'] for row in parent['next_reachable']['candidate_callers']] == [
        '0x13c4984', '0x2102350', '0x25acb8f']

    entries = (0x494A2C0, 0xA00570, 0x7101C0, 0x70F7A0, 0x710150, 0x82A3E0,
               0x712F90, 0x13C3840, 0x13C46F0, 0x13C47F0, 0x13C5240,
               0x13C7B60, 0x2101E40, 0x2246C05, 0x25AC620, 0x2587060)
    for entry in entries:
        p.span(entry)
    references = p.references({0x13C7B60: 'property application parent',
                               0x13C47F0: 'field path and value writer',
                               0x2101E40: 'QSObjectGetValue callback',
                               0x25AC620: 'GetObjectValue callback',
                               0x641F420: 'registered name/callback table'})
    assert [(row['site'], row['target']) for row in references] == [
        ('0x13c3edd', '0x13c7b60'), ('0x13c812b', '0x13c47f0'),
        ('0x2246e09', '0x2101e40'), ('0x2587094', '0x641f420')]
    assert all(row['aligned'] for row in references)

    # 只绑定这一张明确的原虚表，不要求整类只有一个COL/虚表。
    col_slot = data(0x5434AA8, 8, 'QSPrefabComponent vtable preceding COL pointer')
    assert struct.unpack('<Q', bytes.fromhex(col_slot['raw_hex']))[0] == 0x5AF3480
    col = data(0x5AF3480, 24, 'complete object locator')
    signature, offset, cd_offset, td_rva, hierarchy_rva, self_rva = struct.unpack('<6I', bytes.fromhex(col['raw_hex']))
    assert (signature, offset, cd_offset, n.IB + self_rva) == (1, 0, 0, 0x5AF3480)
    td = n.IB + td_rva
    assert td == 0x64C62A0
    text(td + 16, '.?AVQSPrefabComponent@@')
    data(td, 16, 'RTTI type descriptor header')
    vt = data(0x5434AB0, 0x58, 'selected QSPrefabComponent vtable through slot +0x50')
    assert struct.unpack_from('<Q', bytes.fromhex(vt['raw_hex']), 0x50)[0] == 0x13C3840
    prefab = dict(type_name='.?AVQSPrefabComponent@@', col='0x5af3480',
                  type_descriptor=hex(td), hierarchy_va=hex(n.IB + hierarchy_rva),
                  vtable='0x5434ab0', method_slot='+0x50', method='0x13c3840',
                  root_source='rcx saved as rsi; member +0xc0 is passed as the property list')
    for va, name in ((0x541B610, 'mPos'), (0x5400A98, 'mRotation'),
                     (0x543A8F8, 'mNewScale'), (0x543A8D8, 'data/avatars'),
                     (0x543A8E8, r'data\avatars'), (0x5575B18, 'QSObjectGetValue'),
                     (0x55F2348, 'GetObjectValue')):
        text(va, name)

    # 已登记条件容器 -> 反射索引输出。保留类型来源，不能只用A0步长作认定。
    cvt = data(0x538C450, 14 * 8, 'typed vector<stAIConditionItem> helper vtable')
    assert struct.unpack_from('<Q', bytes.fromhex(cvt['raw_hex']), 0x18)[0] == 0x82A3E0
    mvt = data(0x535DA30, 0x238, 'field descriptor vtable through +0x230')
    assert struct.unpack_from('<Q', bytes.fromhex(mvt['raw_hex']), 0x230)[0] == 0x710150
    qs_code = bytes.fromhex(p.span(0x2246C05)['raw_hex'])
    qs = qs_binding(qs_code)
    table = data(0x641F420, 0x37F * 16, 'table span selected by original loop base/count/stride')
    pair = data(0x64201C0, 16, 'GetObjectValue exact name/callback pair')
    obj = object_binding(bytes.fromhex(pair['raw_hex']))
    index = obj['zero_based_index'] * 16
    assert bytes.fromhex(table['raw_hex'])[index:index + 16] == bytes.fromhex(pair['raw_hex'])

    specifications = (
        (0x494A2C0, 0x494A574, 'call', '0xa00570'),
        (0x7101C0, 0x7101C0, 'mov', 'qword ptr [rcx + 0x50], rdx'),
        (0x712F90, 0x7131D5, 'call', 'qword ptr [rax + 0x230]'),
        (0x712F90, 0x7131DB, 'mov', 'qword ptr [rsi], rax'),
        (0x712F90, 0x7131DE, 'mov', 'rdi, qword ptr [rdi + 0x58]'),
        (0x13C3840, 0x13C3ED3, 'lea', 'rdx, [rsi + 0xc0]'),
        (0x13C3840, 0x13C3EDD, 'call', '0x13c7b60'),
        (0x13C7B60, 0x13C7C16, 'call', '0x13c5240'),
        (0x13C7B60, 0x13C7C1E, 'mov', 'qword ptr [rbp - 0x49], rax'),
        (0x13C7B60, 0x13C8100, 'mov', 'r14, qword ptr [rdi + 0x20]'),
        (0x13C7B60, 0x13C8120, 'lea', 'r8, [rbx + 0x20]'),
        (0x13C7B60, 0x13C8124, 'lea', 'r9, [r8 + 0x10]'),
        (0x13C7B60, 0x13C8128, 'mov', 'rdx, r14'),
        (0x13C7B60, 0x13C812B, 'call', '0x13c47f0'),
        (0x13C47F0, 0x13C482D, 'call', '0x71e490'),
        (0x13C47F0, 0x13C4927, 'mov', 'r14, qword ptr [rsi + rax]'),
        (0x13C47F0, 0x13C4933, 'mov', 'rcx, qword ptr [rax + 0x110]'),
        (0x13C47F0, 0x13C4975, 'mov', 'qword ptr [rbp - 0x40], r14'),
        (0x13C47F0, 0x13C4979, 'lea', 'r8, [rbp - 0x40]'),
        (0x13C47F0, 0x13C4984, 'call', '0x712f90'),
        (0x13C47F0, 0x13C49AC, 'mov', 'r8, rbx'),
        (0x13C47F0, 0x13C49AF, 'mov', 'rdx, qword ptr [rbp - 0x40]'),
        (0x13C47F0, 0x13C49B6, 'call', 'qword ptr [r9 + 0x220]'),
        (0x2101E40, 0x21021BA, 'call', '0x7005e0'),
        (0x2101E40, 0x21021BF, 'mov', 'qword ptr [rbp + 0x6f], rax'),
        (0x2101E40, 0x21022D7, 'call', '0x714ea0'),
        (0x2101E40, 0x21022E1, 'call', '0x6fe7a0'),
        (0x2101E40, 0x2102345, 'lea', 'r8, [rbp + 0x67]'),
        (0x2101E40, 0x2102350, 'call', '0x712f90'),
        (0x2101E40, 0x2102369, 'mov', 'rdx, qword ptr [rbp + 0x67]'),
        (0x2101E40, 0x2102380, 'call', 'qword ptr [rax + 0x208]'),
        (0x2101E40, 0x2102395, 'call', '0x2101960'),
        (0x2101E40, 0x210239A, 'mov', 'r12d, 1'),
        (0x2101E40, 0x2102498, 'mov', 'eax, r12d'),
        (0x25AC620, 0x25AC642, 'mov', 'rdx, qword ptr [rcx + 0x20]'),
        (0x25AC620, 0x25AC9AA, 'call', '0x7005e0'),
        (0x25AC620, 0x25AC9AF, 'mov', 'qword ptr [rbp + 0x6f], rax'),
        (0x25AC620, 0x25ACAD6, 'call', '0x714ea0'),
        (0x25AC620, 0x25ACAE0, 'call', '0x6fe7a0'),
        (0x25AC620, 0x25ACB84, 'lea', 'r8, [rbp + 0x67]'),
        (0x25AC620, 0x25ACB8F, 'call', '0x712f90'),
        (0x25AC620, 0x25ACBAA, 'mov', 'rdx, qword ptr [rbp + 0x67]'),
        (0x25AC620, 0x25ACBC1, 'call', 'qword ptr [rax + 0x208]'),
        (0x25AC620, 0x25ACBDD, 'call', '0x18d07d0'),
        (0x25AC620, 0x25ACBE9, 'call', '0x18a3310'),
        (0x2587060, 0x258709B, 'mov', 'r12d, 0x37f'),
        (0x2587060, 0x2587173, 'add', 'r15, 0x10'),
        (0x2587060, 0x2587177, 'sub', 'r12, 1'),
        (0x2587060, 0x258717B, 'jne', '0x25870b0'),
        (0x2587060, 0x25877BC, 'lea', 'rdx, [rbp - 0x18]'),
        (0x2587060, 0x25877C0, 'call', 'qword ptr [rax + 0x100]'))
    for spec in specifications:
        anchor(*spec)

    negatives = [negative_control('QSObjectGetValue callback wrongly paired with GetObjectValue',
                    qs_code, 0x2246E09 - 0x2246C05 + 3,
                    struct.pack('<i', 0x25AC620 - (0x2246E09 + 7)), qs_binding),
                 negative_control('GetObjectValue table callback wrongly paired with QSObjectGetValue',
                    bytes.fromhex(pair['raw_hex']), 8, struct.pack('<Q', 0x2101E40), object_binding)]

    spans = list(p.SPANS.values())
    for item in [*spans, *DATA.values()]:
        with Path(item['path']).open('rb') as stream:
            stream.seek(item['offset'])
            raw = stream.read(item['length'])
        assert raw.hex() == item['raw_hex'] and hashlib.sha256(raw).hexdigest() == item['sha256']
    assert all(item['decoded_bytes'] == item['length'] and not item['external_direct_jumps'] for item in spans)
    ast.parse(Path(__file__).read_text(encoding='utf-8'))
    after = {path: p.digest(path) for path in before}
    assert after == before, 'Watched source/evidence changed during this read-only analysis'
    validation = dict(retained_code_ranges=len(spans), retained_code_bytes=sum(s['length'] for s in spans),
                      data_ranges=len(DATA), instruction_anchors=len(ANCHORS),
                      aligned_references=len(references), root_sources_identified=3,
                      byte_ranges_verified=True, complete_range_decodes=True,
                      unresolved_external_direct_jumps=0, binding_negatives_rejected=len(negatives),
                      restored_bindings_passed=True, previous_source_identities_verified=len(parent['sources']),
                      unchanged_watched_files=len(before), old_eight_deliverables_unchanged=True,
                      python_ast_passed=True, proven_condition_predicates=0, proven_enum_mappings=0)
    result = dict(scope='Direct upper consumers of retained condition reflection output; static bytes only',
        sources=list(p.IDENTITIES.values()), native_map=n.MAP,
        constraints=dict(output_prefix=str(STEM), target_executed=False, provider_started=False,
                         real_save_access=False, production_modified=False),
        parent_evidence=str(HERE / 'partner_ai_condition_eval_20261126.json'),
        code_spans=spans, data_ranges=list(DATA.values()), anchors=ANCHORS, references=references,
        root_sources=dict(prefab=prefab, qs_object_get_value=qs, object_get_value=obj),
        pointer_boundary=dict(typed_vector='0x538c450 vector<stAIConditionItem>',
            element_getter='vtable +0x18 -> 0x82a3e0; begin + signed32(index)*0xa0',
            reflected_element_write='0x7131db [third argument] = element pointer',
            returned_metadata='0x7131de rdi = field descriptor +0x58; function returns metadata',
            conditional='This path returns a condition element only when the descriptor is the registered condition vector. The three callers do not establish that dynamic identity.'),
        findings=dict(observed=[
            'QSPrefabComponent RTTI +0x50 binds 0x13c3840; member +0xc0 feeds 0x13c7b60; named object lookup then a property-path/value pair feeds 0x13c47f0.',
            '0x13c4984 resolves a field and 0x13c49b6 passes the output slot plus input text to metadata +0x220. The no-dot path tests mPos/mRotation/mNewScale names.',
            '0x2101e40 is registered as QSObjectGetValue. It resolves root names through 0x7005e0 or 0x714ea0/0x6fe7a0, then consumes parsed fields through metadata +0x208 and 0x2101960.',
            '0x25ac620 is paired with GetObjectValue at 0x64201c0; original registration count 0x37f, stride 0x10 covers index 218. Parsed fields go through metadata +0x208, 0x18d07d0 and 0x18a3310.',
            'Every code range retained here is byte-covered and fully decoded; no known evaluator VA was discovered.'
        ], conclusions=[
            'These three paths are generic property read/write consumers, not evidence for a FightAI conditional dispatcher. Their metadata indirect targets remain descriptor-dependent.',
            'Their generic fields may include reflected data, but no caller here proves a partner FightAI condition root or reads +0/+4/+0x10 as a conditional predicate.',
            'Do not classify QSObjectGetValue success marker 1, string equality, or metadata callbacks as iType28/iOp semantics.'
        ], unknown=['The original condition-to-runtime alias/call edge, evaluator address and module.',
                    'iType28 predicate; whether iOp+4 is consumed or ignored; vecParams+0x10 operand source and predicate-defining callees.',
                    'Other iType 2/8/60/61 and iOp 1..6 meanings; original AI scheduling.'],
        minimal_missing=dict(kind='one original condition-origin call/alias edge plus the reachable type-28 predicate body',
            known_start='typed helper 0x538c450+0x18 / element output 0x7131db',
            missing_va_range=None,
            reason='No evaluator entry is established. The checked ranges have bytes, so an invented numerical missing range would be false.',
            requested_slice=['Original FightAI-row lookup/selection caller that takes a stAIConditionItem element (preserve root pointer and vector offset/stride).',
                             'Its next direct or resolved indirect call passing that element; include target identity for an indirect call.',
                             'Full callee from +0 iType dispatch through type28 return, with +4 consumed/ignored, +0x10 vector use and predicate-defining callees.'],
            stop_rule='Do not expand the three now-attributed generic roots or repeat registration/name/stride scans without a new FightAI alias anchor.',
            scope_limit='Bounded common seven-byte RIP and E8/E9 references in retained mapped regions; no exhaustive indirect/inlined/server search.')),
        negative_controls=negatives, watched_snapshot=before, validation=validation)
    report = f'''尚未得到原条件求值器；本轮把三个最近上层入口归属为通用属性读写，并补齐可重放的一手来源。类型28和iOp仍未解出，未修改生产。

1. 13C4984这条入口的根来源已确定。磁盘PE的5434AA8保存COL指针5AF3480；COL的type descriptor为64C62A0，原名.?AVQSPrefabComponent@@，offset=0且self RVA校验通过；所选虚表5434AB0的+50是13C3840。该完整函数将this保存在rsi，13C3ED3取成员+c0传给13C7B60。后者从输入条目取对象名，经13C7C16调用13C5240按名称取对象，再将属性路径和值缓存在this+d8树中；13C8120/124把相邻两个16字节字符串交给13C47F0。后者按点号拆路径、在目标+b0..b8对象列表里匹配元数据+110的名字，13C4984调用712F90，13C49AF把更新后的[rbp-40]交给元数据+220并传入值文本。无点号分支有mPos/mRotation/mNewScale文本判定。这是QSPrefabComponent属性应用来源；不能仅以共享反射调用将它命名为伙伴条件求值。这里的字符串比较布尔值也不属于iOp。

2. 2102350这条入口的注册名是QSObjectGetValue。2246C05..2246F0A完整原代码在2246E09取2101E40地址、2246E1D写入闭包槽+20，并在同一注册段通过2246E16取原名字5575B18，2246E37/5D构造名字并登记。2101E40从调用参数取文本路径，以7005E0按名字找对象，fallback为714EA0/6FE7A0；2102350取得字段对象槽，2102369读该槽，经2102380的元数据+208取值，再传给2101960。成功后r12d=1，清理后复制给eax；该返回标志来自字段输出流程，不是已证条件真假。

3. 25ACB8F这条入口的注册名是GetObjectValue。原PE的64201C0为两个qword：[55F2348原名GetObjectValue,25AC620函数]，不是虚表。2587060的2587094取表基址641F420、258709B设置计数37F、2587173每次前进10，实际覆盖至6422C10（末端不含）；该记录为从0开始的第218项。随后25877C0把所收集条目指针交给宿主虚表+100。未把后续连续名字/函数对误当成同一表：原循环计数才是边界。25AC620也按输入文本查对象与字段；25ACBAA读取更新后的[rbp+67]，25ACBC1交元数据+208，再经18D07D0和18A3310封装并输出字段值。

原条件指针来源仍保留严格限定：原vector<stAIConditionItem> helper虚表538C450的+18=82A3E0；字段描述符535DA30的+230=710150；712F90在7131D5调用+230，在7131DB写出元素地址，再在7131DE取元素元数据。只有字段描述符确为原条件向量，输出才可认作条件元素。本轮三个上层都未证明该动态字段身份，也未连出条件+0分派、+4比较和+10参数到谓词返回。它们已可从“尚待确认根身份的AI候选”中排除；不宣称这些通用接口绝不可能读取AI数据。

最小剩余证据已收敛为一条缺失的原调用/别名边：原FightAI行选择器或运行对象如何取得stAIConditionItem指针并交给求值入口。需要的最小切片依次是：保留根指针及向量偏移/步长的原调用者；传递元素的下一次直接调用或已解析的间接目标；该目标从+0分派经过类型28直到返回的完整body及决定谓词的被调体，同时确认+4被消费或忽略、+10参数来源。当前没有求值入口VA，因此missing_va_range=null；所有本轮已核范围均有保存字节，不能编造一个“缺失字节区间”，也不能说整份客户端无求值器。若实际消费者在原服务端，需该真实模块/切片；当前客户端通用反射链不能代替它。停止沿上述三个通用根、注册名称或A0步长反复扩展，取得新的FightAI别名锚点后再继续。

已查范围：上阶段原三复制体和第四复制体、typed getter与反射输出证据作为父记录保留；本轮新增三个根的完整上层/注册/对象查找体、所选QSPrefabComponent RTTI、确切GetObjectValue表记录和原循环边界。只扫保存映射区的常见7字节RIP及E8/E9引用并做完整入口解码校验，不覆盖所有内联、间接调用或未提供服务端。13C2BC0另一次读取被入口边界检查拒绝，未按任意窗口纳入；旧rtti_vector工具要求仅一张虚表，不适用于该类，改用已定位COL/self/type/vtable-slot逐项验证，未据工具断言失败推定字节缺失。

实际验证：{json.dumps(validation, ensure_ascii=False)}。两项有信息价值的负例只改内存输入：QSObjectGetValue闭包源故意错配到25AC620、GetObjectValue表回调故意错配到2101E40，均先拒绝；恢复各自原字节后通过。它们验证来源配对，不是生产行为修复或AI模拟。全部原始范围经文件offset重读、SHA和完整解码复核；前阶段八份交付及受监视生产/既有测试/共享文件前后SHA一致。本轮没有运行生产回归，不累加主会话257项；没有启动客户端、游戏、服务、GM、Ghidra或provider，没有访问真实存档。

JSON保留每一来源完整SHA、原字节/文件offset/范围SHA、指令锚点、四条引用及观察/结论/未知。历史dump代码与当前磁盘PE元数据各自注明来源，未宣称实时版本一致。所有地址为十六进制VA，范围末端不含。
产物前缀：{STEM}，四份.py/.json/.txt/.log。
'''
    STEM.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    STEM.with_suffix('.txt').write_text(report, encoding='utf-8')
    log = json.dumps(validation, ensure_ascii=False) + '\n' + '\n'.join(json.dumps(row, ensure_ascii=False) for row in negatives) + '\n'
    STEM.with_suffix('.log').write_text(log, encoding='utf-8')
    print(log, end='')


if __name__ == '__main__':
    main()
