"""底层非水位的原笔刷占用消费者；仅解释离线原指令窗口。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


def occupancy_probe(x, y, *, base=False, upper=False, water=False, mode=2, z=0):
    cpu = CPU(b'')
    voxel, bitmap, styles = (OUTPUT+n for n in (0x100000, 0x110000, 0x120000))
    cpu.write(voxel+0x30, bitmap, 8)
    cpu.write(voxel+0x50, 47, 8)
    cpu.write(voxel+0x68, styles, 8)
    cpu.write(voxel+0xF8, 47, 4)
    cpu.write(voxel+0xFC, 47, 4)
    indices = [y*47+x] if base else []
    if upper:
        indices.append((14*47+y)*47+x)
    for bit in indices:
        cpu.write(bitmap+bit//8, cpu.read(bitmap+bit//8, 1) | 1 << (bit % 8), 1)
    cpu.write(styles+y*47+x, int(water), 1)
    cpu.reg.update(rcx=voxel, rdx=x, r8=y, r9=z)
    cpu.write(cpu.get('rsp')+0x28, mode, 4)
    start = 0x2E2F0C0
    modeled = []
    while True:
        site = run_window(cpu, start, {0x2E2F16D, 0x2E2F1CF, 0x2E2F111, 0x2E2F11E,
                                     0x2E2F196, 0x2E2F1AD, 0x2E2F1F7})
        if site not in (0x2E2F16D, 0x2E2F1CF):
            break
        number = cpu.get('rcx')
        quotient, remainder = divmod(number, cpu.get('edx'))
        cpu.put('rax', quotient | remainder << 32)
        modeled.append(dict(site=hex(site), number=number, divisor=8,
                            operation='protected division ABI quotient low32/remainder high32'))
        start = site+6
    result = bool(cpu.get('al'))
    expected = bool(water) if mode == 1 else bool(base) if mode == 2 else not (water or base)
    if result != expected:
        raise ValueError(('native base occupancy consumer', x, y, mode, result, expected))
    return dict(point=[x, y, z], base=base, upper=upper, water=water, mode=mode,
                result=result, instructions=cpu.steps, modeled=modeled)


if __name__ == '__main__':
    probes = [occupancy_probe(x, y, base=base, upper=upper, water=water, mode=mode, z=z)
              for x, y in ((0, 0), (3, 4), (46, 46))
              for base in (False, True) for upper in (False, True) for water in (False, True)
              for mode in (0, 1, 2) for z in (0, 14)]
    functions = [function_evidence(a) for a in (0x2E2F0C0, 0x2E2F1B0, 0x2E2DC60, 0x2E2E200)]
    output = Path(__file__).with_name('villa_base_voxel_contract_20261202.json')
    report = dict(schema='villa-base-voxel-contract-v1', as_of='2026-12-02',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
                      dump_sha256=sha256(native.DUMP).hexdigest(), map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        functions=functions, notification_apply_window=window(0x2E281EF, 0x2E28280),
        occupancy_probes=probes,
        observed=['原2e2f0c0模式0判断无水且无底层占用，模式1判断平面水，模式2读取底层位。',
                  '原2e2dc60和2e2e200的笔刷选择条件实际调用该消费者；底层位有实际编辑占用作用。',
                  '原查询2e2f1b0不使用z；高层位不改变该笔刷判断，不能称为高度几何已完成。'],
        scope=dict(offline_only=True, game_started=False, production_saves_modified=False, gpu_executed=False))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    print(json.dumps(dict(path=str(output), occupancy_probes=len(probes)), ensure_ascii=False))
