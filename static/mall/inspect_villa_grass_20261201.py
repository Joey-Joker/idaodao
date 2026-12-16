"""原草皮资源、增减量提取与四位密度读取的可重建离线证据。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_grass as grass
from static.mall import emulate_empty_actor as interpreter
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import native
from static.mall.test_housing_placement_protocol import native_decode


def original_resources():
    archive = Path(__file__).resolve().parents[4]/'SFC/Common.sfc'
    resources = []
    with archive.open('rb') as stream:
        header = stream.read(24)
        raw_index = stream.read(struct.unpack_from('<I', header, 8)[0]*12)
        index = dict(struct.iter_unpack('<QI', raw_index))
        for name in ('GrassConfig', 'TerrainMatConfig'):
            member = 'Data/Script/Logic/GamePlay/Villa/'+name+'.lua'
            key = path_hash(member); offset = index[key]
            stream.seek(offset); packed = stream.read(struct.unpack('<I', stream.read(4))[0])
            data = zstd.decompress(packed); source = data.decode('utf8')
            styles = {int(k): v for k, v in re.findall(r'id\s*=\s*(\d+),\s*name="([^"]+)"', source)}
            if name == 'GrassConfig' and styles != grass.STYLES:
                raise ValueError(('original grass styles differ', styles))
            resources.append(dict(archive=str(archive), member=member, index_key=hex(key), offset=offset,
                index_sha256=sha256(raw_index).hexdigest(), compressed_bytes=len(packed),
                compressed_sha256=sha256(packed).hexdigest(), decoded_sha256=sha256(data).hexdigest(),
                source=source, styles=styles))
    return resources


def delta_probe(raw, *, current=None, maximum_channel=1):
    cpu = interpreter.CPU(b'')
    node, vector, output = interpreter.OUTPUT+0x100000, interpreter.OUTPUT+0x101000, interpreter.OUTPUT+0x102000
    x, y = 3, 4
    cpu.write(node+0x20, x, 2); cpu.write(node+0x22, y, 2); cpu.write(node+0x24, raw, 1)
    cpu.write(vector, output, 8)
    cpu.reg.update(rax=node, r14=vector, r15=1 if current is None else 0, rdi=0)
    original_read = cpu.read
    fixture_reads = {}
    if current is not None:
        for channel in range(1, 8):
            base = 0x6861090+channel*16; data = interpreter.OUTPUT+0x110000+channel*0x4000
            fixture_reads[base, 4] = 94; fixture_reads[base+8, 8] = data
            cpu.write(data+y*94+x, (current if channel == maximum_channel else 0)<<4, 1)
        cpu.read = lambda address, size: fixture_reads[address, size] if (address, size) in fixture_reads else original_read(address, size)
    run_window(cpu, 0x102EBC0, {0x102ED32})
    got = struct.unpack('<HHB', cpu.bytes(output, 5))
    expected = x, y, (raw>>4)-(0 if current is None else current)
    if got != expected:
        raise ValueError(('native density delta', raw, current, maximum_channel, got, expected))
    return dict(raw=raw, current_maximum=current, maximum_channel=maximum_channel if current is not None else None,
        output=list(got), instructions=cpu.steps)


def nibble_probe(index, value):
    cpu = interpreter.CPU(b'')
    bitmap, row = interpreter.OUTPUT+0x100000, interpreter.OUTPUT+0x110000
    frame = interpreter.STACK+0x60000
    pixel = index*2; x, y = pixel % 94, pixel//94
    cpu.reg.update(rbp=frame, rdi=0, rcx=x, rbx=y, r15=row+6)
    cpu.write(frame-0x6D, 0, 2); cpu.write(frame-0x69, index, 8)
    cpu.write(cpu.get('rsp')+0x40, bitmap, 8); cpu.write(bitmap+8+index, value, 1)
    run_window(cpu, 0x2E1EECF, {0x2E1EEF5})
    low = struct.unpack('<HHB', cpu.bytes(row, 5))
    cpu.reg.update(rcx=x, rdi=0, rbx=y, rsi=row+6)
    run_window(cpu, 0x2E1EFE7, {0x2E1F00A})
    high = struct.unpack('<HHB', cpu.bytes(row, 5))
    if (low, high) != ((x, y, value & 15), (x+1, y, value>>4)):
        raise ValueError(('native grass nibble', index, value, low, high))
    return dict(byte_index=index, value=value, low=list(low), high=list(high), instructions=cpu.steps)


def protocol_probes():
    land = 0x7300000000000001; probes = []
    rows = [struct.pack('>i', 1)+grass.LAND.pack(7, land, style, add, 1)+bytes((3, 4, 5))
            for style, add in ((1, 1), (5, 1), (-1, 0))]
    rows += [struct.pack('>i', 11)+b''.join(grass.LAND.pack(7, land+i, 1, 1, 100)+bytes((3, 4, 5))*100
             for i in range(11))]
    for payload in rows:
        result = native_decode(grass.REQUEST, payload)
        if result != (0, len(payload)):
            raise ValueError(('original grass request', result))
        probes.append(dict(mid=hex(grass.REQUEST), bytes=len(payload), body_sha256=sha256(payload).hexdigest(), result=result))
    for versions in ((), ((land, 8),), tuple((land+i, i) for i in range(11))):
        packet = grass.reply(versions); result = native_decode(grass.REPLY, packet[12:])
        if result != (0, len(packet)-12):
            raise ValueError(('original grass reply', result))
        probes.append(dict(mid=hex(grass.REPLY), bytes=len(packet)-12, result=result))
    for count in (0, 5, 8, 9):
        payload = struct.pack('>Qi', land, count)+(struct.pack('>ii', 1, 4418)+bytes(4418))*count
        result = native_decode(grass.SYNC, payload)
        if (count <= 8 and result != (0, len(payload))) or (count == 9 and result[0] != -7):
            raise ValueError(('original grass channel capacity', count, result))
        probes.append(dict(mid=hex(grass.SYNC), channels=count, bytes=len(payload), result=result))
    for configured in (None, {'5': (b'\x21'+bytes(4417)).hex()}):
        packet = grass.snapshot(land, configured)
        cpu = interpreter.CPU(packet[12:]); cpu.reg.update(rdx=grass.SYNC, r8=interpreter.STREAM)
        result = cpu.run(0x3BB73C0)
        if result != (0, len(packet)-12) or cpu.read(interpreter.OUTPUT+8, 4) != 5:
            raise ValueError('production grass snapshot native offsets')
        for style in grass.STYLES:
            row = interpreter.OUTPUT+12+(style-1)*4426
            if (cpu.read(row, 4), cpu.read(row+4, 4), cpu.read(row+8, 1)) != (
                    style, 4418, 0x21 if configured and style == 5 else 0):
                raise ValueError(('production grass channel offsets', style))
        probes.append(dict(mid=hex(grass.SYNC), production=True, nonzero_style=5 if configured else None,
            bytes=len(packet)-12, result=result, all_five_native_channel_offsets_verified=True))
    return probes


if __name__ == '__main__':
    windows = [window(a, b) for a, b in ((0x2E1F140, 0x2E1F9D7), (0x1D52657, 0x1D5266B),
        (0x2E2A930, 0x2E2A957), (0x3916C00, 0x3916CE5), (0x102DFA0, 0x102E53C),
        (0x102EBC0, 0x102ED32), (0x2E1EECF, 0x2E1EEF5), (0x2E1EFE7, 0x2E1F00A))]
    asm = {row['address']: row['asm'] for w in windows for row in w['instructions']}
    checks = {
        '0x2e1f7ca': 'mov r10d, 0xffffffff',
        '0x2e1f83f': 'mov byte ptr [rbp + r13 + 0x24], bl',
        '0x2e1f8b1': 'call 0x36d7e10',
        '0x2e1f8b6': 'mov dword ptr [rbp + r13 + 0x14], eax',
        '0x2e2a94c': 'jmp 0x2e1e6a0',
        '0x3916c79': 'cmp eax, 8',
        '0x3916ca6': 'imul rcx, rax, 0x114a',
        '0x102e34c': 'movzx edi, bpl',
        '0x102e350': 'sub dil, al',
        '0x102ebcc': 'shr bl, 4',
        '0x102ed0b': 'shr r8b, 4',
        '0x102ed13': 'sub bl, r8b',
        '0x2e1eeef': 'and al, 0xf',
        '0x2e1f004': 'shr al, 4',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, expected, asm[address]))
    names = {0x57B3200: '[bX_idx]', 0x57B3210: '[bY_idx]', 0x57B3220: '[bOp_val]'}
    for address, expected in names.items():
        if native.string(address) != expected:
            raise ValueError(('original grass slot label', hex(address)))
    delta = [delta_probe(raw) for raw in range(256)]
    delta += [delta_probe(old<<4, current=current, maximum_channel=channel)
              for channel in range(1, 8) for old in range(16) for current in range(old+1)]
    nibbles = [nibble_probe(index, value) for index in (0, 46, 47, 93, 4417) for value in range(256)]
    probes = protocol_probes()
    report = dict(schema='villa-grass-contract-v1', as_of='2026-12-01',
        scope=dict(offline_only=True, game_started=False, production_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        resources=original_resources(), windows=windows, instruction_checks=checks,
        original_names={hex(k): v for k, v in names.items()}, delta_probes=delta,
        nibble_pair_probes=nibbles, native_protocol_probes=probes,
        observations=[
            '原71BC包含每地服务器版本、土地RID、草皮ID、增减标志和3字节格子；擦除发送草皮ID=-1。',
            'GPU读回路径先算新旧差，再将4位密度增减量发给草皮发送器，bOp_val不是绝对密度。',
            '擦除发送量来自七个引擎通道旧/新最大密度差；本地对五个已配置通道减量并钳制零。',
            '原71BE最多8通道，每通道4418字节；本地发送五个原样式，包括零图用于覆盖旧数据。',
            '本地保存94x94行优先四位密度，偶像素低半字节、奇像素高半字节。',
        ], limitations=[
            '历史代码和当前PE独立留hash；未核同实时字节，未启动客户端或实测渲染。',
            '增减量窗口在真实槽提取后停止；擦除探针只显式替换七个fixture宽度/数据指针全局读取。',
            '半字节窗口显式提供保护除法调用后的商/余数及零起点；未恢复保护导入或执行整个渲染器。',
            '原服务端收费、解锁及精确跨通道擦除规则没有证明；五样式免费内置为本地策略。',
        ], producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        source_hashes={str(Path(grass.__file__).resolve()): sha256(Path(grass.__file__).read_bytes()).hexdigest()})
    path = Path(__file__).with_name('villa_grass_contract_20261201.json')
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(path), checks=len(checks), windows=len(windows),
        delta_probes=len(delta), nibble_pair_probes=len(nibbles), native_protocol_probes=len(probes)), ensure_ascii=False))
