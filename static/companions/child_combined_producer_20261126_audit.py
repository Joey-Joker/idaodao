"""原续段 producer 的有界原指令核验；仅读历史文件和合成内存。"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from mall.emulate_empty_actor import CPU as MemoryCPU, OUTPUT, STACK, instruction
from emulate_child_combined_schedule_20261126 import bits, f32
import current_listen_static as native
from child_combined_producer_20261126_trace import span

PREFIX = 'child_combined_producer_20261126'
ROOT_HELPERS = [(0x49e6bc0, 0x49e6c37), (0x7c56c0, 0x7c56f5),
                (0x6a9b40, 0x6a9b4c), (0x6ea040, 0x6ea04a)]
CODE = [
    ('decode_and_pending_parent', 0x3718212, 0x37183b6),
    ('pending_enqueue', 0x3714ab0, 0x3714c50),
    ('pending_cleanup', 0x3714c50, 0x3714de2),
    ('pending_lookup_and_group_gate', 0x3718c10, 0x3718e1f),
    ('descriptor_flags', 0x371a6a0, 0x371a7b7),
    ('descriptor_terminal_copy', 0x371a9c0, 0x371aac3),
    ('pending_target_association', 0x371ad80, 0x371afb4),
    ('owner_update_cleanup', 0x370f930, 0x370f9f9),
    ('owner_destroy', 0x370f830, 0x370f922),
    ('manplayer_visual_callback', 0x1a671a0, 0x1a67619),
    ('manpuppet_visual_callback', 0x69bcd0, 0x69bcd3),
    ('callback_registry_lookup', 0x3716a50, 0x3716aa0),
    ('accumulate_reset', 0x1a83e20, 0x1a83e8e),
    ('accumulate_queue_builder', 0x1a83e90, 0x1a8419c),
    ('accumulate_queue_selector', 0x1a841a0, 0x1a841f1),
    ('accumulate_request_type_gate', 0x1a79f39, 0x1a79fcd),
    ('accumulate_send_selection', 0x1a76714, 0x1a7682a),
    ('accumulate_update_timeout', 0x1a6f8b1, 0x1a6f95d),
    ('recent_stage_cache', 0x1a7b8ea, 0x1a7b904),
    ('request_recent_stage_gate', 0x1a7574b, 0x1a757bc),
    ('request_gate_return_true', 0x1a75a36, 0x1a75a3a),
    ('request_gate_caller', 0x1a74ecd, 0x1a74ef6),
    ('parent_dispatch_failure_gate', 0x2cc37b3, 0x2cc37c8),
    ('parent_dispatch_failure_callback', 0x2cc5069, 0x2cc508f),
    ('manplayer_failure_callback', 0x1a7c930, 0x1a7cbdb),
    ('recent_stage_interrupt_reset', 0x1a7d960, 0x1a7d96a),
    ('parent_dispatch_flag_callbacks', 0x2cc3893, 0x2cc38af),
    ('flag_callback_dispatcher', 0x2cc7d40, 0x2cc8238),
] + [('last_stage_helper_' + hex(a), a, b) for a, b in ROOT_HELPERS]


class CPU(MemoryCPU):
    """只支持本轮已遇指令；未知指令/调用立即报错。"""
    def __init__(self, ranges, callbacks=None):
        super().__init__(b'')
        self.ranges = ranges
        self.callbacks = callbacks or {}
        self.executed = []
        self.external_calls = []
        self.stopped_at = None

    def bytes(self, address, size):
        if 0x400000 <= address < 0x9000000:
            raw = native.rd(address, size)
            if len(raw) != size:
                raise ValueError(('short native read', hex(address), size))
            return raw
        return super().bytes(address, size)

    def run(self, start, stops=()):
        at = start
        self.f = dict(z=False, s=False, c=False, o=False)
        while at and at not in stops:
            ins = instruction(at)
            if not any(a <= at and at + ins.size <= b for a, b in self.ranges):
                raise ValueError(('unapproved code', hex(at)))
            if len(self.executed) >= 20000:
                raise ValueError('instruction limit')
            self.executed.append(at)
            ops, name = ins.operands, ins.mnemonic
            at += ins.size
            if name in ('mov', 'movzx', 'movss', 'movaps'):
                self.store(ops[0], ins, self.value(ops[1], ins))
            elif name == 'lea':
                self.store(ops[0], ins, self.addr(ops[1], ins))
            elif name in ('cmp', 'test'):
                a, b = self.value(ops[0], ins), self.value(ops[1], ins)
                self.flags(a, b, ops[0].size * 8, None if name == 'cmp' else a & b)
            elif name in ('add', 'sub', 'xor', 'or', 'and', 'shr', 'sar', 'shl', 'rol'):
                a, b, width = self.value(ops[0], ins), self.value(ops[1], ins), ops[0].size * 8
                if name == 'sar' and a & (1 << (width - 1)):
                    a -= 1 << width
                if name == 'add': result = a + b
                elif name == 'sub': result = a - b
                elif name == 'xor': result = a ^ b
                elif name == 'or': result = a | b
                elif name == 'and': result = a & b
                elif name in ('shr', 'sar'): result = a >> b
                elif name == 'shl': result = a << b
                else: result = (a << b) | (a >> (width - b))
                self.store(ops[0], ins, result)
                if name != 'rol':
                    self.flags(a, b, width, None if name == 'sub' else result)
                # ROL preserves ZF/SF; callers compare the loop index next.
                elif b:
                    self.f['c'] = bool(result & 1)
                    if b == 1:
                        self.f['o'] = bool(result & (1 << (width - 1))) != self.f['c']
            elif name in ('inc', 'dec'):
                a, carry = self.value(ops[0], ins), self.f['c']
                result = a + (1 if name == 'inc' else -1)
                self.store(ops[0], ins, result)
                self.flags(a, 1, ops[0].size * 8, result)
                self.f['c'] = carry
            elif name in ('addss', 'divss'):
                a, b = f32(self.value(ops[0], ins)), f32(self.value(ops[1], ins))
                self.store(ops[0], ins, bits(a + b if name == 'addss' else a / b))
            elif name == 'comiss':
                a, b = f32(self.value(ops[0], ins)), f32(self.value(ops[1], ins))
                self.f = dict(z=a == b, c=a < b, s=False, o=False)
            elif name.startswith('cmov'):
                if self.cond(name[4:]):
                    self.store(ops[0], ins, self.value(ops[1], ins))
            elif name == 'jmp':
                at = self.value(ops[0], ins)
            elif name.startswith('j'):
                if self.cond(name[1:]): at = self.value(ops[0], ins)
            elif name == 'call':
                target = self.value(ops[0], ins)
                if target in self.callbacks:
                    self.external_calls.append(dict(va=hex(ins.address), target=hex(target),
                        rcx=hex(self.get('rcx')), rdx=hex(self.get('rdx'))))
                    self.callbacks[target](self)
                else:
                    self.reg['rsp'] -= 8
                    self.write(self.get('rsp'), at, 8)
                    at = target
            elif name == 'ret':
                if ops and ops[0].imm: raise ValueError('nonzero RET immediate')
                at = self.read(self.get('rsp'), 8)
                self.reg['rsp'] += 8
            elif name == 'nop':
                pass
            else:
                raise ValueError(('unsupported instruction', hex(ins.address), name, ins.op_str))
        self.stopped_at = at
        return self.get('rax')


def packet_flags(value):
    cpu = CPU([(0x371a6f9, 0x371a7b7)])
    cpu.put('rdi', OUTPUT)
    cpu.put('r15', OUTPUT + 0x1000)
    cpu.put('r14', 0x400000)
    cpu.put('rax', OUTPUT + 0x2000)
    cpu.write(OUTPUT + 0x1217, value, 2)
    cpu.run(0x371a6f9, (0x371a7b7,))
    return cpu.read(OUTPUT + 0x78, 4), cpu


def cleanup_decision(flags, force):
    cpu = CPU([(0x3714c94, 0x3714cb2)])
    cpu.put('rdi', OUTPUT)
    cpu.put('r15b', force)
    cpu.write(OUTPUT, OUTPUT + 0x1000, 8)
    cpu.write(OUTPUT + 0x1008, flags, 4)
    cpu.run(0x3714c94, (0x3714cb2, 0x3714d7d))
    return cpu.stopped_at == 0x3714cb2, cpu


def enqueue_initialization(spell, flow):
    cpu = CPU([(0x3714afa, 0x3714b69)])
    record, owner, vector = OUTPUT, OUTPUT + 0x1000, OUTPUT + 0x2000
    for name, value in dict(rax=record, rsi=record, r14=owner, r12d=spell, r15w=flow).items():
        cpu.put(name, value)
    cpu.write(owner + 8, vector, 8)
    cpu.write(owner + 0x10, vector, 8)
    cpu.write(owner + 0x18, vector + 8, 8)
    cpu.run(0x3714afa, (0x3714bf8,))
    return cpu, record, owner, vector


def group_aggregation(group_type, sn, spell, *, last_spell):
    owner, full, descriptor = OUTPUT, OUTPUT + 0x1000, OUTPUT + 0x2000
    root, vector, record = OUTPUT + 0x3000, OUTPUT + 0x4000, OUTPUT + 0x5000
    cpu = CPU([(0x3718d45, 0x3718e1f)] + ROOT_HELPERS)
    def allocate(c):
        c.write(record, c.get('r8w'), 2)
        c.write(record + 4, c.get('edx'), 4)
        c.put('rax', record)
    cpu.callbacks = {0x3714ab0: allocate, 0x370c2f0: lambda c: c.put('rax', root)}
    for name, value in dict(rdi=full, rsi=owner, r13=descriptor, r15=123).items(): cpu.put(name, value)
    cpu.write(full + 0x78, group_type, 4)
    cpu.write(full + 0x98, 1000, 4)
    cpu.write(full + 0x9c, sn, 4)
    cpu.write(descriptor + 0x88, spell, 4)
    cpu.write(descriptor + 0x90, 42, 2)
    cpu.write(root + 0x80, vector, 8)
    cpu.write(root + 0x88, vector + 8, 8)
    cpu.write(vector, 1001, 4)
    cpu.write(vector + 4, last_spell, 4)
    cpu.run(0x3718d45, (0x3718e1f,))
    return cpu, record


def accumulated_selection(elapsed, entries):
    cpu = CPU([(0x1a841a0, 0x1a841f1)])
    vector = OUTPUT + 0x1000
    cpu.write(OUTPUT, 9000, 4)
    cpu.write(OUTPUT + 8, bits(elapsed), 4)
    cpu.write(OUTPUT + 0x10, vector, 8)
    cpu.write(OUTPUT + 0x18, vector + len(entries) * 8, 8)
    for i, (spell, end_time) in enumerate(entries):
        cpu.write(vector + i * 8, spell, 4)
        cpu.write(vector + i * 8 + 4, bits(end_time), 4)
    cpu.run(0x1a841a0)
    return cpu.get('eax'), cpu


def accumulate_type_gate(group_type):
    cpu = CPU([(0x1a79f39, 0x1a79fcd)])
    cpu.put('rdi', OUTPUT)
    cpu.put('r14', OUTPUT + 0x1000)
    cpu.put('r12d', 9000)
    cpu.write(OUTPUT + 0x78, group_type, 4)
    cpu.write(OUTPUT + 0x4960, 9000, 4)
    cpu.callbacks[0x1a83e20] = lambda c: c.write(c.get('rcx'), 0, 4)
    cpu.run(0x1a79f39, (0x1a79f5d, 0x1a79fcd))
    return cpu


def recent_request_gate(group_type, *, same_root=True, last=False):
    full, actor, previous = OUTPUT, OUTPUT + 0x1000, OUTPUT + 0x6000
    vector, table, getter = OUTPUT + 0x7000, OUTPUT + 0x8000, OUTPUT + 0x9000
    cpu = CPU([(0x1a7574b, 0x1a757bc)] + ROOT_HELPERS)
    cpu.put('rdi', full)
    cpu.put('rbx', actor)
    cpu.write(full + 0x78, group_type, 4)
    cpu.write(full + 0x98, 1000, 4)
    cpu.write(previous + 0x98, 1000 if same_root else 2000, 4)
    cpu.write(actor + 0x20, table, 8)
    cpu.write(table + 0xb0, getter, 8)
    cpu.write(actor + 0x3c60, 1002 if last else 1001, 4)
    cpu.write(full + 0x80, vector, 8)
    cpu.write(full + 0x88, vector + 8, 8)
    cpu.write(vector, 1001, 4)
    cpu.write(vector + 4, 1002, 4)
    cpu.callbacks = {getter: lambda c: c.put('rax', 123),
                     0x370c2f0: lambda c: c.put('rax', previous)}
    cpu.run(0x1a7574b, (0x1a75a36, 0x1a757bc))
    return cpu


def data_record(label, start, size):
    raw = native.rd(start, size)
    if len(raw) != size: raise ValueError(('short data', label, hex(start)))
    region = next((r for r in native.MAP['regions']
                   if r['va'] <= start and start + size <= r['va'] + r['size']), None)
    source = native.DUMP_PATH if region else native.EXE_PATH
    offset = region['off'] + start - region['va'] if region else native.PE.get_offset_from_rva(start-native.IB)
    with source.open('rb') as stream:
        stream.seek(offset)
        if stream.read(size) != raw: raise ValueError(('data reread differs', label))
    return dict(label=label, start=hex(start), end=hex(start+size), source=str(source),
        offset=offset, length=size, sha256=hashlib.sha256(raw).hexdigest(),
        bytes_base64=base64.b64encode(raw).decode(), source_reread_equal=True)


def generate():
    code = [span(label, a, b) for label, a, b in CODE]
    for entry in code:
        end = int(entry['end'], 16)
        following = next(native.MD.disasm(native.rd(end, 15), end, count=1))
        entry['next_instruction'] = data_record(entry['label'] + '_next', end, following.size)
        entry['next_instruction']['instruction'] = following.mnemonic + ' ' + following.op_str
    data = [data_record('packet_flag_rva_jump_table', 0x371acf4, 44),
            data_record('manplayer_callback_slots_70_78', 0x54af5b0, 16),
            data_record('manpuppet_callback_slots_70_78', 0x54ae828, 16),
            data_record('cast_group_divisor', 0x582fd98, 4),
            data_record('context_cleanup_threshold', 0x582e8bc, 4)]
    sources = []
    for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH):
        h = hashlib.sha256()
        with path.open('rb') as stream:
            for part in iter(lambda: stream.read(1024*1024), b''): h.update(part)
        sources.append(dict(path=str(path), size=path.stat().st_size, sha256=h.hexdigest()))
    mappings = []
    for bit in range(11):
        flags, cpu = packet_flags(1 << bit)
        mappings.append(dict(packet_bit=bit, flags=hex(flags), instructions=len(cpu.executed)))
    manifest = dict(sources=sources, code=code, data=data, flag_mapping=mappings,
        direct_edges=[['0x3718221','0x371a6a0'],['0x371833b','0x3718c10'],
                      ['0x3718cfb','0x3714ab0'],['0x3718dba','0x3714ab0'],
                      ['0x370f9bf','0x3714c50'],['0x370f85c','0x3714c50'],
                      ['0x1a767af','0x1a83e90'],['0x1a767e7','0x1a841a0'],
                      ['0x1a6f958','0x1a77a00'],['0x1a74ee5','0x1a756b0'],
                      ['0x1a74ef1','0x1a76bc0'],['0x3718347','0x2cc3750'],
                      ['0x2cc3896','0x2cc7d40']],
        indirect_edges=[dict(call_va='0x37183a8', table='0x54af540', slot='0x78', target='0x1a671a0'),
                        dict(call_va='0x37183a8', table='0x54ae7b8', slot='0x78', target='0x69bcd0'),
                        dict(call_va='0x2cc508a', table='0x54af540', slot='0x70', target='0x1a7c930')],
        missing_edge='0x2cc7d40按descriptor.flags查询0x63ff370回调表，0x2cc80d5/0x2cc8215的[record+8]实际目标尚未闭合；未证明其会选择type7并发0x172',
        limitations=['历史.text快照与保存PE，不代表当前运行内存',
            '只解释指定原指令区间；lookup/根记录分配的替代回调明列，不执行原分配器',
            '类型排除仅针对本轮已闭合路径，不证明客户端全局没有producer',
            '未重验动作时钟、流水/ACK，也未运行生产或真实客户端'])
    out = HERE / (PREFIX + '_evidence.json')
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(file=str(out), code_spans=len(code), data_spans=len(data),
        code_bytes=sum(s['length'] for s in code)), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generate', action='store_true')
    args = parser.parse_args()
    if args.generate: generate()
