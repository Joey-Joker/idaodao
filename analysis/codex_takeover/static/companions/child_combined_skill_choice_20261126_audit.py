"""恢复单条 skill helper 数据流；只读历史 PE/dump，不执行目标程序。"""
import base64
import hashlib
import json
from pathlib import Path
import sys
from capstone.x86 import X86_OP_IMM

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import current_listen_static as native
from child_combined_producer_20261126_audit import CPU, OUTPUT
from child_combined_producer_20261126_trace import span
from trace_child_combined_schedule_20261126 import boundary

PREFIX = 'child_combined_skill_choice_20261126'
RANGES = [
    ('writer_complete', 0x1A77A00),
    ('skill_helper_complete', 0x1A7DE30),
    ('expression_override_complete', 0x2840D50),
    ('skill_property_match_complete', 0x1A80670),
    ('skill_gate_complete', 0x1A80720),
]


def source_record(start, size, label):
    raw = native.rd(start, size)
    if len(raw) != size:
        raise ValueError(('short source read', label, hex(start), size, len(raw)))
    region = next((r for r in native.MAP['regions']
                   if r['va'] <= start and start + size <= r['va'] + r['size']), None)
    source = native.DUMP_PATH if region else native.EXE_PATH
    offset = region['off'] + start - region['va'] if region else native.PE.get_offset_from_rva(start - native.IB)
    with source.open('rb') as stream:
        stream.seek(offset)
        if stream.read(size) != raw:
            raise ValueError(('source reread mismatch', label))
    return dict(label=label, start=hex(start), end=hex(start + size),
                source=str(source), offset=offset, length=size,
                sha256=hashlib.sha256(raw).hexdigest(),
                bytes_base64=base64.b64encode(raw).decode(),
                source_reread_equal=True)


def code_record(label, address):
    start, end = boundary(address)
    row = span(label, start, end)
    next_ins = next(native.MD.disasm(native.rd(end, 15), end, count=1))
    row['pdata_function'] = [hex(start), hex(end)]
    row['next_instruction'] = dict(
        va=hex(end), bytes=next_ins.bytes.hex(),
        instruction=f'{next_ins.mnemonic} {next_ins.op_str}',
        evidence=source_record(end, next_ins.size, label + '_next'))
    return row


def direct_calls(row, targets, callsites):
    wanted = {hex(x) for x in targets}
    selected = {hex(x) for x in callsites}
    found = []
    for item in row['instructions']:
        if item['va'] not in selected:
            continue
        if not item['instruction'].startswith('call '):
            continue
        ins = next(native.MD.disasm(bytes.fromhex(item['bytes']), int(item['va'], 16), count=1))
        if ins.operands[0].type == X86_OP_IMM and hex(ins.operands[0].imm) in wanted:
            found.append(dict(va=item['va'], bytes=item['bytes'],
                              instruction=item['instruction'],
                              target=hex(ins.operands[0].imm)))
    return found


def bounded_type_branch(fullskill_b8, seed_type, skill_value):
    """解释 writer 的 FullSkill+0xB8 分支，确认下游请求写入地址。"""
    root = OUTPUT + 0x10000
    full = OUTPUT + 0x20000
    cpu = CPU([(0x1A79CC4, 0x1A79E7D)])
    cpu.put('r14', root)
    cpu.put('rdi', full)
    cpu.put('r15', root + 0x3B78)
    cpu.put('r12d', skill_value)
    cpu.put('esi', 0)
    cpu.write(full + 0xB8, fullskill_b8, 4)
    cpu.write(root + 0x3B7C, seed_type, 1)
    cpu.run(0x1A79CC4, (0x1A79E7D,))
    return dict(fullskill_b8=fullskill_b8, seed_type=seed_type,
                skill_value=skill_value,
                type_after=cpu.read(root + 0x3B7C, 1),
                request_after=cpu.read(root + 0x3B78, 4),
                executed=[hex(x) for x in cpu.executed])


def generate():
    code = [code_record(label, address) for label, address in RANGES]
    writer, helper, override, match, gate = code
    witnesses = [bounded_type_branch(6, 0xAA, 0x12345678),
                 bounded_type_branch(7, 0xAA, 0x87654321)]
    result = dict(
        scope='历史 .text/PE helper 数据流静态证据；有界CPU仅验证注入r12d后writer的FullSkill+0xB8下游存储，不解释helper、不执行sender/目标程序',
        sources=[], code=code,
        direct_callers=dict(
            writer_to_skill_helper=direct_calls(writer, [0x1A7DE30], [0x1A79A2E]),
            writer_to_expression_override=direct_calls(writer, [0x2840D50], [0x1A79A48])),
        typed_input=dict(
            function='0x1A77A00',
            entry=['0x1A77A3B mov esi,edx', '0x1A77A3D mov r14,rcx'],
            helper_call=['0x1A79A23 xor r9d,r9d',
                         '0x1A79A26 mov r8,r13',
                         '0x1A79A29 mov edx,esi',
                         '0x1A79A2B mov rcx,r14',
                         '0x1A79A2E call 0x1A7DE30',
                         '0x1A79A33 mov r12d,eax'],
            override_call=['0x1A79A3F mov edx,eax',
                           '0x1A79A41 mov rcx,[0x67F08C0]',
                           '0x1A79A48 call 0x2840D50',
                           '0x1A79A4D mov r12d,eax'],
            request_binding=['0x1A79C8F lea r15,[r14+0x3B78]',
                             '0x1A79E7A mov [r15],r12d']),
        helper_flow=dict(
            function='0x1A7DE30',
            input_registers={'rcx': 'ManPlayer root',
                             'edx': 'caller-provided skill id; saved as ebx and passed to 0x370C2F0 lookup',
                             'r8': 'caller r13 context pointer',
                             'r9b': 'caller flag; writer path supplies zero'},
            direct_operations=['root+0x20 vtable +0xB0 obtains the skill container',
                               '0x370C2F0(container, edx) looks up the same input skill id',
                               'fallback 0x49E7220 uses the same edx when the first lookup is null',
                               '0x1A80670 is called with descriptor-derived values and the same skill id',
                               '0x1B1DDC0 receives the same skill id, r8 context and r9 flag',
                               '0x1A80720(root, same skill id, 0) gates the intermediate result'],
            return_shape='0x1B1DDC0 result is saved in edi; if the final 0x1A80720 gate is zero it returns that saved value; if the gate is nonzero and input r9b is nonzero it returns zero; if the gate is nonzero and input r9b is zero it calls 0x6B9530 then 0x708910 and returns the latter call result. The writer supplies r9b=0, so its helper return may be the 0x708910 result on that branch.',
            request_or_castgroup_reads='No direct read of root+0x3B78 or an explicit CastGroupSN field occurs in the recovered body; the recovered direct callees are skill lookup/property paths.'),
        override_flow=dict(
            function='0x2840D50',
            input_registers={'rcx': 'global table pointer', 'edx': '0x1A7DE30 result'},
            operations=['divides the supplied value by 16 for an index',
                        'selects a 0x38-byte table entry from [rcx+0x40]..[rcx+0x48]',
                        'returns the selected entry field +0x20 when table conditions pass',
                        'otherwise returns the original supplied value'],
            root_binding=False, request_or_castgroup_reads=False),
        witnesses=witnesses,
        decision=dict(next_castgroupsn_subskill_selection_proven=False,
                      helper_result_bound_to_root_request=True,
                      reason='the result is stored at root+0x3B78, while helper inputs and recovered operations establish caller-supplied-skill lookup/property processing and optional global-table mapping, not selection from the CastGroupSN sequence'),
        conclusion='false: this edge does not establish next CastGroupSN subskill selection. The complete helper call receives a caller-supplied skill id and processes it through skill lookup/property/gate paths; its return then flows into the root+0x3B78 request first field, with an optional global-table remap. The helper return is request-bound, but the helper does not establish that it selected a next-stage skill.',
        exact_unknown='This bounded audit does not trace callers of 0x1A77A00, so it cannot establish whether the caller-supplied input was already selected upstream from a CastGroupSN sequence. It does not infer that missing provenance from the helper return.')
    for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH):
        with path.open('rb') as stream:
            result['sources'].append(dict(path=str(path), size=path.stat().st_size,
                                          sha256=hashlib.file_digest(stream, 'sha256').hexdigest()))
    out = HERE / (PREFIX + '_evidence.json')
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    lines = []
    for row in code:
        lines.append(f"{row['label']} {row['start']}..{row['end']} sha256={row['sha256']}")
        lines.extend(f"{item['va']:>12} {item['bytes']:32} {item['instruction']}" for item in row['instructions'])
        nxt = row['next_instruction']
        lines.append(f"NEXT {nxt['va']} {nxt['bytes']} {nxt['instruction']}")
    (HERE / (PREFIX + '_disassembly.txt')).write_text(chr(10).join(lines) + chr(10), encoding='utf-8')
    print(json.dumps(dict(code_functions=len(code), witnesses=len(witnesses), status='false'), ensure_ascii=False))


if __name__ == '__main__':
    generate()
