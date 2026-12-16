"""离线恢复原 flag 注册常量及参与实体分派；仅读历史快照和合成内存。"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import current_listen_static as native
from child_combined_producer_20261126_trace import span
from child_combined_producer_20261126_audit import CPU, OUTPUT
from capstone.x86 import X86_OP_IMM

PREFIX = 'child_combined_flag_callbacks_20261126'
EXPECTED = {1: 0xf6d1dc, 2: 0xf66598, 4: 0xf66590, 8: 0x2cd5908,
            0x40: 0x26b12d0, 0x80: 0x2cd5910, 0x100: 0x2cd5900}
SLOTS = {1: 0x30, 0x80: 0x60, 0x100: 0x68}
TABLES = {'ManPlayer': 0x54af540, 'ManPuppet': 0x54ae7b8}
PREPROCESSOR_TABLES = (0x579efd0, 0x579f030, 0x579f090, 0x579f0f0)
CODE = [
    ('registration_initializer', 0x62e440, 0x62e540),
    ('registry_value_slot', 0x2cc8d00, 0x2cc8e02),
    ('registered_destructor_thunk', 0x4ea19f0, 0x4ea19f5),
    ('registry_destructor', 0x2ccad50, 0x2ccadfd),
    ('receive_to_flag_dispatcher', 0x2cc3893, 0x2cc38af),
    ('flag_dispatcher', 0x2cc7d40, 0x2cc8238),
    ('flag1_thunk', 0xf6d1dc, 0xf6d1e2),
    ('flag80_thunk', 0x2cd5910, 0x2cd5916),
    ('flag100_thunk', 0x2cd5900, 0x2cd5906),
    ('player_flag1', 0x1a7b7f0, 0x1a7bcc8),
    ('player_flag1_child_helper', 0x1a7bcd0, 0x1a7beb9),
    ('player_flag80', 0x1a7c390, 0x1a7c525),
    ('player_flag80_preprocessor_interrupt', 0x1a7dac0, 0x1a7dd26),
    ('player_flag100', 0x1a7c530, 0x1a7c92e),
    ('puppet_flag1', 0x1a29390, 0x1a2974c),
    ('puppet_flag80', 0x1a29750, 0x1a29800),
    ('puppet_flag100', 0x1a29800, 0x1a29909),
    ('preprocessor_concrete_construction', 0x3716b80, 0x3716f2f),
    ('preprocessor_active', 0x3717010, 0x3717043),
    ('preprocessor_finish', 0x3717050, 0x3717083),
    ('preprocessor_interrupt', 0x3717090, 0x37170c3),
    ('soar_interrupt', 0x3717b10, 0x3717b56),
    ('soar_restore', 0x3717bb0, 0x3717d2b),
]


def source_location(start, size):
    region = next((r for r in native.MAP['regions']
                   if r['va'] <= start and start + size <= r['va'] + r['size']), None)
    if region:
        return native.DUMP_PATH, region['off'] + start - region['va']
    return native.EXE_PATH, native.PE.get_offset_from_rva(start - native.IB)


def data_record(label, start, size):
    raw = native.rd(start, size)
    if len(raw) != size:
        raise ValueError(('short data read', label, hex(start), size))
    source, offset = source_location(start, size)
    with source.open('rb') as stream:
        stream.seek(offset)
        if stream.read(size) != raw:
            raise ValueError(('data reread mismatch', label))
    return dict(label=label, start=hex(start), end=hex(start + size),
                source=str(source), offset=offset, length=size,
                sha256=hashlib.sha256(raw).hexdigest(), bytes_base64=base64.b64encode(raw).decode())


def code_record(label, start, end):
    result = span(label, start, end)
    following = next(native.MD.disasm(native.rd(end, 15), end, count=1))
    result['next_instruction'] = dict(va=hex(end), bytes=following.bytes.hex(),
        instruction=f'{following.mnemonic} {following.op_str}',
        evidence=data_record(label + '_next', end, following.size))
    result['pdata_parts'] = []
    return result


def recover_registration():
    """逐原赋值指令执行；operator[] 以显式合成 slot 替代，不冒充堆快照。"""
    assignments = []
    slots = {}
    cpu = CPU([(0x62e44f, 0x62e52f)])
    def value_slot(c):
        if c.get('rcx') != 0x63ff368:
            raise ValueError('unexpected registry object')
        key = c.read(c.get('rdx'), 4)
        slot = OUTPUT + len(slots) * 0x20 + 8
        slots[key] = slot
        assignments.append(dict(flag=hex(key), slot=hex(slot),
            call_va=c.external_calls[-1]['va']))
        c.put('rax', slot)
    cpu.callbacks[0x2cc8d00] = value_slot
    cpu.run(0x62e44f, (0x62e52f,))
    for row in assignments:
        row['callback'] = hex(cpu.read(int(row['slot'], 16), 8))
        index = cpu.executed.index(int(row['call_va'], 16))
        row['callback_lea_va'] = hex(cpu.executed[index + 1])
        row['callback_write_va'] = hex(cpu.executed[index + 2])
    return assignments, cpu


def insert_native_node(key, previous):
    """解释真实新节点链接段；分配与扩容之前的状态由夹具显式给出。"""
    cpu = CPU([(0x2cc8d7d, 0x2cc8dd1)])
    node, obj, buckets, keyptr = [OUTPUT + x for x in (0, 0x1000, 0x2000, 0x3000)]
    for reg, value in dict(rax=node, r14=keyptr, rdi=obj, rbp=0).items():
        cpu.put(reg, value)
    cpu.write(keyptr, key, 4)
    cpu.write(obj + 8, buckets, 8)
    cpu.write(buckets, previous, 8)
    cpu.write(cpu.get('rsp') + 0x50, 0, 1)  # 不需扩容的真实分支。
    cpu.run(0x2cc8d7d, (0x2cc8dd1,))
    return cpu, node, buckets


def dispatch_thunk(flag, table):
    cpu = CPU([(EXPECTED[flag], EXPECTED[flag] + 6)])
    actor, descriptor = OUTPUT, OUTPUT + 0x1000
    cpu.write(actor, table, 8)
    cpu.put('rcx', actor)
    cpu.put('rdx', descriptor)
    target = struct.unpack('<Q', native.rd(table + SLOTS[flag], 8))[0]
    cpu.run(EXPECTED[flag], (target,))
    return cpu, target, actor, descriptor


def terminal_preprocessor(flag, spell_matches=True, flow_matches=True, preproc_flags=0):
    if flag == 0x80:
        start, end = 0x1a7c446, 0x1a7c4a9
        actor_reg, descriptor_reg, vslot = 'rbx', 'rdi', 0x28
    elif flag == 0x100:
        start, end = 0x1a7c629, 0x1a7c65c
        actor_reg, descriptor_reg, vslot = 'rdi', 'rbx', 0x30
    else:
        raise ValueError(flag)
    cpu = CPU([(start, end)])
    actor, desc, owner, preproc, vtable = [OUTPUT + x for x in (0, 0x10000, 0x11000, 0x12000, 0x13000)]
    target = OUTPUT + 0x14000  # 合成观察端，不解释其未知逻辑。
    cpu.put(actor_reg, actor)
    cpu.put(descriptor_reg, desc)
    cpu.write(actor + 0x3c48, owner, 8)
    cpu.write(owner + 8, preproc, 8)
    cpu.write(preproc, vtable, 8)
    cpu.write(vtable + vslot, target, 8)
    cpu.write(desc + 0x88, 19121401, 4)
    cpu.write(desc + 0x90, 0xabcd, 2)
    cpu.write(preproc + 0x10, 19121401 if spell_matches else 19121402, 4)
    cpu.write(preproc + 0x14, 0xabcd if flow_matches else 0xabce, 2)
    cpu.write(preproc + 0x20, preproc_flags, 4)
    cpu.callbacks[target] = lambda c: None
    cpu.run(start, (end, 0x1a7dac0))  # 保留 interrupt helper 为真实原调用边。
    return cpu, preproc


def generate():
    from trace_child_combined_schedule_20261126 import FUNCTIONS
    code = [code_record(*entry) for entry in CODE]
    for row in code:
        a, b = int(row['start'], 16), int(row['end'], 16)
        row['pdata_parts'] = [[hex(x), hex(y)] for x, y in FUNCTIONS if a <= x < b]
        row['calls_and_tail_jumps'] = []
        for ins in native.MD.disasm(native.rd(a, b-a), a):
            if ins.mnemonic in ('call', 'jmp'):
                edge = dict(va=hex(ins.address), bytes=ins.bytes.hex(),
                            instruction=f'{ins.mnemonic} {ins.op_str}')
                if ins.operands[0].type == X86_OP_IMM:
                    edge['direct_target'] = hex(ins.operands[0].imm)
                row['calls_and_tail_jumps'].append(edge)
    data = [data_record('initializer_array_entry', 0x4ed4368, 8),
            data_record('pe_initial_registry_NOT_registered_heap', 0x63ff368, 24)]
    bindings = []
    for kind, table in TABLES.items():
        for flag, offset in SLOTS.items():
            data.append(data_record(kind + '_flag_' + hex(flag), table + offset, 8))
            bindings.append(dict(actor=kind, vtable=hex(table), flag=hex(flag),
                thunk=hex(EXPECTED[flag]), vslot=hex(offset),
                implementation=hex(struct.unpack('<Q', native.rd(table + offset, 8))[0])))
    preprocessor_bindings = []
    for table in PREPROCESSOR_TABLES:
        data.append(data_record('preprocessor_vtable_' + hex(table), table, 0x38))
        preprocessor_bindings.append(dict(vtable=hex(table), slots={
            hex(offset): hex(struct.unpack('<Q', native.rd(table + offset, 8))[0])
            for offset in (0x18, 0x28, 0x30)}))
    source_identities = []
    for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        source_identities.append(dict(path=str(path), size=path.stat().st_size, sha256=digest))
    input_path = HERE / 'child_combined_producer_20261126_dispatch_registration_refs.json'
    assignments, cpu = recover_registration()
    result = dict(scope='历史原代码静态取证及合成内存解释；无原生执行，无当前运行时断言',
        image_base=hex(native.IB), sources=source_identities,
        input_reference_file=dict(path=str(input_path), sha256=hashlib.sha256(input_path.read_bytes()).hexdigest()),
        registry=dict(object='0x63ff368', buckets='0x63ff370', bucket_count='0x63ff378',
            node_key_offset=0, node_callback_offset=8, node_next_offset=16),
        initializer_assignments=assignments, bindings=bindings,
        constructed_preprocessor_bindings=preprocessor_bindings, code=code, data=data,
        interpreter=dict(initializer_steps=[hex(va) for va in cpu.executed],
            substitutions=['0x2cc8d00 operator[] 返回合成 slot；其原新建/命中 return+8 指令另行验证',
                           'terminal_preprocessor 的观察回调是合成端点，不替代其业务语义']),
        resolved_preprocessor_edges=[
            dict(call='0x1a7b8a2', target='[preprocessor.vtable+0x18]', owner='actor_interface+0x3c48 -> +8'),
            dict(call='0x1a7c4a6', target='[preprocessor.vtable+0x28]', owner='actor_interface+0x3c48 -> +8'),
            dict(call='0x1a7c659', target='[preprocessor.vtable+0x30]', owner='actor_interface+0x3c48 -> +8')],
        minimum_unknown='尚缺 type6/7 新skill选择写入到0x172 sender的原调用边；注册表绑定及已保存构造表的0x18/0x28/0x30槽已闭合。未声称已展开所有观察者或其他虚调用。',
        conclusion='优先三项原注册绑定已恢复；已闭合preprocessor回调只置Active/Finish/Interrupt标记（soar另恢复位置）；未证实 type6/7 选下一技能并进入0x172，不据此添加自动派发')
    path = HERE / (PREFIX + '_evidence.json')
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(output=str(path), code_ranges=len(code), code_bytes=sum(r['length'] for r in code),
                          data_ranges=len(data), bindings=bindings), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generate', action='store_true')
    args = parser.parse_args()
    if args.generate:
        generate()
