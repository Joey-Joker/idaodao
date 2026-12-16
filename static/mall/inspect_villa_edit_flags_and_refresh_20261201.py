"""离线保存融合mask位、建造信息刷新及池塘批量请求的原生证据。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static import current_listen_static as native
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from housing_placement_protocol import MOVE_ROW
import housing_villa_protocol as wire


class WindowBoundary(Exception):
    pass


def run_window(cpu, start, boundaries):
    original = interpreter.instruction
    def instruction(address):
        if address in boundaries:
            raise WindowBoundary(address)
        return original(address)
    interpreter.instruction = instruction
    try:
        cpu.run(start)
    except WindowBoundary as boundary:
        return boundary.args[0]
    finally:
        interpreter.instruction = original
    raise ValueError('原指令窗口未到指定边界')


if __name__ == '__main__':
    windows = [window(start, end) for start, end in (
        (0x36D8668, 0x36D8694), (0x36D0D9C, 0x36D0DB8),
        (0x2E239AF, 0x2E239C3), (0x3BB7A4F, 0x3BB7A9F),
        (0x38F24D0, 0x38F2540), (0x38F2540, 0x38F2579),
        (0x3BB23E0, 0x3BB24E6), (0x3BB3B10, 0x3BB3E74),
        (0x3914250, 0x3914324), (0x3BB7B8F, 0x3BB7BDF),
        (0x3BB37E0, 0x3BB3B10), (0x3BB3F20, 0x3BB3FF5))]
    functions = [function_evidence(a) for a in (0x36CD810, 0x36CE3B0,
        0x36CF190, 0x36CF450, 0x36D3920)]
    asm = {row['address']: row['asm'] for item in windows+functions for row in item['instructions']}
    checks = {
        '0x36d8668': 'movzx eax, byte ptr [rdi + 0x2c]',
        '0x36d866e': 'mov byte ptr [rbx + 0x60], al',
        '0x36d8675': 'shr al, 1',
        '0x36d8679': 'mov byte ptr [rbx + 0x61], al',
        '0x36d8680': 'shr al, 2',
        '0x36d8685': 'mov byte ptr [rbx + 0x63], al',
        '0x36d868c': 'shr al, 3',
        '0x36d8691': 'mov byte ptr [rbx + 0x62], al',
        '0x36d0d9c': 'movzx eax, byte ptr [rsi + 0x60]',
        '0x36d0da0': 'mov byte ptr [rbx + 0x68], al',
        '0x36d0da3': 'movzx eax, byte ptr [rsi + 0x61]',
        '0x36d0da7': 'mov byte ptr [rbx + 0x69], al',
        '0x2e239af': 'cmp byte ptr [rdx + 0x68], r13b',
        '0x2e239b9': 'cmp byte ptr [rdx + 0x69], r13b',
        '0x36cd981': 'mov byte ptr [rcx + 0x60], 1',
        '0x36ce8eb': 'mov byte ptr [rdi + 0x60], al',
        '0x36ce8f5': 'mov byte ptr [rdi + 0x61], bl',
        '0x36cf1fc': 'mov byte ptr [r9 + 0x61], 0',
        '0x36cf7de': 'mov byte ptr [rbx + 0x61], r15b',
        '0x36cf7e2': 'mov byte ptr [rbx + 0x60], r12b',
        '0x36cf843': 'mov byte ptr [rbx + 0x61], 1',
        '0x36d3ab5': 'mov byte ptr [rsi + 0x60], 1',
        '0x3bb7a95': 'call 0x38f2540',
        '0x3bb397d': 'cmp eax, 0x40',
        '0x3bb3a84': 'cmp eax, 0x100',
        '0x3bb3f99': 'cmp eax, 0xb',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, expected, asm[address]))
    labels = {0x57AFC18: '[iReserved]', 0x57E2FB0: '[stVilla_building_info_query]',
        0x57B2EA0: '[bNew_scale]', 0x57B2DE8: '[bScale_negative]',
        0x57B2FEC: '[wId]', 0x57B2FF8: '[wType]',
        0x57E30C0: '[bCube_type]', 0x57E3100: '[iBorder_count]',
        0x57E2DB8: '[stBuilding_dig_req]', 0x57E2DD0: '[stBuilding_dig_rsp]'}
    for address, expected in labels.items():
        if native.string(address) != expected:
            raise ValueError((hex(address), expected, native.string(address)))
    CPU, OUTPUT, STREAM = interpreter.CPU, interpreter.OUTPUT, interpreter.STREAM
    mask_probes = []
    for mask in range(256):
        payload = (struct.pack('>ii', 7, 1)
            + MOVE_ROW.pack(0x7E00000000000001, 86400., 316800., 50117.375,
                            0., 0., 0., 1., 0x7300000000000001, mask, 10, 0, 0, bytes(4))
            + struct.pack('>iBQi', 0, 1, 0x7300000000000001, 9))
        cpu = CPU(payload)
        cpu.reg.update(rdx=0x71AF, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        if result != (0, len(payload)) or cpu.read(OUTPUT+8+0x2C, 1) != mask:
            raise ValueError(('原移动包mask偏移', mask, result))
        editor, action = OUTPUT+0x100000, OUTPUT+0x110000
        cpu.reg.update(rdi=OUTPUT+8, rbx=editor)
        run_window(cpu, 0x36D8668, {0x36D8694})
        cpu.reg.update(rsi=editor, rbx=action)
        run_window(cpu, 0x36D0D9C, {0x36D0DB8})
        expected = [mask & 1, (mask >> 1) & 1, (mask >> 3) & 1, (mask >> 2) & 1]
        flags = list(cpu.bytes(editor+0x60, 4))
        if flags != expected or list(cpu.bytes(action+0x68, 4)) != expected:
            raise ValueError(('原融合动作标志拷贝', mask, flags))
        cpu.reg.update(rdx=action, r13=0)
        boundary = run_window(cpu, 0x2E239AF, {0x2E239C3, 0x2E23B89})
        eligible = boundary == 0x2E239C3
        if eligible != (mask & 3 == 3):
            raise ValueError(('原融合标志门槛', mask, hex(boundary)))
        mask_probes.append(dict(mask=mask, flags=flags, passes_two_flag_gate=eligible,
            packet_full_consumption=True, interpreted_instructions=cpu.steps))
    query_probes = []
    for reserved in (0, 7, -1, -2**31, 2**31-1):
        payload = struct.pack('>i', reserved)
        cpu = CPU(payload)
        cpu.reg.update(rdx=wire.BUILDING_QUERY, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        if result != (0, 4) or cpu.read(OUTPUT, 4) != reserved & 0xFFFFFFFF:
            raise ValueError(('原刷新查询保留字段', reserved, result))
        query_probes.append(dict(reserved=reserved, result=result))
    geometry_probes = []
    for cube_count, pool_count, border_count in ((1, 1, 1), (64, 50, 256), (65, 0, 0),
                                                 (0, 51, 0), (0, 0, 257)):
        border = struct.pack('>iQi7fB', 11, 0, 102, 86400., 316800., 50117.375, 0., 0., 0., 1., 1)
        payload = (struct.pack('>iQiiiBi', 1, 0x7300000000000001, 5, 7, 9, 2, cube_count)
                   + bytes((3, 4, 0, 2))*cube_count
                   + struct.pack('>H', pool_count)+struct.pack('>4H', 7, 3, 3, 4)*pool_count
                   + struct.pack('>i', border_count)+border*border_count)
        cpu = CPU(payload)
        cpu.reg.update(rdx=0x71B9, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        valid = cube_count <= 64 and pool_count <= 50 and border_count <= 256
        if valid and result != (0, len(payload)) or not valid and result[0] == 0:
            raise ValueError(('原池塘边界请求容量', cube_count, pool_count, border_count, result))
        geometry_probes.append(dict(cubes=cube_count, pools=pool_count, borders=border_count,
                                    body_bytes=len(payload), result=result))
    output = Path(__file__).with_name('villa_edit_flags_and_refresh_contract_20261201.json')
    report = dict(schema='villa-edit-flags-and-refresh-contract-v1', as_of='2026-12-01',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            dump_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=windows, functions=functions, instruction_checks=checks,
        labels={hex(a): v for a, v in labels.items()}, offline_mask_probes=mask_probes,
        native_query_probes=query_probes, native_geometry_probes=geometry_probes,
        confirmed=[
            '网络MOVE_ROW+0x2c的mask低两位经编辑实体+0x60/+0x61进入融合动作+0x68/+0x69；两位同时为1才通过该必要门槛。后端不需要另造两个持久标志。',
            'mask另外两位2/3分别进入编辑实体+0x63/+0x62；scale是独立字段，不能把底板scale=10误记为mask=0xA。',
            '71B5只有iReserved:int32；71B6应用路径已在原建筑/水池字段报告记录。当前修复接通刷新，不强制保留字段为0。',
            '71B3实际是家具缩放，字段为iOpid/iServer_opid/ullEntity_rid/bNew_scale/bScale_negative；不是水池编辑。',
            '71B9是至多11块土地的批量建造编辑；每地含iFix_dirty/iOpid/iServer_opid、bCube_type与至多64条4字节cube、至多50条8字节pool和至多256条45字节border。',
            'cube字段为四个byte：x/y/z/bPool_type；pool字段为四个u16：wId/wType/x/y；不是同一种坐标记录。',
            '已有后端可接收、保存并转发客户端生成的merged结果；完整服务端自动生成规则与池塘/边界事务仍未完成。'],
        unknowns=[
            '低两位是必要融合门槛，不足以替代附着平面、网格取整和邻居查找；完整融合生成仍需其余几何证据。',
            '位置与旋转生产函数的完整语义仍需核对，不为mask标志提前命名。',
            'bCube_type/bPool_type/wId/wType以及边界操作的完整业务语义和材料规则尚未确证，未将探针样例应用到真实土地。',
            '历史解密指令与当前PE数据各自留hash；CPU解释探针不是新回归单元测试，也不是客户端画面验收。'],
        scope=dict(offline_only=True, game_client_started=False, official_services_contacted=False,
                   production_role_saves_modified=False))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    reread = json.loads(output.read_bytes())
    if reread['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('报告生产脚本身份不一致')
    print(json.dumps(dict(report=str(output), instruction_checks=len(checks),
        mask_probes=len(mask_probes), query_probes=len(query_probes),
        geometry_probes=len(geometry_probes)), ensure_ascii=False))
