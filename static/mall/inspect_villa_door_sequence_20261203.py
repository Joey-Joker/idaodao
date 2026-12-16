"""保留同一控制器执行815墙门完整Add/Modify/Delete及801墙端阻挡。"""
from copy import deepcopy
from hashlib import sha256
import json
from math import cos, pi, sin
from pathlib import Path
import struct

from static.mall import inspect_villa_wall_edit_sequence_20261203 as previous
from static.mall import inspect_villa_blocking_coverage_20261202 as coverage
from static.mall import inspect_villa_blocking_lifecycle_20261202 as lifecycle
from static.mall.inspect_villa_merge_pool_20261202 import DIRECTIONS


add = previous.add
OUTPUT, STACK = previous.OUTPUT, previous.STACK
HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_door_sequence_contract_20261203.json'


class DoorSession(previous.EditSession):
    def __init__(self, *, root=add.ROOT, height=50117.375):
        super().__init__(root=root, height=height)
        self.phases[0]['kind'] = 0
        self.resources = []
        cpu = self.cpu
        original_bytes = cpu.bytes
        def read_bytes(address, size):
            if 0x6EDCF8C <= address and address+size <= 0x6EDCF9C:
                start = address-0x6EDCF8C
                return struct.pack('<4f', 0., 0., 0., 1.)[start:start+size]
            return original_bytes(address, size)
        cpu.bytes = read_bytes
        rows = {row.address: row for row in (*previous.ROWS, *coverage.ROWS, *lifecycle.ROWS)}
        old_rows = previous.world.ROWS
        previous.world.ROWS = [row for row in rows.values() if row.mnemonic != 'shufps']
        try:
            arithmetic, _ = previous.world.fixture(cpu, (1., 0., 1., 1.))
        finally:
            previous.world.ROWS = old_rows
        self.fixtures.update({at: callback for at, callback in arithmetic.items() if at in rows})
        def logical():
            tid = cpu.get('edx')
            if tid not in (801, 808, 815):
                raise ValueError(('unexpected door logical template', tid))
            cpu.put('eax', 801 if tid == 808 else tid)
        def special():
            tid = cpu.get('edx')
            if tid not in (801, 808, 815):
                raise ValueError(('unexpected blocking query', tid))
            self.resources.append(dict(kind='IsBlockingObject', template=tid, result=tid == 815))
            cpu.put('eax', int(tid == 815))
        def real():
            tid, direction = cpu.get('edx'), cpu.get('r8d')
            if tid not in (801, 815) or direction not in (1, 2):
                raise ValueError(('unexpected door real template', tid, direction))
            cpu.put('eax', (801, 808)[direction-1] if tid == 801 else tid)
        def related(blocking):
            tid = cpu.get('r8d')
            if tid not in (801, 808, 815):
                raise ValueError(('unexpected door related template', tid))
            values = (801,) if blocking and tid == 815 else (815,) if not blocking and tid == 801 else ()
            add.list_fixture(cpu, cpu.get('rdx'), values)
            cpu.put('rax', cpu.get('rdx'))
            self.resources.append(dict(kind='GetBlockingTid' if blocking else 'GetBlockedTid',
                                       template=tid, result=values))
        def dimensions():
            if cpu.get('r8d') != 815:
                raise ValueError('door dimensions requested for a different template')
            previous.put_bytes(cpu, cpu.get('rdx'), struct.pack('<2i', 44, 2))
            cpu.put('rax', cpu.get('rdx'))
            self.resources.append(dict(kind='layout-size', template=815, dimensions=(44, 2)))
        def root_query():
            cpu.put('rax', cpu.read(cpu.get('rdx')+0x20, 8))
        def find_root():
            rid = cpu.read(cpu.get('r8'), 8)
            if rid not in {*self.scene, add.RID+0x100, add.RID+0x101}:
                raise ValueError(('unknown door root-cache identity', rid))
            destination = cpu.get('rdx')
            cpu.write(destination, OUTPUT+0x130000, 8)
            cpu.put('rax', destination)
        def math_call(name):
            value = struct.unpack('<f', (cpu.get('xmm0') & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
            result = add.mathematics.APIS[name](value)
            cpu.put('xmm0', int.from_bytes(struct.pack('<f', result), 'little'))
        def truncate(row):
            bits = cpu.value(row.operands[1], row) & 0xFFFFFFFF
            cpu.store(row.operands[0], row, int(struct.unpack('<f', bits.to_bytes(4, 'little'))[0]))
        def minimum(row):
            values = [struct.unpack('<f', (cpu.value(op, row) & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
                      for op in row.operands]
            upper = cpu.value(row.operands[0], row) & ~0xFFFFFFFF
            cpu.store(row.operands[0], row, upper | int.from_bytes(struct.pack('<f', min(values)), 'little'))
        for row in rows.values():
            if row.mnemonic == 'call' and row.operands[0].type == 2:
                target = row.operands[0].imm
                if target in (0x2E2CA00, 0x2E2BD70, 0x2E2BF20):
                    self.fixtures[row.address] = {0x2E2CA00: special, 0x2E2BD70: logical, 0x2E2BF20: real}[target]
            elif row.mnemonic == 'cdq':
                self.fixtures[row.address] = lambda: cpu.put('edx', 0xFFFFFFFF if cpu.get('eax') & 0x80000000 else 0)
            elif row.mnemonic == 'cvttss2si':
                self.fixtures[row.address] = lambda row=row: truncate(row)
            elif row.mnemonic == 'minss':
                self.fixtures[row.address] = lambda row=row: minimum(row)
        for site in (0x2E225EC, 0x2E25663, 0x2E22B59, 0x2E23470, 0x2E228FC):
            self.fixtures[site] = logical
        self.fixtures[0x2E22617] = real
        self.fixtures[0x2E22726] = lambda: related(False)
        self.fixtures[0x2E22738] = lambda: related(True)
        self.fixtures[0x2E2371C] = lambda: related(True)
        self.fixtures[0x2E23335] = dimensions
        self.fixtures[0x2E21D48] = find_root
        self.fixtures[0x2E2345D] = root_query
        self.fixtures[0x2E2342C] = lambda: cpu.put('rax', OUTPUT+0x150000)
        self.fixtures[0x2E2331F] = lambda: math_call('acosf')
        for site in (0x2E23327, 0x2E233CC, 0x2E23452, 0x2E23467, 0x2E2370F):
            self.fixtures[site] = lambda: cpu.put('rax', OUTPUT+0x140000)

    def apply(self, actions):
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
                raise ValueError(('unexpected door sequence action', kind))
        positions = {rid: struct.unpack_from('<3f', raw, 0x2C) for rid, raw in self.scene.items()}
        templates = {rid: struct.unpack_from('<i', raw, 8)[0] for rid, raw in self.scene.items()}
        blockers = set()
        for rid, raw in self.scene.items():
            if (templates[rid] not in (801, 815) or struct.unpack_from('<Q', raw)[0] != rid
                    or struct.unpack_from('<Q', raw, 0x20)[0] != self.root
                    or struct.unpack_from('<4f', raw, 0x3C) != (0., 0., 0., 1.)
                    or raw[0x60:0x62] != bytes((1, 1)) or positions[rid][2] != self.height):
                raise ValueError('door sequence changed invariant source fields')
            if templates[rid] == 815:
                x, y, _ = positions[rid]
                center = int((x-1000.)/50.), int((y-2000.)/50.)
                blockers.update((center[0]+dx, center[1]) for dx in range(-21, 22, 2))
        for rid, raw in self.scene.items():
            if templates[rid] == 815:
                if struct.unpack_from('<i', raw, 0x4C)[0]:
                    raise ValueError('door acquired a wall intersection template')
                continue
            x, y, _ = positions[rid]
            neighbors = {(int((ox-x)/100.), int((oy-y)/100.)): 0
                for other, (ox, oy, oz) in positions.items() if other != rid and templates[other] == 801}
            shape = add.intersection_reference(0, neighbors)
            blocked = False
            if shape in (1, 4, 16, 64):
                opposite = ((shape << 4) | (shape >> 4)) & 255
                dx, dy = DIRECTIONS[opposite]
                blocked = (int((x-1000.)/50.)+dx*2, int((y-2000.)/50.)+dy*2) in blockers
            wanted = 0
            if shape in add.SHAPES and not blocked:
                group, degrees = add.SHAPES[shape]
                wanted = add.VARIANTS[801][group]
                expected = (0., 0., sin(degrees*pi/360), cos(degrees*pi/360))
                actual = struct.unpack_from('<4f', raw, 0x50)
                if any(abs(a-b) > .000003 for a, b in zip(actual, expected)):
                    raise ValueError(('door sequence effective quaternion differs', rid, actual, expected))
            actual = struct.unpack_from('<i', raw, 0x4C)[0]
            if actual != wanted:
                raise ValueError(('door sequence wall reference differs', rid, actual, wanted, shape, blocked))

    def add_doors(self, count):
        cpu = self.cpu
        ids = tuple(add.RID+0x100+index for index in range(count))
        inputs = []
        for index, rid in enumerate(ids):
            raw = bytearray(0xA8)
            struct.pack_into('<Q', raw, 0, rid)
            info = add.info_bytes(add.entity(rid, template=815, parent=self.root,
                position=(-50., 1850., self.height)))
            info[0x60:0x62] = bytes((1, 1))
            raw[8:0x78] = info
            previous.put_bytes(cpu, self.buffer+index*0xA8, raw)
            inputs.append(raw.hex())
        previous.put_bytes(cpu, self.vector, struct.pack('<3Q', self.buffer,
            self.buffer+count*0xA8, self.buffer+count*0xA8))
        fixtures = dict(self.fixtures)
        fixtures[0x2E22A0A] = self.enumerate_scene
        decoder = previous.interpreter.instruction
        start_steps, start_calls = cpu.steps, len(cpu.calls)
        start_allocations, start_frees = len(self.allocations), len(self.frees)
        entries = {hex(a): 0 for a in (0x2E26110, 0x2E223C0, 0x2E220C0, 0x2E231E0, 0x2E236E0, 0x2E269C6)}
        def adapter(address):
            row = decoder(address)
            if hex(address) in entries:
                entries[hex(address)] += 1
            if row.mnemonic in ('call', 'jmp'):
                target = cpu.value(row.operands[0], row)
                if target == OUTPUT+0x192000:
                    size, alignment = cpu.get('rdx'), cpu.get('r8')
                    result = self.base_adapter(address)
                    self.allocations.append(dict(address=cpu.get('rax'), size=size, alignment=alignment))
                    return result
                if target == OUTPUT+0x192010:
                    self.frees.append(cpu.get('rdx'))
                elif target == 0x40AE590:
                    self.frees.append(cpu.get('rcx'))
            return self.base_adapter(address)
        previous.interpreter.instruction = adapter
        try:
            cpu.put('rsp', STACK+0x80000)
            cpu.write(STACK+0x80000, 0, 8)
            cpu.reg.update(rcx=self.controller, rdx=self.vector)
            add.interpreted(cpu, 0x2E26110, fixtures)
            if cpu.get('rsp') != STACK+0x80008 or cpu.tail[-1][0] != '0x2e269c6':
                raise ValueError('door Add did not reach original dispatcher return')
            begin, end = (cpu.read(self.vector+x, 8) for x in (0, 8))
            output = [dict(rid=cpu.read(at, 8), kind=cpu.read(at+0x78, 4), template=cpu.read(at+0x54, 4),
                quaternion=struct.unpack('<4f', cpu.bytes(at+0x58, 16)), changed=bool(cpu.read(at+0xA0, 1)),
                bytes=cpu.bytes(at, 0xA8).hex()) for at in range(begin, end, 0xA8)]
            dispatcher_steps = cpu.steps-start_steps
            if (previous.tree_rows(cpu, self.controller+0x30) or previous.tree_rows(cpu, self.controller+0x58)
                    or cpu.read(OUTPUT+0x140010, 8)):
                raise ValueError('door Add did not clear pools and root cache')
            cpu.put('rsp', STACK+0x80000)
            cpu.write(STACK+0x80000, 0, 8)
            cpu.put('rcx', self.vector)
            add.interpreted(cpu, 0x2E4CAF0, fixtures)
            if cpu.get('rsp') != STACK+0x80008:
                raise ValueError('door Add caller cleanup did not return')
        finally:
            previous.interpreter.instruction = decoder
        allocated, freed = self.allocations[start_allocations:], self.frees[start_frees:]
        owned = {a['address'] for a in allocated}
        if not allocated or (allocated[0]['size'], allocated[0]['alignment']) != (0x98, 4):
            raise ValueError('door Add did not allocate original builder')
        if len(owned) != len(allocated) or any(freed.count(a) != 1 for a in owned):
            raise ValueError('door Add model allocations not freed exactly once')
        external = [a for a in freed if a not in owned]
        if any(a not in (self.buffer, OUTPUT+0x1A0000, OUTPUT+0xA1000) for a in external):
            raise ValueError(('door Add released unknown fixture storage', external))
        if [(r['rid'], r['kind']) for r in output[:count]] != [(rid, 0) for rid in ids]:
            raise ValueError('door Add changed primary identities or kinds')
        if any(row['kind'] != 4 or not row['changed'] or row['rid'] in ids for row in output[count:]):
            raise ValueError('unexpected appended door Add action')
        self.apply(output)
        self.phases.append(dict(name='add_doors', kind=0, input_bytes=inputs, output=output,
            scene=self.scene_summary(), dispatcher_steps=dispatcher_steps, total_steps=cpu.steps-start_steps,
            entries=entries, calls=cpu.calls[start_calls:], allocations=allocated, frees=freed,
            external_fixture_frees=external))
        return ids


def probe(scenario='overlap_delete', *, root=add.ROOT, height=50117.375):
    session = DoorSession(root=root, height=height)
    doors = session.add_doors(1 if scenario == 'move_cycle' else 2)
    if scenario == 'overlap_delete':
        for rid in doors:
            session.run(2, (rid,), name='delete_door')
    elif scenario == 'move_cycle':
        session.run(1, doors, move_x=3000., name='move_door_out')
        session.run(1, doors, move_x=-3000., name='move_door_back')
        session.run(2, doors, name='delete_door')
    elif scenario == 'delete_wall_first':
        session.run(2, (add.RID,), name='delete_blocked_wall')
        session.run(2, doors, name='delete_doors')
    else:
        raise ValueError(('unknown door scenario', scenario))
    session.run(2, tuple(session.scene), name='recycle_walls')
    if session.scene:
        raise ValueError('door sequence left entities')
    return dict(scenario=scenario, root=root, height=height, same_cpu_and_controller=True,
                phases=session.phases, resources=session.resources, final_scene=[])


def main():
    decoder, rows, adapter = previous.interpreter.instruction, previous.world.ROWS, add.interpreted
    parents = [HERE/name for name in ('villa_wall_edit_sequence_contract_20261203.json',
        'villa_blocking_coverage_contract_20261202.json', 'villa_blocking_lifecycle_contract_20261202.json')]
    paths = {Path(__file__).resolve(), *(Path(m.__file__).resolve() for m in (previous, coverage, lifecycle)), *parents}
    parent = json.loads(parents[0].read_bytes())
    for source in parent['sources']:
        path = Path(source['path'])
        if sha256(path.read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(('wall ancestor source drift', str(path)))
        paths.add(path)
    before = {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    resource = coverage.resources()
    cases = [probe(name, height=height) for name in ('overlap_delete', 'move_cycle', 'delete_wall_first')
             for height in (50117.375, 1000000.)]
    restored = (previous.interpreter.instruction is decoder and previous.world.ROWS is rows and add.interpreted is adapter)
    if not restored:
        raise ValueError('door sequence leaked shared adapters')
    after = {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    if before != after:
        raise ValueError('door sequence sources changed')
    report = dict(schema='villa-door-sequence-contract-v1', as_of='2026-12-03', goal_status='active',
        sources=[dict(path=p, sha256=h) for p, h in after.items()], sources_stable=True,
        resource=resource, cases=cases, case_count=len(cases),
        dispatcher_count=sum(len(c['phases']) for c in cases), adapters_restored=restored,
        boundaries=['历史原指令解释，同根plane2、单位根/物件姿态、grid step2，资源/Lua/物理/场景为fixture。',
                    '原资源仅815阻挡801；尺寸44x2与全局单位姿态沿已验证资源/初始化器边界。',
                    '跨版本CRT对应条件保持，高Z只证明数据保持，不是实时客户端输入、网络或GPU验收。'],
        scope=dict(production_changed=False, game_started=False, production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('door report readback differs')
    print(json.dumps(dict(path=str(REPORT), cases=len(cases), dispatchers=report['dispatcher_count'],
                         adapters_restored=restored), ensure_ascii=False))


if __name__ == '__main__':
    main()
