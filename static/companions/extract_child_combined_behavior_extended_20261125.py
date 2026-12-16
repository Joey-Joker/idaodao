"""只读原包，扩展师妹合击动作证据；不改写既有证据或运行源码。"""
import argparse
import base64
import json
import re
import struct
from datetime import datetime

import extract_child_combined_behavior as original

HERE = original.HERE
OUTPUT = HERE / 'child_combined_behavior_extended_20261125.json'
REQUEST = HERE / 'child_combined_runtime_sources_20261125.json'
PARSE_ERRORS = (ValueError, AssertionError, KeyError, struct.error, UnicodeError)
EXTENDED_RANGES = (
    ('m_vecDashBehaviorSet', 'dash', 'stDashBehavior', 0x4a3b780, 0x4a3c979),
    ('m_vecDisappearSet', 'disappear', 'stDisappearBehavior', 0x4a4b1f0, 0x4a4bbee),
    ('m_kTrailEffectBehaviorSet', 'trail', 'stTrailEffectBehavior', 0x4a4bc00, 0x4a4c9c4),
    ('m_kFullScreenMotionBlurBehaviorSet', 'full_screen_blur', 'stFullScreenMotionBlurBehavior', 0x4a1f950, 0x4a20892),
    ('m_kFlowingColorBehaviorSet', 'flow_color', 'stFlowingColorBehavior', 0x4a28a70, 0x4a296b8),
    ('m_vecShowAttackAreaSet', 'show_attack_area', 'stShowAttackAreaBehavior', 0x4a468a0, 0x4a47b4c),
    ('m_vecPopTalkBehaviorSet', 'pop_talk', 'stPopTalkBehavior', 0x4a33150, 0x4a338ae),
    ('m_kCastBarBehaviorSet', 'cast_bar', 'stCastBarBehavior', 0x4a60230, 0x4a60bea),
    (None, 'flow_config', 'QSFlowColorConfig', 0x4a296c0, 0x4a2af3e),
)
NESTED = {
    ('full_screen_blur', 'mCenter'): 'vec2_extended',
    ('show_attack_area', 'm_DiffuseColor'): 'vec4_extended',
    ('trail', 'mOffset1'): 'vec3', ('trail', 'mOffset2'): 'vec3',
    ('trail', 'mTrailConfig'): 'trail_config',
    ('flow_color', 'mConfig'): 'flow_config',
    ('flow_config', 'mColor'): 'colorb_extended',
    **{('flow_config', key): 'vec2_extended' for key in
       ('mBaseScale', 'mBaseSpeed', 'mMaskScale', 'mMaskSpeed', 'mUVMapScale', 'mUVMapSpeed')},
    ('trail_config', 'mUvAdjustment'): 'vec4_extended',
    ('trail_config', 'mDiffuseColor'): 'colorb_extended',
    ('trail_config', 'mColorFadeSpeed'): 'colorb_extended',
}


def optimized_trail_schema():
    native = original.reflection.s
    fields = []
    field = constructor = None
    for ins in native.MD.disasm(native.rd(0x74abf0, 0x74c411-0x74abf0), 0x74abf0):
        if ins.mnemonic == 'lea' and ins.op_str.startswith('rdx,'):
            for operand in ins.operands:
                if operand.type == native.X86_OP_MEM and operand.mem.base == native.X86_REG_RIP:
                    name = native.string(ins.address+ins.size+operand.mem.disp)
                    if name and name.startswith('m'):
                        field = (name, hex(ins.address))
                        constructor = None
        if ins.mnemonic == 'call':
            if ins.op_str in set(original.base.SCALARS) | {'0x70c610', '0x70c440', '0x70cb30'}:
                constructor = (ins.op_str, hex(ins.address))
            if any(op.type == native.X86_OP_MEM and op.mem.disp == 0x1b8 for op in ins.operands):
                assert field and constructor, hex(ins.address)
                fields.append(dict(field=field[0], field_va=field[1], constructor=constructor[0],
                    constructor_va=constructor[1], registration_va=hex(ins.address)))
    assert len(fields) == 26
    return fields


def configure_extended():
    native = original.reflection.s
    evidence = {}
    for member, kind, class_name, start, end in EXTENDED_RANGES:
        fields = original.native_schema(start, end)
        evidence[kind] = dict(class_name=class_name, start_va=hex(start), end_va=hex(end),
            **byte_evidence(native.rd(start, end-start), 0, end-start), raw_fields=fields)
        original.base.SCHEMAS[kind] = original.base.normalize(kind, fields)
        if member:
            atom_field, = [row for row in original.base.SCHEMAS['atom'] if row['field'] == member]
            factory = int(atom_field['constructor'], 16)
            calls = []
            for ins in native.MD.disasm(native.rd(factory, 0x140), factory):
                if ins.mnemonic == 'call' and ins.op_str.startswith('0x'):
                    if ins.op_str == '0x7101c0':
                        break
                    calls.append(int(ins.op_str, 16))
            wrapper = calls[-1]
            vtables = []
            for ins in native.MD.disasm(native.rd(wrapper, 0x39), wrapper):
                if ins.mnemonic == 'lea' and ins.op_str.startswith('rcx,'):
                    for op in ins.operands:
                        if op.type == native.X86_OP_MEM and op.mem.base == native.X86_REG_RIP:
                            vtables.append(ins.address+ins.size+op.mem.disp)
            vtable, = vtables
            rtti = original.hierarchy(vtable)
            assert class_name in rtti['base_classes'][0], (member, rtti)
            evidence[kind]['vector_binding'] = dict(atom_field=atom_field,
                factory_va=hex(factory), factory_code=byte_evidence(native.rd(factory, 0x139), 0, 0x139),
                element_wrapper_constructor_va=hex(wrapper),
                element_wrapper_code=byte_evidence(native.rd(wrapper, 0x39), 0, 0x39), rtti=rtti)
            original.base.ATOM_TYPES[member] = kind
    fields = optimized_trail_schema()
    original.base.SCHEMAS['trail_config'] = fields
    evidence['trail_config'] = dict(start_va='0x74abf0', end_va='0x74c411', raw_fields=fields,
        **byte_evidence(native.rd(0x74abf0, 0x74c411-0x74abf0), 0, 0x74c411-0x74abf0),
        note='优化构建按任意寄存器+0x1b8虚表登记提取；0x70c610枚举构造大小4，原字段值按int32保留。')
    for kind, field_name, count in [('full_screen_blur', 'mCenter', 2),
        ('show_attack_area', 'm_DiffuseColor', 4),
        *[('flow_config', key, 2) for key in ('mBaseScale', 'mMaskScale', 'mUVMapScale')]]:
        fields = original.base.SCHEMAS[kind]
        at = next(i for i, field in enumerate(fields) if field['field'] == field_name)
        inner = fields[at+1:at+1+count]
        assert [field['field'] for field in inner] == list('xyzw')[:count]
        del fields[at+1:at+1+count]
    evidence['nested_layouts'] = {kind+'.'+field: nested for (kind, field), nested in NESTED.items()}
    evidence['nested_layout_note'] = ('原类型登记包含Vector2/3/4、QSVec2f、QSColorb、QSTrailParam、'
        'QSFlowColorConfig；每个嵌套记录单独核对字段数与读取边界。QSColorb大小4，保留四个原byte。')
    return evidence


class ExtendedReader(original.EvidenceReader):
    def record(self, kind):
        if kind in ('vec2_extended', 'vec4_extended', 'colorb_extended'):
            start = self.offset
            count = 2 if kind == 'vec2_extended' else 4
            assert self.scalar('H') == count, (kind, start)
            values = [self.scalar('B' if kind == 'colorb_extended' else 'f') for _ in range(count)]
            return dict(values=values, **original.stamp(self.raw, start, self.offset))
        extended_kinds = {row[1] for row in EXTENDED_RANGES} | {'trail_config'}
        if kind not in extended_kinds:
            return super().record(kind)
        start = self.offset
        fields = original.base.SCHEMAS[kind]
        count = self.scalar('H')
        assert count == len(fields), (kind, start, count, len(fields))
        out = {}
        for field in fields:
            key, ctor = field['field'], field['constructor']
            if (kind, key) in NESTED:
                value = self.record(NESTED[kind, key])
            elif key == 'mAttachedAvatars':
                count = self.scalar('I')
                assert count <= 4096, (kind, key, count)
                value = [self.scalar('i') for _ in range(count)]
            elif ctor in ('0x70c4e0', '0x70c440'):
                value = self.string(key)
            elif ctor == '0x70c610':
                value = self.scalar('i')
            else:
                value = self.scalar(original.base.SCALARS[ctor])
            out[key] = value
        out.update(original.stamp(self.raw, start, self.offset))
        return out


def identity(path):
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=original.sha(raw))


def byte_evidence(raw, start, end):
    return dict(**original.stamp(raw, start, end), end_offset_exclusive=end,
                read_bytes_base64=base64.b64encode(raw[start:end]).decode('ascii'))


def parse_row(raw, start, nested, reader_type=ExtendedReader):
    reader = reader_type(raw, start, nested)
    try:
        row = reader.record('skill')
    except PARSE_ERRORS as exc:
        frames = []
        trace = exc.__traceback__
        while trace:
            frame = trace.tb_frame
            if frame.f_code.co_name != 'parse_row':
                values = {key: frame.f_locals[key] for key in
                          ('kind', 'key', 'name', 'start', 'count', 'ctor')
                          if key in frame.f_locals and isinstance(frame.f_locals[key], (str, int))}
                frames.append(dict(function=frame.f_code.co_name, line=trace.tb_lineno, **values))
            trace = trace.tb_next
        return dict(complete=False, consumed=byte_evidence(raw, start, reader.offset),
                    partial_record=reader.root,
                    first_failure=dict(type=type(exc).__name__, message=str(exc),
                        cursor_offset=reader.offset, field_stack=frames,
                        next_64_bytes_hex=raw[reader.offset:reader.offset+64].hex(),
                        next_check='沿 field_stack 最内层字段的原反射 constructor 和登记地址核对嵌套类型；'
                                   '对照该 cursor 的字段计数及后继完整行，区分缺少结构与边界错位。'))
    return dict(complete=True, consumed=byte_evidence(raw, start, reader.offset), record=row)


def fetch_table(stream, index, name):
    member = 'Cache/' + name.replace('.', '/') + '.bin'
    encoded, source = original.fetch(stream, index, member)
    prefix = encoded[:encoded[0]+1]
    ciphertext_start = len(prefix)+384
    ciphertext = encoded[ciphertext_start:]
    assert len(ciphertext) % 16 == 0, name
    iv = (b'0'+prefix[1:]).ljust(16, b'\0')[:16]
    plain = original.AES.new(original.KEY, original.AES.MODE_CBC, iv=iv).decrypt(ciphertext)
    padding = plain[-1]
    assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding])*padding, name
    raw = plain[:-padding]
    assert raw.startswith(prefix+prefix), name
    header_start = len(prefix)*2
    count, version, rows = struct.unpack_from('<HII', raw, header_start)
    assert (count, version) == (2, 45), (name, count, version)
    source.update(table=name, path_hash_hex=f'{original.path_hash(member):016x}',
                  frame_offset=source['length_offset']+4,
                  frame_end_offset_exclusive=source['length_offset']+4+source['compressed_size'],
                  encoded_bytes=len(encoded), encoded_sha256=original.sha(encoded),
                  ciphertext_offset_in_encoded=ciphertext_start, iv_hex=iv.hex(),
                  prefix_hex=prefix.hex(), padding_bytes=padding,
                  decrypted_bytes=len(raw), decrypted_sha256=original.sha(raw),
                  table_header=byte_evidence(raw, header_start, header_start+10),
                  table_header_fields=dict(field_count=count, version=version, rows=rows),
                  records_start=header_start+10)
    return raw, source


def extract(baseline=False):
    protected = [HERE / 'extract_child_combined_behavior.py',
                 HERE / 'child_combined_behavior_20261123.json', REQUEST, original.LOOKUP]
    before = [identity(path) for path in protected]
    request = json.loads(REQUEST.read_bytes())
    groups = request['missing_behavior_ids_by_group']
    target_ids = {bid for bids in groups.values() for bid in bids}
    assert len(groups) == 13 and len(target_ids) == 68
    schema_evidence, nested = original.configure()
    extended_evidence = {} if baseline else configure_extended()
    reader_type = original.EvidenceReader if baseline else ExtendedReader
    native = original.reflection.s
    dependency_dir = original.reflection.HERE
    result = dict(schema='child-combined-original-behavior-extended-v1', evidence_label_date='2026-11-25',
        verified_local_time=datetime.now().astimezone().isoformat(),
        evidence_kind='只读原包与已有原生代码快照；没有启动客户端或反编译引擎',
        requested_groups=groups, protected_inputs=before,
        parse_mode='original_baseline' if baseline else 'extended',
        parser=identity(original.pathlib.Path(__file__)),
        native_sources=[identity(path) for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH)],
        native_source_note='原生text是既有历史快照，PE只用于保存文件的元数据和RTTI；没有声明当前运行字节等价。',
        schema_dependencies=[identity(dependency_dir / name) for name in (
            'cylinder_binary_reflection_schemas_20261112.json',
            'cylinder_extra_reflection_schemas_20261112.json',
            'peach_original_buff_behaviors_20261112.json',
            'youyu_state_animation_reflection_probe_20261112.json',
            'youyu_morpheme_param_reflection_probe_20261112.json',
            'youyu_map_skill_key_reflection_probe_20261112.json')],
        reflection=schema_evidence,
        extended_reflection=extended_evidence,
        schema_fields=original.base.SCHEMAS,
        atom_types=original.base.ATOM_TYPES,
        behavior_sources=[], behaviors={}, missing=[], failures=[],
        limitations=[
            '按原 SkillBehavior.xml 目录中的全部 MenPai 成员定位目标；不声称其他目录无重号。',
            '目标完整字段读取及紧接下一完整根记录分别验证；不将目标字节搜索称为全表遍历。',
            '原时间、角色、Strike、DamageBehavior、KeyEvent保留原字段；未确认消费方的时间单位、'
            '分支选择、玩家/师妹绑定、伤害触发与调度语义。',
            '唐门 BehaviorID=0 的已知逻辑子技能是14131101至14131140（首阶段分支）；'
            '纠正旧独立 findings 中“末段40级”的文字，不改写旧证据。'])
    occurrences = {bid: [] for bid in target_ids}
    raws = {}
    with original.ARCHIVE.open('rb') as stream:
        header = stream.read(12)
        assert struct.unpack('<III', header) == (0x1a434653, 4, 11011)
        index_bytes = stream.read(11011*12)
        assert original.sha(index_bytes) == original.INDEX_SHA
        index = dict(struct.iter_unpack('<QI', index_bytes))
        root, root_source = original.fetch(stream, index, 'Data/Table/SkillBehavior.xml')
        names = [value.decode('ascii') for value in re.findall(rb'RefObj="([^"]+)"', root)]
        selected = [name for name in names if name.startswith('Data.Table.SkillBehavior.MenPai.')]
        assert len(selected) == 14 and len(set(selected)) == 14
        result['archive'] = dict(path=str(original.ARCHIVE), bytes=original.ARCHIVE.stat().st_size,
            header_hex=header.hex(), index_offset=12, index_bytes=len(index_bytes),
            index_sha256=original.sha(index_bytes), behavior_directory=dict(**root_source,
                **byte_evidence(root, 0, len(root))), searched_tables=selected)
        for name in selected:
            raw, source = fetch_table(stream, index, name)
            result['behavior_sources'].append(source)
            raws[name] = raw
            for bid in sorted(target_ids):
                marker = struct.pack('<Hi', len(original.base.SCHEMAS['skill']), bid)
                start = raw.find(marker)
                while start >= 0:
                    occurrences[bid].append((name, start))
                    start = raw.find(marker, start+1)
    cache = {}
    for bid, positions in sorted(occurrences.items()):
        if len(positions) != 1:
            result['missing'].append(dict(behavior_id=bid, occurrences=positions,
                next_check='无匹配时读取同一 SkillBehavior.xml 的非 MenPai 成员；多匹配时逐条按完整结构和原逻辑引用核验。'))
            continue
        name, start = positions[0]
        raw = raws[name]
        key = name, start
        if key not in cache:
            cache[key] = parse_row(raw, start, nested, reader_type)
        parsed = cache[key]
        entry = dict(table=name, groups=[group for group, bids in groups.items() if bid in bids],
                     marker_occurrences_in_searched_tables=1, **parsed)
        if parsed['complete']:
            assert parsed['record']['mID'] == bid
            end = parsed['consumed']['end_offset_exclusive']
            next_key = name, end
            if next_key not in cache:
                cache[next_key] = parse_row(raw, end, nested, reader_type)
            successor = cache[next_key]
            entry['next_record_check'] = successor
            if successor['complete']:
                entry['next_record_check']['mID'] = successor['record']['mID']
                assert successor['record']['_serialized_offset'] == end
                assert successor['record']['mID'] != bid
                entry['boundary_verified'] = True
            else:
                entry['boundary_verified'] = False
                result['failures'].append(dict(behavior_id=bid, where='next_record',
                    **successor['first_failure']))
        else:
            entry['boundary_verified'] = False
            result['failures'].append(dict(behavior_id=bid, where='target_record',
                **parsed['first_failure']))
        result['behaviors'][str(bid)] = entry
        print(json.dumps(dict(id=bid, table=name, complete=entry['complete'],
            boundary_verified=entry['boundary_verified'],
            failure=entry.get('first_failure', {}).get('message')), ensure_ascii=False), flush=True)
    after = [identity(path) for path in protected]
    assert before == after, '既有证据/基底解析器发生变化'
    result['protected_inputs_unchanged'] = True
    result['summary'] = dict(requested_groups=len(groups), requested_behavior_ids=len(target_ids),
        located=len(result['behaviors']),
        complete=sum(row['complete'] for row in result['behaviors'].values()),
        boundary_verified=sum(row['boundary_verified'] for row in result['behaviors'].values()),
        missing=len(result['missing']), failed=len(result['failures']))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=original.pathlib.Path, default=OUTPUT)
    parser.add_argument('--baseline', action='store_true', help='复现未扩展的原解析器缺口；必须指定独立输出')
    args = parser.parse_args()
    assert args.output.resolve().parent == HERE
    assert 'behavior_extended_20261125' in args.output.name
    assert not args.baseline or args.output.resolve() != OUTPUT
    result = extract(args.baseline)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=identity(args.output), summary=result['summary']), ensure_ascii=False))


if __name__ == '__main__':
    main()
