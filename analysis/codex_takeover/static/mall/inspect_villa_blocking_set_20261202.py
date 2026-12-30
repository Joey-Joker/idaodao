"""执行原墙门覆盖集合插入/查重/红黑平衡，仅内存分配为fixture。"""
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted


def allocator_fixture(cpu, sentinel, allocator):
    cpu.write(sentinel, sentinel, 8)
    cpu.write(sentinel+8, sentinel, 8)
    cpu.write(sentinel+0x10, 0, 8)
    cpu.write(sentinel+0x18, 0, 1)
    cpu.write(sentinel+0x20, 0, 4)
    cpu.write(allocator, allocator+0x100, 8)
    allocations, frees = [], []
    def allocate():
        if cpu.get('rdx') != 0x38 or cpu.get('r8d') != 8:
            raise ValueError('原阻挡集合节点分配规格错误')
        address = OUTPUT+0x1D0000+len(allocations)*0x40
        allocations.append(address)
        cpu.write(address, int.from_bytes(bytes.fromhex('a5')*0x38, 'little'), 0x38)
        cpu.put('rax', address)
    modeled = {0x2E4DCA0: lambda: cpu.put('rcx', allocator), 0x2E4DCB3: allocate,
        0x2E4DD3B: lambda: cpu.put('rcx', allocator),
        0x2E4DD4B: lambda: frees.append(cpu.get('rdx'))}
    return modeled, allocations, frees


def tree_rows(cpu, sentinel):
    seen, ordered = set(), []
    def walk(node, parent, low=None, high=None):
        if not node:
            return 1
        if node in seen or cpu.read(node+0x10, 8) != parent:
            raise ValueError('原阻挡红黑树循环或父链错误')
        seen.add(node)
        key = struct.unpack('<Q4i', cpu.bytes(node+0x20, 24))
        sort_key = key[1], key[2], key[0], key[3], key[4]
        if (low is not None and sort_key <= low) or (high is not None and sort_key >= high):
            raise ValueError('原阻挡集合键顺序错误')
        left, right, color = cpu.read(node+8, 8), cpu.read(node, 8), cpu.read(node+0x18, 1)
        if color not in (0, 1) or (not color and any(child and not cpu.read(child+0x18, 1) for child in (left, right))):
            raise ValueError('原阻挡红黑树颜色错误')
        left_black = walk(left, node, low, sort_key)
        ordered.append(key)
        right_black = walk(right, node, sort_key, high)
        if left_black != right_black:
            raise ValueError('原阻挡红黑树黑高不一致')
        return left_black+color
    root = cpu.read(sentinel+0x10, 8)
    if root and cpu.read(root+0x18, 1) != 1:
        raise ValueError('原阻挡红黑树根不是黑色')
    walk(root, sentinel)
    if len(seen) != cpu.read(sentinel+0x20, 4):
        raise ValueError('原阻挡集合计数不符')
    if ordered:
        if (cpu.bytes(cpu.read(sentinel+8, 8)+0x20, 24) != struct.pack('<Q4i', *ordered[0])
                or cpu.bytes(cpu.read(sentinel, 8)+0x20, 24) != struct.pack('<Q4i', *ordered[-1])):
            raise ValueError('原阻挡集合最小/最大节点错误')
    return ordered


def probe(batches):
    cpu = CPU(b'')
    sentinel, allocator, data = OUTPUT+0x10000, OUTPUT+0x20000, OUTPUT+0x30000
    modeled, allocations, frees = allocator_fixture(cpu, sentinel, allocator)
    stack = cpu.get('rsp')
    expected, operations = set(), []
    for rows in batches:
        raw = b''.join(struct.pack('<Q4i', *key) for key in rows)
        cpu.write(data, int.from_bytes(raw, 'little'), len(raw))
        cpu.put('rsp', stack)
        cpu.write(stack, 0, 8)
        cpu.reg.update(rcx=sentinel, rdx=data, r8=data+len(raw))
        sites = interpreted(cpu, 0x2E4DC70, modeled)
        expected.update(rows)
        actual = tree_rows(cpu, sentinel)
        if actual != sorted(expected, key=lambda key: (key[1], key[2], key[0], key[3], key[4])):
            raise ValueError('原阻挡集合未保留恰好一份完整键')
        if len(allocations)-len(frees) != len(expected) or len(set(frees)) != len(frees):
            raise ValueError('原阻挡重复键分配释放不符')
        operations.append(dict(input_keys=rows, keys_after=actual, allocated=len(allocations),
            duplicate_frees=len(frees), modeled_sites=sites))
    return dict(operations=operations, interpreted_instructions=cpu.steps,
        executed_calls=sorted({row[1] for row in cpu.calls}), allocations=allocations, duplicate_frees=frees)


if __name__ == '__main__':
    center = (0x7300000000000001, 815, 2, -20, 30)
    variants = [center]
    for index in range(5):
        for delta in (-1, 1):
            key = list(center)
            key[index] += delta
            variants.append(tuple(key))
    variants += [(0xF300000000000004, 815, 2, -20, 30), (0xFFFFFFFFFFFFFFFF, -1, -2, -20, -30)]
    cases = [probe((rows, rows[::-1], [])) for rows in (variants, variants[::-1], sorted(variants), sorted(variants, reverse=True))]
    cases += [probe(([variants[index] for index in order], variants, [center]*3)) for order in permutations(range(3))]
    coverage = [(center[0], 815, center[2], -21+index*2, 0) for index in range(22)]
    cases += [probe((coverage, coverage, coverage[5:15])), probe(([], [], []))]
    windows = []
    for start, end in ((0x2E4DC70, 0x2E4DD6E), (0x733E60, 0x734300)):
        raw = native.rd(start, end-start)
        current = native.PE.get_data(start-native.IB, end-start)
        windows.append(dict(range=[hex(start), hex(end)], historical_sha256=sha256(raw).hexdigest(),
            current_pe_sha256=sha256(current).hexdigest(), bytes_equal=raw == current,
            scope='bounded code window; not an asserted single unwind/function range'))
    output = Path(__file__).with_name('villa_blocking_set_contract_20261202.json')
    report = dict(schema='villa-blocking-set-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), code_windows=windows,
        find_function=function_evidence(0x2E53EB0), set_cases=cases,
        observations=['原2e4dc70不是向量追加，而是有序集合插入；完整24字节键相同才去重。',
            '原排序顺序为signed逻辑类型、signed层、unsigned根RID、signedX、signedY。',
            '重复覆盖先分配56字节节点再释放临时节点，集合计数不增；不同根/类型/层/坐标均保留。',
            '树查找、前驱、插入、旋转和红黑平衡实际执行原指令；逐批检查父链/键顺序/颜色/黑高及极值。'],
        limitations=['仅节点内存分配/释放为fixture；没有执行游戏分配器或启动客户端。',
            '这是单个builder阻挡覆盖集合，不证明删除某一门后其他门的场景重建和最终输出已完成。'],
        production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('阻挡集合报告读回不符')
    print(json.dumps(dict(report=str(output), cases=len(cases), batches=sum(len(row['operations']) for row in cases),
        max_steps=max(row['interpreted_instructions'] for row in cases)), ensure_ascii=False))
