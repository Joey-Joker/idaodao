"""离线核对71B9格子/边界发送链、71BA回执及水体样式导入。"""
from bisect import bisect_right
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, exceptions, function_evidence, native)
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
import housing_villa_catalog as catalog


def direct_callers(targets):
    result = {target: [] for target in targets}
    starts = [row[0] for row in exceptions]
    for region in native.MAP['regions']:
        code = native.DUMP[region['off']:region['off']+region['size']]
        at = 0
        while (at := code.find(b'\xe8', at)) >= 0:
            if at+5 <= len(code):
                address = region['va']+at
                target = address+5+struct.unpack_from('<i', code, at+1)[0]
                if target in result:
                    row = exceptions[bisect_right(starts, address)-1]
                    if not row[0] <= address < row[1]:
                        raise ValueError(('call outside unwind range', hex(address)))
                    ins = next(native.MD.disasm(native.rd(address, 5), address))
                    if ins.mnemonic != 'call' or ins.op_str != hex(target):
                        raise ValueError(('not a direct call', hex(address)))
                    result[target].append(dict(address=hex(address),
                        unwind_range=[hex(row[0]), hex(row[1])]))
            at += 1
    return {hex(target): rows for target, rows in result.items()}


if __name__ == '__main__':
    windows = [window(start, end) for start, end in (
        (0x2E2CCe0, 0x2E2CDB3), (0x2E2DCE0, 0x2E2DD92),
        (0x2E2DDA0, 0x2E2DE60), (0x2E2F0C0, 0x2E2F1AE),
        (0x2E2EB50, 0x2E2EF2E),
        (0x2E30010, 0x2E300CC), (0x2E300D0, 0x2E30129),
        (0x2E31480, 0x2E3175B), (0x2E317D0, 0x2E31B4E),
        (0x2E31C00, 0x2E32482), (0x2E32490, 0x2E324E8),
        (0x2E324F0, 0x2E329F0), (0x2E329F0, 0x2E32F12),
        (0x2E32F20, 0x2E334E0),
        (0x36DBAA7, 0x36DBCD2), (0x2E2A8B0, 0x2E2A92C),
        (0x2E28130, 0x2E28172),
        (0x3BB4120, 0x3BB4250), (0x3BB4250, 0x3BB4470),
        (0x3BB4470, 0x3BB46C0), (0x3BB46C0, 0x3BB48B0))]
    asm = {row['address']: row['asm'] for item in windows for row in item['instructions']}
    checks = {
        '0x36dbb5a': 'mov byte ptr [rbp + rax + 0x1fc8], 1',
        '0x36dbb70': 'mov byte ptr [rbp + rax + 0x1fc8], 2',
        '0x36dbb81': 'mov byte ptr [rbp + rax + 0x1fc8], dil',
        '0x36dbbb6': 'mov byte ptr [rbp + rcx + 0x1fcd], al',
        '0x36dbbc6': 'mov byte ptr [rbp + rcx + 0x1fce], al',
        '0x36dbbd6': 'mov byte ptr [rbp + rcx + 0x1fcf], al',
        '0x36dbbe6': 'mov byte ptr [rbp + rcx + 0x1fd0], al',
        '0x36dbc0f': 'call 0x2e31c00',
        '0x36dbc2b': 'call 0x36d7e10',
        '0x36dbc30': 'mov dword ptr [rbx], eax',
        '0x36dbc50': 'mov edx, 0x71b9',
        '0x2e31e84': 'mov byte ptr [rcx + rsi + 0x2df], 2',
        '0x2e31ed5': 'mov byte ptr [rcx + rsi + 0x2df], 2',
        '0x2e31f26': 'mov byte ptr [rcx + rsi + 0x2df], 1',
        '0x2e324ba': 'call 0x2e324f0',
        '0x2e324d5': 'mov edx, 0x71b9',
        '0x2e3254a': 'mov dword ptr [rsi + 0xc], 1',
        '0x2e32559': 'mov dword ptr [rsi], 1',
        '0x2e32b96': 'movzx eax, word ptr [r15 - 4]',
        '0x2e32b9f': 'mov ecx, 0xff',
        '0x2e32ba7': 'cmove r8d, r12d',
        '0x2e2813a': 'cmp dword ptr [rcx + 4], 0',
        '0x2e28157': 'jmp 0x2e317d0',
        '0x2e28168': 'jmp 0x2e31760',
        '0x2e2ebc4': 'mov qword ptr [rbx + 0x20], 0x2f',
        '0x2e2ebcc': 'mov qword ptr [rbx + 0x28], 0x2f',
        '0x2e2ebd4': 'mov r14d, 0xf',
        '0x2e2ebda': 'mov qword ptr [rbx + 0x30], r14',
        '0x2e33166': 'call 0x2e334e0',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, expected, asm[address]))
    mode_probes = []
    for desired in range(3):
        for previous in range(3):
            cpu = CPU(b'')
            brush = OUTPUT+0x1000
            cpu.reg.update(rsi=brush, rbx=0)
            cpu.write(brush+0xAC, desired, 4)
            cpu.write(brush+0xB0, previous, 4)
            run_window(cpu, 0x2E2CD74, {0x2E2CDA0})
            action = cpu.read(brush+0xB4, 4)
            packet = OUTPUT+0x10000
            source = OUTPUT+0x20000
            cpu.write(source+0x80, action, 4)
            cpu.reg.update(r8=0, rbx=source, r9=0,
                rbp=packet-0x1FB0, rdi=0)
            run_window(cpu, 0x36DBB44, {0x36DBB89})
            cube_type = cpu.read(packet+0x18, 1)
            expected_action = 0 if desired == 1 else 1 if desired == 2 else 2 if previous == 1 else 3
            expected_wire = {0: 1, 1: 2, 2: 0, 3: 0}[expected_action]
            if (action, cube_type) != (expected_action, expected_wire):
                raise ValueError(('native brush mode', desired, previous, action, cube_type))
            mode_probes.append(dict(desired=desired, previous=previous,
                internal_action=action, bCube_type=cube_type))
    reply_probes = []
    for pools, mappings, valid in ((0, 0, True), (1, 1, True), (50, 256, True),
                                    (51, 0, False), (0, 257, False)):
        payload = (struct.pack('>iiiiQH', 0, 1, 7, 9, 0x7300000000000001, pools)
            +struct.pack('>4H', 4, 2, 3, 5)*pools+struct.pack('>i', mappings)
            +struct.pack('>iQ', 99, 0x7E00000000000001)*mappings)
        cpu = CPU(payload)
        cpu.reg.update(rdx=0x71BA, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        if valid and result != (0, len(payload)) or not valid and result[0] == 0:
            raise ValueError(('native dig reply capacity', pools, mappings, result))
        if valid and (cpu.read(OUTPUT+8, 4), cpu.read(OUTPUT+12, 4),
                cpu.read(OUTPUT+16, 8), cpu.read(OUTPUT+24, 2),
                cpu.read(OUTPUT+8+0x1A2, 4)) != (7, 9, 0x7300000000000001, pools, mappings):
            raise ValueError('native dig reply field offsets')
        reply_probes.append(dict(pools=pools, mappings=mappings, valid=valid,
            body_bytes=len(payload), result=result, interpreted_instructions=cpu.steps))
    lua_path = Path(__file__).with_name('villa_water_grid_contract_20261128.json')
    lua = json.loads(lua_path.read_bytes())['lua']
    furniture_path = catalog.SOURCE.with_name('villa_furniture_original_20261128.json')
    furniture = {str(tid): catalog.furniture()[tid] for tid in (1054, 1063)}
    if any(row['bUncountable'] != 'TRUE' for row in furniture.values()):
        raise ValueError('original water furniture countability changed')
    output = Path(__file__).with_name('villa_water_edit_contract_20261201.json')
    report = dict(schema='villa-water-edit-contract-v1', as_of='2026-12-01',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        scope=dict(offline_only=True, game_started=False, production_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=windows, instruction_checks=checks,
        edge_water_type_helper=function_evidence(0x2E334E0),
        water_furniture=dict(path=str(furniture_path),
            sha256=sha256(furniture_path.read_bytes()).hexdigest(), rows=furniture),
        direct_callers=direct_callers((0x2E31C00, 0x2E317D0, 0x2E32490,
                                     0x2E31480, 0x2E329F0, 0x2E32F20)),
        base_brush_vtable=current_vtable_evidence(0x56B8810, 20),
        lua_source=dict(report=str(lua_path), report_sha256=sha256(lua_path.read_bytes()).hexdigest(),
            member=lua['member'], decoded_sha256=lua['decoded_sha256']),
        native_mode_probes=mode_probes, native_reply_probes=reply_probes,
        confirmed=[
            '36DAE10的kind3分支把0xA8字节编辑动作按土地分组；36DBC50发送71B9。单地最多64条cube，总土地上限11。',
            'base brush desired1 -> internal0 -> bCube_type1；desired2 -> internal1 -> bCube_type2；desired0按previous1产生internal2，否则internal3，两者wire均0。不要把wire0等同于无操作。',
            '2E31480的internal0调用2E300D0标记水体格并写入样式；internal2调用2E30010清位及清除水体样式。2E2DCE0的base brush输出z=0，不能据此限制整个原协议的z。',
            '2E31C00从待更新边界集合生成差量；bOp_type2删除旧RID，1新建并填模板/临时RID/变换，替换含先删后建。',
            '2E32490发送独立的71B9修复请求；2E324F0置iLand_cnt1及首行iFix_dirty1。其零土地/操作/版本字段的服务端上下文仍未解决。',
            '原71BA回执是iRet、iLand_cnt，最多11行；每行iOpid/iServer_opid/ullLand_rid/wPool_count/8字节pool数组/iMapping_count/12字节iClient_idx+ullBorder_rid映射。单地pool上限50、mapping上限256。',
            '71BA原处理器只在land count大于0时，按iRet非零回滚water preview或成功清理编辑状态；错误回复不能只发零行，否则原处理器不回滚。',
            '2E329F0按x/y读取pool样式种子，将wType255替换成1，再传播到四向连通的0xFF水体格；该导入器未使用wId。',
            'MergeConfig.lua明确水底1054/1063分别对应style1/2；边界style1仅1055/1056/1062/1057/1058，style2仅1064/1065/1070/1066/1067。',
            '泳池bitmap为47x47的277字节，wire位索引x*47+y；内部样式byte grid为y*47+x。'],
        voxel_dimensions=dict(width=47, height=47, depth=15, cells=47*47*15,
            packed_bytes=(47*47*15+7)//8, pool_style_cells=47*47),
        remaining=[
            'wId在其他消费者中的完整用途、pool分裂/合并/编号规则及完整材料结算仍待确认。原表1054/1063均bUncountable=TRUE，解锁主体与非水体规则不能由此推断。',
            '不得把独立修复发送器中的零字段猜作土地别名或版本绕过。',
            '本报告保存历史指令与当前PE各自hash，不证明实时字节等价，不启动原客户端。'])
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), windows=len(windows), assertions=len(checks),
        mode_probes=len(mode_probes), reply_probes=len(reply_probes)), ensure_ascii=False))
