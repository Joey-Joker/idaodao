"""旋转附着帧下的原完整动作；物理命中与输入姿态明确作为离线夹具。"""
from copy import deepcopy
from hashlib import sha256
import json
from math import cos, pi, sin, sqrt
from pathlib import Path
import struct

import housing_villa_placement as placement
from static.mall import inspect_villa_diagonal_sequence_20261203 as previous
from static.mall.inspect_villa_attachment_frame_20261202 import f32, put_bytes


HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_rotated_root_sequence_contract_20261203.json'
ROTATIONS = {'yaw90': (0., 0., sqrt(.5), sqrt(.5)),
             'tilt90': (sqrt(.5), 0., 0., sqrt(.5)),
             'axis_cycle': (.5, .5, .5, .5)}
add = previous.add


class RotatedRootSession(previous.DiagonalSession):
    def __init__(self, *, rotation, root=add.ROOT, family=801, height=50117.375):
        self.rotated = False
        self.frame_rotation = tuple(map(f32, rotation))
        self.frame_origin = (1000., 2000., height-200.)
        self.source_rotation = tuple(map(f32, placement._rotation_product(
            self.frame_rotation, previous.ROTATION)))
        self.physics_events = []
        super().__init__(root=root, family=family, height=height)

    def physics(self):
        cpu = self.cpu
        parameters = struct.unpack('<6f', cpu.bytes(cpu.get('rdx'), 24))
        direction = placement._rotate(self.source_rotation, (0., 0., -1.))
        if cpu.get('r8d') != 1 or any(abs(a-b) > .000003 for a, b in zip(parameters[3:], direction)):
            raise ValueError('native rotated-root ray direction or query flag differs')
        self.physics_events.append(dict(origin=parameters[:3], direction=parameters[3:],
            root=self.root, plane=2, hit_position=self.frame_origin, hit_rotation=self.frame_rotation))
        target = cpu.get('r9')
        cpu.write(target, self.root, 8)
        cpu.write(target+0x10, 2, 4)
        put_bytes(cpu, target+0x14, struct.pack('<7f', *self.frame_origin, *self.frame_rotation))
        cpu.put('eax', 1)

    def add_diagonal(self):
        self.rotated = True
        self.fixtures[0x2E221A3] = self.physics
        execute = add.interpreted
        actual_inputs = []
        def prepare(cpu, start, fixtures):
            if start == 0x2E26110:
                begin, end = (cpu.read(self.vector+x, 8) for x in (0, 8))
                if end-begin != 3*0xA8:
                    raise ValueError('rotated Add requires three explicit input rows')
                for index, at in enumerate(range(begin, end, 0xA8)):
                    raw = bytearray(cpu.bytes(at, 0xA8))
                    local = (100.+100.*index, -150.+100.*index, 200.)
                    offset = placement._rotate(self.frame_rotation, local)
                    position = tuple(f32(a+b) for a, b in zip(self.frame_origin, offset))
                    struct.pack_into('<3f', raw, 0x34, *position)
                    struct.pack_into('<4f', raw, 0x44, *self.source_rotation)
                    put_bytes(cpu, at, raw)
                    actual_inputs.append(raw.hex())
            return execute(cpu, start, fixtures)
        add.interpreted = prepare
        try:
            super().add_diagonal()
        finally:
            add.interpreted = execute
        phase = self.phases[-1]
        phase.update(name='add_rotated_root', input_bytes=actual_inputs,
                     physics=deepcopy(self.physics_events))

    def scene_summary(self):
        rows = super().scene_summary()
        for row in rows:
            raw = self.scene[row['rid']]
            row.update(source_rotation=struct.unpack_from('<4f', raw, 0x3C),
                       parent=struct.unpack_from('<Q', raw, 0x20)[0])
        return rows

    def apply(self, actions):
        if not self.rotated:
            return super().apply(actions)
        for row in actions:
            rid, kind = row['rid'], row['kind']
            if kind == 2:
                del self.scene[rid]
            elif kind in (0, 1):
                self.scene[rid] = bytes.fromhex(row['bytes'])[8:0x78]
            elif kind == 4:
                raw = bytearray(self.scene[rid])
                struct.pack_into('<i4f', raw, 0x4C, row['template'], *row['quaternion'])
                self.scene[rid] = bytes(raw)
            else:
                raise ValueError(('unexpected rotated-root action kind', kind))
        axes = [placement._rotate(self.frame_rotation, axis)
                for axis in ((1., 0., 0.), (0., 1., 0.))]
        grid = {}
        for rid, raw in self.scene.items():
            if (struct.unpack_from('<Q', raw)[0] != rid
                    or struct.unpack_from('<i', raw, 8)[0] != self.input_tid
                    or struct.unpack_from('<Q', raw, 0x20)[0] != self.root
                    or struct.unpack_from('<4f', raw, 0x3C) != self.source_rotation
                    or raw[0x60:0x62] != bytes((1, 1))):
                raise ValueError('rotated-root scene changed a source invariant')
            point = struct.unpack_from('<3f', raw, 0x2C)
            displacement = tuple(a-b for a, b in zip(point, self.frame_origin))
            grid[rid] = tuple(int(add.mathematics.APIS['roundf'](
                sum(a*b for a, b in zip(displacement, axis))/50.)) for axis in axes)
        for rid, raw in self.scene.items():
            x, y = grid[rid]
            neighbors = {(int((ox-x)/2), int((oy-y)/2)): 1
                         for other, (ox, oy) in grid.items() if other != rid
                         and (ox-x) % 2 == 0 and (oy-y) % 2 == 0}
            shape = add.intersection_reference(1, neighbors)
            wanted = 0
            if shape in add.SHAPES:
                group, degrees = add.SHAPES[shape]
                wanted = add.VARIANTS[self.family][group]
                relative = struct.unpack_from('<4f', raw, 0x50)
                actual = placement._rotation_product(self.source_rotation, relative)
                expected = placement._rotation_product(self.frame_rotation,
                    (0., 0., sin(degrees*pi/360), cos(degrees*pi/360)))
                error = min(max(abs(a-b) for a, b in zip(actual, expected)),
                            max(abs(a+b) for a, b in zip(actual, expected)))
                if error > .000006:
                    raise ValueError(('rotated-root effective merge pose differs', rid, actual, expected))
            if struct.unpack_from('<i', raw, 0x4C)[0] != wanted:
                raise ValueError(('rotated-root Lua-grid result differs', rid, shape, wanted))


def probe(scenario='shift_cycle', *, rotation='tilt90', root=add.ROOT, family=801):
    session = RotatedRootSession(rotation=ROTATIONS[rotation], root=root, family=family)
    for index, (kind, ids, move_x) in enumerate(previous.previous.SCENARIOS[scenario], 1):
        before = len(session.physics_events)
        phase = session.run(kind, tuple(add.RID+i for i in ids), move_x=move_x,
                            name=f'{scenario}_{index}')
        phase['physics'] = deepcopy(session.physics_events[before:])
    if session.scene:
        raise ValueError('rotated-root sequence left unrecycled furniture')
    return dict(scenario=scenario, rotation=rotation, frame_rotation=session.frame_rotation,
        frame_origin=session.frame_origin, source_rotation=session.source_rotation, root=root,
        family=family, input_tid=session.input_tid, same_cpu_and_controller=True,
        setup_phases=session.setup_phases, phases=session.phases, final_scene=[])


def main():
    decoder, rows, adapter = add.interpreter.instruction, add.world.ROWS, add.interpreted
    sources = {str(Path(m.__file__).resolve()) for m in (previous, previous.previous, add,
                placement, add.mathematics, add.world, add.interpreter)} | {str(Path(__file__).resolve())}
    before = {p: sha256(Path(p).read_bytes()).hexdigest() for p in sorted(sources)}
    cases = [probe(scenario, rotation=rotation) for rotation in ROTATIONS
             for scenario in ('shift_cycle', 'delete_middle')]
    restored = (add.interpreter.instruction is decoder and add.world.ROWS is rows
                and add.interpreted is adapter)
    after = {p: sha256(Path(p).read_bytes()).hexdigest() for p in sorted(sources)}
    if not restored or before != after:
        raise ValueError('rotated-root probe changed a source or shared adapter')
    report = dict(schema='villa-rotated-root-sequence-contract-v1', as_of='2026-12-03',
        goal_status='active', sources=[dict(path=p, sha256=h) for p, h in after.items()],
        identity=dict(exe=str(add.native.EXE_PATH),
            exe_sha256=sha256(add.native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(add.native.DUMP_PATH), historical_dump_sha256=sha256(add.native.DUMP).hexdigest(),
            map_sha256=sha256(add.native.MAP_PATH.read_bytes()).hexdigest()),
        source_contracts=[dict(path=str(HERE/name), sha256=sha256((HERE/name).read_bytes()).hexdigest())
            for name in ('villa_diagonal_sequence_contract_20261203.json',
                         'villa_math_binding_contract_20261202.json')],
        cases=cases, dispatcher_count=sum(len(c['phases']) for c in cases),
        setup_dispatcher_count=sum(len(c['setup_phases']) for c in cases),
        adapters_restored=restored, sources_stable=True,
        boundaries=['历史原指令解释执行，输入向量、同根plane2物理命中及根姿态为明确夹具。',
                    '资源/Lua、根查询、线程、分配器及跨版本CRT绑定沿用既有边界。',
                    '轴向Add/Delete只作空控制器准备，另列次数；最终动作与分配析构逐步核验。',
                    '不是当前客户端鼠标、真实碰撞、跨根重映射或GPU画面验收。'],
        scope=dict(production_changed=False, game_started=False, production_role_saves_modified=False))
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('rotated-root report readback differs')
    print(json.dumps(dict(path=str(REPORT), cases=len(cases), dispatchers=report['dispatcher_count'],
                         setup_dispatchers=report['setup_dispatcher_count']), ensure_ascii=False))


if __name__ == '__main__':
    main()
