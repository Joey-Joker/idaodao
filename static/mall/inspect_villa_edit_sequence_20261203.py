"""保留同一原生控制器解释状态，串联Add/Modify/Delete；场景查询为显式边界。"""
from copy import deepcopy
from hashlib import sha256
import json
from math import cos, pi, sin
from pathlib import Path
import struct
from types import SimpleNamespace

from static.mall import inspect_villa_add_complete_20261203 as add
from static.mall import emulate_empty_actor as interpreter
from static.mall.emulate_empty_actor import OUTPUT, STACK
from static.mall.inspect_villa_attachment_frame_20261202 import put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence
from static.mall import inspect_villa_world_merge_rotation_20261202 as world
from static.mall.inspect_villa_blocking_set_20261202 import tree_rows


HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_edit_sequence_contract_20261203.json'
FUNCTIONS = [function_evidence(a) for a in (0x2E24390, 0x2E24520, 0x2E249D0,
    0x2E24B90, 0x2E24CE0, 0x2E25180, 0x2E23C00, 0x2E23E50, 0x2E23BB0)]
ROWS = [r for f in FUNCTIONS for x in f['instructions'] for r in
        add.native.MD.disasm(bytes.fromhex(x['bytes']), int(x['address'], 16))]


class EditSession:
    def __init__(self, *, root=add.ROOT):
        self.root = root
        self.scene = {}
        self.phases = []
        previous = add.interpreted
        retained = {}
        def capture(cpu, start, fixtures):
            adapter = interpreter.instruction
            result = previous(cpu, start, fixtures)
            retained.update(cpu=cpu, fixtures=fixtures, adapter=adapter, memory=dict(cpu.mem))
            return result
        add.interpreted = capture
        try:
            self.add_result = deepcopy(add.probe(count=3, root=root))
        finally:
            add.interpreted = previous
        self.cpu = retained['cpu']
        self.cpu.mem = retained['memory']
        self.base_adapter = retained['adapter']
        self.fixtures = retained['fixtures']
        self.controller, self.vector, self.buffer = (OUTPUT+x for x in (0x170000, 0x180000, 0x120000))
        self.allocations, self.frees, self.boundaries = [], [], []
        self.apply(self.add_result['final']['actions'])
        self.phases.append(dict(name='add', output=self.add_result['final']['actions'], scene=self.scene_summary(),
            dispatcher_steps=self.add_result['dispatcher_steps'], total_steps=self.add_result['steps'],
            entries=self.add_result['entry_counts'], allocations=self.add_result['allocations'],
            frees=self.add_result['frees'], caller_cleanup_outstanding=self.add_result['final']['caller_cleanup_outstanding']))

    def scene_summary(self):
        return [dict(rid=rid, template=struct.unpack_from('<i', raw, 0x4C)[0],
            position=struct.unpack_from('<3f', raw, 0x2C), quaternion=struct.unpack_from('<4f', raw, 0x50))
            for rid, raw in sorted(self.scene.items())]

    def apply(self, actions):
        for row in actions:
            rid, kind = row['rid'], row['kind']
            if kind == 2:
                del self.scene[rid]
            elif kind in (0, 1):
                self.scene[rid] = bytes.fromhex(row['bytes'])[8:0x78]
            elif kind == 4:
                info = bytearray(self.scene[rid])
                struct.pack_into('<i4f', info, 0x4C, row['template'], *row['quaternion'])
                self.scene[rid] = bytes(info)
            else:
                raise ValueError(('unexpected final action kind', kind))
        for rid, raw in self.scene.items():
            if (struct.unpack_from('<Q', raw)[0] != rid or struct.unpack_from('<i', raw, 8)[0] != 801
                    or struct.unpack_from('<Q', raw, 0x20)[0] != self.root
                    or struct.unpack_from('<4f', raw, 0x3C) != (0., 0., 0., 1.) or raw[0x60:0x62] != bytes((1, 1))):
                raise ValueError('retained scene changed an invariant furniture field')
            x, y, _ = struct.unpack_from('<3f', raw, 0x2C)
            neighbors = {}
            for other, info in self.scene.items():
                if other != rid:
                    ox, oy, _ = struct.unpack_from('<3f', info, 0x2C)
                    neighbors[(int((ox-x)/100.), int((oy-y)/100.))] = 0
            shape = add.intersection_reference(0, neighbors)
            wanted = 0
            if shape in add.SHAPES:
                group, degrees = add.SHAPES[shape]
                wanted = add.VARIANTS[801][group]
                actual = struct.unpack_from('<4f', raw, 0x50)
                expected = (0., 0., sin(degrees*pi/360), cos(degrees*pi/360))
                if any(abs(a-b) > .000003 for a,b in zip(actual, expected)):
                    raise ValueError(('retained scene effective quaternion differs', rid, actual, expected))
            if struct.unpack_from('<i', raw, 0x4C)[0] != wanted:
                raise ValueError(('retained scene merged template differs from Lua-grid reference', rid, wanted))

    def enumerate_scene(self):
        cpu = self.cpu
        if cpu.get('rdx') != self.root or cpu.get('r9d') != 2:
            raise ValueError('sequence enumeration root or plane differs')
        start, destination = OUTPUT+0x1A0000, cpu.get('rcx')
        data = b''.join(self.scene.values())
        put_bytes(cpu, start, data)
        put_bytes(cpu, destination, struct.pack('<3Q', start, start+len(data), start+len(data)))
        cpu.put('rax', destination)
        self.boundaries.append(dict(kind='scene-enumeration', rids=list(self.scene)))

    def lookup(self):
        cpu = self.cpu
        rid, destination = cpu.get('rdx'), cpu.get('r8')
        self.boundaries.append(dict(kind='entity-lookup', rid=rid, found=rid in self.scene))
        if rid in self.scene:
            put_bytes(cpu, destination, self.scene[rid])
        cpu.put('eax', int(rid in self.scene))

    def related_entities(self):
        cpu = self.cpu
        rid, types = cpu.get('rdx'), cpu.get('r8')
        accepted = []
        def walk(node):
            if node:
                walk(cpu.read(node+8, 8))
                accepted.append(cpu.read(node+0x20, 4))
                walk(cpu.read(node, 8))
        walk(cpu.read(types+0x10, 8))
        rows = [raw for raw in self.scene.values() if struct.unpack_from('<Q', raw, 0x20)[0] == rid
                and struct.unpack_from('<i', raw, 8)[0] in accepted]
        data = b''.join(rows)
        start = OUTPUT+0x1A0000 if data else 0
        if data:
            put_bytes(cpu, start, data)
        self.boundaries.append(dict(kind='related-entities', rid=rid, types=accepted, query_kind=cpu.get('r9d'), count=len(rows)))
        put_bytes(cpu, cpu.get('rcx'), struct.pack('<3Q', start, start+len(data), start+len(data)))
        cpu.put('rax', cpu.get('rcx'))

    def run(self, kind, ids, *, move_x=0., name=None):
        cpu = self.cpu
        inputs = []
        for index, rid in enumerate(ids):
            at = self.buffer+index*0xA8
            raw = bytearray(0xA8)
            struct.pack_into('<Q', raw, 0, rid)
            raw[8:0x78] = self.scene[rid]
            struct.pack_into('<i', raw, 0x78, kind)
            if kind == 1:
                x, = struct.unpack_from('<f', raw, 0x34)
                struct.pack_into('<f', raw, 0x34, x+move_x)
            put_bytes(cpu, at, raw)
            inputs.append(raw.hex())
        put_bytes(cpu, self.vector, struct.pack('<3Q', self.buffer, self.buffer+len(ids)*0xA8, self.buffer+len(ids)*0xA8))
        fixtures = dict(self.fixtures)
        fixtures[0x2E22A0A] = self.enumerate_scene
        def math_call(site, name):
            value = struct.unpack('<f', (cpu.get('xmm0') & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
            returned = add.mathematics.APIS[name](value)
            cpu.put('xmm0', int.from_bytes(struct.pack('<f', returned), 'little'))
            self.boundaries.append(dict(kind='conditional-math', site=hex(site), name=name, input=value, result=returned))
        for site, function in ((0x2E228DC, 'acosf'), (0x2E2290C, 'roundf'), (0x2E22940, 'roundf')):
            fixtures[site] = lambda site=site, function=function: math_call(site, function)
        fixtures[0x2E2294A] = lambda: cpu.put('edx', 0xFFFFFFFF if cpu.get('eax') & 0x80000000 else 0)
        previous_rows = world.ROWS
        world.ROWS = [row for row in ROWS if row.mnemonic != 'shufps']
        try:
            arithmetic, _ = world.fixture(cpu, (1., 0., 1., 1.))
        finally:
            world.ROWS = previous_rows
        fixtures.update({site: callback for site, callback in arithmetic.items() if site in {row.address for row in ROWS}})
        def truncate(row):
            bits = cpu.value(row.operands[1], row) & 0xFFFFFFFF
            value = struct.unpack('<f', bits.to_bytes(4, 'little'))[0]
            cpu.store(row.operands[0], row, int(value))
        for row in ROWS:
            if row.mnemonic == 'cvttss2si':
                fixtures[row.address] = lambda row=row: truncate(row)
        start_steps, start_calls = cpu.steps, len(cpu.calls)
        start_allocations, start_frees = len(self.allocations), len(self.frees)
        start_boundaries = len(self.boundaries)
        entry_counts = {hex(at): 0 for at in (0x2E26110, 0x2E24390, 0x2E24520, 0x2E249D0,
            0x2E24B90, 0x2E24CE0, 0x2E25180, 0x2E23C00, 0x2E23E50, 0x2E269C6)}
        def adapter(address):
            row = interpreter_base(address)
            if hex(address) in entry_counts:
                entry_counts[hex(address)] += 1
            if address == 0x2E221A3:
                self.boundaries.append(dict(kind='physics-hit-fixture',
                    origin_direction=struct.unpack('<6f', cpu.bytes(cpu.get('rdx'), 24)),
                    root=self.root, plane=2))
            if address in fixtures:
                return self.base_adapter(address)
            callback = None
            if row.mnemonic in ('call', 'jmp'):
                target = cpu.value(row.operands[0], row)
                if target == 0x1AB6A10:
                    callback = lambda: cpu.put('rax', OUTPUT+0x140000)
                elif target == 0x36D5290:
                    callback = self.lookup
                elif target == 0x2275AF0:
                    def empty_handle():
                        put_bytes(cpu, cpu.get('rcx'), bytes(16))
                        cpu.put('rax', cpu.get('rcx'))
                    callback = empty_handle
                elif target == 0x2E2CA00:
                    callback = lambda: cpu.put('eax', 0)
                elif target == 0x2E2BF20:
                    callback = self.fixtures[0x2E22617]
                elif target == 0x2E2B950:
                    if cpu.get('edx') != 801:
                        raise ValueError('unexpected grid-step template')
                    callback = lambda: cpu.put('eax', 2)
                elif target == 0x2E2BD70:
                    if cpu.get('edx') != 801:
                        raise ValueError('unexpected eligibility template')
                    callback = lambda: cpu.put('eax', 801)
                elif target == 0x2E34350:
                    callback = self.related_entities
                elif target == 0x40AE590:
                    def delete():
                        self.frees.append(cpu.get('rcx'))
                        self.fixtures[0x2E21D01]()
                    callback = delete
                elif target == 0x6B9530:
                    callback = lambda: cpu.put('rax', OUTPUT+0x140000)
                elif target == 0x708FE0:
                    callback = lambda: None
                elif target == OUTPUT+0x192000:
                    size, alignment = cpu.get('rdx'), cpu.get('r8')
                    result = self.base_adapter(address)
                    self.allocations.append(dict(address=cpu.get('rax'), size=size, alignment=alignment))
                    return result
                elif target == OUTPUT+0x192010:
                    self.frees.append(cpu.get('rdx'))
            if callback is not None:
                self.boundaries.append(dict(kind='call-fixture', site=hex(address), target=hex(target)))
                callback()
                return SimpleNamespace(address=address, size=row.size, mnemonic='ret' if row.mnemonic == 'jmp' else 'nop', operands=[], op_str='')
            return self.base_adapter(address)
        interpreter_base = interpreter.instruction
        interpreter.instruction = adapter
        cpu.put('rsp', STACK+0x80000)
        cpu.write(STACK+0x80000, 0, 8)
        cpu.reg.update(rcx=self.controller, rdx=self.vector)
        try:
            add.interpreted(cpu, 0x2E26110, fixtures)
            if cpu.get('rsp') != STACK+0x80008 or cpu.tail[-1][0] != '0x2e269c6':
                raise ValueError('edit dispatcher did not return through native epilogue')
            begin, end = (cpu.read(self.vector+x, 8) for x in (0, 8))
            output = [dict(rid=cpu.read(at, 8), kind=cpu.read(at+0x78, 4),
                template=cpu.read(at+0x54, 4), quaternion=struct.unpack('<4f', cpu.bytes(at+0x58, 16)),
                changed=bool(cpu.read(at+0xA0, 1)), bytes=cpu.bytes(at, 0xA8).hex())
                for at in range(begin, end, 0xA8)]
            dispatcher_steps = cpu.steps-start_steps
            if tree_rows(cpu, self.controller+0x30) or tree_rows(cpu, self.controller+0x58):
                raise ValueError('retained controller was not cleared')
            if cpu.read(OUTPUT+0x140010, 8):
                raise ValueError('root cache was not cleared')
            cpu.put('rsp', STACK+0x80000)
            cpu.write(STACK+0x80000, 0, 8)
            cpu.put('rcx', self.vector)
            add.interpreted(cpu, 0x2E4CAF0, fixtures)
            if cpu.get('rsp') != STACK+0x80008:
                raise ValueError('caller destructor stack differs')
        except Exception:
            print(json.dumps(dict(tail=cpu.tail[-16:], calls=cpu.calls[-12:], boundaries=self.boundaries[start_boundaries:]),ensure_ascii=False))
            raise
        finally:
            interpreter.instruction = interpreter_base
        allocated = self.allocations[start_allocations:]
        freed = self.frees[start_frees:]
        allocated_addresses = {row['address'] for row in allocated}
        external_frees = [address for address in freed if address not in allocated_addresses]
        if len(allocated_addresses) != len(allocated) or any(address not in
                (OUTPUT+0xA1000, OUTPUT+0x1A0000, self.buffer) for address in external_frees):
            raise ValueError('allocator reused live storage or released unknown fixture storage')
        if not allocated or (allocated[0]['size'], allocated[0]['alignment']) != (0xC0, 4):
            raise ValueError('edit did not allocate the original Modify/Delete builder')
        for allocation in allocated:
            if freed.count(allocation['address']) != 1:
                raise ValueError(('allocation not freed exactly once', allocation, freed))
        if [(row['rid'],row['kind']) for row in output[:len(ids)]] != [(rid,kind) for rid in ids]:
            raise ValueError('native edit changed primary action identities or order')
        if any(row['kind'] != 4 or not row['changed'] or row['rid'] in ids for row in output[len(ids):]):
            raise ValueError('unexpected appended edit action')
        self.apply(output)
        phase = dict(name=name or {1: 'modify', 2: 'delete'}[kind], kind=kind, input_rids=list(ids),
            input_bytes=inputs, output=output, scene=self.scene_summary(), dispatcher_steps=dispatcher_steps, total_steps=cpu.steps-start_steps,
            entries=entry_counts, calls=cpu.calls[start_calls:], allocations=allocated, frees=freed,
            external_fixture_frees=external_frees,
            boundaries=self.boundaries[start_boundaries:])
        self.phases.append(phase)
        return phase


SCENARIOS = {
    'shift_cycle': ((1, (2,), 100.), (1, (2,), -100.), (2, (2,), 0.), (2, (1,), 0.), (2, (0,), 0.)),
    'delete_middle': ((2, (1,), 0.), (2, (0, 2), 0.)),
    'delete_all': ((2, (0, 1, 2), 0.),),
    'delete_outer': ((2, (0, 2), 0.), (2, (1,), 0.)),
    'batch_move': ((1, (0, 1, 2), 100.), (1, (0, 1, 2), -100.), (2, (0, 1, 2), 0.)),
}


def probe(scenario='shift_cycle', *, root=add.ROOT):
    session = EditSession(root=root)
    for index, (kind, ids, move_x) in enumerate(SCENARIOS[scenario], 1):
        session.run(kind, tuple(add.RID+i for i in ids), move_x=move_x, name=f'{scenario}_{index}')
    if session.scene:
        raise ValueError('sequence did not recycle every added entity')
    return dict(scenario=scenario, root=root, same_cpu_and_controller=True, phases=session.phases, final_scene=[])


if __name__ == '__main__':
    decoder, arithmetic_rows, interpreted = interpreter.instruction, world.ROWS, add.interpreted
    cases = [probe(name) for name in SCENARIOS]
    if interpreter.instruction is not decoder or world.ROWS is not arithmetic_rows or add.interpreted is not interpreted:
        raise ValueError('sequence left a shared interpreter adapter installed')
    previous_contract = HERE/'villa_add_complete_contract_20261203.json'
    previous = json.loads(previous_contract.read_bytes())
    sources = list(dict.fromkeys([str(Path(__file__).resolve()), str(previous_contract),
        str(HERE/'villa_native_edit_matrix_contract_20261202.json'),
        *(row['path'] for row in previous['sources'])]))
    report = dict(schema='villa-edit-sequence-contract-v1', as_of='2026-12-03', goal_status='active',
        target=dict(path=str(add.native.EXE_PATH), sha256=sha256(add.native.EXE_PATH.read_bytes()).hexdigest()),
        historical_map=dict(path=str(add.native.DUMP_PATH), sha256=sha256(add.native.DUMP).hexdigest()),
        sources=[dict(path=path, sha256=sha256(Path(path).read_bytes()).hexdigest()) for path in sources],
        native_functions=FUNCTIONS, additional_native_functions=[function_evidence(0x2E2C0E0)],
        case_count=len(cases), dispatcher_count=sum(len(case['phases']) for case in cases), cases=cases,
        decoder_restored=True, arithmetic_rows_restored=True, add_adapter_restored=True,
        observations=[
            '五组序列各保留同一CPU、controller和Add返回后的内存；从最终动作更新外部场景fixture，再执行Modify/Delete。',
            '每步从2e26110连续执行到2e269c6返回；原0xC0 Modify/Delete构造、虚表策略、脏键/融合、追加、析构均执行。',
            '主动作RID/kind/顺序不变；追加动作只允许changed=true的kind4；逐步对照Lua邻接模板和有效相对姿态。',
            '每步原普通/阻挡树与根缓存清空，调用方vector由原2e4caf0析构；各模型分配恰好释放一次。',
            '移出/移回末端、删除中间/全部/两端以及整批移动/返回均以回收所有家具结束。',
            '删除动作可保留旧融合模板且changed=false；融合模板0不要求清除无效相对姿态。'],
        explicit_boundaries=[
            '历史保存指令的有界解释执行，不是当前游戏进程或实时鼠标、网络、GPU验收。',
            '继承完整Add contract的线程/epoch、allocator、资源/Lua、根、物理命中和跨版本数学绑定边界。',
            'scene是由前步最终动作更新的显式外部fixture；原实体查询和按类型/父RID枚举由它提供，不是真实客户端场景。',
            '资源列表、场景枚举及输入vector使用固定fixture存储；其释放只记调用，不实际释放，也不计入模型allocator所有权断言。',
            '普通801非blocking、已初始化grid step=2、空shared handle、singleton和日志为明确fixture；仅同根平面2及单位姿态。',
            '原2e2c0e0按资源回调建立801/808类型集合；相关实体按原传入类型和父RID筛选，根查询并非一律空。',
            'fixture输入与保留实机矩阵的旧merged状态不同；不声称全字节相同，未覆盖子附件、跨根及其他家具。'],
        scope=dict(production_changed=False, game_started=False, official_services_contacted=False, production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('sequence contract readback mismatch')
    print(json.dumps(dict(path=str(REPORT), sha256=sha256(REPORT.read_bytes()).hexdigest(),
        cases=len(cases), dispatchers=report['dispatcher_count'],
        max_dispatcher_steps=max(p['dispatcher_steps'] for c in cases for p in c['phases'])), ensure_ascii=False))
