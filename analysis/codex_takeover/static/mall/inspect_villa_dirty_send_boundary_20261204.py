"""只读追踪独立修边消息从原发送器到原编码器，网络边界只捕获不发送。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.test_housing_placement_protocol import native_decode
import housing_villa_dig_protocol as wire

OUT = Path(__file__).with_name('villa_dirty_send_boundary_20261204')
ACTOR = 0x10000034FA033


def sender_native(land, width, height):
    cpu = CPU(b'')
    manager, voxel, styles = (OUTPUT+n for n in (0x100000, 0x110000, 0x120000))
    cpu.write(voxel+0xF8, width, 4)
    cpu.write(voxel+0xFC, height, 4)
    cpu.write(voxel+0x68, styles, 8)
    cpu.reg.update(rdx=land, rax=0x20CB0)
    at = 0x2E3249C
    while True:
        site = run_window(cpu, at, {0x2E324AD, 0x2E32506, 0x2E32511, 0x2E324DA})
        if site == 0x2E324AD:
            pointer, size = cpu.get('rcx'), cpu.get('r8')
            for i in range(size):
                cpu.write(pointer+i, 0, 1)
        elif site == 0x2E32506:
            cpu.put('rax', manager)
        elif site == 0x2E32511:
            if cpu.get('rdx') != land:
                raise ValueError('原发送器未按传入土地查找voxel')
            cpu.put('rax', voxel)
        else:
            if (cpu.get('edx'), cpu.get('r9d')) != (wire.REQUEST, 0x20C89):
                raise ValueError('修边消息类型或原生长度变化')
            return cpu.bytes(cpu.get('r8'), cpu.get('r9d')), cpu.steps
        at = site+5


def encode(payload):
    cpu = CPU(b'')
    message, destination, length = OUTPUT+0x1000, OUTPUT+0x80000, OUTPUT+0x70000
    # 仅构造原发送外层头；原修边体逐字节来自sender_native，不填土地或版本。
    header = struct.pack('<4IQI', 28+len(payload), wire.REQUEST, 0, 1, ACTOR, wire.REQUEST)
    for i, value in enumerate(header+payload):
        cpu.write(message+i, value, 1)
    cpu.reg.update(rcx=message, rdx=destination, r8=0x20000, r9=length)
    status, _ = cpu.run(0x3CF19F0)
    size = cpu.read(length, 8)
    if status or not 28 <= size <= 0x20000:
        raise ValueError(('原编码器失败', status, size))
    packet = cpu.bytes(destination, size)
    if native_decode(wire.REQUEST, packet[28:]) != (0, size-28):
        raise ValueError('原编码器输出未被原解码器完整消费')
    command, = wire.decode(ACTOR, packet)
    return command, packet, cpu.steps, cpu.calls


def main():
    OUT.mkdir(exist_ok=True)
    addresses = (0x2E32490, 0x1D4F150, 0x38E1CF0, 0x38E08C0, 0x38E09C0,
                 0x3CF19F0, 0x3BB8200, 0x3BB3E80, 0x3BB3610)
    functions = [function_evidence(a) for a in addresses]
    instructions = {i['address']: i['asm'] for f in functions for i in f['instructions']}
    expected = {'0x2e324da': 'call 0x1d4f150', '0x1d4f1aa': 'call 0x38e1cf0',
                '0x1d4f2d7': 'call 0x38e1cf0', '0x38e1dfd': 'call 0x38e08c0',
                '0x38e096b': 'mov rdx, r11', '0x38e0975': 'call 0x40b0648',
                '0x38e09b2': 'jmp 0x38e09c0', '0x38e0a19': 'call 0x3cf19f0',
                '0x3cf1bb4': 'call 0x3ce67e0', '0x3bb8226': 'jmp 0x3bb7090'}
    for address, assembly in expected.items():
        if instructions[address] != assembly:
            raise ValueError(('发送链原指令变化', address, instructions[address], assembly))
    for f in functions:
        start, end = (int(a, 16) for a in f['range'])
        path = OUT/(f['range'][0]+'.bin')
        path.write_bytes(native.rd(start, end-start))
        f['extracted_path'] = str(path)
    cases = []
    for land, width, height in ((0x7300000000000001, 47, 47), (0x7300000000000021, 47, 1),
                                (0x7300000000000022, 1, 47), (0x7300000000000039, 1, 1)):
        payload, steps = sender_native(land, width, height)
        command, packet, encoded_steps, calls = encode(payload)
        if (command.land, command.fix_dirty, command.operation, command.version, command.cube_type,
                command.cubes, command.pools, command.borders) != (0, 1, 0, 0, 0, (), (), ()):
            raise ValueError(('零字段在编码中发生变化', command))
        cases.append(dict(input_land=land, dimensions=[width, height],
                          wire_land=command.land, wire_operation=command.operation, wire_version=command.version,
                          wire_dirty=command.fix_dirty, encoded_bytes=len(packet), encoded_hex=packet.hex(),
                          sender_steps=steps, encoder_steps=encoded_steps, encoder_calls=calls, native_roundtrip=True))
    # 对照只修改原生体中三个明确字段，验证编码器按输入序列化而非统一强制清零。
    sentinel = bytearray(payload)
    struct.pack_into('<Q', sentinel, 4, 0x7300000000000001)
    struct.pack_into('<ii', sentinel, 16, 37, 19)
    command, packet, encoded_steps, calls = encode(sentinel)
    if (command.land, command.operation, command.version) != (0x7300000000000001, 37, 19):
        raise ValueError('编码器未保留对照土地/操作/版本')
    report = dict(schema='villa-dirty-send-boundary-v1', as_of='2026-12-04', goal_status='active',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        identity=dict(source_dump=str(native.DUMP_PATH), source_dump_sha256=sha256(native.DUMP).hexdigest(),
                      source_map=str(native.MAP_PATH), source_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest(),
                      executable=str(native.EXE_PATH), executable_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest()),
        functions=functions, checked_instruction_edges=expected, cases=cases,
        positive_control=dict(land=command.land, operation=command.operation, version=command.version,
                              encoded_hex=packet.hex(), encoder_steps=encoded_steps, native_roundtrip=True),
        findings=['已跟随原发送外层、连接发送、原生消息拷贝和原编码器；无后续填入土地/版本的证据。',
                  '四种明确空voxel输入均编码为土地0/操作0/版本0且dirty1，原解码完整消费。',
                  '正对照证明编码器保留明确提供的非零土地/操作/版本，零字段来自原发送体。'],
        unknowns=['原服怎样将零土地编号后续请求关联到先前71BF触发通知，客户端侧这条链不提供关联字段。'],
        rea=dict(open_succeeded=False, reason='ghidra未配置，Windows provider不支持raw x86_64；未安装或修改配置。',
                 evidence_source='本报告为本地Capstone与既有有界解释器结果，不是REA反编译Evidence。'),
        scope=dict(historical_reference_only=True, current_runtime_equivalence_verified=False,
                   empty_voxel_fixture_only=True, manager_lookup_and_memset_modeled=True,
                   outer_packet_header_fixture=True, network_send_executed=False, game_started=False,
                   production_modules_modified=False, character_saves_modified=False),
        implementation_decision='保留零RID修边拒绝，不猜当前土地、不绕过版本；正常服务端完整水体重建路径不变。')
    path = OUT/'contract.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(path.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('证据写盘读回不一致')
    print(json.dumps(dict(path=str(path), cases=len(cases), positive_control=True,
                          sender_zero_fields_survive_encoding=True, production_modified=False), ensure_ascii=False))


if __name__ == '__main__':
    main()
