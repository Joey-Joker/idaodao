"""续查原阈值/通知边界；只解释保存字节和合成内存，不运行客户端。"""
import hashlib
import json
import struct
import sys
from pathlib import Path
from compression import zstd

HERE = Path(__file__).resolve().parent
OUT = HERE / 'partner_story_completion_20261126_followup'
PREVIOUS = HERE / 'partner_story_completion_20261126'
BUSINESS = HERE.parents[1]
ROOT = BUSINESS.parents[1]
sys.path[:0] = [str(HERE.parent / 'mall'), str(HERE.parent / 'skills'), str(BUSINESS)]
import emulate_empty_actor as emu
from partner_story_completion_20261126_trace import Image
from quest_protocol import build_events


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def main():
    image = Image()
    interpreted = {}
    original_instruction = emu.instruction

    def instruction(va):
        ins = original_instruction(va)
        raw, source = image.rd(va, ins.size)
        assert raw == bytes(ins.bytes)
        interpreted[va] = dict(va=va, source=source, bytes=raw.hex(), sha256=sha(raw),
                               mnemonic=ins.mnemonic, operands=ins.op_str)
        return ins

    emu.instruction = instruction

    def slice_run(cpu, start, stops):
        # 无调用的原指令片段；借用已有解释器的寄存器、内存和条件码语义。
        # cdqe 是本片段明确需要的符号扩展；未覆盖的指令立即失败。
        cpu.f = dict(z=False, s=False, c=False, o=False)
        at, visited = start, []
        while at not in stops:
            assert len(visited) < 500, (hex(at), visited)
            ins = instruction(at)
            visited.append(at)
            ops, name = ins.operands, ins.mnemonic
            at += ins.size
            if name in ('mov', 'movzx', 'movsx', 'movsxd'):
                value = cpu.value(ops[1], ins)
                if name in ('movsx', 'movsxd') and value >> (ops[1].size * 8 - 1):
                    value -= 1 << (ops[1].size * 8)
                cpu.store(ops[0], ins, value)
            elif name == 'cdqe':
                value = cpu.get('eax')
                cpu.put('rax', value - (1 << 32) if value & 0x80000000 else value)
            elif name == 'lea':
                cpu.store(ops[0], ins, cpu.addr(ops[1], ins))
            elif name in ('cmp', 'test'):
                a, b = cpu.value(ops[0], ins), cpu.value(ops[1], ins)
                cpu.flags(a, b, ops[0].size * 8, None if name == 'cmp' else a & b)
            elif name in ('add', 'sub', 'xor'):
                a, b = cpu.value(ops[0], ins), cpu.value(ops[1], ins)
                value = a + b if name == 'add' else a - b if name == 'sub' else a ^ b
                cpu.store(ops[0], ins, value)
                cpu.flags(a, b, ops[0].size * 8, None if name == 'sub' else value)
            elif name == 'jmp':
                at = cpu.value(ops[0], ins)
            elif name.startswith('j'):
                if cpu.cond(name[1:]):
                    at = cpu.value(ops[0], ins)
            elif name.startswith('cmov'):
                if cpu.cond(name[4:]):
                    cpu.store(ops[0], ins, cpu.value(ops[1], ins))
            elif name == 'nop':
                pass
            else:
                raise AssertionError(('unsupported slice instruction', hex(ins.address), name, ins.op_str))
        return at, [hex(v) for v in visited]

    previous_integrity = []
    for path in (PREVIOUS / 'manifest.json', HERE / 'partner_native_bridge_20261126/manifest_native_bridge_20261126.json'):
        manifest = json.loads(path.read_text(encoding='utf8'))
        for row in manifest['files']:
            raw = Path(row['path']).read_bytes()
            assert len(raw) == row['size'] and sha(raw) == row['sha256'], row['path']
        previous_integrity.append(dict(manifest=str(path), manifest_sha256=sha(path.read_bytes()), unchanged_files=len(manifest['files'])))

    quests = json.loads((PREVIOUS / 'verified_original_resource_rows.json').read_text(encoding='utf8'))['quests']
    # 首轮 manifest 覆盖其表证据；本轮再按保留的六个原始范围校验原载体。
    for row in quests:
        src = row['source']
        with Path(src['path']).open('rb') as handle:
            handle.seek(src['offset'])
            raw = handle.read(src['size'])
        assert sha(raw) == src['sha256']
        assert row['original_request']['enumGoal'] == 'QRT_COMPLETE_EVENT' and row['request_index'] == 0

    enum = instruction(0x4d265e3)
    assert enum.mnemonic == 'mov' and enum.op_str == 'edx, 0x17'
    enum_string = image.string(0x52b23d0)
    assert enum_string['text'] == 'QRT_COMPLETE_EVENT'
    remap, remap_source = image.rd(0x24561a6, 1)
    assert remap == b'\x0c'
    target_data, target_source = image.rd(0x24560d4, 4)
    target = image.base + struct.unpack('<I', target_data)[0]
    assert target == 0x24541ae
    factory_cases, counter_cases, qmi_cases = [], [], []
    quest_mem, vector, target_mem = emu.OUTPUT + 0x3000, emu.OUTPUT + 0x4000, emu.OUTPUT + 0x5000
    packet_mem, string_mem = emu.OUTPUT + 0x6000, emu.OUTPUT + 0x7000
    for row in quests:
        for initial in (0, 1, 2):
            cpu = emu.CPU(b'')
            cpu.put('rbp', emu.STACK + 0x60000)
            cpu.put('r12', quest_mem)
            cpu.put('r13', packet_mem)
            cpu.put('r15d', 0)
            cpu.write(cpu.get('rsp') + 0x54, 23, 4)
            cpu.write(cpu.get('rsp') + 0x58, row['event_id'], 4)
            cpu.write(cpu.get('rsp') + 0x5c, row['plane_id'], 4)
            cpu.write(cpu.get('rbp') - 0x80, 0, 8)
            cpu.write(packet_mem + 0x12, initial, 4)
            stop, path = slice_run(cpu, 0x2453ed8, {0x2456055})
            assert hex(target) in path and '0x2454164' in path
            assert cpu.get('r9d') == 1 and cpu.get('r8d') == initial and cpu.get('edx') == 0
            assert cpu.read(cpu.get('rsp') + 0x20, 4) == 23
            assert cpu.read(cpu.get('rsp') + 0x28, 4) == row['event_id']
            assert not any(instruction(int(va, 16)).mnemonic == 'call' for va in path)
            init = emu.CPU(b'')
            init.put('rcx', quest_mem)
            init.put('edx', 0)
            init.put('r8d', cpu.get('r8d'))
            init.put('r9d', cpu.get('r9d'))
            init.write(quest_mem + 0x40, vector, 8)
            init.write(quest_mem + 0x48, vector + 8, 8)
            init.write(vector, target_mem, 8)
            init.write(string_mem, 0, 8)
            for offset, value, size in ((0x28, 23, 4), (0x30, row['event_id'], 4), (0x38, string_mem, 8)):
                init.write(init.get('rsp') + offset, value, size)
            init.run(0x2440140)
            assert init.read(target_mem, 4) == initial
            assert init.read(target_mem + 4, 4) == 1
            assert init.read(target_mem + 0x14, 4) == 23
            assert init.read(target_mem + 0x18, 4) == row['event_id']
            assert init.read(target_mem + 0x10, 2) == 0
            factory_cases.append(dict(partner=row['partner_id'], quest=row['quest_id'], event=row['event_id'], plane=row['plane_id'],
                                      snapshot_fixture=initial, threshold=1, path=path, init_steps=init.steps,
                                      init_calls=init.calls, scope='actual switch and initializer instructions; preallocated synthetic target vector'))
        for value in (-1, 0, 1, 2, row['event_id']):
            cpu = emu.CPU(b'')
            cpu.put('r15d', 0)
            cpu.put('r10d', 1)
            cpu.put('r14', vector)
            cpu.put('rdi', 0)
            cpu.put('r12d', value)
            cpu.write(vector, target_mem, 8)
            cpu.write(target_mem + 4, 1, 4)
            stop, clamp_path = slice_run(cpu, 0x24438d3, {0x24438e8})
            wanted = min(value, 1) & 0xffffffff
            assert cpu.read(target_mem, 4) == wanted
            cpu.put('rcx', vector)
            cpu.put('r8d', 0)
            cpu.put('r14b', 1)
            cpu.put('r11d', 0)
            cpu.put('rbx', emu.OUTPUT + 0x8000)
            cpu.put('bpl', 1)
            cpu.put('dil', 0)
            stop, compare_path = slice_run(cpu, 0x2440580, {0x24405ae})
            assert cpu.get('bpl') == int(value >= 1)
            counter_cases.append(dict(partner=row['partner_id'], input_fixture=value, stored_signed=min(value, 1),
                                      single_required_goal_satisfied=bool(cpu.get('bpl')), clamp_path=clamp_path, compare_path=compare_path))
        for value in (0, 1):
            body = struct.pack('>iBIBiB', 1, 1, row['quest_id'], 0, value, 0)
            decoded = emu.CPU(body)
            status, used = decoded.run(0x3a89e10)
            assert status == 0 and used == 15 and decoded.read(emu.OUTPUT + 10, 4) == value
            encoded = emu.CPU(b'')
            dest = emu.OUTPUT + 0x10000
            encoded.write(emu.STREAM, dest, 8)
            encoded.write(emu.STREAM + 16, 15, 8)
            for offset, field, size in ((0, 1, 4), (4, 1, 1), (5, row['quest_id'], 4), (9, 0, 1), (10, value, 4), (14, 0, 1)):
                encoded.write(emu.OUTPUT + offset, field, size)
            status, used = encoded.run(0x3a89d40)
            assert status == 0 and used == 15 and encoded.bytes(dest, used) == body
            assert build_events([(1, (row['quest_id'], 0, value, None))])[12:] == body
            qmi_cases.append(dict(partner=row['partner_id'], quest=row['quest_id'], value_fixture=value, body=body.hex(),
                                  encoder_steps=encoded.steps, decoder_steps=decoded.steps))

    state_gate_cases = []
    for state in (-1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9):
        cpu = emu.CPU(b'')
        cpu.put('rsi', quest_mem)
        cpu.write(quest_mem + 0x24, state, 4)
        stop, path = slice_run(cpu, 0x2443848, {0x2443868, 0x2443cd0})
        accepted = stop == 0x2443868
        assert accepted == (state in (0, 1, 5, 8))
        state_gate_cases.append(dict(state=state, accepted=accepted, path=path))
    repeated_cases = []
    for current, incoming in ((0, 0), (1, 1), (0, 1), (1, 0)):
        cpu = emu.CPU(b'')
        cpu.put('rbp', emu.STACK + 0x60000)
        cpu.put('r15d', 0)
        cpu.put('r10d', 1)
        cpu.put('r14', vector)
        cpu.put('r12d', incoming)
        cpu.write(vector, target_mem, 8)
        cpu.write(target_mem, current, 4)
        stop, path = slice_run(cpu, 0x244387a, {0x2443896, 0x2443cd0})
        assert (stop == 0x2443cd0) == (current == incoming)
        repeated_cases.append(dict(current=current, incoming=incoming, exits_unchanged=stop == 0x2443cd0, path=path))

    display_cases = []
    for module in (0, 1, 2, 10, 14, 15, 16, 17, 18):
        cpu = emu.CPU(b'')
        cpu.put('r12', packet_mem)
        cpu.write(packet_mem, module, 4)
        stop, path = slice_run(cpu, 0x2a12af6, {0x2a12bb7, 0x2a12b0f, 0x2a12baa})
        expected = 0x2a12bb7 if module in (15, 16) else 0x2a12b0f if module == 17 else 0x2a12baa
        assert stop == expected
        display_cases.append(dict(module_fixture=module, branch=hex(stop), path=path, actual_story_module=False))
    template_cases = []
    # 原handler此处只取manager指针；记录过的离线全局可为0，不调用下游。
    for template in (-1, 0, 1, 32767):
        cpu = emu.CPU(b'')
        cpu.put('rcx', packet_mem)
        cpu.write(packet_mem + 8, template, 2)
        stop, path = slice_run(cpu, 0x1d286b0, {0x2a11810, 0x2a12f70})
        assert stop == (0x2a11810 if template <= 0 else 0x2a12f70)
        template_cases.append(dict(template_fixture=template, branch=hex(stop), path=path))

    index = json.loads((HERE.parent / 'dungeons/event_chain/common_logic/index.json').read_text(encoding='utf8'))
    quest_lua = next(r for r in index['lua_sources'] if r['frame'] == 153985070 and Path(r['archive']).name.lower() == 'common.sfc')
    path = HERE.parent / 'dungeons/event_chain/common_logic' / quest_lua['file']
    raw = path.read_bytes()
    with (ROOT / 'SFC/Common.sfc').open('rb') as handle:
        handle.seek(quest_lua['frame'] - 4)
        compressed_length = struct.unpack('<I', handle.read(4))[0]
        compressed = handle.read(compressed_length)
    original_lua = zstd.ZstdDecompressor().decompress(compressed, max_length=16*1024*1024)
    assert original_lua == raw and sha(raw) == quest_lua['sha256']
    lua_proof = dict(path=str(path), frame=quest_lua['frame'], sha256=sha(raw), compressed_sha256=sha(compressed),
                     scope='update_counter lines228..237 and finish_quest239..245 refresh request description; no completion send in these functions')
    save('verified_quest_lua.json', lua_proof)
    save('interpreted_instructions.json', dict(method='Python-only codec/selected source-bound instruction slices; no native execution',
                                             instructions=[interpreted[k] for k in sorted(interpreted)]))
    result = dict(factory_cases=factory_cases, counter_cases=counter_cases, qmi_codec_cases=qmi_cases,
                  state_gate_cases=state_gate_cases, repeated_cases=repeated_cases, display_module_cases=display_cases,
                  display_template_cases=template_cases, previous_integrity=previous_integrity,
                  actual_server_stage_or_message_sequence_verified=False, production_modified=False,
                  enum=dict(value=23, text=enum_string, remap=dict(source=remap_source, bytes=remap.hex()),
                            target=dict(source=target_source, bytes=target_data.hex(), va=hex(target))))
    result['case_count'] = sum(len(result[k]) for k in ('factory_cases', 'counter_cases', 'qmi_codec_cases', 'state_gate_cases',
                                                      'repeated_cases', 'display_module_cases', 'display_template_cases'))
    save('verification.json', result)
    message = f'PASS: {result["case_count"]} focused cases; six original mappings; threshold1 switch/initializer and QMI codec; {len(interpreted)} original instructions; previous story/native deliveries unchanged.'
    (OUT / 'verification.log').write_text(message + '\n', encoding='utf8')
    print(message)


if __name__ == '__main__':
    main()
