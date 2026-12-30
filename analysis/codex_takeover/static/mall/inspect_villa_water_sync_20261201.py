"""原71BF应用参数、dirty分支与零目标池边修复发送器的离线证据。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
import housing_villa_protocol as wire
import housing_villa_water as water
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import native


class RepairBoundary(Exception):
    pass


def empty_native_repair(target):
    cpu = interpreter.CPU(b'')
    voxel, grid, message = interpreter.OUTPUT+0x100000, interpreter.OUTPUT+0x110000, interpreter.OUTPUT+0x10000
    cpu.write(voxel+0xF8, 47, 4)
    cpu.write(voxel+0xFC, 47, 4)
    cpu.write(voxel+0x68, grid, 8)
    cpu.reg.update(rcx=interpreter.OUTPUT+0x120000, rdx=target, r8=message)
    original = interpreter.instruction
    def instruction(address):
        if address in (0x2E32506, 0x2E32511):
            raise RepairBoundary(address)
        return original(address)
    interpreter.instruction = instruction
    start = 0x2E324F0
    lookup_target = None
    try:
        while True:
            try:
                result, _ = cpu.run(start)
                if result & 0xFF != 1:
                    raise ValueError(('native repair return', result))
                break
            except RepairBoundary as boundary:
                if boundary.args[0] == 0x2E32506:
                    cpu.put('rax', interpreter.OUTPUT+0x120000)
                    start = 0x2E3250B
                else:
                    lookup_target = cpu.get('rdx')
                    cpu.put('rax', voxel)
                    start = 0x2E32516
    finally:
        interpreter.instruction = original
    count = cpu.read(message, 4)
    land, fix, operation, version, mode = struct.unpack('<QiiiB', cpu.bytes(message+4, 21))
    counts = (cpu.read(message+0x19, 4), cpu.read(message+0x11D, 2), cpu.read(message+0x2AF, 4))
    if (lookup_target, count, land, fix, operation, version, mode, counts) != (target, 1, 0, 1, 0, 0, 0, (0, 0, 0)):
        raise ValueError(('native repair fields', lookup_target, count, land, fix, operation, version, mode, counts))
    body = struct.pack('>iQiiiBiHi', count, land, fix, operation, version, mode, *counts)
    decoder = interpreter.CPU(body)
    decoder.reg.update(rdx=0x71B9, r8=interpreter.STREAM)
    if decoder.run(0x3BB73C0) != (0, len(body)):
        raise ValueError('native empty repair wire did not decode completely')
    return dict(client_lookup_target=str(lookup_target), wire_land=land, fix_dirty=fix, operation=operation,
        version=version, counts=counts, body_hex=body.hex(), interpreted_instructions=cpu.steps,
        native_decoder_full_consumption=True)


if __name__ == '__main__':
    windows = [window(a, b) for a, b in ((0x1D52643, 0x1D52657), (0x2E2A8B0, 0x2E2A92C),
        (0x3BB69A0, 0x3BB6C80), (0x2E32490, 0x2E324E8), (0x2E324F0, 0x2E329F0),
        (0x3BB6C80, 0x3BB7045), (0x1D524C7, 0x1D524DB))]
    asm = {r['address']: r['asm'] for w in windows for r in w['instructions']}
    checks = {
        '0x1d52643': 'lea r8, [rip + 0x10d8266]',
        '0x1d5264a': 'mov edx, 0x71bf',
        '0x2e2a8c9': 'movsxd rcx, dword ptr [rdi + 0x13a6]',
        '0x2e2a8d0': 'lea r10, [rdi + 0x13aa]',
        '0x2e2a8d7': 'movzx r11d, word ptr [rdi + 0x1214]',
        '0x2e2a8df': 'lea rbx, [rdi + 0x1216]',
        '0x2e2a8e6': 'movsxd r9, dword ptr [rdi + 0x10f0]',
        '0x2e2a8ed': 'lea r8, [rdi + 0x10f4]',
        '0x2e2a90e': 'call 0x2e30c60',
        '0x2e2a913': 'cmp dword ptr [rdi + 8], 0',
        '0x2e2a921': 'call 0x2e32490',
        '0x2e324ad': 'call 0x40b064e',
        '0x2e324ba': 'call 0x2e324f0',
        '0x2e324d5': 'mov edx, 0x71b9',
        '0x2e3254a': 'mov dword ptr [rsi + 0xc], 1',
        '0x2e32559': 'mov dword ptr [rsi], 1',
        '0x1d524ce': 'mov edx, 0x71ba',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, asm[address], expected))
    names = {0x57E2ED0: '[iDirty]', 0x57E3278: '[iDig_bitmap_cnt]', 0x57E3290: '[szDig_bitmap]',
        0x57E32A0: '[iPool_bitmap_cnt]', 0x57E32B8: '[szPool_bitmap]',
        0x57E30E0: '[wPool_count]', 0x57E3100: '[iBorder_count]'}
    for address, expected in names.items():
        if native.string(address) != expected:
            raise ValueError(('native water notify field', hex(address)))
    land = next(iter(catalog.local_lands()))
    probes = []
    for style in (0, 1, 2):
        state = None
        if style:
            cells = {(3, 4): style}
            shape = water.boundary_shapes(cells, land, 50117.375)[191]
            state = dict(height=50117.375, cells=[[3, 4, style]], borders=[[191, 0x7E00000000000001, *shape]])
        packet = wire.building_dig_sync(land, water=state)
        cpu = interpreter.CPU(packet[12:])
        cpu.reg.update(rdx=0x71BF, r8=interpreter.STREAM)
        result = cpu.run(0x3BB73C0)
        if result != (0, len(packet)-12):
            raise ValueError(('native water notification decoder', result))
        if (cpu.read(interpreter.OUTPUT, 8), cpu.read(interpreter.OUTPUT+8, 4),
                cpu.read(interpreter.OUTPUT+0x10F0, 4)) != (land, 0, 277):
            raise ValueError('native water notification offsets')
        cpu.reg.update(rcx=interpreter.OUTPUT-4)
        run_window(cpu, 0x2E2A8B0, {0x2E2A8C4})
        cpu.put('rax', interpreter.OUTPUT+0x100000)
        run_window(cpu, 0x2E2A8C9, {0x2E2A90E})
        stack = cpu.get('rsp')
        got = dict(land=cpu.get('rdx'), bitmap_pointer=cpu.get('r8'), bitmap_bytes=cpu.get('r9'),
            pool_pointer=cpu.read(stack+0x20, 8), pool_count=cpu.read(stack+0x28, 8),
            border_pointer=cpu.read(stack+0x30, 8), border_count=cpu.read(stack+0x38, 8))
        expected = dict(land=land, bitmap_pointer=interpreter.OUTPUT+0x10F4, bitmap_bytes=277,
            pool_pointer=interpreter.OUTPUT+0x1216, pool_count=int(style != 0),
            border_pointer=interpreter.OUTPUT+0x13AA, border_count=int(style != 0))
        if got != expected:
            raise ValueError(('native water handler arguments', got, expected))
        probes.append(dict(style=style, decoder_result=result, handler_arguments=got,
            interpreted_instructions=cpu.steps))
    dirty_probes = []
    for dirty in (0, 1, 2, -1):
        cpu = interpreter.CPU(b'')
        cpu.reg.update(rdi=interpreter.OUTPUT)
        cpu.write(interpreter.OUTPUT+8, dirty, 4)
        boundary = run_window(cpu, 0x2E2A913, {0x2E2A91E, 0x2E2A926})
        if (boundary == 0x2E2A91E) != (dirty != 0):
            raise ValueError(('native water dirty repair branch', dirty, hex(boundary)))
        dirty_probes.append(dict(dirty=dirty, enters_independent_repair=dirty != 0))
    repair_probes = [empty_native_repair(land), empty_native_repair(land+1)]
    if repair_probes[0]['body_hex'] != repair_probes[1]['body_hex']:
        raise ValueError('empty repair requests unexpectedly identify target land')
    path = Path(__file__).with_name('villa_water_sync_contract_20261201.json')
    report = dict(schema='villa-water-sync-contract-v1', as_of='2026-12-01',
        scope=dict(offline_only=True, game_started=False, production_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=windows, instruction_checks=checks, original_names={hex(k): v for k, v in names.items()},
        production_packet_and_handler_probes=probes, dirty_branch_probes=dirty_probes,
        native_empty_repair_probes=repair_probes,
        source_hashes={str(Path(module.__file__).resolve()): sha256(Path(module.__file__).read_bytes()).hexdigest()
            for module in (wire, water)},
        observations=[
            '71BF注册到2e2a8b0；格式为土地RID、iDirty、dig字节数组、pool bitmap、pool种子、包边，省略owner/version/slot/height，使用已初始化地块上下文。',
            '水格/种子/包边由该处理器交给2e30c60；iDirty非零另发71B9独立修复，正常权威更新使用0。',
            '独立修复构造器确实为两块不同目标土地生成完全相同的35字节空修复请求：只有land_count=1和iFix_dirty=1非零。不能将零RID解释为当前土地。',
        ], adjacent_edit_routes=dict(
            grass_request=dict(mid='0x71BC', sender=window(0x2E1F96F, 0x2E1F980),
                field_names={hex(a): native.string(a) for a in (0x57B2FA0, 0x57B3000, 0x57B33E0, 0x57E2F40, 0x57B0170, 0x57B0180)},
                printer_window=window(0x3BB5600, 0x3BB5684)),
            grass_notify=dict(mid='0x71BE', registration=window(0x1D52657, 0x1D5266B),
                handler=window(0x2E2A930, 0x2E2A957)),
            ground_request=dict(mid='0x71C0', sender=window(0x2E14967, 0x2E14989)),
            status='separate original editing paths located; not implemented or reclassified as water requests'), limitations=[
            '仅解释已保存历史代码，不执行客户端；历史代码与当前PE独立留hash。',
            '71BF应用参数探针在2e30c60前停下，未执行渲染器；其后dirty分支另做原指令探针。',
            '修复构造探针显式提供singleton/已查询voxel对象，空水格避免资源与几何调用；不是原服务端修复上下文的证明。',
        ], producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(path), checks=len(checks), production_packet_and_handler_probes=len(probes),
        dirty_probes=len(dirty_probes), empty_repair_probes=len(repair_probes)), ensure_ascii=False))
