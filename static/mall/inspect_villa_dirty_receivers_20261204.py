"""解释原回执与完整通知控制流；缓存、错误提示和渲染入口为显式边界。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_dig_protocol as dig
import housing_villa_protocol as wire
from static.mall.emulate_empty_actor import CPU, OUTPUT, STACK, STREAM
from static.mall.inspect_villa_intersection_output_20261202 import interpreted
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_entity_create_transform_20261130 import native


def probe(error, row_count):
    cpu = CPU(b'')
    cache = OUTPUT+0x100000
    cpu.write(cache+8, 77, 4)
    for offset in (0x10, 0x38):
        sentinel = cache+offset
        cpu.write(sentinel, sentinel, 8)
        cpu.write(sentinel+8, sentinel, 8)
    events = []

    def decode(packet):
        cpu.wire = packet[12:]
        cpu.write(STREAM+8, 0, 8)
        cpu.write(STREAM+16, len(cpu.wire), 8)
        cpu.reg.update(rcx=OUTPUT, rdx=int.from_bytes(packet[4:8], 'big'), r8=STREAM, rsp=STACK+0x80000)
        cpu.write(cpu.get('rsp'), 0, 8)
        assert cpu.run(0x3BB73C0) == (0, len(cpu.wire))
        cpu.reg.update(rcx=OUTPUT-4, rsp=STACK+0x80000)
        cpu.write(cpu.get('rsp'), 0, 8)

    packet = dig.reply((dig.LandResult(0, 0, 0),)*row_count, error=error)
    decode(packet)
    interpreted(cpu, 0x2E28130, {
        0x2E28146: lambda: events.append('error_prompt_boundary'),
        0x2E2814B: lambda: cpu.put('rax', cache),
        0x2E2815C: lambda: cpu.put('rax', cache),
        0x2E31782: lambda: events.append('empty_cell_tree_destroy_boundary'),
        0x2E317A4: lambda: events.append('empty_edge_tree_destroy_boundary'),
    })
    assert cpu.read(cache+8, 4) == (0 if row_count else 77)
    if row_count:
        for offset in (0x10, 0x38):
            assert cpu.read(cache+offset, 8) == cpu.read(cache+offset+8, 8) == cache+offset
            assert cpu.read(cache+offset+0x10, 8) == 0
    applied = []
    land = 0x7300000000000001
    decode(wire.building_dig_sync(land))

    def apply():
        applied.append(dict(land=cpu.get('rdx'), bitmap_bytes=cpu.get('r9'),
                            bitmap_sha256=sha256(cpu.bytes(cpu.get('r8'), cpu.get('r9'))).hexdigest()))

    interpreted(cpu, 0x2E2A8B0, {0x2E2A8C4: lambda: cpu.put('rax', OUTPUT+0x110000),
        0x2E2A90E: apply, 0x2E2A921: lambda: events.append('unexpected_dirty_send')})
    assert len(applied) == 1 and applied[0]['land'] == land and applied[0]['bitmap_bytes'] == 277
    assert 'unexpected_dirty_send' not in events
    return dict(error=error, row_count=row_count, preview_state=cpu.read(cache+8, 4),
                events=events, full_snapshot_applied_at_renderer_boundary=applied, instructions=cpu.steps)


if __name__ == '__main__':
    cases = [probe(error, count) for error in (-1, 0) for count in (0, 1)]
    report = dict(schema='villa-dirty-receivers-v1', as_of='2026-12-04', cases=cases,
        source=dict(path=str(native.DUMP_PATH), sha256=sha256(native.DUMP).hexdigest()),
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        windows=[window(a, b) for a, b in ((0x2E28130, 0x2E28172), (0x2E31760, 0x2E317CB),
                 (0x2E317D0, 0x2E31B4E), (0x2E2A8B0, 0x2E2A92C))],
        boundaries=['预览树为空；未模拟已有编辑回滚。', '错误提示、单例及完整水体渲染器调用为显式边界。',
                    '本报告验证控制流；真实缓存、网络和GPU由隔离客户端验收。'])
    output = Path(__file__).with_name('villa_dirty_receivers_20261204.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(report=str(output), cases=len(cases)), ensure_ascii=False))
