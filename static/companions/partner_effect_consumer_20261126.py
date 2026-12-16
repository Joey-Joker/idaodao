"""从七处已存调用点追踪词缀行；只写同名前缀证据和报告。"""
from collections import deque
from pathlib import Path
import bisect
import hashlib
import json
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path[:0] = [str(HERE), str(CORE / 'static')]
from partner_effect_runtime_20261125 import code_span, identity, IDENTITIES, native
from capstone.x86 import X86_OP_REG, X86_OP_MEM, X86_OP_IMM, X86_REG_RIP
from capstone import CS_AC_WRITE

STEM = Path(__file__).with_suffix('')
GETTER = 0x4814500
HELPER = 0x33381B0
INDEXER = 0x7C9A10
WORLD_GETTER = 0x24EDB90
OWNERS = [(0x33381B0, 0x3338293), (0x3345060, 0x334A342),
          (0x334C7F0, 0x3350637), (0x358D1E0, 0x358FA54),
          (0x3589310, 0x3589FC1), (0x3589FD0, 0x358A845)]
SEEDS = [0x333825D, 0x33475CF, 0x334CB3C, 0x334F182, 0x334F33C,
         0x358E9B0, 0x358EB4F, 0x3589865, 0x358A46D]
ARRAYS = {'Buff': (0xC50, 0xC68), 'Deco': (0xD58, 0xD70)}
DECODED = {}


def instructions(start, end):
    key = start, end
    if key not in DECODED:
        rows = list(native.MD.disasm(native.rd(start, end - start), start))
        if sum(row.size for row in rows) != end - start:
            raise ValueError('incomplete saved function disassembly ' + hex(start))
        DECODED[key] = rows
    return DECODED[key]


def register(ins, number):
    name = ins.reg_name(number) or ''
    for suffix in ('b', 'w', 'd'):
        if name.startswith('r') and name[1:-1].isdigit() and name.endswith(suffix):
            return name[:-1]
    aliases = {'eax':'rax', 'ax':'rax', 'al':'rax', 'ah':'rax',
               'ebx':'rbx', 'bx':'rbx', 'bl':'rbx', 'bh':'rbx',
               'ecx':'rcx', 'cx':'rcx', 'cl':'rcx', 'ch':'rcx',
               'edx':'rdx', 'dx':'rdx', 'dl':'rdx', 'dh':'rdx',
               'esi':'rsi', 'si':'rsi', 'sil':'rsi', 'edi':'rdi', 'di':'rdi', 'dil':'rdi',
               'ebp':'rbp', 'bp':'rbp', 'bpl':'rbp', 'esp':'rsp', 'sp':'rsp', 'spl':'rsp'}
    return aliases.get(name, name)


def slot(ins, operand):
    if operand.type != X86_OP_MEM or operand.mem.index:
        return None
    base = register(ins, operand.mem.base)
    if base in ('rsp', 'rbp'):
        return 'stack:' + base + ':' + str(operand.mem.disp)
    return None


def pointer_value(ins, operand, state):
    if operand.type == X86_OP_REG and operand.size == 8:
        return state.get(register(ins, operand.reg), frozenset())
    key = slot(ins, operand)
    return state.get(key, frozenset()) if key and operand.size == 8 else frozenset()


def trace(seed, bounds, initial_state=None):
    rows = instructions(*bounds)
    by_address = {row.address: row for row in rows}
    if initial_state is None:
        call = by_address[seed]
        assert call.mnemonic == 'call' and call.operands[0].imm in (GETTER, HELPER)
        entry, initial_state = seed + call.size, {'rax': frozenset((0,))}
    else:
        entry = seed
    pending = deque([(entry, initial_state)])
    incoming = {}
    accesses, calls, boundaries, returns = {}, {}, {}, {}
    transfers = 0
    while pending:
        va, state = pending.popleft()
        if va not in by_address:
            boundaries[('outside', va)] = dict(kind='outside_owner', va=hex(va))
            continue
        previous = incoming.get(va)
        if previous is not None:
            merged = {key: previous.get(key, frozenset()) | state.get(key, frozenset())
                      for key in previous.keys() | state.keys()}
            if merged == previous:
                continue
            state = merged
        incoming[va] = state
        if any(len(values) > 32 for values in state.values()):
            boundaries[('widen', va)] = dict(kind='offset_set_exceeded32', va=hex(va))
            continue
        transfers += 1
        if transfers > 40000:
            raise ValueError('bounded pointer trace exhausted ' + hex(seed))
        ins = by_address[va]
        mnemonic, ops = ins.mnemonic, ins.operands
        next_state = dict(state)
        effective = {}
        for index, operand in enumerate(ops):
            if operand.type != X86_OP_MEM:
                continue
            base = register(ins, operand.mem.base)
            values = state.get(base, frozenset())
            indexed = state.get(register(ins, operand.mem.index), frozenset()) if operand.mem.index else frozenset()
            if not values and not indexed:
                continue
            if operand.mem.index or indexed:
                boundaries[('index', va)] = dict(kind='row_related_dynamic_index', va=hex(va),
                                                 instruction=mnemonic + ' ' + ins.op_str)
                continue
            offsets = frozenset(value + operand.mem.disp for value in values)
            effective[index] = offsets
            key = va, index
            old = accesses.get(key, {}).get('offsets', [])
            accesses[key] = dict(va=hex(va), instruction=mnemonic + ' ' + ins.op_str,
                                 mode='address' if mnemonic == 'lea' else 'memory',
                                 width=operand.size, offsets=sorted(set(old) | offsets))
        if mnemonic == 'call':
            target = ops[0].imm if ops[0].type == X86_OP_IMM else None
            arguments = {reg: sorted(state[reg]) for reg in ('rcx', 'rdx', 'r8', 'r9') if reg in state}
            if arguments:
                old = calls.get(va, {}).get('arguments', {})
                for reg, values in old.items():
                    arguments[reg] = sorted(set(arguments.get(reg, ())) | set(values))
                calls[va] = dict(va=hex(va), target=hex(target) if target is not None else ins.op_str,
                                 arguments=arguments, scope='register arguments only; callee body separate')
            if target in (GETTER, HELPER):
                boundaries[('new_row', va)] = dict(kind='next_row_query', va=hex(va), target=hex(target))
                continue
            for reg in ('rax', 'rcx', 'rdx', 'r8', 'r9', 'r10', 'r11'):
                next_state.pop(reg, None)
        elif mnemonic == 'ret':
            if 'rax' in state:
                returns[va] = dict(va=hex(va), offsets=sorted(state['rax']))
            continue
        else:
            _, written = ins.regs_access()
            for reg in written:
                next_state.pop(register(ins, reg), None)
            if ops and ops[0].type in (X86_OP_REG, X86_OP_MEM) and ops[0].access & CS_AC_WRITE:
                dest = register(ins, ops[0].reg) if ops[0].type == X86_OP_REG else slot(ins, ops[0])
                if dest:
                    next_state.pop(dest, None)
                    values = frozenset()
                    if mnemonic == 'mov' and len(ops) == 2 and ops[0].size == 8:
                        values = pointer_value(ins, ops[1], state)
                    elif mnemonic == 'lea' and ops[0].size == 8:
                        values = effective.get(1, frozenset())
                    elif mnemonic in ('add', 'sub') and ops[0].type == X86_OP_REG and dest in state:
                        if ops[1].type == X86_OP_IMM:
                            step = ops[1].imm * (1 if mnemonic == 'add' else -1)
                            values = frozenset(value + step for value in state[dest])
                            old = accesses.get((va, 'arithmetic'), {}).get('offsets', [])
                            accesses[va, 'arithmetic'] = dict(va=hex(va),
                                instruction=mnemonic + ' ' + ins.op_str, mode='address_arithmetic',
                                width=8, offsets=sorted(set(old) | values))
                        else:
                            boundaries[('arithmetic', va)] = dict(kind='unknown_pointer_arithmetic', va=hex(va),
                                                                  instruction=mnemonic + ' ' + ins.op_str)
                    elif mnemonic.startswith('cmov'):
                        values = state.get(dest, frozenset()) | pointer_value(ins, ops[1], state)
                    if values:
                        next_state[dest] = values
                elif mnemonic == 'mov' and len(ops) == 2:
                    values = pointer_value(ins, ops[1], state)
                    if values:
                        boundaries[('escape', va)] = dict(kind='row_pointer_store_outside_tracked_stack',
                                                          va=hex(va), offsets=sorted(values),
                                                          instruction=mnemonic + ' ' + ins.op_str)
            for reg, values in state.items():
                if reg.startswith('stack:') or reg in next_state:
                    continue
                if mnemonic not in ('mov', 'lea', 'add', 'sub', 'xor', 'pop') and not mnemonic.startswith('cmov'):
                    boundaries[('write', va, reg)] = dict(kind='unmodeled_row_register_write',
                                                         va=hex(va), register=reg,
                                                         instruction=mnemonic + ' ' + ins.op_str)
        if mnemonic == 'jmp':
            if ops[0].type != X86_OP_IMM:
                boundaries[('indirect', va)] = dict(kind='indirect_jump_not_expanded', va=hex(va))
                continue
            successors = [ops[0].imm]
        elif mnemonic.startswith('j'):
            successors = [va + ins.size, ops[0].imm]
        else:
            successors = [va + ins.size]
        for successor in successors:
            pending.append((successor, next_state))
    rows = sorted(accesses.values(), key=lambda row: int(row['va'], 16))
    array_hits = [row for row in rows if any(
        start <= offset < end for offset in row['offsets'] for start, end in ARRAYS.values())]
    return dict(seed=hex(seed), owner=[hex(value) for value in bounds],
                abstract_cfg_visits=transfers, row_relative_accesses=rows, array_hits=array_hits,
                pointer_arguments=sorted(calls.values(), key=lambda row: int(row['va'], 16)),
                returned_row_offsets=list(returns.values()), boundaries=list(boundaries.values()),
                limit='Intraprocedural may-analysis of row addresses and fixed stack spills; not an event executor. '
                      'Loaded field values are not treated as row pointers. Calls/unknown arithmetic are explicit boundaries.')


def direct_sites(targets, functions):
    starts = [start for start, end in functions]
    output = {hex(target): [] for target in targets}
    for region in native.MAP['regions']:
        data = native.DUMP[region['off']:region['off'] + region['size']]
        for match in re.finditer(b'[\xe8\xe9]', data):
            at = match.start()
            if at + 5 > len(data):
                continue
            va = region['va'] + at
            target = va + 5 + struct.unpack_from('<i', data, at + 1)[0]
            if target not in targets:
                continue
            index = bisect.bisect_right(starts, va) - 1
            bounds = functions[index] if index >= 0 and va < functions[index][1] else None
            matched = None
            if bounds:
                matched = next((ins for ins in instructions(*bounds) if ins.address == va), None)
            output[hex(target)].append(dict(va=hex(va), owner=[hex(v) for v in bounds] if bounds else None,
                                            aligned_call=bool(matched and matched.mnemonic in ('call', 'jmp')
                                                              and matched.operands[0].type == X86_OP_IMM
                                                              and matched.operands[0].imm == target)))
    return output


def build():
    previous_path = HERE / 'partner_effect_runtime_20261125.json'
    previous = json.loads(previous_path.read_text(encoding='utf-8'))
    watched = list(previous['watched_snapshot']['unchanged'])
    before = {name: dict(identity(name)) for name in watched}
    for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH):
        actual = identity(path)
        expected = next(row for row in previous['sources'] if row['path'] == str(path))
        assert actual['sha256'] == expected['sha256'], 'saved native source changed since previous stage'
    identity(previous_path)
    identity(HERE / 'partner_effect_runtime_20261125.py')
    identity(CORE / 'static/current_listen_static.py')
    directory = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    functions = sorted((native.IB + a, native.IB + b) for a, b, _ in struct.iter_unpack(
        '<III', native.rd(native.IB + directory.VirtualAddress, directory.Size)) if a and b > a)
    for owner in OWNERS:
        assert owner in functions
    sites = direct_sites({HELPER, INDEXER, WORLD_GETTER}, functions)
    assert [row['va'] for row in sites[hex(HELPER)]] == ['0x3589865', '0x358a46d']
    assert all(row['aligned_call'] for rows in sites.values() for row in rows)
    traces = []
    for seed in SEEDS:
        bounds = next(owner for owner in OWNERS if owner[0] <= seed < owner[1])
        traces.append(trace(seed, bounds))
    copy_trace = trace(0x7CCCAE, (0x7CCCA0, 0x7CE276),
                       {'stack:rsp:72': frozenset((0,))})
    assert any(row['va'] == '0x7ce0f1' and row['offsets'] == [0xC50]
               for row in copy_trace['array_hits'])
    assert any(row['va'] == '0x7ce251' and row['offsets'] == [0xD58]
               for row in copy_trace['array_hits'])
    assert any(row['va'] == '0x7ce106' and row['arguments'].get('rdx') == [0xC50]
               for row in copy_trace['pointer_arguments'])
    assert any(row['va'] == '0x7ce266' and row['arguments'].get('rdx') == [0xD58]
               for row in copy_trace['pointer_arguments'])
    assert next(row for row in traces if row['seed'] == '0x333825d')['returned_row_offsets']
    assert next(row for row in traces if row['seed'] == '0x358e9b0')['row_relative_accesses']
    owners = []
    for start, end in OWNERS:
        data = code_span(start, end - start)
        hits = {hex(ins.address) for ins in instructions(start, end)
                if any(operand.type == X86_OP_MEM and operand.mem.disp in (0xC50, 0xC58, 0xC60, 0xD58, 0xD60, 0xD68)
                       for operand in ins.operands)}
        data['literal_array_offsets'] = [row for row in data['instructions'] if row['va'] in hits]
        owners.append(data)
    followup_ranges = [
        ('getter', GETTER, 0x2D), ('manager_leaf', WORLD_GETTER, 8),
        ('row_indexer', INDEXER, 0x1D), ('manager_enumeration', 0x3588A04, 0x18A),
        ('alternate_enumeration', 0x24CA9F6, 0x132),
        ('resource_merge', 0x48145A0, 0x191),
        ('row_copy', 0x7CCCA0, 0x15D6), ('int_vector_copy', 0x7A07F0, 0x76),
        ('int_property_format', 0x33445B0, 0x100),
        ('percent_property_format', 0x33446B0, 0x32),
        ('int_property_range_color', 0x33447D0, 0x41A),
        ('percent_property_range_color', 0x3344BF0, 0x46E),
        ('buff_array_registration', 0x4820F37, 0x13E),
        ('deco_array_registration', 0x4821CE1, 0x13E)]
    followup = {name: code_span(va, size) for name, va, size in followup_ranges}
    assert native.rd(WORLD_GETTER, 8).hex() == '488b81b81e0000c3'
    assert native.rd(0x7C9A1D, 7).hex() == '4869c0700d0000'
    assert not any(row['array_hits'] for row in traces)
    unchanged = {}
    for name, stamp in before.items():
        with Path(name).open('rb') as stream:
            unchanged[name] = hashlib.file_digest(stream, 'sha256').hexdigest() == stamp['sha256']
    assert all(unchanged.values()), 'watched file changed during read-only analysis'
    identity(Path(__file__))
    return dict(schema='partner-effect-consumer-20261126-v1',
                method='REA evidence discipline; saved bytes and Capstone only; target never launched',
                source_identity='Historical saved code and current PE unwind metadata are separately hashed; not a live observation.',
                inherited_getter_sites=[row['va'] for row in previous['accessory_getter_direct_sites']],
                row_pointer_traces=traces, full_owner_spans=owners, extra_direct_sites=sites,
                next_static_evidence=followup, positive_copy_trace=copy_trace,
                snapshot_unchanged=unchanged,
                classification=[
                    dict(sites=['0x333825d'], kind='matching_query_return', upper_calls=['0x3589865','0x358a46d'],
                         upper_result='expediteSkill metadata UI'),
                    dict(sites=['0x33475cf','0x334cb3c'], kind='property_description_construction'),
                    dict(sites=['0x334f182','0x334f33c'], kind='special_description_and_expedition_score'),
                    dict(sites=['0x358e9b0','0x358eb4f'], kind='forging_preview_type_and_skill_list'),
                    dict(sites=['0x7ce106','0x7ce266'], kind='resource_row_vector_copy',
                         source_offsets=['0xc50','0xd58'], event_dispatch_proved=False)],
                next_bounded_entry=dict(owner=['0x24c8310','0x24cac06'],
                    indexed_row_calls=['0x24caa45','0x24caa59','0x24caa7b','0x24caaa6','0x24caace'],
                    reason='7C9A10 original D70 row indexer bypasses 4814500; this alternate owner is not fully traced.',
                    observed_excerpt='type/label UI projection',
                    constraint='Do not label it gameplay or claim complete original consumer coverage before full pointer-use analysis.'),
                first_party_gaps=previous['first_party_gaps'],
                sources=list(IDENTITIES.values()))


def report(data):
    summaries = []
    for trace_row in data['row_pointer_traces']:
        offsets = sorted({offset for row in trace_row['row_relative_accesses'] for offset in row['offsets']})
        summaries.append(trace_row['seed'] + ': row offsets ' + ','.join(hex(v) for v in offsets)
                         + '; boundaries=' + str(len(trace_row['boundaries'])))
    return '''伙伴词缀直接消费者核查（2026-11-26）

本阶段只新增同名前缀工具/JSON/报告/日志；不修改生产源码、既有测试和共享记录。
采用REA证据要求，只读保留代码/资源身份及Capstone反汇编；没有启动游戏、服务、GM或Ghidra。

核查范围
- 4814500的7处已保存直接call；4个完整所属函数共47744字节，均连续完整解码。
- 33381B0返回词缀行，追加检查它的2处直接调用者（另2函数共5414字节）。
- JSON保存完整原字节、原dump偏移、SHA256、反汇编、RIP字符串和行指针的CFG内固定偏移传播。
- 尚未把静态may-analysis当作实测事件；调用、未知算术、间接跳转及跨函数边界明确保留。

七处结论及返回行去向
1. 333825D（33381B0..3338293）：从装备+3D0神思池与回包65字节记录的词缀ID匹配，
   成功返回原行；自身不读+c50/+d58。不能仅凭该函数认定为运行消费者。
   其2个直接调用点3589865、358A46D继续读取行+0/+8/+28/+2C/+40/+44，
   写bExpediteSkill、expediteSkillId/Name/Type/SubType/GroupId/Priority界面字段。
2. 33475CF（3345060..334A342）：basicAttrList/playerAttrList/spSkillDesc/expedSkillDesc
   提示构造。原行保存到r15和[rbp+1B0]，读取+190等属性格式化输入；未定位Buff/Deco数组消费。
3. 334CB3C（334C7F0..3350637）：原行保存到r14和[rbp+98]，
   +190等基础属性格式化，外层有bIsPartnerEquipItem及拍卖提示字段。
4. 334F182（同上）：高级池+3CC匹配，原行r15；+8名称、+18描述，
   FORMAT_OF_DESC_ABOUT_PARTNER_EQUIP_SKILL_DESC→spSkillDesc；+48累加expeditionZhanli。
5. 334F33C（同上）：神思池+3D0匹配，原行r15；成功跳33504B8，
   +8名称、+18描述格式化→expedSkillDesc；+48累加expeditionZhanli。
6. 358E9B0（358D1E0..358FA54）：读取行+28词缀类型，归入去重列表，生成skillTypeList。
7. 358EB4F（同上）：原行rsi；+8/+18写skillName/skillTips，附加skillQuality，
   属于GetDataOfPreviewOfForging及PartnerPanelAboutForging预览分支。

数组检查及结论边界
- 上述6函数未见+c50/+c58/+c60或+d58/+d60/+d68的直接内存位移。
  七个原调用点及两个上层调用点的行指针传播中，未发现两个数组范围内的固定偏移访问。
- c50、d58原反射注册仍只证明字段存在，不是进入/换装/退出的生命周期。
- 可以将这7处归为查询辅助/提示/界面列表；没有一处已经证明为关卡Buff或Decorator装卸消费者。
  这一结论限定于已保存直接调用及明确展开的上层；不证明间接调用、其他模块或原服务端不存在。
- 子对象地址送入其他函数的边界在JSON逐条列出；额外保存33445B0/33446B0/33447D0/3344BF0
  格式化/颜色函数，其中原文字串指向整数/百分比范围及GetPartnerEquipAttrColor。
  不把仅有字段位移搜索当成完整语义xref。

新增有根据的静态入口
- 7C9A10是另一条取词缀行的路径：7C9A1D按索引乘0xD70，加[rcx]返回原行。
  3588A04读取world全局6EE5058，3588A0B取world+1EB8，3588A32加容器偏移78；
  随后3588A56等6次调用7C9A10，证明它可绕过4814500。
- 有界直接call搜索还发现24CAA45/59/7B/AA6/ACE（owner24C8310..24CAC06）和
  481470F（owner48145A0..4814731）。24CA9FD经24EDB90取得同一个world+1EB8管理器，
  已读的24CAA段同样写type/label；24C8310完整owner尚未做行指针全程核查。
- 48145A0..4814731已补读：遍历+50来源，清理/预留自身+78容器，枚举行后经7C9A30复制。
  7C9A30调用7CCCA0复制D70字节行的各字段；7CE106传源/目标+c50，7CE266传+d58
  给7A07F0。7A0842/4B读取源向量end/begin，再复制元素。这是资源归并/向量复制，
  不能算作Buff附加、Decorator事件消费或退场移除。
  用同一传播器核验该原复制函数，确实识别c50/d58的add寻址及callee参数，作为阳性校验。
- 下一条尚未完整核查的静态入口明确为24C8310..24CAC06内上述5个索引取行点，
  依据是它使用相同管理器和D70原行、绕过4814500；局部已显示UI，不能预称战斗入口。
  完整核查时继续区分元数据投影与真实数组读取；不重复七处原查询。
- 24EDB90原8字节488b81b81e0000c3是world+1EB8叶访问器，它的直接调用只有
  24CA9FD和358E795；前者界面type/label，后者位于既有锻造预览owner。

实际复核
- 7个原call和2个上层call的目标核对，完整owner解码、固定偏移传播和独立取行stride核对。
  原复制函数阳性校验能识别c50/d58；原辅助返回行及类别+28访问也被实际识别。
- ''' + str(len(data['snapshot_unchanged'])) + '''个关注源码/测试/规则文件运行前后SHA256一致；没有重跑既有完整目录测试。
- Buff26623186本体、九回调、时长及field72权威事件消费者仍未捕获。未生成属性、伤害、概率或触发实现。

逐调用固定偏移传播摘要（完整访问、callee参数和未展开边界见JSON）
''' + '\n'.join(summaries) + f'''

复跑：E:/Python315/python.exe -B {Path(__file__)}
证据：{STEM.with_suffix('.json')}
'''


if __name__ == '__main__':
    result = build()
    STEM.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    STEM.with_suffix('.txt').write_text(report(result), encoding='utf-8')
    print(json.dumps(dict(evidence=str(STEM.with_suffix('.json')), report=str(STEM.with_suffix('.txt')),
                          traced_calls=len(result['row_pointer_traces']), owners=len(result['full_owner_spans']),
                          verified_array_reads=sum(len(row['array_hits']) for row in result['row_pointer_traces']),
                          watched_unchanged=all(result['snapshot_unchanged'].values())), ensure_ascii=False))
