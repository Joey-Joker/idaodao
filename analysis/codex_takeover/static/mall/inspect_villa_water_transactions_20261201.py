"""复核生产水体快照、40字节包边和原样式种子写入；不启动客户端。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
import housing_villa_dig_protocol as wire
import housing_villa_protocol as villa
import housing_villa_water as water
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.emulate_empty_actor import CPU, OUTPUT, STACK, STREAM
from static import current_listen_static as native


if __name__ == '__main__':
    windows = [window(a, b) for a, b in ((0x3915310, 0x391538D),
        (0x2E32B96, 0x2E32BE1), (0x2E30A40, 0x2E30C59),
        (0x2E31F87, 0x2E3205E), (0x2E31080, 0x2E3113D))]
    instructions = {row['address']: row['asm'] for w in windows for row in w['instructions']}
    checks = {
        '0x391531d': 'call 0x38e8430',
        '0x2e32b96': 'movzx eax, word ptr [r15 - 4]',
        '0x2e32ba7': 'cmove r8d, r12d',
        '0x2e32bdd': 'mov byte ptr [rcx + rax], r8b',
        '0x2e30bdd': 'movss dword ptr [rbp + 0xc0], xmm5',
        '0x2e30be5': 'movss dword ptr [rbp + 0xc4], xmm2',
        '0x2e30bed': 'movss dword ptr [rbp + 0xc8], xmm0',
        '0x2e31f87': 'mov edx, 0x8a1',
        '0x2e31f99': 'mov edx, 0x2f',
        '0x2e31ff0': 'addss xmm14, xmm7',
        '0x2e32028': 'addss xmm15, xmm7',
    }
    for address, expected in checks.items():
        if instructions[address] != expected:
            raise ValueError((address, expected, instructions[address]))
    seed_probes = []
    for x, y in ((3, 4), (46, 0), (0, 46)):
        for style in (1, 2, 255):
            cpu = CPU(b'')
            frame, grid, cells, record = OUTPUT+0x1000, OUTPUT+0x2000, OUTPUT+0x10000, OUTPUT+0x90000
            cpu.reg.update(r13=frame, r15=record+6, r12=1, rbp=STACK+0x60000)
            cpu.write(STACK+0x60030, frame, 8)
            cpu.write(frame+0x38, grid, 8)
            cpu.write(grid+0xF8, 47, 4); cpu.write(grid+0xFC, 47, 4)
            cpu.write(grid+0x68, cells, 8)
            cpu.write(record+2, style, 2); cpu.write(record+4, x, 2); cpu.write(record+6, y, 2)
            run_window(cpu, 0x2E32B96, {0x2E32BE1})
            got = cpu.read(cells+y*47+x, 1)
            if got != (1 if style == 255 else style):
                raise ValueError(('native water style seed', x, y, style, got))
            seed_probes.append(dict(x=x, y=y, wType=style, native_style=got,
                byte_grid_index=y*47+x, interpreted_instructions=cpu.steps))
    land = next(iter(catalog.local_lands()))
    attributes = catalog.lands()[catalog.local_lands()[land][2]]
    probes = []
    for style, tid in ((1, 1058), (2, 1067)):
        state = dict(height=50117.375, cells=[[3, 4, style]], borders=[[191,
            0x7E00000000000001, tid, int(attributes['iPosX'])+1400.,
            int(attributes['iPosY'])+1800., 50117.375, 0., 0., 0., 1.]])
        water.validate(state, land, {})
        packet = villa.building(land, 0x10000034FA031, 8, int(attributes['iSlotID']),
                                state['height'], water=state)
        cpu = CPU(packet[12:]); cpu.reg.update(rdx=villa.BUILDING_SYNC, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        if (result != (0, len(packet)-12) or cpu.read(OUTPUT+0x1224, 2) != 1
                or cpu.read(OUTPUT+0x13BA, 4) != 1
                or cpu.bytes(OUTPUT+0x13BE, 40) != struct.pack('<Qi7f', *state['borders'][0][1:])):
            raise ValueError(('native production water snapshot', style, result))
        probes.append(dict(mid='0x71B6', style=style, body=packet[12:].hex(), result=result))
        reply = wire.reply((wire.LandResult(75, 8, land, water.pool_rows(state['cells']),
                            ((191, state['borders'][0][1]),)),))
        cpu = CPU(reply[12:]); cpu.reg.update(rdx=wire.REPLY, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        if result != (0, len(reply)-12):
            raise ValueError(('native production water reply', style, result))
        probes.append(dict(mid='0x71BA', style=style, body=reply[12:].hex(), result=result))
    furniture_path = catalog.SOURCE.with_name('villa_furniture_original_20261128.json')
    original = {str(tid): catalog.furniture()[tid] for tid in water.WATER_TEMPLATES.values()}
    if any(row['bUncountable'] != 'TRUE' for row in original.values()):
        raise ValueError('original water countability changed')
    output = Path(__file__).with_name('villa_water_transactions_contract_20261201.json')
    report = dict(schema='villa-water-transactions-contract-v1', as_of='2026-12-01',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=windows, instruction_checks=checks, native_seed_probes=seed_probes,
        native_packet_probes=probes, water_furniture=dict(path=str(furniture_path),
            sha256=sha256(furniture_path.read_bytes()).hexdigest(), rows=original),
        confirmed=['完整71B6包边为u64 RID/i32模板/7个float32，共40字节；不含请求的客户端索引和操作byte。',
            '水体bitmap使用x*47+y位序，原样式写入byte-grid使用y*47+x；原导入器把wType255转1。',
            '正常客户端包边位置以土地左下锚点加400格距及200中心偏移；Z取原土地测得高度。',
            '原表1054/1063标记bUncountable=TRUE；本轮没有按格增减仓库或结算银两。'],
        local_choices=['池号wId按每块土地、同样式四向连通区域的最小row-major格索引+1生成；这是本地可重建编号，不声称原服编号或分合池策略。',
            '本地一级别业开放样式1；样式2要求请求者仓库有1063解锁行，数量可为0。原服解锁/收费主体尚未完整恢复。',
            '包边仍采用原客户端提交的模板与变换，校验水格、样式、格中心和高度；未宣称完整服务端自动生成包边。'],
        unsupported=['bCube_type2非水体体素、z非0、iFix_dirty修复和请求内非空astPool_arr仍失败回滚，不猜业务含义。',
            '普通跨所有者有数量家具的材料归属仍未决；本轮未改变既有摆放/回收授权规则。',
            '所有验证离线并使用临时存档；历史指令与当前PE分别留hash，不声称实时字节或视觉验收。'])
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), assertions=len(checks), seed_probes=len(seed_probes),
        packet_probes=len(probes)), ensure_ascii=False))
