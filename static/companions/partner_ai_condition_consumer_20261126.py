"""只读复核伙伴原AI条件；仅写本文件同名前缀的证据和报告。"""
from pathlib import Path
from collections import Counter
import ast
import bisect
import hashlib
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path.insert(0, str(CORE / 'static'))
import current_listen_static as native
from capstone import CS_GRP_JUMP
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_RIP

STEM = Path(__file__).with_suffix('')
IDENTITIES = {}
SPANS = {}
DIRECTORY = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
FUNCTIONS = sorted((native.IB + a, native.IB + b) for a, b, _ in struct.iter_unpack(
    '<III', native.PE.get_data(DIRECTORY.VirtualAddress, DIRECTORY.Size)) if a and b > a)
STARTS = [r[0] for r in FUNCTIONS]
LEAVES = {0x49533A0: 8, 0x49469B0: 13, 0x4946990: 11, 0x784180: 0x19,
          0x784580: 0xB, 0x82FD10: 0x24, 0x8460D0: 0x2B}


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def identity(path):
    path = Path(path).resolve()
    key = str(path)
    if key not in IDENTITIES:
        IDENTITIES[key] = dict(path=key, bytes=path.stat().st_size, sha256=digest(path))
    return IDENTITIES[key]


def location(va, length):
    for r in native.MAP['regions']:
        if r['va'] <= va and va + length <= r['va'] + r['size']:
            return dict(path=str(native.DUMP_PATH), offset=r['off'] + va - r['va'],
                        provenance='historical saved bytes; no process opened')
    return dict(path=str(native.EXE_PATH), offset=native.PE.get_offset_from_rva(va - native.IB),
                provenance='current disk PE metadata; not a live capture')


def owner(va):
    index = bisect.bisect_right(STARTS, va) - 1
    if index >= 0 and va < FUNCTIONS[index][1]:
        return FUNCTIONS[index]
    for start, length in LEAVES.items():
        if start <= va < start + length:
            return start, start + length
    return None


def span(va, length=None):
    if length is None:
        bounds = owner(va)
        if bounds is None or bounds[0] != va:
            raise ValueError('No checked entry boundary: ' + hex(va))
        length = bounds[1] - va
    key = f'{va:#x}+{length:#x}'
    if key in SPANS:
        return SPANS[key]
    raw = native.rd(va, length)
    instructions = list(native.MD.disasm(raw, va))
    decoded = sum(ins.size for ins in instructions)
    if len(raw) != length or decoded != length:
        raise ValueError(f'Incomplete saved instruction range {key}: {decoded}/{length}')
    rows, external = [], []
    for ins in instructions:
        row = dict(va=hex(ins.address), raw_hex=ins.bytes.hex(),
                   mnemonic=ins.mnemonic, operands=ins.op_str)
        strings = []
        for op in ins.operands:
            if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                target = ins.address + ins.size + op.mem.disp
                text = native.string(target)
                if text:
                    strings.append(dict(va=hex(target), text=text, **location(target, len(text) + 1)))
        if strings:
            row['rip_strings'] = strings
        if ins.group(CS_GRP_JUMP) and ins.operands[0].type == X86_OP_IMM:
            target = ins.operands[0].imm
            if not va <= target < va + length:
                external.append(dict(site=hex(ins.address), target=hex(target)))
        rows.append(row)
    disk = native.PE.get_data(va - native.IB, length)
    result = dict(evidence_id='native:' + key, va=hex(va), length=length,
                  **location(va, length), sha256=hashlib.sha256(raw).hexdigest(),
                  raw_hex=raw.hex(), decoded_bytes=decoded, instructions=rows,
                  matches_current_disk_code=raw == disk,
                  disk_code_sha256=hashlib.sha256(disk).hexdigest(),
                  external_direct_jumps=external,
                  boundary_source='current PE unwind entry or explicitly checked leaf/contiguous fragments')
    SPANS[key] = result
    return result


def read_resources():
    path = HERE / 'companion_combat_sources_20261123.json'
    identity(path)
    saved = json.loads(path.read_bytes())
    source = Path(saved['source'])
    identity(source)
    rows, conditions, unmatched = [], [], []
    pairs, types, ops, targets, action_types = Counter(), Counter(), Counter(), Counter(), Counter()
    literal_matches = 0

    def serialize(node):
        return dict(tag=node.tag, attributes=dict(node.attrib), children=[serialize(c) for c in node])

    def walk(node, ai, path, state=None, group=None):
        nonlocal literal_matches
        a = node['attributes']
        if node['tag'] == 'astStates' and 'iId' in a:
            state = int(a['iId'])
        if node['tag'] == 'vecMutualExclusiveGroups' and 'iId' in a:
            group = int(a['iId'])
        if 'iType' in a and 'iOp' in a:
            kind, op = int(a['iType']), int(a['iOp'])
            record = dict(ai=ai, state=state, group=group, path=path, attributes=a,
                          params=[], float_params=[], target=None)
            for c in node['children']:
                if c['tag'] == 'vecParams':
                    record['params'] = [int(v['attributes']['v']) for v in c['children']]
                elif c['tag'] == 'vecFloatParams':
                    record['float_params'] = [v['attributes']['v'] for v in c['children']]
                elif c['tag'] == 'stTarget':
                    record['target'] = c
            pairs[kind, op] += 1
            types[kind] += 1
            ops[op] += 1
            if kind == 28:
                group_actions = [a for a in saved['partner_ai'][ai]['actions'] if a['group_id'] == group]
                ids = {skill for action in group_actions for skill in action['params']}
                if record['params'][0] in ids:
                    literal_matches += 1
                else:
                    unmatched.append(dict(ai=ai, state=state, group=group, condition_path=path,
                                          condition_params=record['params'],
                                          action_params=[a['params'] for a in group_actions]))
            conditions.append(record)
        if node['tag'] == 'stTarget' and 'iType' in a:
            targets[tuple(sorted(a.items()))] += 1
        for i, child in enumerate(node['children']):
            walk(child, ai, path + '/' + child['tag'] + f'[{i}]', state, group)

    with source.open('rb') as stream:
        for ai, item in saved['partner_ai'].items():
            evidence = item['source']
            stream.seek(evidence['offset'])
            raw = stream.read(evidence['bytes'])
            assert hashlib.sha256(raw).hexdigest() == evidence['sha256'], ai
            # 原表方言使用[XlsProp]，与已有提取器相同地只去掉属性名方括号。
            root = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            states = [serialize(n) for n in root.findall('./astStates/astStates')]
            assert states == item['states'], (ai, 'original state tree differs')
            assert root.attrib['iId'] == ai
            actions = []
            for state in root.findall('./astStates/astStates'):
                for group in state.findall('./stActSet/vecMutualExclusiveGroups/vecMutualExclusiveGroups'):
                    for action in group.findall('./vecItems/vecItems'):
                        actions.append(dict(state_id=int(state.attrib['iId']), group_id=int(group.attrib['iId']),
                            group_priority=int(group.attrib['iPriority']), action_type=int(action.attrib['iType']),
                            delay_ms=int(action.attrib['iDelayMS']),
                            params=[int(n.attrib['v']) for n in action.findall('./vecParams/vecParams')],
                            target=dict(action.find('./stTarget').attrib)))
            assert actions == item['actions'], (ai, 'original action projection differs')
            rows.append(dict(ai=ai, name=root.attrib['szName'], path=str(source), **evidence,
                             raw_sha_verified=True, state_tree_exact=True, action_projection_exact=True,
                             states=len(states), actions=len(actions)))
            action_types.update(a['action_type'] for a in actions)
            for i, node in enumerate(states):
                walk(node, ai, f'states[{i}]')
        for npc, item in saved['partner_npcs'].items():
            e = item['source']
            stream.seek(e['offset'])
            raw = stream.read(e['bytes'])
            assert hashlib.sha256(raw).hexdigest() == e['sha256'], npc
            root = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            assert int(root.attrib['dwFightingAI']) == item['ai']
            assert str(item['ai']) in saved['partner_ai']
    assert len(saved['partner_npcs']) == 17 and len(rows) == 16
    assert set(types) == {2, 8, 28, 60, 61} and set(ops) == {1, 2, 3, 4, 5, 6}
    assert pairs[28, 3] == 323 and literal_matches == 318 and len(unmatched) == 5
    action_groups = {(ai, a['group_id']) for ai, row in saved['partner_ai'].items() for a in row['actions']}
    type28_groups = {(c['ai'], c['group']) for c in conditions if c['attributes']['iType'] == '28'}
    assert len(action_groups) == 323 and type28_groups == action_groups
    return dict(npc_templates=len(saved['partner_npcs']), ai_rows=rows,
                npc_sources=saved['partner_npcs'], state_count=sum(r['states'] for r in rows),
                action_count=sum(action_types.values()), action_types=dict(action_types),
                condition_count=len(conditions), condition_types=dict(sorted(types.items())),
                condition_ops=dict(sorted(ops.items())),
                condition_pairs=[dict(iType=k[0], iOp=k[1], count=v) for k, v in sorted(pairs.items())],
                target_fields=[dict(attributes=dict(k), count=v) for k, v in targets.items()],
                type28_first_param_equals_an_action_param_in_same_group=literal_matches,
                type28_first_param_unmatched_in_same_group=unmatched,
                literal_relation_limit='A shared skill ID is a resource fact, not proof of the condition operation.',
                conditions=conditions)


def rtti_vector(name_va):
    raw = native.EXE_PATH.read_bytes()
    td = name_va - 16
    needle, pos, found = struct.pack('<I', td - native.IB), 0, []
    while (pos := raw.find(needle, pos)) >= 0:
        at = pos - 12
        pos += 1
        if at < 0:
            continue
        values = struct.unpack_from('<6I', raw, at)
        if values[0] != 1:
            continue
        va = native.IB + native.PE.get_rva_from_offset(at)
        if values[5] + native.IB != va:
            continue
        cursor = 0
        while (cursor := raw.find(struct.pack('<Q', va), cursor)) >= 0:
            vt = native.IB + native.PE.get_rva_from_offset(cursor + 8)
            cursor += 1
            entries = []
            while True:
                dest = struct.unpack('<Q', native.rd(vt + len(entries) * 8, 8))[0]
                if not any(s.Characteristics & 0x20000000 and native.IB + s.VirtualAddress <= dest <
                           native.IB + s.VirtualAddress + s.Misc_VirtualSize for s in native.PE.sections):
                    break
                entries.append(dest)
            found.append(dict(type_descriptor=hex(td), type_name_va=hex(name_va),
                              type_name=native.string(name_va), col_va=hex(va), col_hex=raw[at:at + 24].hex(),
                              vtable=hex(vt), **location(vt, len(entries) * 8),
                              entries=[hex(v) for v in entries]))
    assert len(found) == 1
    return found[0]


def copy_field_flow(va):
    """仅对无分支的原结构复制体做静态值传播，不执行客户端。"""
    evidence = span(va)
    registers = dict(rcx=('pointer', 'destination', 0), rdx=('pointer', 'source', 0),
                     rsp=('pointer', 'stack', 0))
    stack, writes, calls = {}, [], []

    def reg(ins, number):
        name = ins.reg_name(number)
        return {'eax': 'rax', 'ecx': 'rcx', 'edx': 'rdx', 'esp': 'rsp'}.get(name, name)

    def address(ins, op):
        if op.mem.index:
            raise ValueError('Indexed address outside scalar-copy contract')
        base = registers.get(reg(ins, op.mem.base))
        if isinstance(base, tuple) and base[0] == 'pointer':
            return base[:2] + (base[2] + op.mem.disp,)
        return None

    def read(ins, op):
        if op.type == X86_OP_IMM:
            return op.imm
        if op.type == X86_OP_REG:
            return registers.get(reg(ins, op.reg))
        p = address(ins, op)
        if p is None:
            return None
        if p[1] == 'stack':
            return stack[p[2]]
        return ('field', p[1], p[2], op.size, hex(ins.address))

    for ins in native.MD.disasm(native.rd(va, evidence['length']), va):
        if ins.mnemonic == 'mov':
            destination, source = ins.operands
            value = read(ins, source)
            if destination.type == X86_OP_REG:
                registers[reg(ins, destination.reg)] = value
            else:
                p = address(ins, destination)
                assert p is not None
                if p[1] == 'stack':
                    stack[p[2]] = value
                else:
                    writes.append(dict(destination=p, value=value, size=destination.size, va=hex(ins.address)))
        elif ins.mnemonic in ('add', 'sub'):
            destination, amount = ins.operands
            assert destination.type == X86_OP_REG and amount.type == X86_OP_IMM
            name = reg(ins, destination.reg)
            base = registers[name]
            assert isinstance(base, tuple) and base[0] == 'pointer'
            registers[name] = base[:2] + (base[2] + amount.imm * (1 if ins.mnemonic == 'add' else -1),)
        elif ins.mnemonic == 'call':
            assert ins.operands[0].type == X86_OP_IMM
            calls.append(dict(va=hex(ins.address), target=hex(ins.operands[0].imm),
                              rcx=registers.get('rcx'), rdx=registers.get('rdx')))
            for name in ('rax', 'rcx', 'rdx', 'r8', 'r9', 'r10', 'r11'):
                registers[name] = None
        elif ins.mnemonic == 'ret':
            assert registers['rax'] == ('pointer', 'destination', 0)
            break
        else:
            raise ValueError('Unexpected instruction in straight scalar copy: ' + ins.mnemonic)
    assert [(w['destination'][1:], w['value'][1:4], w['size']) for w in writes] == [
        (('destination', o), ('source', o, 4), 4) for o in (0, 4, 8, 0x98)]
    assert [(c['rcx'], c['rdx']) for c in calls] == [
        (('pointer', 'destination', o), ('pointer', 'source', o)) for o in (0x10, 0x28, 0x40)]
    return dict(evidence_id=evidence['evidence_id'], scalar_writes=writes, subobject_calls=calls,
                interpretation='Literal field transfers; no conditional branch consumes iType or iOp here.')


def references(targets):
    rip_pattern = re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    result = []
    for region in native.MAP['regions']:
        raw = native.DUMP[region['off']:region['off'] + region['size']]
        for kind, pattern, width, displacement in (('rip7', rip_pattern, 7, 3),
                                                   ('rel32', re.compile(b'[\xe8\xe9]'), 5, 1)):
            for match in pattern.finditer(raw):
                off = match.start()
                if off + width > len(raw):
                    continue
                va = region['va'] + off
                target = va + width + struct.unpack_from('<i', raw, off + displacement)[0]
                if target not in targets:
                    continue
                bounds = owner(va)
                aligned = False
                evidence_id = None
                if bounds:
                    code = span(bounds[0])
                    aligned = any(int(ins['va'], 16) == va and len(bytes.fromhex(ins['raw_hex'])) == width
                                  for ins in code['instructions'])
                    evidence_id = code['evidence_id']
                result.append(dict(site=hex(va), target=hex(target), target_name=targets[target],
                                   kind=kind, aligned=aligned,
                                   owner=None if bounds is None else [hex(v) for v in bounds],
                                   evidence_id=evidence_id))
    return sorted(result, key=lambda r: int(r['site'], 16))


def field_flow_negative_control():
    # 只改本进程交给解析器的副本，把源iOp+4读成iUseTag+8，验证值传播会拒绝。
    entry, instruction, changed = 0xA15900, 0xA15926, 0x8
    original_rd = native.rd
    length = span(entry)['length']
    original = original_rd(entry, length)
    rejected = False

    def altered_rd(va, size):
        raw = original_rd(va, size)
        if va == entry and size == length:
            copy = bytearray(raw)
            copy[instruction - entry + 2] = changed
            return bytes(copy)
        return raw

    native.rd = altered_rd
    try:
        try:
            copy_field_flow(entry)
        except AssertionError:
            rejected = True
    finally:
        native.rd = original_rd
    assert rejected, 'The scalar provenance checker accepted an incorrect source field'
    assert original_rd(entry, length) == original
    copy_field_flow(entry)
    return dict(mode='parser input copy only, no target execution or file mutation',
                changed_instruction=hex(instruction), change='source displacement 4 -> 8',
                rejected=True, original_passed_after_restore=True)


def main():
    watched = [CORE / 'SISTER_PARTNER_OFFLINE_RULES.txt', CORE / 'SISTER_PARTNER_REPAIR_CURRENT.txt',
               CORE.parents[1] / 'AGENTS.md', CORE / 'native_partner_summons.py',
               CORE / 'native_partner_catalog.py', CORE / 'native_partner_growth.py',
               CORE / 'partner_equipment_effects.py', CORE / 'partner_state.py']
    watched += sorted(HERE.glob('test_partner*.py'))
    before = {str(p): digest(p) for p in watched}
    for path in (Path(__file__), native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH,
                 CORE / 'static/current_listen_static.py',
                 CORE / 'static/dungeons/inspect_ai_native.py',
                 CORE / 'static/dungeons/ai_field_reflection.txt',
                 CORE / 'static/dungeons/ai_native_refs.txt'):
        identity(path)
    resources = read_resources()
    item_vector = rtti_vector(0x645B9A0)
    assert item_vector['vtable'] == '0x538c450' and len(item_vector['entries']) == 14
    entry_names = {0x4EF1B0: 'condition template registration',
        0x4EF5B0: 'FightAITable registration', 0x745520: 'generic reflection registrar',
        0x9F91B0: 'FightAITable metadata constructor', 0x49469D0: 'FightAITable allocation factory',
        0x9F90D0: 'FightAITable instance constructor', 0x4945F50: 'FightAITable field reflection',
        0x4945DB0: 'FightAITable resource merging', 0x49533A0: 'FightAITable metadata address',
        0x49469B0: 'FightAITable virtual metadata address', 0x4946990: 'FightAITable return this',
        0xA1E860: 'metadata compatibility query', 0xA010B0: 'checked table cast',
        0x494A5F0: 'stAIConditionItemTemplate field reflection',
        0x494A2C0: 'condition group field reflection', 0xA00570: 'typed condition container creation',
        0xA10BA0: 'typed condition container constructor',
        0xA15900: 'condition scalar assignment', 0xA26F60: 'condition copy construction',
        0xA27010: 'condition transfer assignment', 0xA159B0: 'condition subobject initialization',
        0xA15A10: 'condition subobject destruction', 0xA20920: 'condition element swapping',
        0xA48FB0: 'condition range assignment', 0xA16A80: 'parameter vector assignment',
        0x791BC0: 'float parameter vector assignment', 0xA16650: 'condition target assignment',
        0x835680: 'condition vector index wrapper', 0x8460D0: 'condition vector 0xa0-byte index stride',
        0x82FD10: 'condition vector size',
        0xA18520: 'condition vector resize', 0xA185D0: 'condition vector append',
        0xA18660: 'condition vector insertion', 0xA18730: 'condition vector erasure'}
    for entry in item_vector['entries']:
        entry_names.setdefault(int(entry, 16), 'typed condition container vtable method')
    for va, name in entry_names.items():
        span(va)['reviewed_role'] = name
    flow = [copy_field_flow(v) for v in (0xA15900, 0xA26F60, 0xA27010)]
    negative_control = field_flow_negative_control()
    anchors = {0x494A738: '482b542430', 0x494A771: '41b804000000',
               0x494A7E7: '4883c104', 0x494A7F8: '4883c204',
               0x494A835: '41b804000000', 0x494A654: '41b9a0000000',
               0x494AD01: '4881c198000000', 0xA15918: '8b09',
               0xA15926: '8b4904', 0xA10896: '39442448'}
    for va, expected in anchors.items():
        assert native.rd(va, len(bytes.fromhex(expected))).hex() == expected, hex(va)
        bounds = owner(va)
        assert any(ins['va'] == hex(va) for ins in span(bounds[0])['instructions'])
    # 通用分配/反射辅助函数的全局调用者不建立AI字段来源，只追已连回原条件的入口。
    target_names = {0x68209D0: 'FightAITable metadata singleton',
                    0x538C450: 'stAIConditionItem vector vtable'}
    target_names.update({va: entry_names[va] for va in (
        0x49533A0, 0x49469B0, 0x49469D0, 0xA1E860, 0xA010B0,
        0xA15900, 0xA26F60, 0xA27010, 0xA20920, 0xA159B0, 0xA15A10,
        0xA00570, 0xA10BA0)})
    refs = references(target_names)
    table_refs = [r for r in refs if r['target'] == '0x68209d0']
    table_calls = [r for r in refs if r['target'] == '0x49533a0']
    assert len(table_refs) == 5 and all(r['aligned'] for r in table_refs)
    assert len(table_calls) == 2 and all(r['aligned'] for r in table_calls)
    span(0x37D0AC0, 0x139)['reviewed_role'] = (
        'Excluded name-only NpcAI anchor: initialization copies 4-byte IDs from r9+0x40/+0x48; '
        'three contiguous unwind fragments, no established connection to FightAI condition fields.')
    source = (CORE / 'native_partner_summons.py').read_text(encoding='utf-8-sig')
    function = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == '_attack_profiles')
    after = {str(p): digest(p) for p in watched}
    snapshot = {p: dict(before=before[p], after=after[p], unchanged=before[p] == after[p]) for p in before}
    assert all(v['unchanged'] for v in snapshot.values()), 'A watched input changed during this analysis'
    findings = dict(
        observed=[
            'All 17 NPC AI links, 16 original AI row hashes, 101 state trees and 323 action projections agree with the retained source.',
            '991 condition nodes use iType={2,8,28,60,61} and iOp={1,2,3,4,5,6}. These are literal values, without recovered enum names.',
            'Native condition metadata describes a 0xa0-byte item: iType+0, iOp+4, iUseTag+8, vecParams+0x10, vecFloatParams+0x28, stTarget+0x40, iPriority+0x98.',
            'Three original scalar-copy bodies transfer iType/iOp unchanged; their subobject arguments point to +0x10/+0x28/+0x40.',
            'The 0xa10896 compare uses two container index arguments, and 0xa48fb0 compares a range element count; neither reads iOp.',
            'The 0x49469d0 factory allocates 0x90 bytes and constructs a FightAITable. It does not dispatch on condition iType.',
            'Five aligned common RIP references reach the table metadata singleton; the getter has two aligned direct callers: the getter sweep and metadata compatibility query.'
        ],
        inferences=[
            'The recovered path supports reflection/container/storage operations. It supplies no usable mapping from the five condition types or six operators to evaluation semantics.',
            'NpcAI/MonsterAI names alone do not connect their methods to the partner FightAI row. The examined NpcAI initialization is excluded from enum evidence.'
        ],
        proven_numeric_meanings=[],
        unknown=[
            'The meaning and operand sources of condition iType 2, 8, 28, 60, 61.',
            'The mapping of iOp 1..6 to comparison or predicates; operand order, signedness, float/integer treatment, and failure behavior.',
            'The runtime connection from the reflected condition item to a condition factory/dispatcher/evaluator.',
            'iUseTag/iPriority/group iSuccTimes evaluation and scheduling remain separate unknowns; preserved resource order does not define them.'
        ],
        minimum_next_evidence=dict(
            priority='iType=28 / iOp=3, present in all 323 action groups',
            required='One original native dispatch/evaluation body with a proven stAIConditionItem pointer origin, reading +0 for dispatch and the +0x10 parameter vector. Establish whether +4 is consumed or ignored; include callees that determine the returned predicate.',
            why='All 323 action groups use (28,3); 318 first parameters equal a same-group action skill ID. Five counterexamples are retained explicitly, so the relation cannot define the operation.',
            expand_after_anchor='Recover dispatch entries 2,8,60,61 and the iOp 1..6 truth table from the same original evaluator, preserving operand order and return value.',
            acquisition='Read an already retained original server-side evaluation slice/module if available; metadata registrations, an unrelated comparator, mode_evidence guesses, and another identical client-name search do not close this gap.'),
        search_boundary='Saved client_text_nr2 regions: common seven-byte RIP LEA/MOV forms and e8/e9 rel32 candidates, checked against decoded entry boundaries; typed condition-container vtable and selected direct helpers; current PE RTTI/metadata. This is not exhaustive indirect-call, inlining, alias, immediate-address or whole-server coverage.'
    )
    result = dict(scope='partner AI original condition consumer; static read-only evidence, 2026-11-26',
        constraints=dict(target_process_started=False, provider_started=False, production_or_test_modified=False),
        sources=list(IDENTITIES.values()), native_map=native.MAP, resource_check=resources,
        validation_history=[
            dict(result='failed', reason='No checked entry boundary: 0x82fd10',
                 resolution='Recovered 36-byte leaf through its original ret; no implicit unwind fallback.'),
            dict(result='failed', reason='Broad generic helper xrefs reached incomplete range 0x1097b00+0xe50 (3616/3664 decoded bytes)',
                 resolution='Excluded generic-global caller expansion that has no established AI-field origin; final named reference targets are retained explicitly.'),
            dict(result='corrected_observation', reason='Raw resource equality check found 318/323 same-group action ID matches, not 323/323',
                 resolution='Retained five literal counterexamples and did not infer enum semantics.')],
        original_condition_vector=item_vector, scalar_field_flow=flow, byte_anchors={hex(k): v for k, v in anchors.items()},
        field_flow_negative_control=negative_control,
        references=refs, table_metadata_references=table_refs, table_getter_direct_callers=table_calls,
        code_spans=list(SPANS.values()), findings=findings,
        offline_profile=dict(path=str(CORE / 'native_partner_summons.py'), line=function.lineno,
                             end_line=function.end_lineno, sha256=after[str(CORE / 'native_partner_summons.py')],
                             status='unchanged offline action filtering; no original condition evaluator added'),
        watched_snapshot=snapshot)
    STEM.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    summary = dict(original_ai_rows=16, states=resources['state_count'], conditions=resources['condition_count'],
                   actions=resources['action_count'], native_ranges=len(SPANS),
                   native_bytes=sum(s['length'] for s in SPANS.values()),
                   all_ranges_decoded=True, scalar_copy_flows=len(flow),
                   wrong_source_field_rejected=negative_control['rejected'],
                   code_ranges_matching_current_disk=sum(s['matches_current_disk_code'] for s in SPANS.values()),
                   literal_type28_action_matches=resources['type28_first_param_equals_an_action_param_in_same_group'],
                   type28_action_counterexamples=5,
                   unchanged_watched_files=len(snapshot), new_enum_mappings=0)
    report = f'''本阶段未证实任何 iType/iOp 枚举含义，未把资源数字或演武推测写成原算法。

原始资料复核：17个伙伴NPC的dwFightingAI链接、16份AI原文字节SHA全部吻合；101个状态树及323条动作投影逐项一致。991个条件使用iType 2/8/28/60/61、iOp 1至6。完整路径、参数、目标字段及每对数字的次数见同名JSON。原XML是带[XlsProp]属性名的方言，按已有提取器的去方括号规则解析；没有改原资源。

原反射链：0x4ef1b0把stAIConditionItemTemplate注册到0x494a5f0。后者登记0xa0字节元素：iType+0、iOp+4、iUseTag+8、vecParams+0x10、vecFloatParams+0x28、stTarget+0x40、iPriority+0x98。iType/iOp字段宽度均4字节；此处没有原枚举名称、比较分支或条件返回值。不要把动作iType、目标iType与条件iType混成同一枚举。

权威存储消费者：原RTTI的vector<stAIConditionItem>对应0x538c450，14个虚表入口均保留字节。0xa15900、0xa26f60、0xa27010从源+0/+4读出iType/iOp，写到目标同偏移；静态值传播同时核实+8和+0x98的4字节复制，三个子对象调用参数分别为+0x10/+0x28/+0x40。这三处没有按字段值作条件分支。0xa10896的cmp来自两个容器索引参数；0xa48fb0按0xa0步长复制范围并比较剩余元素个数。它们不能证明iOp数值。

表工厂边界：0x4ef5b0 -> 0x9f91b0登记0x49469d0。该工厂分配0x90字节并调用0x9f90d0构造FightAITable，未见条件类型分派。表元数据0x68209d0的五处已对齐RIP引用为0x4ef5d2、0x4945f57、0x49469b5、0x49533a0、0x4e7cc74，分别落在登记、字段反射、虚表元数据访问、直接元数据访问、清理入口。0x49533a0的两个直接调用者是0x6c0acc（连续表访问器调用，返回值随下一次call被覆盖）和0xa1e88d（元数据兼容查询）；0x4945db0使用后者完成表资源归并。没有从这条已查链连到伙伴条件求值函数。

排除的同名入口：PE中的NpcAI/MonsterAI原RTTI只证明类名存在。所查NpcAI 0x37d0ac0..0x37d0bf9由三个连续unwind片段组成，初始化从r9+0x40/+0x48指向的4字节ID数组拷贝到自身容器；尚无其第四参数来自伙伴FightAI状态/条件行的证据，因此不采纳为条件消费者，也不沿类名扩大解释。

数值边界：323个动作组都有(28,3)条件，其中318个首参数等于同组某个动作技能ID，另5处明确不相等：2021100106081的21211104对20211104；2021100703083、2021100706083的20211506对20211701；2021100907081的20211602对20211901；2021101101081的22211801对22212101。保留原值，不纠正为看似匹配的技能。这些关联与反例都不能把28命名为技能可用、把3命名为相等。2、8、60、61与iOp 1至6的含义全部继续未知，已证实枚举映射数量为0。

最小下一证据：优先补一份原生求值体，能证明condition_ptr来自stAIConditionItem，按+0进入类型28分支，读取+0x10参数向量，核实+4的iOp=3被使用还是被该分支忽略，并保留决定返回谓词的调用体。这一个锚点覆盖全部323个动作组中的共同前置条件；之后从同一调度器补2/8/60/61和六个比较值的左右操作数、类型及真值。若已有原服务端静态代码切片/模块，可直接按此字段链定位；仅补另一处注册、无字段来源的通用比较函数或再查同一批客户端名称不会解决缺口。本阶段没有证据给出该求值体VA，不捏造地址。

已查范围：历史client_text_nr2三个region内常见7字节RIP LEA/MOV、e8/e9直接调用候选，并从原入口解码核对指令边界；原条件容器虚表及选定直接辅助体；当前磁盘PE的RTTI与unwind。不是完整间接调用、内联、别名、立即数地址或原服务端覆盖。JSON对每段保留原字节、来源偏移、SHA、反汇编、跨边界跳转及与磁盘PE该段是否一致；历史捕获不等同当前运行状态。

实际验证：{json.dumps(summary, ensure_ascii=False)}。负例仅改解析器的内存输入副本，把0xa15926源字段从+4改为+8，值传播按预期拒绝；恢复原字节后通过。工具首轮因0x82fd10缺unwind停止，核对原36字节叶函数至ret后通过；通用辅助函数全局调用者曾遇不完整字节范围，已明确排除无AI字段来源的泛用调用者扩展，未把失败范围算作有效证据。最终范围均完整解码，但与当前磁盘对应代码字节全部不同，不据此宣称当前运行代码或推断版本关系。仅运行本解析脚本；22个受监视生产/测试/共享文件的前后SHA一致。未启动游戏、服务、GM、Ghidra或其他反编译provider，未访问真实存档。已有257项完整回归是主会话先前结果，本阶段不把解析检查计入该数字。

产物：
{Path(__file__).resolve()}
{STEM.with_suffix('.json')}
{STEM.with_suffix('.txt')}
'''
    STEM.with_suffix('.txt').write_text(report, encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
