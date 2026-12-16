"""仅取证 ManPlayer 最近阶段缓存的首个有类型消费者；不执行原生程序。"""
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import current_listen_static as native
from child_combined_flag_callbacks_20261126_audit import code_record, data_record
from child_combined_finish_actor_callback_20261126_audit import decode_type
from child_combined_producer_20261126_audit import CPU, OUTPUT, ROOT_HELPERS
from trace_child_combined_schedule_20261126 import FUNCTIONS
from capstone.x86 import X86_OP_IMM

PREFIX = 'child_combined_recent_stage_cache_20261126'
PRIMARY, SECONDARY = 0x54aee18, 0x54af540
ACTOR, FULL, PREVIOUS, VECTOR, LOOKUP = [OUTPUT + x for x in
    (0, 0x10000, 0x11000, 0x12000, 0x13000)]
REQUEST_SPELL, CACHE_SPELL, LAST_SPELL = 1000, 1001, 1002
CODE = [
    ('ManPlayer_factory_complete', 0x1a6a920, 0x1a6a964),
    ('ManPlayer_constructor_complete', 0x1a6aac0, 0x1a6c523),
    ('ManPlayer_flag1_writer_complete', 0x1a7b7f0, 0x1a7bcc8),
    ('ManPlayer_interface_update_complete', 0x1a6deb0, 0x1a6fc46),
    ('request_owner_complete', 0x1a74b20, 0x1a756a2),
    ('request_gate_complete', 0x1a756b0, 0x1a75a9e),
] + [('last_stage_helper_' + hex(a), a, b) for a, b in ROOT_HELPERS]


class CacheCPU(CPU):
    def __init__(self, ranges):
        self.observed_writes = []
        super().__init__(ranges)

    def write(self, address, value, size):
        super().write(address, value, size)
        self.observed_writes.append((address, size, value & ((1 << (size * 8)) - 1)))


def fixture(group_type=6, *, same_root=True, last=False, empty_vector=False):
    """查表结果为显式合成输入；根组比较、向量末项判断及AL分支解释原指令。"""
    cpu = CacheCPU([(0x1a7574b, 0x1a757bc), (0x1a75a36, 0x1a75a3a),
                    (0x1a74eea, 0x1a74ef6)] + ROOT_HELPERS)
    cpu.put('rdi', FULL)
    cpu.put('rbx', ACTOR)
    cpu.write(ACTOR + 0x20, SECONDARY, 8)
    cpu.write(ACTOR + 0x3c60, LAST_SPELL if last else CACHE_SPELL, 4)
    cpu.write(ACTOR + 0x3b78, REQUEST_SPELL, 4)
    cpu.write(FULL + 0x78, group_type, 4)
    cpu.write(FULL + 0x98, REQUEST_SPELL, 4)
    cpu.write(FULL + 0x80, VECTOR, 8)
    cpu.write(FULL + 0x88, VECTOR if empty_vector else VECTOR + 8, 8)
    cpu.write(PREVIOUS + 0x98, REQUEST_SPELL if same_root else 2000, 4)
    cpu.write(VECTOR, CACHE_SPELL, 4)
    cpu.write(VECTOR + 4, LAST_SPELL, 4)
    getter = struct.unpack('<Q', native.rd(SECONDARY + 0xb0, 8))[0]
    cpu.callbacks[getter] = lambda c: c.put('rax', LOOKUP)
    cpu.callbacks[0x370c2f0] = lambda c: c.put('rax', PREVIOUS)
    cpu.observed_writes.clear()
    return cpu


def consume_cache(**kwargs):
    cpu = fixture(**kwargs)
    cpu.run(0x1a7574b, (0x1a757bc, 0x1a75a55))
    return cpu


def follow_existing_request(cpu):
    if cpu.stopped_at != 0x1a75a55:
        raise ValueError('only the original early AL=1 return is modeled here')
    # 门禁尾声恢复调用者rdi；本片段的输入明确恢复为已证同一根对象。
    cpu.put('rdi', ACTOR)
    cpu.callbacks[0x1a76bc0] = lambda c: None
    cpu.run(0x1a74eea, (0x1a74ef6, 0x1a74f0a))
    return cpu


def register_writers(start, end, register):
    return [dict(va=hex(i.address), bytes=i.bytes.hex(),
                 instruction=f'{i.mnemonic} {i.op_str}')
            for i in native.MD.disasm(native.rd(start, end-start), start)
            if any(native.MD.reg_name(r) == register for r in i.regs_access()[1])]


def generate():
    code = [code_record(*entry) for entry in CODE]
    for row in code:
        a, b = int(row['start'], 16), int(row['end'], 16)
        row['pdata_parts'] = [[hex(x), hex(y)] for x, y in FUNCTIONS if a <= x < b]
        row['control_edges'] = []
        for ins in native.MD.disasm(native.rd(a, b-a), a):
            if ins.mnemonic in ('call', 'jmp'):
                edge = dict(va=hex(ins.address), bytes=ins.bytes.hex(),
                            instruction=f'{ins.mnemonic} {ins.op_str}')
                if ins.operands[0].type == X86_OP_IMM:
                    edge['direct_target'] = hex(ins.operands[0].imm)
                row['control_edges'].append(edge)
    types = [decode_type(PRIMARY, 'ManPlayer_primary'),
             decode_type(SECONDARY, 'ManPlayer_interface')]
    data = [data_record('interface_update_slot', SECONDARY + 8, 8),
            data_record('interface_flag1_slot', SECONDARY + 0x30, 8),
            data_record('interface_getter_slot', SECONDARY + 0xb0, 8)]
    data += [r for kind in types for r in kind['raw']]
    sources = []
    for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        sources.append(dict(path=str(path), size=path.stat().st_size, sha256=digest))
    witnesses = []
    for label, args in [
            ('type6_same_root_nonlast', {}),
            ('type1_same_root_nonlast', dict(group_type=1)),
            ('type6_last', dict(last=True)),
            ('type6_other_root', dict(same_root=False)),
            ('type7_not_this_reader', dict(group_type=7)),
            ('type6_empty_vector', dict(empty_vector=True))]:
        cpu = consume_cache(**args)
        gate_stop = cpu.stopped_at
        if gate_stop == 0x1a75a55:
            follow_existing_request(cpu)
        witnesses.append(dict(label=label, input=args, gate_stop=hex(gate_stop),
            early_al1=gate_stop == 0x1a75a55,
            instruction_trace=[hex(va) for va in cpu.executed],
            external_calls=cpu.external_calls,
            actor_writes=[dict(address=hex(a), size=n, value=hex(v))
                for a, n, v in cpu.observed_writes if ACTOR <= a < ACTOR + 0x4360],
            request_spell_after=cpu.read(ACTOR + 0x3b78, 4),
            cache_spell_after=cpu.read(ACTOR + 0x3c60, 4)))
    this_sources = [dict(function=hex(a), register=reg, writers=register_writers(a, b, reg))
                    for a, b, reg in ((0x1a6deb0, 0x1a6fc46, 'rsi'),
                        (0x1a74b20, 0x1a756a2, 'rdi'),
                        (0x1a756b0, 0x1a75a9e, 'rbx'))]
    result = dict(scope='历史原字节静态数据流与合成内存有界解释；无目标执行',
        image_base=hex(native.IB), sources=sources, code=code, data=data, types=types,
        this_sources=this_sources, typed_chain=[
            '0x1A6A952 -> constructor 0x1A6AAC0',
            '0x1A6AAFF/0x1A6AB06: ManPlayer root+0x20 vptr = 0x54AF540 (COL offset 0x20)',
            '0x54AF548: interface vtable+8 = 0x1A6DEB0',
            '0x1A6DF0A: rsi = interface rcx; no reassignment before call',
            '0x1A6EFDE/0x1A6EFE2: rcx=rsi-0x20; call 0x1A74B20',
            '0x1A74B57: rdi=root rcx; no reassignment before call',
            '0x1A74EE2/0x1A74EE5: rcx=rdi; call 0x1A756B0',
            '0x1A756D7: rbx=root rcx; reads at 0x1A75760/0x1A757A6 address root+0x3C60',
            'root+0x3C60 == interface+0x3C40; writer 0x1A7B8FE'],
        reader=dict(function='0x1a756b0..0x1a75a9e',
            sites=['0x1a75760', '0x1a757a6'], request_types=[1, 6],
            effect='同根且缓存非请求FullSkill子技能向量末项时提前返回AL=1；调用者允许已有请求继续',
            no_new_skill_or_flow_selection=True),
        interpreter=dict(witnesses=witnesses,
            execution_boundary='只执行0x1A7574B..0x1A757BC、0x1A75A36..0x1A75A3A及4个末项helper；随后单独解释调用者0x1A74EEA..0x1A74EF6。未声称执行完整update/request/gate或sender。',
            substitutions=['原接口+B0 getter替换为合成查表容器指针',
                '0x370C2F0查表结果替换为合成FullSkill；未覆盖查表失败后的全局fallback',
                '门禁尾声恢复rdi在调用者片段输入处显式给出；未模拟整段栈帧',
                '0x1A76BC0仅记录调用者实际call和原this，不执行sender，不断言发包成功'],
            original_helpers=[hex(a) for a, _ in ROOT_HELPERS]),
        conclusion='首个有ManPlayer类型来源的消费者是已有请求的门禁；缓存不产生新skill/flow。按要求在此边停止。',
        minimum_unknown='仍缺type6/7下一skill及flow的实际生产/入队调用者到0x1A76BC0或0x1D4F150的边；本缓存读链不能填补此边。未扩展其他读取者、UI或观察者。')
    (HERE / (PREFIX + '_evidence.json')).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    listing = []
    for row in code:
        listing.append(f"\n{row['label']} {row['start']}..{row['end']} sha256={row['sha256']}")
        listing += [f"{i['va']:>12} {i['bytes']:32} {i['instruction']}" for i in row['instructions']]
        following = row['next_instruction']
        listing.append(f"NEXT {following['va']} {following['bytes']} {following['instruction']}")
    (HERE / (PREFIX + '_disassembly.txt')).write_text('\n'.join(listing) + '\n', encoding='utf-8')
    print(json.dumps(dict(code_spans=len(code), code_bytes=sum(r['length'] for r in code),
                         data_spans=len(data), witnesses=len(witnesses)), ensure_ascii=False))


if __name__ == '__main__':
    generate()
