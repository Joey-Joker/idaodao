"""仅闭合 flag100 的本地主体 +3D0；解释历史原字节，不启动原生程序。"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import current_listen_static as native
from child_combined_flag_callbacks_20261126_audit import code_record, data_record
from emulate_child_combined_schedule_20261126 import CPU, OUTPUT
from trace_child_combined_schedule_20261126 import FUNCTIONS
from capstone.x86 import X86_OP_IMM

PREFIX = 'child_combined_finish_actor_callback_20261126'
GLOBAL = 0x6ee5058
PRIMARY = 0x54aee18
SECONDARY = 0x54af540
IMPLEMENTATION = 0x1a73180
CODE = [
    ('caller_ManPlayer_flag100_complete', 0x1a7c530, 0x1a7c92e),
    ('caller_ManPuppet_flag100_complete', 0x1a29800, 0x1a29909),
    ('ManPlayer_factory_complete', 0x1a6a920, 0x1a6a964),
    ('ManPlayer_constructor_complete', 0x1a6aac0, 0x1a6c523),
    ('primary_3d0_implementation_complete', 0x1a73180, 0x1a7321c),
    ('secondary_b0_value_getter_complete', 0x1ab6100, 0x1ab6108),
    ('descriptor_vector_begin_complete', 0x77e8d0, 0x77e8de),
    ('descriptor_vector_end_complete', 0x77ed80, 0x77ed8f),
]
TARGET_RANGES = [(a, b) for label, a, b in CODE if label in (
    'primary_3d0_implementation_complete', 'secondary_b0_value_getter_complete',
    'descriptor_vector_begin_complete', 'descriptor_vector_end_complete')]
ACTOR, DESC, WORLD, ITEMS = [OUTPUT + x for x in (0, 0x10000, 0x20000, 0x30000)]
LOCAL_ID = 0x1122334455667788


class FinishCPU(CPU):
    def __init__(self, spans):
        self.observed_writes = []
        super().__init__(spans)
        self.synthetic_world = WORLD

    def bytes(self, address, size):
        if address == GLOBAL and size == 8:
            return self.synthetic_world.to_bytes(8, 'little')
        return super().bytes(address, size)

    def write(self, address, value, size):
        super().write(address, value, size)
        self.observed_writes.append((address, size, value & ((1 << (8 * size)) - 1)))


def fixture(spans, members=(), count=4, caster=LOCAL_ID + 1):
    cpu = FinishCPU(spans)
    cpu.write(WORLD + 0x130, ACTOR, 8)
    cpu.write(ACTOR, PRIMARY, 8)
    cpu.write(ACTOR + 0x20, SECONDARY, 8)
    cpu.write(ACTOR + 0x508, LOCAL_ID, 8)
    cpu.write(ACTOR + 0x3b2c, count, 4)
    cpu.write(DESC + 0x18, caster, 8)
    cpu.write(DESC + 0x28, ITEMS, 8)
    cpu.write(DESC + 0x30, ITEMS + len(members) * 8, 8)
    cpu.write(DESC + 0x88, 19121401, 4)
    cpu.write(DESC + 0x90, 0xabcd, 2)
    for i, member in enumerate(members):
        cpu.write(ITEMS + i * 8, member, 8)
    cpu.observed_writes.clear()
    return cpu


def invoke_target(members=(), count=4):
    cpu = fixture(TARGET_RANGES, members, count)
    cpu.invoke(IMPLEMENTATION, rcx=ACTOR, rdx=DESC)
    return cpu


def invoke_caller_edge(kind, *, members=(), count=4, caster=LOCAL_ID + 1):
    if kind == 'ManPlayer':
        a, b = 0x1a7c5c8, 0x1a7c629
        desc_reg = 'rbx'
    elif kind == 'ManPuppet':
        a, b = 0x1a29899, 0x1a298f9
        desc_reg = 'rdi'
    else:
        raise ValueError(kind)
    cpu = fixture([(a, b)] + TARGET_RANGES, members, count, caster)
    cpu.put(desc_reg, DESC)
    cpu.run(a, (b,))
    return cpu


def decode_type(table, label):
    pointer = data_record(label + '_col_pointer', table - 8, 8)
    col = struct.unpack('<Q', native.rd(table - 8, 8))[0]
    fields = struct.unpack('<6I', native.rd(col, 24))
    name_address = native.IB + fields[3]
    name = native.rd(name_address + 16, 128).split(b'\0')[0]
    return dict(vtable=hex(table), col=hex(col), object_offset=fields[1],
        rtti_name=name.decode('ascii'), raw=[pointer,
            data_record(label + '_col', col, 24),
            data_record(label + '_type_descriptor', name_address, 17 + len(name))])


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
             decode_type(SECONDARY, 'ManPlayer_secondary')]
    data = [data_record('primary_3d0_slot', PRIMARY + 0x3d0, 8),
            data_record('secondary_b0_slot', SECONDARY + 0xb0, 8)]
    data += [item for kind in types for item in kind['raw']]
    sources = []
    for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        sources.append(dict(path=str(path), size=path.stat().st_size, sha256=digest))
    witnesses = []
    for label, members, count in (('empty', (), 4), ('local_present', (LOCAL_ID,), 4),
            ('other_only', (LOCAL_ID + 1,), 4), ('disabled_sentinel', (), 0x7fffffff)):
        cpu = invoke_target(members, count)
        witnesses.append(dict(label=label, before=count, after=cpu.read(ACTOR + 0x3b2c, 4),
            original_instruction_trace=[hex(va) for va in cpu.executed],
            non_stack_writes=[dict(address=hex(a), size=n, value=hex(v))
                for a, n, v in cpu.observed_writes if OUTPUT <= a < OUTPUT + 0x200000]))
    result = dict(scope='只追flag100的本地主体+3D0；历史原字节+合成内存，无原生程序执行',
        sources=sources, image_base=hex(native.IB), code=code, data=data, types=types,
        source_pointer=dict(global_pointer=hex(GLOBAL), local_principal_offset='0x130',
            caller_sites=['0x1a7c623', '0x1a298f3'],
            provenance='两个完整调用者均从global->+0x130取本地主体；复用既有ManPlayer本地主体类型来源，并保存原factory/constructor/RTTI。未声称采集了当前运行实例或重新展开world字段赋值者。'),
        type_binding=dict(factory='0x1a6a920', constructor='0x1a6aac0',
            constructor_call='0x1a6a952', primary_store='0x1a6aafc',
            secondary_store='0x1a6ab06', sentinel_init='0x1a6b374',
            primary_vtable=hex(PRIMARY), slot='0x3d0', implementation=hex(IMPLEMENTATION)),
        behavior=dict(counter='actor+0x3b2c', disabled_value='0x7fffffff',
            getter='0x1ab6100 reads [actor_interface+0x4e8] == [actor+0x508]',
            vector='descriptor+0x28 begin; descriptor+0x30 end; stride 8',
            update='若counter非sentinel且local getter值不在vector中，inc counter；否则不变',
            new_skill_or_flow_write=False, reaches_requested_senders=False),
        synthetic_boundary=['唯一原生全局0x6ee5058读取以合成WORLD指针替代；对象/descriptor/vector为合成内存',
                            '目标、getter、vector begin/end均逐原指令解释，未stub其返回或目标业务逻辑'],
        witnesses=witnesses,
        remaining='本条边闭合为状态计数；未提供type6/7选择下一skill/flow到1A76BC0/1D4F150的边。计数其他消费者及UI/观察者按范围不展开。')
    (HERE / (PREFIX + '_evidence.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = []
    for row in code:
        lines.append(f'\n{row["label"]} {row["start"]}..{row["end"]} bytes={row["length"]} sha256={row["sha256"]}')
        lines += [f'{i["va"]:12} {i["bytes"]:30} {i["instruction"]}' for i in row['instructions']]
    (HERE / (PREFIX + '_disassembly.txt')).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps(dict(code_ranges=len(code), code_bytes=sum(r['length'] for r in code),
        data_ranges=len(data), target=hex(IMPLEMENTATION), witnesses=[
            {k: row[k] for k in ('label', 'before', 'after')} for row in witnesses]), indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generate', action='store_true')
    args = parser.parse_args()
    if args.generate:
        generate()
