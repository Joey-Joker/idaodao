"""追原条件存储的直接消费边界；只解析保存字节，只写本文件同名前缀。"""
from pathlib import Path
import ast
import hashlib
import json
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path.insert(0, str(HERE))
import partner_ai_condition_consumer_20261126 as prior
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG

n = prior.native
STEM = Path(__file__).with_suffix('')
SEEDS = (0xA15900, 0xA26F60, 0xA27010)
CALLERS = (0xA107D0, 0xA20920, 0xA305D0, 0xA44190,
           0xA45730, 0xA47A60, 0xA48FB0)
# 这些短函数已从入口读到ret；不因没有unwind而丢弃。
LEAVES = {0x77E8D0: 14, 0x77E990: 11, 0x77ED80: 15, 0x69D110: 4,
          0x84B970: 33, 0x7101C0: 9}
prior.LEAVES.update(LEAVES)
ANCHORS = []


def anchor(entry, site, mnemonic, operands):
    s = prior.span(entry)
    row = next(i for i in s['instructions'] if int(i['va'], 16) == site)
    assert (row['mnemonic'], row['operands']) == (mnemonic, operands), hex(site)
    ANCHORS.append(dict(evidence_id=s['evidence_id'], **row))
    return row


def direct_refs(targets):
    rows = []
    for region in n.MAP['regions']:
        raw = n.DUMP[region['off']:region['off'] + region['size']]
        for match in re.finditer(b'[\xe8\xe9]', raw):
            off = match.start()
            if off + 5 > len(raw):
                continue
            site = region['va'] + off
            target = site + 5 + struct.unpack_from('<i', raw, off + 1)[0]
            if target not in targets:
                continue
            bounds = prior.owner(site)
            assert bounds is not None, ('unowned candidate', hex(site))
            code = prior.span(bounds[0])
            ins = next((i for i in code['instructions'] if int(i['va'], 16) == site), None)
            aligned = ins is not None and ins['mnemonic'] in ('call', 'jmp') and int(ins['operands'], 16) == target
            rows.append(dict(site=hex(site), target=hex(target), aligned=aligned,
                             owner=[hex(v) for v in bounds], evidence_id=code['evidence_id']))
    return rows


def fourth_copy(raw=None):
    entry = 0xA21930
    code = prior.span(entry)
    regs = dict(rcx=('ptr', 'dest', 0), rdx=('ptr', 'source', 0), rsp=('ptr', 'stack', 0))
    stack, writes, calls = {}, [], []

    def reg(ins, number):
        name = ins.reg_name(number)
        return {'eax': 'rax', 'ecx': 'rcx', 'edx': 'rdx'}.get(name, name)

    def address(ins, op):
        assert not op.mem.index
        base = regs[reg(ins, op.mem.base)]
        assert base[0] == 'ptr'
        return base[:2] + (base[2] + op.mem.disp,)

    def read(ins, op):
        if op.type == X86_OP_IMM:
            return op.imm
        if op.type == X86_OP_REG:
            return regs[reg(ins, op.reg)]
        at = address(ins, op)
        if at[1] == 'stack':
            return stack[at[2]]
        return ('field', at[1], at[2], op.size)

    for ins in n.MD.disasm(bytes.fromhex(code['raw_hex']) if raw is None else raw, entry):
        if ins.mnemonic == 'mov':
            dest, source = ins.operands
            value = read(ins, source)
            if dest.type == X86_OP_REG:
                regs[reg(ins, dest.reg)] = value
            else:
                at = address(ins, dest)
                if at[1] == 'stack':
                    stack[at[2]] = value
                else:
                    writes.append(dict(site=hex(ins.address), address=at, value=value, bytes=dest.size))
        elif ins.mnemonic in ('add', 'sub'):
            dest, amount = ins.operands
            assert dest.type == X86_OP_REG and amount.type == X86_OP_IMM
            name = reg(ins, dest.reg)
            base = regs[name]
            assert base[0] == 'ptr'
            regs[name] = base[:2] + (base[2] + amount.imm * (1 if ins.mnemonic == 'add' else -1),)
        elif ins.mnemonic == 'call':
            assert ins.operands[0].type == X86_OP_IMM
            calls.append(dict(site=hex(ins.address), target=hex(ins.operands[0].imm),
                              destination=regs['rcx'], source=regs['rdx']))
            for name in ('rax', 'rcx', 'rdx', 'r8', 'r9', 'r10', 'r11'):
                regs[name] = None
        elif ins.mnemonic == 'ret':
            assert regs['rax'] == ('ptr', 'dest', 0)
        else:
            assert ins.mnemonic == 'nop', ins.mnemonic
    assert [(w['address'], w['value'], w['bytes']) for w in writes] == [
        (('ptr', 'dest', o), ('field', 'source', o, 4), 4) for o in (0, 4, 8, 0x98)]
    assert [(c['destination'], c['source']) for c in calls] == [
        (('ptr', 'dest', o), ('ptr', 'source', o)) for o in (0x10, 0x28, 0x40)]
    return dict(evidence_id=code['evidence_id'], writes=writes, subobjects=calls,
                return_value='destination pointer', field_value_branch=False)


class GetterReader:
    """仅解释已核getter及四个短helper；不是运行客户端，也不解释AI条件。"""
    ENTRIES = (0x82A3E0, 0x77E8D0, 0x77ED80, 0x835680, 0x8460D0)

    def __init__(self, index, override=None):
        self.code = {}
        for entry in self.ENTRIES:
            s = prior.span(entry)
            raw = bytes.fromhex(s['raw_hex'])
            if override is not None and entry == 0x8460D0:
                raw = override
            ins = list(n.MD.disasm(raw, entry))
            assert sum(i.size for i in ins) == len(raw)
            self.code[entry] = {i.address: i for i in ins}
        self.regs = dict(rax=0, rcx=0x100000, rdx=index & 0xFFFFFFFF,
                         rsp=0x900000, r8=0, r9=0, r10=0, r11=0)
        # 明确的合成内存夹具；填零不代表原栈值。helper的dummy字节不影响寻址。
        self.memory = {a: 0 for a in range(0x8FF000, 0x901000)}
        self.reads, self.steps, self.equal = [], [], False
        self.put(0x100010, 0x110000, 8)
        self.put(0x110000, 0x200000, 8)
        self.put(0x110008, 0x2001E0, 8)  # 三个0xa0字节元素

    def put(self, at, value, size):
        raw = (value & ((1 << (size * 8)) - 1)).to_bytes(size, 'little')
        for i, byte in enumerate(raw):
            self.memory[at + i] = byte

    def get(self, at, size):
        self.reads.append((at, size))
        return int.from_bytes(bytes(self.memory[at + i] for i in range(size)), 'little')

    @staticmethod
    def register(ins, number):
        name = ins.reg_name(number)
        aliases = {'eax': 'rax', 'ecx': 'rcx', 'edx': 'rdx', 'esp': 'rsp', 'al': 'rax'}
        return aliases.get(name, re.sub(r'(r\d+)[dbw]$', r'\1', name))

    def addr(self, ins, op):
        assert not op.mem.index
        return self.regs[self.register(ins, op.mem.base)] + op.mem.disp

    def read(self, ins, op):
        if op.type == X86_OP_IMM:
            return op.imm
        if op.type == X86_OP_MEM:
            return self.get(self.addr(ins, op), op.size)
        return self.regs[self.register(ins, op.reg)] & ((1 << (op.size * 8)) - 1)

    def write(self, ins, op, value):
        if op.type == X86_OP_MEM:
            self.put(self.addr(ins, op), value, op.size)
        else:
            self.regs[self.register(ins, op.reg)] = value & ((1 << (op.size * 8)) - 1)

    def run(self, entry):
        pc = entry
        for _ in range(120):
            ins = self.code[entry][pc]
            self.steps.append(hex(pc))
            pc += ins.size
            ops, kind = ins.operands, ins.mnemonic
            if kind in ('mov', 'movzx', 'movsxd'):
                value = self.read(ins, ops[1])
                if kind == 'movsxd' and value & (1 << 31):
                    value -= 1 << 32
                self.write(ins, ops[0], value)
            elif kind == 'lea':
                self.write(ins, ops[0], self.addr(ins, ops[1]))
            elif kind in ('add', 'sub'):
                self.write(ins, ops[0], self.read(ins, ops[0]) + self.read(ins, ops[1]) * (1 if kind == 'add' else -1))
            elif kind == 'imul':
                assert len(ops) == 3
                self.write(ins, ops[0], self.read(ins, ops[1]) * self.read(ins, ops[2]))
            elif kind == 'cmp':
                self.equal = self.read(ins, ops[0]) == self.read(ins, ops[1])
            elif kind in ('je', 'jmp'):
                if kind == 'jmp' or self.equal:
                    pc = ops[0].imm
            elif kind == 'xor':
                assert ops[0].reg == ops[1].reg
                self.write(ins, ops[0], 0)
            elif kind == 'call':
                assert ops[0].type == X86_OP_IMM and ops[0].imm in self.code
                self.regs['rsp'] -= 8
                self.put(self.regs['rsp'], pc, 8)
                self.run(ops[0].imm)
                self.regs['rsp'] += 8
            elif kind == 'ret':
                return self.regs['rax']
            else:
                raise ValueError(('unsupported getter instruction', hex(ins.address), kind))
        raise ValueError('Getter exceeded its finite instruction budget')


def getter_check():
    rows = []
    for index in (0, 1, 2, 3, 4, -1):
        reader = GetterReader(index)
        result = reader.run(0x82A3E0)
        expected = 0 if index == 3 else 0x200000 + index * 0xA0
        assert result == expected, (index, hex(result), hex(expected))
        element_reads = [(a, s) for a, s in reader.reads if 0x200000 <= a < 0x2001E0]
        assert not element_reads
        rows.append(dict(index=index, result=hex(result), expected=hex(expected),
                         executed_by='Python instruction reader on synthetic addresses only',
                         instruction_path=reader.steps,
                         nonstack_reads=[dict(address=hex(a), bytes=s) for a, s in reader.reads if a < 0x8FF000],
                         condition_element_reads=element_reads))
    # 只在解析器输入副本将stride 0xa0改成0x98，应先失败，恢复原字节应通过。
    s = prior.span(0x8460D0)
    altered = bytearray.fromhex(s['raw_hex'])
    site = 0x8460E3
    ins = next(i for i in n.MD.disasm(bytes(altered), 0x8460D0) if i.address == site)
    assert ins.imm_size == 4 and ins.operands[-1].imm == 0xA0
    struct.pack_into('<i', altered, site - 0x8460D0 + ins.imm_offset, 0x98)
    negative = GetterReader(1, bytes(altered)).run(0x82A3E0)
    try:
        assert negative == 0x2000A0, f'wrong pointer: {negative:#x}, expected 0x2000a0'
    except AssertionError as error:
        failure = str(error)
    else:
        raise AssertionError('Incorrect getter stride was accepted')
    assert negative == 0x200098
    restored = GetterReader(1).run(0x82A3E0)
    assert restored == 0x2000A0
    return dict(cases=rows, limit='These prove address arithmetic only; no AI predicate is evaluated.',
                negative_control=dict(changed_instruction=hex(site), change='stride 0xa0 -> 0x98',
                                      expected_failure=failure, mismatch_observed=hex(negative),
                                      original_passed_after_restore=hex(restored)))


def watched():
    paths = [CORE.parents[1] / 'AGENTS.md', *sorted(CORE.glob('SISTER_PARTNER_*.txt'))]
    paths += [CORE / name for name in ('native_partner_summons.py', 'native_partner_catalog.py',
              'native_partner_growth.py', 'partner_equipment_effects.py', 'partner_state.py')]
    paths += sorted(HERE.glob('test_partner*.py'))
    paths += sorted(HERE.glob('partner_ai_condition_consumer_20261126.*'))
    return {str(p.resolve()): prior.digest(p) for p in paths}


def main():
    before = watched()
    previous = json.loads((HERE / 'partner_ai_condition_consumer_20261126.json').read_bytes())
    for path in (Path(__file__), HERE / 'partner_ai_condition_consumer_20261126.py',
                 HERE / 'partner_ai_condition_consumer_20261126.json', n.DUMP_PATH, n.MAP_PATH,
                 n.EXE_PATH, CORE / 'static/current_listen_static.py'):
        prior.identity(path)
    ast.parse(Path(__file__).read_text(encoding='utf-8'))
    # 复用已接受的来源身份，但重新核对本轮实际读取的原字节。
    for identity in previous['sources']:
        if identity['path'] in (str(n.DUMP_PATH), str(n.MAP_PATH), str(n.EXE_PATH)):
            assert prior.identity(identity['path'])['sha256'] == identity['sha256']
    initial = direct_refs(set(SEEDS))
    assert len(initial) == 10 and all(r['aligned'] for r in initial)
    assert {int(r['owner'][0], 16) for r in initial} == set(CALLERS)
    for entry in SEEDS:
        prior.copy_field_flow(entry)
    extra = fourth_copy()
    raw = bytearray.fromhex(prior.span(0xA21930)['raw_hex'])
    assert raw[0xA2195F - 0xA21930:0xA2195F - 0xA21930 + 3] == bytes.fromhex('8b4904')
    raw[0xA2195F - 0xA21930 + 2] = 8
    try:
        fourth_copy(bytes(raw))
    except AssertionError:
        copy_negative = dict(changed_instruction='0xa2195f', change='source iOp+4 -> iUseTag+8',
                             rejected=True, original_passed_after_restore=fourth_copy()['return_value'])
    else:
        raise AssertionError('Incorrect fourth-copy source field was accepted')

    typed_entries = (0xA18520, 0xA185D0, 0xA18660, 0xA18730, 0xA30480,
                     0xA3A780, 0xA3FAC0, 0xA3C190, 0xA3C1E0, 0xA3C200,
                     0xA41DF0, 0xA41E50, 0xA45690, 0xA456F0, 0xA47A20,
                     0xA308D0, 0xA3FA10, 0xA15A10, 0x7916F0, 0x7B9000,
                     0x791DD0, 0x82ED10, 0x78EAC0, 0xA10A30,
                     0xA10900, 0xA109C0, 0xA10880)
    for entry in (*CALLERS, *typed_entries, *LEAVES, 0x82A3E0, 0x82A390, 0x784440,
                  0xA00570, 0xA10BA0, 0xA10B10, 0x70F7A0, 0x70F9F0,
                  0x70F840, 0x70F940, 0x70FE10, 0x710150, 0x712F90, 0x494A2C0):
        prior.span(entry)
    # 只扩条件专属搬运体；这些低地址迭代helper被其他类型共享，不能沿其全局调用者归属AI。
    typed_graph_roots = {entry for entry in typed_entries if entry >= 0xA00000}
    graph = direct_refs({*CALLERS, 0xA21930, *typed_graph_roots,
                         0xA00570, 0x82A3E0, 0x710150, 0x712F90})
    assert all(r['aligned'] for r in graph)
    # 712e90实际跨三段unwind；保存完整连续体，不把首段55字节当完整函数。
    joined = prior.span(0x712E90, 0xFE)
    joined['unwind_fragments'] = [[hex(a), hex(b)] for a, b in prior.FUNCTIONS if 0x712E90 <= a < 0x712F8E]
    assert joined['unwind_fragments'] == [['0x712e90', '0x712ec7'], ['0x712ec7', '0x712f47'], ['0x712f47', '0x712f8e']]
    assert not joined['external_direct_jumps']
    for ref in graph:
        if ref['site'] == '0x712eb0':
            ref['unwind_owner_fragment'] = ref['owner']
            ref['owner'] = ['0x712e90', '0x712f8e']
            ref['evidence_id'] = joined['evidence_id']
    del prior.SPANS['0x712e90+0x37']
    for entry in (0x13C47F0, 0x2101E40, 0x25AC620):
        prior.span(entry)

    getter = getter_check()
    vt = previous['original_condition_vector']
    vt_raw = n.rd(int(vt['vtable'], 16), 14 * 8)
    assert [hex(v) for v in struct.unpack('<14Q', vt_raw)] == vt['entries']
    name_raw = n.rd(int(vt['type_name_va'], 16), len(vt['type_name']) + 1)
    assert name_raw == vt['type_name'].encode() + b'\0'
    metadata_vt = n.rd(0x535DA30, 0x238)
    assert struct.unpack_from('<Q', metadata_vt, 0x230)[0] == 0x710150
    checks = (
        (0xA00570, 0xA00684, 'call', '0x7101c0'),
        (0x7101C0, 0x7101C0, 'mov', 'qword ptr [rcx + 0x50], rdx'),
        (0xA10BA0, 0xA10BBF, 'mov', 'qword ptr [rax], rcx'),
        (0xA10B10, 0xA10B61, 'mov', 'qword ptr [rax + 0x10], rcx'),
        (0x70F7A0, 0x70F7C6, 'mov', 'qword ptr [rbx], rax'),
        (0x70F9F0, 0x70F9F6, 'mov', 'qword ptr [rcx + 0x58], rdx'),
        (0x494A2C0, 0x494A574, 'call', '0xa00570'),
        (0x710150, 0x710164, 'mov', 'rcx, qword ptr [rcx + 0x50]'),
        (0x710150, 0x710175, 'call', 'qword ptr [rax + 0x58]'),
        (0x710150, 0x71017F, 'call', 'qword ptr [rax + 8]'),
        (0x710150, 0x710199, 'call', 'qword ptr [rax + 0x30]'),
        (0x710150, 0x7101B8, 'jmp', 'qword ptr [rax + 0x18]'),
        (0x712F90, 0x7131D5, 'call', 'qword ptr [rax + 0x230]'),
        (0x712F90, 0x7131DB, 'mov', 'qword ptr [rsi], rax'),
        (0x712F90, 0x7131DE, 'mov', 'rdi, qword ptr [rdi + 0x58]'),
        (0x70F840, 0x70F8FE, 'call', 'qword ptr [r9 + 0x158]'),
        (0x70F940, 0x70F9C0, 'call', 'qword ptr [r8 + 0x160]'),
        (0x70FE10, 0x70FFA7, 'call', 'qword ptr [r10 + 0x140]'))
    for values in checks:
        anchor(*values)
    for entry, site, target in ((0xA10BA0, 0xA10BB8, 0x538C450),
                                 (0x70F7A0, 0x70F7BF, 0x535DA30)):
        row = next(i for i in prior.span(entry)['instructions'] if int(i['va'], 16) == site)
        ins = next(n.MD.disasm(bytes.fromhex(row['raw_hex']), site))
        assert ins.mnemonic == 'lea' and site + ins.size + ins.operands[1].mem.disp == target
        ANCHORS.append(dict(evidence_id=prior.span(entry)['evidence_id'], rip_target=hex(target), **row))
    return_uses = [
        dict(entry='0xa107d0', sites=['0xa1086c'], after='0xa10871 xor eax,eax; returns constant zero'),
        dict(entry='0xa20920', sites=['0xa2094f', '0xa2096d', '0xa20987'], after='copy return discarded; subsequent iterator/cleanup call overwrites rax'),
        dict(entry='0xa305d0', sites=['0xa30676', '0xa306d6'], after='0xa3067b/0xa306db reload vector from stack; update end/capacity'),
        dict(entry='0xa44190', sites=['0xa4421c'], after='loop; final output is advanced destination iterator via hidden result pointer'),
        dict(entry='0xa45730', sites=['0xa457ab'], after='loop count; returns advanced destination pointer'),
        dict(entry='0xa47a60', sites=['0xa47adb'], after='backward loop count; returns decremented destination pointer'),
        dict(entry='0xa48fb0', sites=['0xa49023'], after='loop count; returns advanced destination pointer')]
    assert sum(len(r['sites']) for r in return_uses) == 10
    before_after = watched()
    assert before_after == before, 'Watched files changed during static read'
    spans = list(prior.SPANS.values())
    for s in spans:
        with Path(s['path']).open('rb') as source:
            source.seek(s['offset'])
            raw = source.read(s['length'])
        assert raw.hex() == s['raw_hex'] and hashlib.sha256(raw).hexdigest() == s['sha256']
        assert s['decoded_bytes'] == s['length']
    validation = dict(seed_calls=10, seed_callers=7, fourth_copy_calls=sum(r['target'] == '0xa21930' for r in graph),
                      retained_spans=len(spans), retained_bytes=sum(s['length'] for s in spans),
                      all_raw_ranges_verified=True, all_decoded=True, getter_paths=len(getter['cases']),
                      wrong_stride_rejected=True, wrong_fourth_copy_field_rejected=True,
                      joined_unwind_fragments=3, unchanged_watched_files=len(before),
                      previous_four_deliverables_unchanged=True, proven_ai_enum_mappings=0)
    result = dict(scope='Original condition storage direct consumers; no production implementation',
                  sources=list(prior.IDENTITIES.values()), native_map=n.MAP,
                  constraints=dict(target_execution=False, provider_started=False, real_save_access=False,
                                   output_prefix=str(STEM), old_evidence_modified=False),
                  seed_direct_calls=initial, direct_reference_graph=graph,
                  seed_copy_returns=return_uses, fourth_copy=extra,
                  fourth_copy_negative=copy_negative, getter_address_validation=getter,
                  condition_container=dict(**vt, raw_hex=vt_raw.hex(), sha256=hashlib.sha256(vt_raw).hexdigest()),
                  metadata_vtable=dict(va='0x535da30', **prior.location(0x535DA30, len(metadata_vt)),
                                       raw_hex=metadata_vt.hex(), sha256=hashlib.sha256(metadata_vt).hexdigest()),
                  anchors=ANCHORS, code_spans=spans, watched_snapshot=before,
                  observed=[
                      'Ten seed-copy return values feed only container movement, loops or cleanup; no returned condition field enters a predicate in those seven bodies.',
                      'A fourth native copy at 0xa21930 transfers +0/+4/+8/+0x98 and subobjects +0x10/+0x28/+0x40, returning destination without field-value branching.',
                      'The typed helper vtable slot +0x18 is 0x82a3e0; +0x20 and +0x28 are first/next element outputs.',
                      '0x710150 binds a vector, clamps negative indices to zero, appends defaults via helper +0x30 until the index exists, then tails through helper +0x18; 0x712f90 writes that address through its third argument and returns field metadata rather than a condition predicate.',
                      '0x712e90 spans three unwind fragments; its true result follows successful field resolution and metadata callbacks, without reading condition iType/iOp.'
                  ],
                  next_reachable=dict(
                      output_site='0x7131db', output='[third argument] receives element pointer; 0x7131de selects element metadata',
                      candidate_callers=[dict(site='0x13c4984', pointer_slot='[rbp-0x40]', next_consumer='0x13c49b6 metadata virtual +0x220'),
                                         dict(site='0x2102350', pointer_slot='[rbp+0x67]', next_consumer='0x2102380 metadata virtual +0x208'),
                                         dict(site='0x25acb8f', pointer_slot='[rbp+0x67]', next_consumer='0x25acbc1 metadata virtual +0x208')],
                      status='Concrete static pointer-consumer sites, not proven FightAI runtime consumers; their root object and field path are not tied to a partner AI row.',
                      minimum_missing='One original caller/root-object + field-path identity linking this output (or an inlined condition element load) to the partner FightAI row, followed by +0 type dispatch and the type-28 branch with +4/+0x10 use and predicate-defining callees.',
                      missing_byte_range=None,
                      reason='Every checked body is byte-covered. No evaluator address has been established; inventing a numeric missing range would be false. Unknown is the runtime alias/call edge, not a hole in the checked byte ranges.'),
                  unknown=['iType 28,2,8,60,61 meanings; iOp 1..6 meanings; original runtime dispatch and predicate return.',
                           'No claim that an evaluator is absent from the whole dump; indirect calls, inlining and server modules are not exhausted.'],
                  validation=validation)
    STEM.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report = f'''已交付存储输出的精确边界；尚未证实类型28求值器，不新增iType/iOp语义。

三处既有复制体的10处直接调用落在7个完整范围：A107D0..A10878、A20920..A2099F、A305D0..A308C8、A44190..A4423A、A45730..A457BC、A47A60..A47AEC、A48FB0..A49034（均为十六进制VA，末端不含）。JSON的seed_copy_returns逐点列出返回值去向。赋值返回的目标指针没有在这些调用者中解引用成条件字段：它被覆盖、忽略或作为迭代器输出。A107D0返回常数0；A44190使用隐藏返回槽输出迭代器；不能将它们的eax/al当条件谓词。

沿插入分支新核出A21930..A219E5：这是第四个原字段复制体。+0/+4/+8/+98均原样复制，+10/+28/+40交给子对象函数，返回目标地址；无按字段值分支。它的六处直接调用仍为追加、插入/扩容、未初始化范围复制。69D110原四字节是mov rax,rdx; ret，故相关调用返回既有目标地址，不能误认为读出新条件对象或AI工厂结果。7B9000返回的布尔值来自两个迭代器的地址不等；不读取iType/iOp。

已核条件指针读取接口：原RTTI vector<stAIConditionItem>虚表538C450的+18=82A3E0；其完整返回是begin+signed32(index)*A0，只有与end相等时返回0。+20=784440返回首元素；+28=82A390前进A0返回下一个元素。共享同机器码的泛用容器不能仅凭A0步长认作条件容器，类型来源必须保留538C450这条证据。合成地址解释覆盖0/1/2/3/4/-1索引，观察到等于end判空，并未把它扩写成原代码没有的上下界检查。解释过程中读取的非栈地址仅为helper+10和vector的begin/end，不读取条件元素内容。

元数据输出链已缩小：494A2C0..494A5DC将stAIConditionGroup.vecItems登记在+8，调用A00570；A00570经7101C0把条件helper存至字段描述符+50；70F7A0的原虚表535DA30的+230=710150。710150先绑定vector、将负索引归零、通过helper+30（A10A30）追加默认元素直到索引存在，最后经helper虚表+18尾调用82A3E0。这是可写的反射索引接口，不是纯读访问器。712F90..71344A在7131D5调用描述符+230，7131DB把结果写回第三参数指向的对象槽，7131DE切到描述符+58的元素元数据；字段描述符为这条已登记条件向量时，可静态接上上述条件指针出口，未观察到运行时执行。此完整函数返回的是元数据指针，不是AI条件真假。70F840/70F940/70FE10也把first/next返回的元素指针传给元素元数据+158/+160/+140；这是字段递归/读写接口证据，不能改名为战斗求值回调。

最近可达上层712E90..712F8E已合并三段连续unwind（712E90..712EC7、712EC7..712F47、712F47..712F8E），核实到两个ret。成功路径的al=1发生于字段解析和元数据+218/+220/+208、宿主+E8/+E0调用之后；没有条件+0/+4/+10的求值链。仅取首段55字节会遗漏真实返回，已避免这一误判。

可执行下一静态位置：712F90返回后，13C4984的第三参数槽[rbp-40]在13C49B6进入元数据+220；2102350与25ACB8F的[rbp+67]分别在2102380/25ACBC1进入元数据+208。三组完整owner字节均已保留。这里只证明它们消费通用字段解析输出，尚没有它们的root object/字段路径来自伙伴FightAI行的证据；不得把这些地址直接标成AI求值器。下一步应先核上述root object与字段路径身份，命中stAIConditionGroup.vecItems后再追返回指针+0分派；类型28分支须同时核+4被使用/忽略、+10参数与决定返回谓词的调用体。若根对象不属于FightAI，应排除该调用者，不能沿通用元数据继续无界扩展。

缺口性质：本轮所有已核范围都有保存字节，没有发现“某已知VA的消费体缺字节”。没有定位求值器VA，故不编造缺失地址区间，也不宣称整个client_text_nr2没有求值器。当前最小缺失是一条从伙伴FightAI条件元素到原求值入口的指针别名/调用边；这条边若在原服务端，需该实际模块/切片及其调用者，而非再次搜索相同客户端注册名称。iType28及其他类型、六个iOp语义仍全部未知；未使用条件参数与动作ID相等作反推。

实际验证：{json.dumps(validation, ensure_ascii=False)}。先失败后通过的负例只改解析器的内存输入：8460E3的stride A0改98，index=1返回200098，原2000A0契约失败；恢复原字节通过。A2195F的源+4改+8，字段来源校验拒绝；恢复通过。没有运行原生代码或战斗模拟；这不是生产回归，也不累加主会话既有257项。受监视生产/既有测试/共享文件及上阶段四份交付前后SHA一致。仅新增本前缀文件，未启动客户端、服务、GM、Ghidra或其他provider，未访问真实存档。

证据身份：同名JSON含原文件完整SHA、每段原字节/offset/SHA/完整解码、直接引用及虚表原字节。历史代码与磁盘PE元数据分别标记，未宣称与当前运行状态相同。
产物：{STEM}.py、{STEM}.json、{STEM}.txt、{STEM}.log。
'''
    STEM.with_suffix('.txt').write_text(report, encoding='utf-8')
    log = ['Command: E:/Python315/python.exe -B ' + str(Path(__file__)),
           json.dumps(validation, ensure_ascii=False),
           'Expected negative: ' + getter['negative_control']['expected_failure'],
           'Restored original stride: ' + getter['negative_control']['original_passed_after_restore'],
           'Fourth-copy source +4 -> +8: rejected; original restored and passed.',
           'No client/native code/provider was executed. Existing production/test/shared files and previous four deliverables unchanged.']
    STEM.with_suffix('.log').write_text('\n'.join(log) + '\n', encoding='utf-8')
    print(json.dumps(validation, ensure_ascii=False))


if __name__ == '__main__':
    main()
