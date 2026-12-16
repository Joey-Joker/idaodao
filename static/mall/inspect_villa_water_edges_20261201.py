"""离线核对水池EdgeMerge入口、四邻格掩码及原Lua包边表。"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
import housing_villa_water as water
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)


class NativeBoundary(Exception):
    pass


def native_mask(style, x, y, neighbors):
    cpu = interpreter.CPU(b'')
    voxel = interpreter.OUTPUT+0x100000
    grid, context, result = voxel+0x1000, voxel+0x2000, voxel+0x2100
    cpu.write(voxel, 0x56B88B8, 8)
    cpu.write(voxel+0x68, grid, 8)
    cpu.write(voxel+0xF8, 47, 4)
    cpu.write(voxel+0xFC, 47, 4)
    cpu.write(voxel+0xA8, 0x56B8B30, 8)
    cpu.write(voxel+0xB0, voxel, 8)
    cpu.write(context, 0x56B88D0, 8)
    cpu.write(context+8, style, 4)
    cpu.write(context+12, y*47+x, 4)
    cpu.write(grid+y*47+x, style, 1)
    for (dx, dy), near in zip(((1, 0), (0, 1), (-1, 0), (0, -1)), neighbors):
        if 0 <= x+dx < 47 and 0 <= y+dy < 47:
            cpu.write(grid+(y+dy)*47+x+dx, near, 1)
    cpu.reg.update(rcx=voxel+0xA8, rdx=context, r8=result)
    boundaries = {0x2E3039D, 0x2E30447, 0x2E31235, 0x2E31263, 0x2E21000}
    original = interpreter.instruction
    def instruction(address):
        if address in boundaries:
            raise NativeBoundary(address)
        return original(address)
    interpreter.instruction = instruction
    start, imports = 0x2E20F20, []
    try:
        while True:
            try:
                answer, _ = cpu.run(start)
                if answer & 0xFF:
                    raise ValueError(('unexpected EdgeMerge return', answer))
                return 0, cpu.steps, imports
            except NativeBoundary as boundary:
                address = boundary.args[0]
                if address == 0x2E21000:
                    if cpu.get('edx') != style:
                        raise ValueError('EdgeMerge传给Lua的样式变化')
                    return cpu.get('r8d'), cpu.steps, imports
                if address == 0x2E3039D:
                    # 外部保护槽没有可解释函数体；只建模其调用点要求的商/余数ABI。
                    numerator, denominator = cpu.get('ecx'), cpu.get('edx')
                    q, r = divmod(numerator, denominator)
                    cpu.put('rax', q | r << 32)
                    imports.append(dict(site=hex(address), numerator=numerator, divisor=denominator))
                    start = 0x2E303A3
                elif address == 0x2E30447:
                    cpu.put('rax', voxel+0x3000)
                    start = 0x2E3044C
                elif address == 0x2E31235:
                    cpu.put('rax', voxel+0x3100)
                    start = 0x2E3123A
                else:
                    # 目前本地模型没有相接公摊水格；空邻地注册表返回空指针。
                    cpu.put('rax', 0)
                    start = 0x2E31268
    finally:
        interpreter.instruction = original


if __name__ == '__main__':
    lua_path = Path(__file__).with_name('villa_water_grid_contract_20261128.json')
    record = json.loads(lua_path.read_bytes())['lua']
    lua = record['source']
    if sha256(lua.encode('utf8')).hexdigest() != record['decoded_sha256']:
        raise ValueError('原MergeConfig Lua内容散列变化')
    merged = lua.split('edgeMergedConfig =', 1)[1].split('edgeTypeConfig', 1)[0]
    templates = {}
    for style, block in re.findall(r'\[(\d+)\]\s*=\s*\{([^{}]*)\}', merged):
        if int(style) in (1, 2):
            templates[int(style)] = dict((int(k), int(v)) for k, v in
                re.findall(r'\[(\d+)\]\s*=\s*(\d+)', block))
    config = lua.split('edgeTypeConfig =', 1)[1].split('function GetIntersectionMergedTypeId', 1)[0]
    bits = dict(NeighborRight=1, NeighborUp=4, NeighborLeft=16, NeighborDown=64)
    shapes = {}
    for expression, block in re.findall(r'\[([^\]]+)\]\s*=\s*\{([^{}]*)\}', config):
        mask = sum(bits[name.strip()] for name in expression.split('+'))
        shapes[mask] = dict(rotation=int(re.search(r'rotation\s*=\s*(\d+)', block)[1]),
                            group=int(re.search(r'edgeTypeGroup\s*=\s*(\d+)', block)[1]))
    if len(shapes) != 15 or set(templates) != {1, 2}:
        raise ValueError('原四邻格边界表不完整')
    tables = [current_vtable_evidence(a, count) for a, count in (
        (0x56B8B30, 1), (0x56B88D0, 5), (0x56B88B8, 2), (0x56B8028, 5))]
    if [t['entries'][0] for t in tables[:1]] != ['0x2e20f20']:
        raise ValueError('EdgeMerge虚函数入口变化')
    if tables[0]['complete_object_locator']['type_name'] != '.?AVEdgeMerge@PlaceObjectMergeDetail@@':
        raise ValueError('原水体EdgeMerge类型变化')
    directions = struct.unpack('<4i', native.rd(0x5330EF0, 16))
    if directions != (1, 4, 16, 64):
        raise ValueError(('原EdgeMerge枚举方向变化', directions))
    constants = {hex(a): list(struct.unpack('<'+'f'*(n//4), native.rd(a, n)))
        for a, n in ((0x582F064, 4), (0x582FC9C, 4), (0x58305D0, 16),
                     (0x582E698, 4), (0x5830F40, 16))}
    if constants != {'0x582f064': [3.1415927410125732], '0x582fc9c': [180.],
            '0x58305d0': [0., 0., 1., 0.], '0x582e698': [.5], '0x5830f40': [0., 0., 0., 1.]}:
        raise ValueError(('原旋转常量变化', constants))
    functions = [function_evidence(a) for a in (0x2E20F20, 0x2E20280, 0x2E54670,
        0x2E21000, 0x2E31140, 0x2E31080, 0x2E30130, 0x2E30520, 0x10E1590)]
    windows = [window(a, b) for a, b in ((0x2E2EC83, 0x2E2EC9F),
        (0x2E2FA8A, 0x2E2FBC7), (0x2E30360, 0x2E3051C),
        (0x2E214D0, 0x2E21555), (0x70F750, 0x70F754), (0x2E26A40, 0x2E26A45),
        (0xFA5750, 0xFA57B7))]
    asm = {r['address']: r['asm'] for f in functions+windows for r in f['instructions']}
    checks = {
        '0x2e2ec8a': 'mov qword ptr [rsi + 0xa8], rax',
        '0x2e2ec91': 'mov qword ptr [rsi + 0xb0], rsi',
        '0x2e2fac5': 'mov dword ptr [rsp + 0x68], eax',
        '0x2e2fac9': 'mov dword ptr [rsp + 0x6c], r14d',
        '0x2e2faec': 'call qword ptr [rax]',
        '0x2e20f8f': 'call qword ptr [rax + 0x10]',
        '0x2e20fb1': 'call 0x2e21000',
        '0x2e54691': 'call qword ptr [rax + 8]',
        '0x2e54696': 'jne 0x2e5469e',
        '0x2e5469c': 'or dword ptr [rax], edi',
        '0x2e3041b': 'cmp ecx, eax',
        '0x2e3041f': 'mov al, 1',
        '0x2e30494': 'call 0x2e31140',
        '0x2e3049d': 'xor al, al',
        '0x2e304fa': 'cmp eax, esi',
        '0x2e304fc': 'sete al',
        '0x2e301c0': 'call 0x2e30520',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, asm[address], expected))
    names = {0x56B58C0: 'Logic.GamePlay.Villa.MergeConfig.GetEdgeMergedTypeId',
             0x2E21534+0x2894354: 'Logic.GamePlay.Villa.MergeConfig.GetCornerTypeId'}
    for a, expected in names.items():
        if native.string(a) != expected:
            raise ValueError(('edge/corner Lua entry', hex(a), native.string(a)))
    probes = []
    land = next(iter(catalog.local_lands()))
    attributes = catalog.lands()[catalog.local_lands()[land][2]]
    rotations = {0: (0., 1.), 90: (2**-.5, 2**-.5), 180: (1., 0.), 270: (2**-.5, -(2**-.5))}
    for style in (1, 2):
        for x, y in ((23, 23), (0, 0), (46, 0), (0, 46), (46, 46), (0, 23), (46, 23), (23, 0), (23, 46)):
            for neighbors in product((0, 1, 2), repeat=4):
                expected = sum(bit for (dx, dy), bit, near in zip(
                    ((1, 0), (0, 1), (-1, 0), (0, -1)), (1, 4, 16, 64), neighbors)
                    if not (0 <= x+dx < 47 and 0 <= y+dy < 47) or near != style)
                got, steps, imports = native_mask(style, x, y, neighbors)
                if got != expected:
                    raise ValueError(('native water edge mask', style, x, y, neighbors, got, expected))
                cells = {(x, y): style}
                for (dx, dy), near in zip(((1, 0), (0, 1), (-1, 0), (0, -1)), neighbors):
                    if near and 0 <= x+dx < 47 and 0 <= y+dy < 47:
                        cells[x+dx, y+dy] = near
                generated = water.boundary_shapes(cells, land, 50117.375).get(y*47+x)
                if got:
                    config = shapes[got]
                    expected_shape = (templates[style][config['group']],
                        int(attributes['iPosX'])+x*400+200, int(attributes['iPosY'])+y*400+200,
                        50117.375, 0., 0., *rotations[config['rotation']])
                    if generated[:6] != expected_shape[:6] or any(
                            abs(a-b) > 1e-12 for a, b in zip(generated[6:], expected_shape[6:])):
                        raise ValueError(('production edge differs from native mask/Lua', generated, expected_shape))
                elif generated is not None:
                    raise ValueError('production generated interior edge with native mask zero')
                probes.append(dict(style=style, xy=[x, y], neighbors=neighbors, mask=got,
                    interpreted_instructions=steps, modeled_div_calls=len(imports), production_shape_matches=True))
    output = Path(__file__).with_name('villa_water_edges_contract_20261201.json')
    report = dict(schema='villa-water-edges-contract-v1', as_of='2026-12-01',
        scope=dict(offline_only=True, game_started=False, production_role_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        vtables=tables, functions=functions, windows=windows, instruction_checks=checks,
        original_lua=dict(path=str(lua_path), sha256=sha256(lua_path.read_bytes()).hexdigest(),
            decoded_sha256=record['decoded_sha256'], edge_templates=templates, edge_shapes=shapes),
        native_mask_probes=probes, direction_constants=directions, rotation_constants=constants,
        protected_slots=[dict(address=hex(a), pointer=hex(struct.unpack('<Q', native.PE.get_data(a-native.IB, 8))[0]),
            source='current protected PE metadata; not a resolved callable import') for a in (0x4EB1F08, 0x4EB25A0)],
        production_water_sha256=sha256(Path(water.__file__).read_bytes()).hexdigest(),
        observations=[
            '水体渲染对象+a8的EdgeMerge首虚函数2e20f20调用GetEdgeMergedTypeId；2e214d0是独立GetCornerTypeId路径。',
            'EdgeMerge枚举方向1/4/16/64，邻居不同样式或缺失才累加；2e31080并非该EdgeMerge使用的相同样式谓词。',
            '原Lua给出15种非零掩码、两样式各5种模板和旋转；掩码0不生成池边。',
            '2e30520将角度乘pi/180，绕(0,0,1)轴旋转；fa5750初始四元数为(0,0,0,1)。',
        ],
        limitations=[
            '原指令解释保留边界计算、遍历、谓词和格子寻址；在2e21000前停下，Lua表直接来自原资源，不声称执行Lua虚拟机。',
            '4eb25a0保护槽仍没有可用原函数体，探针在唯一调用点显式建模商/余数ABI；未反汇编其元数据指针。',
            'singleton显式给隔离上下文；公摊/邻地注册表为空。跨地相接网格及公摊水体语义未由这些探针证明。',
            '历史解密代码与当前PE分别留hash；不宣称当前客户端运行或实时字节等价。',
        ], producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), instruction_checks=len(checks), native_mask_probes=len(probes)), ensure_ascii=False))
