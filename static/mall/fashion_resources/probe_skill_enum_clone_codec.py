"""五个 SkillElement 模板克隆字段的原始 enum32 codec 静态证据。"""
from pathlib import Path
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import current_listen_static as native
from capstone.x86 import X86_OP_MEM, X86_OP_IMM, X86_REG_RIP

ROWS = (
    (5, 'm_eCooperatorType', 'CooperatorTypeTemplate', 0x4a00cd0, 0x49ec7bd, 0xb0),
    (62, 'm_eCdCheckType', 'CDCheckTypeTemplate', 0x49fffc0, 0x49ee2bc, 0x128),
    (73, 'm_eSkillShowType', 'SkillShowTypeTemplate', 0x49ff6d0, 0x49ef4fa, 0x1c8),
    (85, 'm_vSkillHideTips', 'SkillHideTipsTemplate', 0x49ff4c0, 0x49efe2e, 0x208),
    (93, 'm_eNormalAttackSkillType', 'NormalAttackSkillType', 0x49ff2d0, 0x49ebeef, 0x7c),
)


def main():
    ordered_path = HERE / 'skill_element_binary_field_order_v2_20261112.json'
    order = json.loads(ordered_path.read_bytes())
    ordered = {r['ordinal']: r for r in order['rows']}
    spans = []
    proof_rows = []
    for ordinal, field, template, init, lookup, offset in ROWS:
        row = ordered[ordinal]
        assert row['field'] == field
        end = int(row['registration_va'], 16) + 6
        spans.extend(((template + '_initializer', init, init + 0x6e),
                      (field + '_clone_registration', lookup, end)))
        initial = list(native.MD.disasm(native.rd(init, 0x6e), init))
        clone = list(native.MD.disasm(native.rd(lookup, end - lookup), lookup))
        calls = lambda ins: [(i.address, i.operands[0].imm) for i in ins
                            if i.mnemonic == 'call' and i.operands[0].type == X86_OP_IMM]
        init_calls = calls(initial)
        assert (init + 0x2a, 0x70c610) in init_calls
        assert (init + 0x69, 0x713ba0) in init_calls
        assert native.rd(init + 0x1f, 8) == bytes.fromhex('41b80400000033d2')
        assert any(target == 0x713b50 for _, target in calls(clone))
        assert any(i.mnemonic == 'call' and i.op_str == 'qword ptr [rax + 0x1d0]' for i in clone)
        assert any(i.mnemonic == 'mov' and i.op_str == 'eax, 4' for i in clone)
        assert any(i.mnemonic == 'div' and i.op_str == 'rcx' for i in clone)
        assert any(target == 0x70cb30 for _, target in calls(clone))
        assert any(i.mnemonic == 'add' and i.op_str == f'rax, {offset:#x}' for i in clone)
        names = []
        for i in initial + clone:
            for op in i.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    at = i.address + i.size + op.mem.disp
                    value = native.string(at)
                    if value:
                        names.append(dict(instruction=hex(i.address), target=hex(at), text=value))
        assert any(n['text']==template and init<=int(n['instruction'],16)<init+0x6e for n in names)
        assert any(n['text']==template and lookup<=int(n['instruction'],16)<end for n in names)
        proof_rows.append(dict(ordinal=ordinal, field=field, template=template,
            initializer=hex(init), enum_factory_call=hex(init + 0x2a),
            template_map_insert_call=hex(init + 0x69), clone_lookup=hex(lookup),
            registration=row['registration_va'], runtime_offset=hex(offset),
            constructor='0x70c610', property_vtable='0x535dfd0',
            clone_function='0x70f540', binary_function='0x70f360',
            binary_codec='raw 4-byte enum scalar; little-endian i32 preserves bit pattern',
            binary_bytes=4, element_count=1, strings=names))

    spans.extend((
        ('template_map_lookup', 0x713b50, 0x713b94),
        ('template_map_insert', 0x713ba0, 0x713bd4),
        ('enum_factory', 0x70c610, 0x70c6a5),
        ('enum_ctor_install_vtable', 0x70d3c0, 0x70d439),
        ('enum_vtable', 0x535dfd0, 0x535dfd0 + 0x260),
        ('enum_clone', 0x70f540, 0x70f636),
        ('enum_clone_copy_flags', 0x70c580, 0x70c58d),
        ('enum_binary_scalar4', 0x70f360, 0x70f38c),
        ('property_base_ctor', 0x70bad0, 0x70bb5b),
        ('property_size', 0x70c600, 0x70c605),
        ('property_set_offset', 0x72a000, 0x72a005),
        ('property_destination', 0x72a060, 0x72a068),
        ('property_total_width_configuration', 0x70cb30, 0x70cc40),
        ('configured_property_getter', 0x6dadf0, 0x6dadf5),
        ('memory_stream_read', 0x72a8c0, 0x72a98d),
    ))
    expected = {0x158: 0x70f360, 0x170: 0x70c600, 0x1d0: 0x70f540,
                0x1d8: 0x70c580, 0x208: 0x72a060}
    for off, target in expected.items():
        assert struct.unpack('<Q', native.rd(0x535dfd0 + off, 8))[0] == target
    assert native.rd(0x70f378, 6) == bytes.fromhex('41b804000000')
    assert native.rd(0x70f56e, 5) == bytes.fromhex('e89dd0ffff')
    assert native.rd(0x70c580, 13) == bytes.fromhex('8b41088942088b4148894248c3')
    blob = bytearray()
    listing = []
    segments = []
    for label, start, end in spans:
        raw = native.rd(start, end-start)
        assert len(raw) == end-start
        segments.append(dict(label=label, va=hex(start), end=hex(end), bytes=len(raw),
                             blob_offset=len(blob), sha256=hashlib.sha256(raw).hexdigest()))
        blob.extend(raw)
        listing.append(f'[{label}] {start:#x}..{end:#x}')
        if label == 'enum_vtable':
            listing.extend(f'{start + off:08x} +{off:03x} {struct.unpack_from("<Q", raw, off)[0]:#x}'
                           for off in range(0, len(raw), 8))
        else:
            listing.extend(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str}'
                           for i in native.MD.disasm(raw, start))
    stem = HERE / 'skill_enum_clone_codec_20261112'
    stem.with_suffix('.bin').write_bytes(blob)
    stem.with_suffix('.asm.txt').write_text('\n'.join(listing)+'\n', encoding='utf8')
    report = dict(schema='original-skill-five-template-enum-clone-codec-v1',
        method='Only static reads of saved EXE/text; no game/native executable invocation, RPM, elevation, firewall, installation or configuration changes.',
        sources=dict(exe=dict(path=str(native.EXE_PATH), sha256=hashlib.sha256(native.PE.__data__).hexdigest()),
                     saved_text=dict(path=str(native.DUMP_PATH), sha256=hashlib.sha256(native.DUMP).hexdigest()),
                     ordered_fields=dict(path=str(ordered_path), sha256=hashlib.sha256(ordered_path.read_bytes()).hexdigest())),
        rows=proof_rows, native_segments=segments,
        virtuals={hex(off): hex(target) for off, target in expected.items()},
        causal_proof=[
            'Each exact named template initializer calls70C610(name,offset0,totalWidth4) and stores the returned property pointer with713BA0 into the same manager map read by713B50. Names pass through714EA0 in both insert and lookup paths.',
            '70C610 calls70D3C0;70D3EF installs enum VT535DFD0.70D3DE passes width4 to70BAD0, which stores width at property+2A. The factory configures count=totalWidth/4=1 through70CB30.',
            'VT535DFD0+1D0=70F540 clones the template:70F55B/70F560 read source width/offset and70F56E calls70C610. The enum-name map is copied; clone final virtual+1D8=70C580 only copies +8 flags and+48 default bits and cannot replace the constructor-installed vtable.',
            'Every original SkillElement field lookup calls this+1D0 clone,72A000 sets its runtime offset,745510 changes its name, and70C600/70CB30 sets total native width4 divided by known enum width4, giving count1.70CB59 stores property itself at+40 for count1;6DADF0 merely returns+40. This returns the enum property itself, not a vector property.',
            'Actual enum binary+158=70F360 calls destination+208=72A060(base+u16Offset), then tailcalls stream virtual0 with R8d=4. It has no count prefix, element loop, enum-name serialization, transform or endian swap. The recorded memory-stream reader copies those4 raw bytes and advances its cursor.',
        ],
        conclusion='All five remaining clone fields have the same original0x70c610 enum32 scalar codec, including m_vSkillHideTips. A4-byte little-endian signed integer reader preserves their original binary bit patterns. This report proves codec/type; it does not independently validate full source-row parsing or business semantics.',
        validation=dict(five_initializer_calls_checked=True, five_matching_template_names_checked=True,
                        five_clone_registration_offsets_and_total_widths_checked=True,
                        vtable_slots_checked=True, fixed_codec_opcodes_checked=True,
                        segments_complete=True, live_reads=0))
    report['artifacts'] = {p.name: dict(bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                           for p in (stem.with_suffix('.bin'), stem.with_suffix('.asm.txt'), Path(__file__))}
    output = stem.with_suffix('.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(path=str(output), sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                          fields=len(proof_rows), segments=len(segments)), ensure_ascii=False))


if __name__ == '__main__':
    main()
