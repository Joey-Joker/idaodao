"""跨根移动的原根缓存及完整Modify；运行态场景和物理仍为显式夹具。"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from static.mall import inspect_villa_rotated_root_sequence_20261203 as rotated
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence


add = rotated.add
OUTPUT = add.OUTPUT
HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_cross_root_sequence_contract_20261203.json'
FUNCTIONS = [function_evidence(a) for a in (0x2E21D20, 0x2E21F20, 0xA53690, 0xE89AF0)]


class CrossRootSession(rotated.RotatedRootSession):
    def __init__(self, *, recompute_root=False):
        self.cross_root = False
        self.supports = {}
        super().__init__(rotation=rotated.ROTATIONS['tilt90'])
        self.supports = {self.root: self.frame_origin,
                         self.root+100: (self.frame_origin[0]+400., *self.frame_origin[1:])}
        self.cross_root = True
        cpu = self.cpu
        registry, table, buckets = (OUTPUT+x for x in (0x1E0000, 0x1E1000, 0x1E2000))
        cpu.write(registry+0x28, table, 8)
        cpu.write(table+0x38, buckets, 8)
        cpu.write(table+0x40, 3, 4)
        # 取消旧的缓存命中夹具，运行原查找、插入、分配与析构。
        del self.fixtures[0x2E21D48]
        rows = [row for evidence in FUNCTIONS for x in evidence['instructions'] for row in
                add.native.MD.disasm(bytes.fromhex(x['bytes']), int(x['address'], 16))]
        for row in [*rows, *add.ROWS, *rotated.previous.previous.ROWS]:
            if row.mnemonic == 'call' and row.op_str == '0x1ab6a10':
                self.fixtures[row.address] = lambda: cpu.put('rax', registry)
        def divide():
            quotient, remainder = divmod((cpu.get('rdx') << 64) | cpu.get('rax'), cpu.get('r8'))
            cpu.put('rax', quotient)
            cpu.put('rdx', remainder)
        self.fixtures[0x2E21DF7] = divide
        self.fixtures[0x2E21FB2] = divide
        def floor_membership():
            tid = cpu.read(cpu.get('rdx'), 4)
            if tid != 3021:
                raise ValueError(('unexpected cross-root support template', tid))
            cpu.put('eax', 0)
        self.fixtures[0x2E2201E] = floor_membership
        self.root_queries = []
        self.active_queries = []
        base_adapter = self.base_adapter
        def observe(address):
            if address == 0x2E21D63 and recompute_root:
                row = add.native.MD.disasm(add.native.rd(address, 2), address, count=1)
                row = next(row)
                if bytes(row.bytes) != bytes.fromhex('7412') or row.op_str != '0x2e21d77':
                    raise ValueError('selected historical root-cache branch changed')
                return SimpleNamespace(address=address, size=row.size, mnemonic='jmp',
                                       operands=row.operands, op_str=row.op_str)
            if address == 0x2E21D20:
                info = cpu.get('rdx')
                query = dict(rid=cpu.read(info, 8), parent=cpu.read(info+0x20, 8),
                             source='input' if info >= self.buffer and info < self.buffer+0xA8*3 else 'scene')
                self.root_queries.append(query)
                self.active_queries.append(query)
            elif address in (0x2E21D76, 0x2E21F13):
                query = self.active_queries.pop()
                query.update(result=cpu.get('rax'), cache_hit=address == 0x2E21D76)
            return base_adapter(address)
        self.base_adapter = observe

    def lookup(self):
        if not self.cross_root:
            return super().lookup()
        cpu = self.cpu
        rid, destination = cpu.get('rdx'), cpu.get('r8')
        if rid in self.supports:
            info = add.info_bytes(add.entity(rid, template=3021, position=self.supports[rid],
                                            rotation=self.frame_rotation))
            rotated.put_bytes(cpu, destination, info)
            cpu.put('eax', 1)
            self.boundaries.append(dict(kind='support-lookup-fixture', rid=rid))
        else:
            super().lookup()

    def physics(self):
        if not self.cross_root:
            return super().physics()
        cpu = self.cpu
        root, target = cpu.get('rbx'), cpu.get('r9')
        if root not in self.supports:
            raise ValueError(('unregistered physical support fixture', root))
        cpu.write(target, root, 8)
        cpu.write(target+0x10, 2, 4)
        rotated.put_bytes(cpu, target+0x14, struct.pack('<7f', *self.supports[root], *self.frame_rotation))
        cpu.put('eax', 1)
        self.physics_events.append(dict(root=root, plane=2, hit_position=self.supports[root],
                                        hit_rotation=self.frame_rotation))

    def enumerate_scene(self):
        if not self.cross_root:
            return super().enumerate_scene()
        cpu = self.cpu
        root, start, destination = cpu.get('rdx'), OUTPUT+0x1A0000, cpu.get('rcx')
        if root not in self.supports or cpu.get('r9d') != 2:
            raise ValueError('cross-root scene query differs')
        rows = [raw for raw in self.scene.values() if struct.unpack_from('<Q', raw, 0x20)[0] == root]
        data = b''.join(rows)
        rotated.put_bytes(cpu, start, data)
        rotated.put_bytes(cpu, destination, struct.pack('<3Q', start, start+len(data), start+len(data)))
        cpu.put('rax', destination)
        self.boundaries.append(dict(kind='cross-root-scene-fixture', root=root, count=len(rows)))

    def apply(self, actions):
        if not self.cross_root:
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
                raise ValueError(('unexpected cross-root action kind', kind))


def probe(*, recompute_root=False):
    session = CrossRootSession(recompute_root=recompute_root)
    before = session.scene_summary()
    execute, inputs = add.interpreted, []
    destination = session.root+100
    def prepare(cpu, start, fixtures):
        if start == 0x2E26110:
            at = cpu.read(session.vector, 8)
            raw = bytearray(cpu.bytes(at, 0xA8))
            struct.pack_into('<Q', raw, 0x28, destination)
            offset = rotated.placement._rotate(session.frame_rotation, (100., -150., 200.))
            struct.pack_into('<3f', raw, 0x34, *(a+b for a,b in zip(session.supports[destination], offset)))
            rotated.put_bytes(cpu, at, raw)
            inputs.append(raw.hex())
        return execute(cpu, start, fixtures)
    add.interpreted = prepare
    try:
        phase = session.run(1, (add.RID+2,), name='move_to_other_support')
    finally:
        add.interpreted = execute
    phase['input_bytes'] = inputs
    after = session.scene_summary()
    old_middle = next(r for r in after if r['rid'] == add.RID+1)
    expected = add.VARIANTS[801][add.SHAPES[add.intersection_reference(1, {(-1, -1): 1})][0]]
    return dict(before=before, after=after, initial_phase=session.phases[0], phase=phase,
                recompute_root_candidate=recompute_root,
                supports=session.supports, root_queries=session.root_queries,
                old_middle_expected_template=expected,
                old_middle_actual_template=old_middle['template'],
                root_results_match_each_input=all(q['result'] == q['parent'] for q in session.root_queries),
                old_middle_rebuilt=old_middle['template'] == expected)


def main():
    decoder, rows, adapter = add.interpreter.instruction, add.world.ROWS, add.interpreted
    paths = (Path(__file__).resolve(), Path(rotated.__file__).resolve(),
             HERE/'villa_rotated_root_sequence_contract_20261203.json')
    before = {str(p): sha256(p.read_bytes()).hexdigest() for p in paths}
    baseline, candidate = probe(), probe(recompute_root=True)
    if (baseline['root_results_match_each_input'] or baseline['old_middle_rebuilt']
            or not candidate['root_results_match_each_input'] or not candidate['old_middle_rebuilt']):
        raise ValueError('cross-root baseline/candidate did not distinguish the cache hazard')
    restored = (add.interpreter.instruction is decoder and add.world.ROWS is rows
                and add.interpreted is adapter)
    if not restored:
        raise ValueError('cross-root probe leaked shared adapters')
    after = {str(p): sha256(p.read_bytes()).hexdigest() for p in paths}
    if before != after:
        raise ValueError('cross-root sources changed during execution')
    report = dict(schema='villa-cross-root-sequence-contract-v1', as_of='2026-12-03',
        goal_status='active', baseline=baseline, candidate=candidate, functions=FUNCTIONS,
        sources=[dict(path=p, sha256=h) for p, h in after.items()], sources_stable=True,
        adapters_restored=restored,
        candidate_instruction=dict(address='0x2e21d63', original='7412', proposed='eb12',
            applied_to='isolated_instruction_adapter_only', production_patch_applied=False),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        boundaries=['保存的历史原指令解释；场景注册表、同plane物理命中、Lua/资源及CRT绑定为明确夹具。',
                    '两附着根使用相同倾斜姿态，世界位置相差400；根缓存查找插入与释放执行原指令。',
                    '未启动游戏，不能据此断言当前客户端的真实跨根表现。'],
        scope=dict(production_changed=False, game_started=False, production_role_saves_modified=False))
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('cross-root report readback differs')
    print(json.dumps(dict(path=str(REPORT), baseline_old_middle=baseline['old_middle_actual_template'],
        candidate_old_middle=candidate['old_middle_actual_template'],
        expected=baseline['old_middle_expected_template'], adapters_restored=restored), ensure_ascii=False))


if __name__ == '__main__':
    main()
