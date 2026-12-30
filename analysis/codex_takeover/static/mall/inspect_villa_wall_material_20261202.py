"""原墙体实际实体与仓库材料分流；只解释保留指令，不运行游戏。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window


def source_probe(selected):
    global_address = 0x29627AD+7+0x45828A4
    manager, table, metadata = (OUTPUT+n for n in (0x100000, 0x110000, 0x120000))
    class SourceCPU(CPU):
        def bytes(self, address, size):
            if address == global_address and size == 8:
                return manager.to_bytes(8, 'little')
            return super().bytes(address, size)
    cpu = SourceCPU(b'')
    action, source, result, flag = (OUTPUT+n for n in (0x100, 0x200, 0x300, 0x400))
    cpu.write(manager+0x1D58, table, 8)
    cpu.write(action+0x18, source, 8)
    cpu.write(source+0x10, selected, 2)
    cpu.write(source+0x14, 2, 4)
    binding = int(catalog.furniture()[selected].get('iBindEntityId', 0))
    cpu.write(metadata+4, binding, 4)
    cpu.reg.update(rcx=action, rdx=result, r8=flag)
    start = 0x2962730
    boundaries = {0x29627C2, 0x296281B, 0x296287E, 0x296286D}
    modeled = []
    while True:
        site = run_window(cpu, start, boundaries)
        if site in (0x296287E, 0x296286D):
            break
        if site == 0x29627C2:
            if (cpu.get('rcx'), cpu.get('edx')) != (table, selected):
                raise ValueError('原source查表未使用实际来源编号')
            cpu.put('rax', metadata)
            modeled.append(dict(site=hex(site), operation='original catalog row fixture', selected=selected,
                                iBindEntityId=binding))
        else:
            cpu.put('rax', 1)
            modeled.append(dict(site=hex(site), operation='one available source item fixture'))
        start = site+5
    actual = cpu.bytes(result, 6)
    expected = bytes([2])+(binding or selected).to_bytes(2, 'little')+bytes([0, 1, 0])
    if actual != expected:
        raise ValueError(('原仓库source记录不符', selected, actual.hex(), expected.hex()))
    return dict(selected=selected, binding=binding, kind=actual[0], material=int.from_bytes(actual[1:3], 'little'),
                fengshui=actual[3], count=int.from_bytes(actual[4:6], 'little'),
                native_bytes=actual.hex(), interpreted_instructions=cpu.steps, modeled=modeled)


if __name__ == '__main__':
    functions = [function_evidence(a) for a in (0x2962730, 0x29627A0, 0x29627E5, 0x274A090)]
    windows = [window(a, b) for a, b in ((0x489B060, 0x489B0CB),
        (0x2E1945A, 0x2E1946F), (0x2E195AD, 0x2E195C0),
        (0x2E17C88, 0x2E17C92), (0x2E17CF2, 0x2E17CFA),
        (0x36DB355, 0x36DB369), (0x36DB4AA, 0x36DB4C2))]
    asm = {r['address']: r['asm'] for f in functions+windows for r in f['instructions']}
    checks = {'0x489b065': 'add rcx, 4',
              '0x489b087': 'lea rdx, [rip + 0x96cff2]',
              '0x29627cc': 'mov eax, dword ptr [rax + 4]',
              '0x29627d1': 'cmovne esi, eax',
              '0x29627d7': 'mov word ptr [rbx + 1], si',
              '0x2e19464': 'call 0x2e2bf20',
              '0x2e195bb': 'call 0x2e17a60',
              '0x36db361': 'mov eax, dword ptr [r10 + 0x10]',
              '0x36db4ad': 'call 0x2962730'}
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, expected, asm[address]))
    if native.string(0x5208080) != 'iBindEntityId':
        raise ValueError('原材料绑定字段名变化')
    pairs = [(801, 808), (816, 823), (833, 840), (849, 855)]
    probes = [source_probe(tid) for pair in pairs for tid in pair]
    output = Path(__file__).with_name('villa_wall_material_contract_20261202.json')
    report = dict(schema='villa-wall-material-contract-v1', as_of='2026-12-02',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
                      dump_sha256=sha256(native.DUMP).hexdigest(), map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        instruction_checks=checks, functions=functions, windows=windows, source_probes=probes,
        observed=['原iBindEntityId注册到资源记录+4；原仓库source打包优先以该字段替换来源编号。',
                  '原刷子GetRealTid结果进入动作实体template；发送器独立从动作source构造材料记录。',
                  '四组墙体的斜向实体与基本墙材料不同；source数量1，仓库来源风水0。'],
        limits=['元数据行和仓库可用数是明确标出的fixture；原查表容器与库存管理器未执行。',
                '本报告不恢复自动邻接融合规则，不证明画面效果。'],
        scope=dict(offline_only=True, game_started=False, production_saves_modified=False, network_send_executed=False))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(report=str(output), probes=len(probes), materials=[p['material'] for p in probes]), ensure_ascii=False))
