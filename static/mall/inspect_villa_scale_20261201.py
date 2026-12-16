"""保存原家具缩放配置、18字节请求、20字节回执及字节钳制指令证据。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
from static import current_listen_static as native
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence


if __name__ == '__main__':
    functions = [function_evidence(a) for a in (0x36614E0, 0x3661900, 0x36CF9A0,
        0x36CFC10, 0x36D13A0, 0x36D1510, 0x36D1680, 0x3BB22C0, 0x2E27020)]
    windows = [window(start, end) for start, end in (
        (0x3915D70, 0x3915E79), (0x3BB24F0, 0x3BB258C), (0x39157B8, 0x39157DC))]
    instructions = {row['address']: row['asm'] for f in functions+windows for row in f['instructions']}
    checks = {
        '0x36615dc': 'call 0x36d1680',
        '0x366167a': 'call 0x36d1510',
        '0x366170e': 'call 0x36d13a0',
        '0x36617e4': 'movzx esi, byte ptr [rcx + 0x38]',
        '0x36cfa84': 'cmp byte ptr [rax + 0xfc], 0',
        '0x36cfa91': 'movzx edx, byte ptr [rax + 0x105]',
        '0x36cfaa2': 'movzx ecx, byte ptr [rax + 0x104]',
        '0x36cfab1': 'mov byte ptr [rbp + 0x48], cl',
        '0x36d14a6': 'movzx edi, byte ptr [rax + 0x104]',
        '0x36d1616': 'movzx edi, byte ptr [rax + 0x105]',
        '0x3bb239d': 'mov byte ptr [r10 + 0x10], cl',
        '0x3bb23c0': 'mov byte ptr [r10 + 0x11], cl',
        '0x39157b8': 'movzx eax, byte ptr [rsi + 0x30]',
        '0x2e2702f': 'mov ecx, dword ptr [rbx + 8]',
        '0x2e27052': 'mov edx, dword ptr [rbx]',
        '0x2e2705c': 'jmp 0x36dbfb0',
    }
    for address, expected in checks.items():
        if instructions[address] != expected:
            raise ValueError((address, expected, instructions[address]))
    binding_bytes = native.PE.get_data(0x6423C50-native.IB, 32)
    binding = struct.unpack('<4Q', binding_bytes)
    if binding != (0x578B070, 0x36614E0, 0x578B088, 0x3661900):
        raise ValueError(('原AS缩放桥接表', binding))
    names = {0x578B070: 'GetFurnitureScaleConfig', 0x578B088: 'SetFurnitureScale',
             0x57B2EA0: '[bNew_scale]', 0x57B2DE8: '[bScale_negative]'}
    for address, name in names.items():
        if native.string(address) != name:
            raise ValueError((address, name, native.string(address)))
    scalable = {tid: row for tid, row in catalog.furniture().items() if row.get('bScalable') == 'TRUE'}
    groups = {}
    for tid, row in scalable.items():
        bounds = int(row['fScaleMin']), int(row['fScaleMax'])
        if not 0 < bounds[0] <= bounds[1] <= 255:
            raise ValueError(('原家具缩放范围', tid, bounds))
        groups.setdefault(bounds, []).append(tid)
    clamp_probes = []
    for (minimum, maximum), ids in sorted(groups.items()):
        for value in range(256):
            cpu = CPU(b'')
            table, selection = OUTPUT+0x1000, OUTPUT+0x2000
            cpu.write(table+0x104, maximum, 1)
            cpu.write(table+0x105, minimum, 1)
            cpu.reg.update(rax=table, rbp=selection, r13=value)
            run_window(cpu, 0x36CFA91, {0x36CFAB4})
            actual = cpu.read(selection+0x48, 1)
            if actual != min(max(value, minimum), maximum):
                raise ValueError(('原UI缩放钳制', minimum, maximum, value, actual))
            clamp_probes.append(dict(minimum=minimum, maximum=maximum, input=value, output=actual,
                                     interpreted_instructions=cpu.steps))
    packet_probes = []
    for operation, version, rid, value, negative in ((7, 9, 0x7E00000000000001, 20, 0),
            (-1, 2**31-1, 0x7E01000000000002, 50, 1), (99, 0, 1234, 255, 255)):
        body = struct.pack('>iiQBB', operation, version, rid, value, negative)
        cpu = CPU(body); cpu.reg.update(rdx=0x71B3, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        actual = struct.unpack('<iiQBB', cpu.bytes(OUTPUT, 18))
        if result != (0, len(body)) or actual != (operation, version, rid, value, negative):
            raise ValueError(('原缩放请求字段', result, actual))
        packet_probes.append(dict(mid='0x71b3', body=body.hex(), result=result,
                                  native_fields=list(actual)))
        for error in (0, -1):
            response = struct.pack('>iiiQ', operation, version, error, rid)
            cpu = CPU(response); cpu.reg.update(rdx=0x71B4, r8=STREAM)
            result = cpu.run(0x3BB73C0)
            actual = struct.unpack('<iiiQ', cpu.bytes(OUTPUT, 20))
            if result != (0, len(response)) or actual != (operation, version, error, rid):
                raise ValueError(('原缩放回执字段', result, actual))
            packet_probes.append(dict(mid='0x71b4', body=response.hex(), result=result,
                                      native_fields=list(actual)))
    source = catalog.SOURCE.with_name('villa_furniture_original_20261128.json')
    output = Path(__file__).with_name('villa_scale_contract_20261201.json')
    report = dict(schema='villa-scale-contract-v1', as_of='2026-12-01',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            dump_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        functions=functions, windows=windows, instruction_checks=checks,
        current_pe_as_bindings=dict(address='0x6423c50', bytes=binding_bytes.hex(),
            sha256=sha256(binding_bytes).hexdigest(), names={hex(a): v for a, v in names.items()}),
        furniture_catalog=dict(path=str(source), sha256=sha256(source.read_bytes()).hexdigest(),
            total=len(catalog.furniture()), scalable=len(scalable),
            groups=[dict(minimum=a, maximum=b, entity_ids=ids) for (a,b),ids in sorted(groups.items())]),
        offline_clamp_probes=clamp_probes, native_packet_probes=packet_probes,
        confirmed=[
            '原AS桥接GetFurnitureScaleConfig读取可缩放、最小值、最大值和当前字节值；SetFurnitureScale发ACCURATE_SCALE事件。',
            '原客户端36cf9a0先要求BuildingEntity+0xfc可缩放，再将UI目标字节钳制到+0x105最小和+0x104最大，写选中实体的+0x38缩放字段（hash节点+0x48）。',
            '71B3请求精确为iOpid:i32、iServer_opid:i32、ullEntity_rid:u64、bNew_scale:u8、bScale_negative:u8；18字节。',
            '71B4回执精确为iOpid:i32、iServer_opid:i32、iRet:i32、ullEntity_rid:u64；20字节。原响应处理器用+8错误及+0操作号结束该次编辑。',
            '已有MOVE_ROW的+0x30字段原名同为bScale_negative；沿用该字节字段，不与mask或缩放值混淆。'],
        implementation_choices=[
            '本地服务器对不可缩放或超出原表范围的输入返回非零通用结果-1，不将越界请求静默钳制成成功。此为服务器边界策略，不声称还原原服的精确错误号。',
            '目标RID在当前已加载、已测高且仍有权进入的地块间解析；版本、持久化、子节点变换、回执和观察者通知复用既有MOVE事务。',
            'bScale_negative按既有原协议完整字节保存；未凭名称创造新的位枚举或资产镜像规则。'],
        limits=['历史代码与当前PE独立留hash，未宣称当前游戏进程字节相同。',
                '原指令离线解释和完整包消费不是游戏画面验收；本轮没有启动客户端。',
                '本报告不把独立缩放等同于完成自动融合、池塘或边界业务。'],
        scope=dict(offline_only=True, game_client_started=False, official_services_contacted=False,
                   production_role_saves_modified=False))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    reread = json.loads(output.read_bytes())
    if reread['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('缩放报告生产脚本身份不一致')
    print(json.dumps(dict(report=str(output), instruction_checks=len(checks), scalable=len(scalable),
        bound_groups=len(groups), clamp_probes=len(clamp_probes), packet_probes=len(packet_probes)), ensure_ascii=False))
