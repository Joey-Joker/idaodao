"""原静态初始化器为墙门覆盖全局写入单位四元数；不声称运行态观测。"""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted

FUNCTIONS = [function_evidence(address) for address in (0x617FF0, 0xFA5750)]
GLOBAL, SINGLETON, GUARD, CONSTANT = 0x6EDCF8C, 0x6EE4440, 0x6EE4438, 0x5830F40
IDENTITY = struct.pack('<4f', 0., 0., 0., 1.)
if native.rd(CONSTANT, 16) != IDENTITY:
    raise ValueError('单位四元数原常量改变')


class InitializerCPU(CPU):
    def __init__(self):
        super().__init__(b'')
        self.global_writes = []

    def translated(self, address, size):
        for original, count, destination in ((GLOBAL, 16, OUTPUT+0x10000),
                (SINGLETON, 16, OUTPUT+0x20000), (GUARD, 4, OUTPUT+0x30000)):
            if original <= address and address+size <= original+count:
                return destination+address-original
        return address

    def bytes(self, address, size):
        return super().bytes(self.translated(address, size), size)

    def write(self, address, value, size):
        translated = self.translated(address, size)
        if translated != address:
            self.global_writes.append(dict(address=hex(address), bytes=(value & (2**(8*size)-1)).to_bytes(size, 'little').hex()))
        return super().write(translated, value, size)


def run_initializer(guard, epoch, previous):
    cpu = InitializerCPU()
    tls = OUTPUT+0x40000
    cpu.write(tls, tls+0x100, 8)
    cpu.write(tls+0x13C, epoch & 0xFFFFFFFF, 4)
    cpu.write(GUARD, guard & 0xFFFFFFFF, 4)
    put = lambda address, raw: cpu.write(address, int.from_bytes(raw, 'little'), len(raw))
    put(SINGLETON, previous)
    put(GLOBAL, bytes.fromhex('a5')*16)
    cpu.global_writes.clear()
    locks = []
    def enter():
        if cpu.get('rcx') != GUARD:
            raise ValueError('原初始化guard地址错误')
        locks.append('admit-initialization-fixture')
        cpu.write(GUARD, 0xFFFFFFFF, 4)
    def leave():
        if cpu.get('rcx') != GUARD:
            raise ValueError('原初始化发布guard地址错误')
        locks.append('publish-initialization-fixture')
        cpu.write(GUARD, 0, 4)
    modeled = {0xFA5754: lambda: cpu.put('rax', tls), 0xFA5783: enter, 0xFA57A6: leave}
    sites = interpreted(cpu, 0x617FF0, modeled)
    expected = previous if guard <= epoch else IDENTITY
    if cpu.bytes(GLOBAL, 16) != expected or cpu.bytes(SINGLETON, 16) != expected:
        raise ValueError('原初始化器未复制实际getter四元数')
    expected_locks = [] if guard <= epoch else ['admit-initialization-fixture', 'publish-initialization-fixture']
    if locks != expected_locks:
        raise ValueError('原初始化器分支错误')
    return dict(initial_guard=guard, thread_epoch_fixture=epoch, prior_singleton=previous.hex(),
        resulting_global=cpu.bytes(GLOBAL, 16).hex(), global_writes=cpu.global_writes,
        lock_fixtures=locks, modeled_sites=sites, interpreted_instructions=cpu.steps)


def references():
    pattern = re.compile(rb'[\x40-\x4f]?[\x89\x8b\x8d][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]|[\xf2\xf3\x66]?\x0f[\x10\x11\x28\x29\x6f\x7f][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    candidates = []
    for region in native.MAP['regions']:
        code = native.DUMP[region['off']:region['off']+region['size']]
        for match in pattern.finditer(code):
            at = match.start()
            end = match.end()+4
            if end > len(code):
                continue
            target = region['va']+end+struct.unpack_from('<i', code, match.end())[0]
            if not GLOBAL <= target < GLOBAL+16:
                continue
            address = region['va']+at
            instruction, = native.MD.disasm(code[at:at+15], address, count=1)
            candidates.append(dict(address=hex(address), bytes=instruction.bytes.hex(),
                asm=(instruction.mnemonic+' '+instruction.op_str).strip(), target=hex(target)))
    return candidates


if __name__ == '__main__':
    refs = references()
    initializer_pointer = native.PE.get_data(0x4ED38B0-native.IB, 8)
    if initializer_pointer != struct.pack('<Q', 0x617FF0):
        raise ValueError('当前PE初始化函数指针改变')
    cases = [run_initializer(0, -2147483648, bytes.fromhex('a5')*16),
             run_initializer(0, 0, IDENTITY),
             run_initializer(0, 0, struct.pack('<4f', .5, -.5, .5, -.5))]
    output = Path(__file__).with_name('villa_blocking_global_contract_20261202.json')
    report = dict(schema='villa-blocking-global-initializer-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), functions=FUNCTIONS,
        global_address=hex(GLOBAL), singleton_address=hex(SINGLETON), identity_constant=dict(address=hex(CONSTANT), bytes=IDENTITY.hex()),
        current_pe_initializer_pointer=dict(address='0x4ed38b0', bytes=initializer_pointer.hex(), target='0x617ff0'),
        reference_candidates=refs, initializer_cases=cases,
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump_sha256=sha256(native.DUMP).hexdigest(), map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        observations=['历史617ff0调用fa5750并把其16字节返回值写入6edcf8c；当前PE数据中保留617ff0函数指针。',
            'fa5750首次初始化从5830f40复制(0,0,0,1)至6ee4440，返回该地址；正常初始化后的覆盖全局有单位四元数静态依据。',
            '已初始化getter直接返回已有单例内容；故初始化推导不能冒充任意时刻的运行态只读保证。'],
        limitations=['TLS与初始化同步边界显式fixture；执行的是历史代码，两个函数与当前受保护PE代码不同。',
            '公共RIP指令模式检索仅列候选引用，不能排除间接写入或其他编码；不宣称全局运行时永不改变。',
            '当前PE中的初始化器指针不是完整CRT启动路径或同版本运行观测。'],
        current_runtime_global_observed=False, production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('全局初始化报告读回不符')
    print(json.dumps(dict(report=str(output), initializer_cases=len(cases), candidate_references=len(refs)), ensure_ascii=False))
