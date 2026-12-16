"""核对自动融合的附着底板、局部网格和邻接掩码，保留尚未恢复的条件。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static import current_listen_static as native
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence)


if __name__ == '__main__':
    functions = [function_evidence(address) for address in (
        0x2E201F0, 0x2E20280, 0x2E20410, 0x2E20990, 0x2E20F20,
        0x2E220C0, 0x2E223C0, 0x2E22990, 0x2E25380, 0x2E33C30)]
    instructions = {row['address']: row['asm'] for f in functions for row in f['instructions']}
    checks = {
        '0x2e2042d': 'call 0x2e20990',
        '0x2e2048b': 'call 0x2e204c0',
        '0x2e20f7a': 'call 0x2e20280',
        '0x2e20fb1': 'call 0x2e21000',
        '0x2e209ce': 'mov edi, 1',
        '0x2e209e9': 'mov dword ptr [rbp - 0x79], 0x80',
        '0x2e209f9': 'mov dword ptr [rbp - 0x79], 4',
        '0x2e20a09': 'mov dword ptr [rbp - 0x79], 2',
        '0x2e22107': 'addss xmm0, dword ptr [rip + 0x2a0c589]',
        '0x2e22135': 'call 0x12800d0',
        '0x2e221a3': 'call 0x36dcea0',
        '0x2e221ac': 'cmp qword ptr [rsp + 0x30], rbx',
        '0x2e22469': 'call 0x2e220c0',
        '0x2e22b24': 'call 0x2e33c30',
        '0x2e253af': 'call 0x12800d0',
        '0x2e2549e': 'cmp eax, 4',
        '0x2e33c56': 'subss xmm7, dword ptr [r8 + 0xc]',
        '0x2e33c66': 'subss xmm8, dword ptr [r8 + 4]',
        '0x2e33c7b': 'subss xmm9, dword ptr [r8 + 8]',
        '0x2e33c89': 'call 0x12800d0',
        '0x2e33caf': 'divss xmm0, dword ptr [rip + 0x29fbefd]',
        '0x2e33cb7': 'call qword ptr [rip + 0x207e24b]',
        '0x2e33cda': 'mov dword ptr [rdi], eax',
        '0x2e33cdc': 'call 0x12800d0',
        '0x2e33cfb': 'divss xmm9, dword ptr [rip + 0x29fbeb0]',
        '0x2e33d08': 'call qword ptr [rip + 0x207e1fa]',
        '0x2e33d2b': 'mov dword ptr [rdi + 4], eax',
    }
    for address, expected in checks.items():
        if instructions[address] != expected:
            raise ValueError((address, expected, instructions[address]))
    constants = {}
    for address, expected in ((0x582FBB4, (50.,)), (0x582E698, (0.5,)),
            (0x5830360, (1., 0., 0., 0.)), (0x5830420, (0., 1., 0., 0.)),
            (0x5830660, (0., 0., -1., 0.))):
        data = native.PE.get_data(address-native.IB, len(expected)*4)
        actual = struct.unpack('<'+'f'*len(expected), data)
        if actual != expected:
            raise ValueError((hex(address), actual, expected))
        constants[hex(address)] = dict(source='current PE data, not retained historical memory',
            bytes=data.hex(), values=actual)
    directions = {}
    for address, expected in ((0x5330EF0, (1, 4, 16, 64)),
                               (0x5330F00, (1, 2, 4, 8, 16, 32, 64, 128))):
        data = native.PE.get_data(address-native.IB, len(expected)*4)
        actual = struct.unpack('<'+'i'*len(expected), data)
        if actual != expected:
            raise ValueError((hex(address), actual, expected))
        directions[hex(address)] = dict(source='current PE data', bytes=data.hex(), values=actual)
    intersection = current_vtable_evidence(0x56B8C38, 1)
    edge = current_vtable_evidence(0x56B8B30, 1)
    for vtable, name, entry in ((intersection, '.?AVIntersectionMerge@PlaceObjectMergeDetail@@', '0x2e20410'),
            (edge, '.?AVEdgeMerge@PlaceObjectMergeDetail@@', '0x2e20f20')):
        if vtable['complete_object_locator']['type_name'] != name or vtable['entries'] != [entry]:
            raise ValueError('current PE merger class identity mismatch')
    prior = Path(__file__).with_name('villa_water_grid_contract_20261128.json')
    lua = json.loads(prior.read_bytes())['lua']
    if sha256(lua['source'].encode('utf-8')).hexdigest() != lua['decoded_sha256']:
        raise ValueError('retained original Lua digest mismatch')
    report = dict(schema='villa-merge-grid-contract-v1', as_of='2026-12-01',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            dump_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        instruction_checks=checks, functions=functions, current_pe_constants=constants,
        current_pe_direction_arrays=directions, current_pe_vtables=[intersection, edge],
        original_lua=dict(report=str(prior), report_sha256=sha256(prior.read_bytes()).hexdigest(),
            member=lua['member'], decoded_sha256=lua['decoded_sha256']),
        observations=[
            '原Lua将墙交点和铺地边缘分为intersection/edge；当前PE RTTI分别绑定2e20410及2e20f20。',
            '保留代码2e20410经2e20990计算交点邻接；2e20f20经2e20280枚举边缘方向，再调用各自Lua映射包装器。',
            '保留代码2e220c0以物件位置Z+0.5及旋转后的向下向量查询附着根；命中根不符时读取指定根的完整姿态，根缺失明确报错。',
            '保留代码2e33c30先减附着根位置，再投影到根旋转后的X/Y基向量，各除同一地址582fbb4后经间接调用及float到int转换；该地址当前PE数据为50.0。',
            '当前PE方向数组为四向1/4/16/64及八向1/2/4/8/16/32/64/128，与原Lua枚举一致。'],
        unknowns=[
            '间接调用槽4eb1f08的历史运行时目标尚未恢复，不把它默认当作round/floor/trunc。',
            '50.0是坐标索引换算的当前PE常量，不等于所有家具的实际邻接距离；实际邻居索引偏移和允许误差尚未核定。',
            '附着网格的层/有效性条件和共建根跨界换算尚未完整恢复。',
            '全部函数分别保存historical/current PE hash和相等性；不声称保留代码等于当前PE或观察过客户端运行。'],
        implementation=dict(production_behavior_changed=False, game_client_started=False,
            official_services_contacted=False, production_role_saves_modified=False,
            next_step='Follow the merger neighbor-provider virtual slot and attached-grid validity checks; resolve historical rounding target before generating automatic merged rows.'))
    output = Path(__file__).with_name('villa_merge_grid_contract_20261201.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    reread = json.loads(output.read_bytes())
    if reread['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('producer verification failed')
    print(json.dumps(dict(report=str(output), instruction_checks=len(checks),
        functions=len(functions), grid_divisor_in_current_pe=50,
        historical_current_matches=sum(f['historical_equals_current_pe'] for f in functions),
        unknowns=reread['unknowns'][:3]), ensure_ascii=False))
