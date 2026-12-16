"""只读核验保存的请求流水指令；不加载客户端或启动反编译引擎。"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import current_listen_static as native
import trace_child_combined_schedule_20261126 as trace
from emulate_child_combined_schedule_20261126 import CPU
from mall.emulate_empty_actor import CPU as WireCPU, OUTPUT, STACK, STREAM

FLOW = 0x75eeed8


class FlowCPU(CPU):
    def bytes(self, address, size):
        if FLOW <= address and address + size <= FLOW + 2:
            return bytes(self.mem.get(address + i, 0) for i in range(size))
        return super().bytes(address, size)

    def write(self, address, value, size):
        if FLOW <= address and address + size <= FLOW + 2:
            raw = (value & ((1 << (size * 8)) - 1)).to_bytes(size, 'little')
            for i, byte in enumerate(raw):
                self.mem[address + i] = byte
            return
        super().write(address, value, size)


def increment_flow(value, count=1):
    cpu = FlowCPU([(0x1a75dac, 0x1a75dc2)])
    cpu.write(FLOW, value, 2)
    cpu.put('rsp', STACK)
    for _ in range(count):
        cpu.steps = 0
        cpu.run(0x1a75dac, stops=(0x1a75dc2,))
    return dict(global_value=cpu.read(FLOW, 2), packet_value=cpu.read(STACK + 0x68, 2),
                instruction_count=len(cpu.executed))


def flow_references():
    # Only these direct RIP-relative word forms are searched. No claim of
    # completeness for indirect reads, resets or other request senders.
    forms = [(rb'\x0f\xb7[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', 7),
             (rb'\x66[\x89\x8b\xff][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', 7),
             (rb'\x66\xc7\x05', 9)]
    result = []
    for region in native.MAP['regions']:
        data = native.DUMP[region['off']:region['off'] + region['size']]
        for pattern, size in forms:
            for match in re.finditer(pattern, data):
                offset = match.start()
                if offset + size > len(data):
                    continue
                va = region['va'] + offset
                if va + size + struct.unpack_from('<i', data, offset + 3)[0] != FLOW:
                    continue
                try:
                    start, end = trace.boundary(va)
                except ValueError:
                    continue
                decoded = {ins.address: ins for ins in native.MD.disasm(native.rd(start, end-start), start)}
                ins = decoded.get(va)
                if ins is None or ins.size != size:
                    continue
                result.append(dict(va=hex(va), function=hex(start), bytes=ins.bytes.hex(),
                                   instruction=f'{ins.mnemonic} {ins.op_str}'))
    return sorted(result, key=lambda row: int(row['va'], 16))


def retained_span(label, start, end):
    raw = native.rd(start, end - start)
    decoded = list(native.MD.disasm(raw, start))
    if sum(ins.size for ins in decoded) != len(raw):
        raise ValueError(f'incomplete instruction span: {label}')
    region = next((r for r in native.MAP['regions']
                   if r['va'] <= start and end <= r['va'] + r['size']), None)
    source = native.DUMP_PATH if region else native.EXE_PATH
    offset = (region['off'] + start - region['va'] if region
              else native.PE.get_offset_from_rva(start - native.IB))
    return dict(label=label, start=hex(start), end=hex(end), source=str(source),
                offset=offset, length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                bytes_base64=base64.b64encode(raw).decode(),
                instructions=[dict(va=hex(ins.address), bytes=ins.bytes.hex(),
                                   instruction=f'{ins.mnemonic} {ins.op_str}') for ins in decoded])


def match_receipt(spell, flow, records):
    cpu = CPU([(0x371adcc, 0x371ae0f)])
    descriptor, array = OUTPUT + 0x1000, OUTPUT + 0x2000
    cpu.put('rbp', descriptor)
    cpu.put('rcx', array)
    cpu.put('rdx', array + len(records) * 8)
    cpu.write(descriptor + 0x88, spell, 4)
    cpu.write(descriptor + 0x90, flow, 2)
    for index, (other_spell, other_flow) in enumerate(records):
        row = OUTPUT + 0x3000 + index * 0x100
        cpu.write(array + index * 8, row, 8)
        cpu.write(row, other_flow, 2)
        cpu.write(row + 4, other_spell, 4)
    cpu.run(0x371adcc, stops=(0x371adff, 0x371ae0f))
    return dict(matched=cpu.executed[-1] == 0x371adf4,
                visited=[hex(va) for va in cpu.executed],
                boundary='synthetic pending-record list; list registration/lifetime not emulated')


def encode_word(value):
    start, end = 0x38e8160, 0x38e819b  # Leaf has no .pdata; ends at actual ret.
    cpu = WireCPU(b'')
    cpu.write(STREAM, OUTPUT + 0x1000, 8)
    cpu.write(STREAM + 16, 16, 8)
    cpu.put('rcx', STREAM)
    cpu.put('edx', value)
    cpu.run(start)
    return dict(wire_hex=cpu.bytes(OUTPUT + 0x1000, 2).hex(), cursor=cpu.read(STREAM + 8, 8),
                return_code=cpu.get('eax'))


def generate():
    spans = [
        ('request_zero_sequence_and_increment', 0x1a75d91, 0x1a75dc2),
        ('request_send_172_and_log_flow', 0x1a765de, 0x1a76688),
        ('second_172_counter', 0x1a76d05, 0x1a76d63),
        ('unrelated_6e96_uses_same_counter_low_byte', 0x1a774fe, 0x1a7752d),
        ('request_encoder', 0x3be8410, 0x3be84fd),
        ('request_decoder', 0x3be8500, 0x3be85f6),
        ('request_named_flow', 0x3be8679, 0x3be86ac),
        ('broadcast_named_flow', 0x371812d, 0x371818e),
        ('broadcast_calls_descriptor_copy', 0x371821a, 0x3718232),
        ('broadcast_flow_to_descriptor90', 0x371a6a0, 0x371a710),
        ('broadcast_calls_pending_record_consumer', 0x3718841, 0x3718853),
        ('pending_record_consumer_pair_match', 0x371ad80, 0x371ae0f),
    ]
    start, end = 0x38e8160, 0x38e819b
    spans.append(('original_big_endian_word_encoder', start, end))
    code = [retained_span(*row) for row in spans]
    source_rows = []
    for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH,
                 Path(__file__), HERE / 'child_combined_flow_cycle_20261126_session.py',
                 HERE.parents[1] / 'child_combined_combat.py',
                 HERE.parents[1] / 'career_session.py', HERE.parents[1] / 'native_children.py',
                 HERE.parents[1] / 'skill_protocol.py'):
        raw = path.read_bytes()
        source_rows.append(dict(path=str(path), length=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
    result = dict(
        evidence_id='child_combined_flow_cycle_20261126',
        sources=source_rows,
        limits=[
            'historical saved .text plus current PE metadata; no live-byte or client-run claim',
            'counter scan covers specified direct word forms only; no complete reset/writer proof',
            'CPU interprets original instructions with synthetic memory; no machine code executed',
            'intervening65527/65528 counter increments are CPU arithmetic, not65528 session requests',
            'original Server replay window, pending-list lifetime and automatic child-stage producer remain unknown'],
        flow_global=hex(FLOW), direct_word_references=flow_references(), code=code,
        cpu=dict(increment_cases={str(value): increment_flow(value) for value in (0, 100, 65534, 65535)},
                 root_collision_gap=increment_flow(107, 65528),
                 stage_collision_gap=increment_flow(107, 65527),
                 full_cycle=increment_flow(100, 65536),
                 encoder_cases={str(value): encode_word(value) for value in (0, 101, 65535)},
                 pending_match=match_receipt(17141101, 101, [(17141101, 101)]),
                 wrong_flow=match_receipt(17141101, 102, [(17141101, 101)]),
                 wrong_spell=match_receipt(17141201, 101, [(17141101, 101)])),
        proven=dict(flow_width_bits=16, source='incremented shared client counter',
                    zero_skipped=False, request_struct_offset=8, request_wire_offset=36,
                    original_root_sequence_id=0,
                    broadcast_struct_flow_offset=0x215, descriptor_flow_offset=0x90,
                    pending_record_key=['spell at+4', 'uint16 flow at+0']))
    path = HERE / 'child_combined_flow_cycle_20261126_native.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = []
    for row in code:
        lines.append(f"\n{row['label']} {row['start']}..{row['end']} offset={row['offset']} sha256={row['sha256']}")
        lines.extend(f"{ins['va']} {ins['bytes']:24} {ins['instruction']}" for ins in row['instructions'])
    path.with_name('child_combined_flow_cycle_20261126_disassembly.txt').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps(dict(code_spans=len(code), direct_refs=len(result['direct_word_references']),
                          cpu=result['cpu']), ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inspect', nargs='*', type=lambda v: int(v, 0))
    parser.add_argument('--slice', nargs=2, type=lambda v: int(v, 0))
    args = parser.parse_args()
    if args.slice is not None:
        start, end = args.slice
        native.dis(start, end-start)
        return
    if args.inspect is not None:
        for address in args.inspect:
            start, end = trace.boundary(address)
            native.dis(start, end-start)
        print('FLOW_REFERENCES', json.dumps(flow_references(), ensure_ascii=False))
        print('ACTOR_SLOT80', hex(struct.unpack('<Q', native.rd(0x54af540 + 0x80, 8))[0]))
        return
    generate()


if __name__ == '__main__':
    main()
