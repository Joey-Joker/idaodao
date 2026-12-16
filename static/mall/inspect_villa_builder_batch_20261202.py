"""执行原操作策略分派和构造，验证附着帧缓存属于一次builder实例。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, current_vtable_evidence, native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted


VTABLES = [current_vtable_evidence(address, 5) for address in (0x56B8AA0, 0x56B8AD0, 0x56B8B90)]
EXPECTED = {0: (0x56B8AA0, 0x98), 1: (0x56B8B90, 0xC0), 2: (0x56B8AD0, 0xC0)}


class Constructed(Exception):
    pass


def probe(kind, empty):
    cpu = CPU(b'')
    controller, vector, action, builder, allocator, vtable = (OUTPUT+offset for offset in
        (0x10000, 0x20000, 0x30000, 0x40000, 0x50000, 0x60000))
    cpu.write(vector, action, 8)
    cpu.write(vector+8, action if empty else action+0xA8, 8)
    cpu.write(action+0x78, kind & 0xFFFFFFFF, 4)
    cpu.write(allocator, vtable, 8)
    cpu.write(vtable+8, OUTPUT+0x70000, 8)
    allocations = []
    def allocate():
        allocations.append(dict(size=cpu.get('edx'), alignment=cpu.get('r8d')))
        put_bytes(cpu, builder, bytes.fromhex('a5')*0xC0)
        cpu.put('rax', builder)
    def stop():
        raise Constructed()
    modeled = {site: lambda: cpu.put('rcx', allocator) for site in (0x2E26158, 0x2E2623D, 0x2E26351)}
    modeled.update({site: allocate for site in (0x2E2616D, 0x2E26252, 0x2E26366)})
    modeled.update({site: lambda: cpu.put('rax', allocator) for site in (0x2E2620B, 0x2E2631F, 0x2E26433)})
    modeled.update({site: lambda: None for site in (0x2E26221, 0x2E26335, 0x2E26449)})
    modeled[0x2E26457] = stop
    used = []
    def recorded(address, callback):
        def invoke():
            used.append(hex(address))
            callback()
        return invoke
    modeled = {address: recorded(address, callback) for address, callback in modeled.items()}
    cpu.reg.update(rcx=controller, rdx=vector)
    reached = False
    try:
        interpreted(cpu, 0x2E26110, modeled)
    except Constructed:
        reached = True
    sites = sorted(set(used))
    expected = not empty and kind in EXPECTED
    if reached != expected or len(allocations) != int(expected):
        raise ValueError(('原策略分派不符', kind, empty, reached, allocations))
    actual_vtable, headers = None, []
    if expected:
        expected_vtable, size = EXPECTED[kind]
        actual_vtable = cpu.read(builder, 8)
        if actual_vtable != expected_vtable or allocations != [dict(size=size, alignment=4)]:
            raise ValueError(('原策略类型/构造大小不符', kind, actual_vtable, allocations))
        # 三棵公共树分别从+8/+30/+58开始；检查原指令确实覆盖了A5填充。
        for offset in (8, 0x30, 0x58):
            header = builder+offset
            actual = [cpu.read(header, 8), cpu.read(header+8, 8), cpu.read(header+0x10, 8),
                      cpu.read(header+0x18, 1), cpu.read(header+0x20, 4)]
            if actual != [header, header, 0, 0, 0]:
                raise ValueError(('原空缓存树构造不符', kind, hex(offset), actual))
            headers.append(dict(offset=hex(offset), left_self=True, right_self=True, root=0, flag=0, size=0))
    return dict(action_kind=kind, empty_actions=empty, strategy_created=expected, allocations=allocations,
        vtable=hex(actual_vtable) if actual_vtable is not None else None, empty_tree_headers=headers,
        interpreted_instructions=cpu.steps, modeled_sites=sites)


if __name__ == '__main__':
    probes = [probe(kind, empty) for kind in (0, 1, 2, 3, 4, -1) for empty in (False, True)]
    source = Path(__file__).with_name('villa_frame_cache_contract_20261202.json')
    output = Path(__file__).with_name('villa_builder_batch_contract_20261202.json')
    report = dict(schema='villa-builder-batch-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_sha256=sha256(native.DUMP).hexdigest(), map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        dispatcher=function_evidence(0x2E26110), current_pe_strategy_vtables=VTABLES, allocation_probes=probes,
        previous_frame_contract=dict(path=str(source), sha256=sha256(source.read_bytes()).hexdigest()),
        confirmed=['原入口按第一条动作kind分派：0=Add，1=Modify，2=Delete；其他kind和空数组直接退出本融合入口。',
            '每次支持的非空调用新分配builder；其+8附着帧树及+30/+58另外两棵公共树都由原构造指令初始化为空。',
            '因此同根第一帧复用属于本builder实例；不能把本探针结果扩大为跨调用/跨会话永久缓存。',
            '当前PE RTTI把2e23970绑定到Add策略+8槽，Delete/Modify分别使用2e23c00/2e24390。'],
        limitations=['allocator对象/分配返回与日志为显式fixture，不调用游戏分配器；构造写入覆盖A5哨兵后逐字段读回。',
            '在进入动作循环之前停止，不声称本探针执行了整段581条指令、析构或完整融合。',
            '仅直接证明按首条动作选择策略，未据此断言混合kind数组的上游是否合法。',
            'RTTI/vtable来源为当前PE元数据，控制流为历史text，两者分别留证。'],production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('策略批次producer读回不符')
    print(json.dumps(dict(report=str(output), probes=len(probes),
        constructed=sum(row['strategy_created'] for row in probes)), ensure_ascii=False))
