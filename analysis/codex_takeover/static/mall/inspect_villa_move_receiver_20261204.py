"""离线执行原家具移动接收函数；场景查询及容器分配为明确夹具。"""
from dataclasses import replace
from hashlib import sha256
import json
from math import cos, sin, sqrt
from pathlib import Path
import struct

import housing_villa_placement as placement
from static import current_listen_static as native
from static.mall.emulate_empty_actor import CPU, OUTPUT, STACK, STREAM
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_attachment_frame_20261202 import info_bytes, put_bytes, f32
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence
from static.mall.inspect_villa_intersection_output_20261202 import interpreted
from static.mall import inspect_villa_world_merge_rotation_20261202 as arithmetic


EVIDENCE = [function_evidence(address) for address in (0x36D7EB0, 0x36D8730, 0x13F1D40, 0xFA5750)]
ROWS = [instruction for evidence in EVIDENCE for row in evidence['instructions']
        for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]


class NativeMoveReceiver:
    def __init__(self, rows):
        self.original = {row.rid: row for row in rows}
        self.cpu = CPU(b'')
        self.manager, self.input = OUTPUT+0x10000, OUTPUT+0x20000
        self.records = {row.rid: OUTPUT+0x100000+index*0x100 for index, row in enumerate(rows)}
        for row in rows:
            raw = info_bytes(dict(rid=row.rid, template=row.template, parent=row.parent,
                                  position=row.position, rotation=row.rotation, inherit=bool(row.mask & 4)))
            raw[0x38] = row.scale
            raw[0x60:0x64] = bytes((row.mask & 1, row.mask >> 1 & 1, row.mask >> 3 & 1, row.mask >> 2 & 1))
            struct.pack_into('<H', raw, 0x28, row.attach_index)
            struct.pack_into('<I', raw, 0x64, row.mirror)
            raw[0x68:0x6C] = row.color
            put_bytes(self.cpu, self.records[row.rid], raw)
        self.allocations, self.frees, self.events = [], [], []
        self.heap = OUTPUT+0x80000
        self.allocator, self.vtable = OUTPUT+0x60000, OUTPUT+0x61000
        self.context, self.flags = OUTPUT+0x62000, OUTPUT+0x63000
        tls, thread = OUTPUT+0x64000, OUTPUT+0x65000
        self.cpu.write(tls, thread, 8)
        self.cpu.write(thread+0x3C, 1, 4)
        identity = native.PE.get_data(0x5830F40-native.IB, 16)
        if identity != struct.pack('<4f', 0., 0., 0., 1.):
            raise ValueError('默认四元数常量不符')
        self.cpu.write(self.allocator, self.vtable, 8)
        self.cpu.write(self.context+0x48, self.flags, 8)
        self.cpu.write(self.flags+4, 1, 4)
        read = self.cpu.bytes
        def read_bytes(address, size):
            if (address, size) == (0x58, 8):
                return struct.pack('<Q', tls)
            if (address, size) == (0x6EE4438, 4):
                return bytes(4)
            if 0x6EE4440 <= address and address+size <= 0x6EE4450:
                return identity[address-0x6EE4440:address-0x6EE4440+size]
            if (address, size) == (0x67ED1B0, 8):
                return struct.pack('<Q', self.allocator)
            return read(address, size)
        self.cpu.bytes = read_bytes
        previous_rows = arithmetic.ROWS
        arithmetic.ROWS = ROWS
        try:
            self.fixtures, imports = arithmetic.fixture(self.cpu, ())
        finally:
            arithmetic.ROWS = previous_rows
        if imports:
            raise ValueError('移动接收器不应建模数学导入')
        for address in (0x36D7F24, 0x36D878C):
            self.fixtures[address] = self.lookup
        for address in (0x36D8567, 0x36D8826):
            self.fixtures[address] = lambda: self.cpu.put('rax', self.context)
        for address in (0x36D7FB5, 0x36D8AC3):
            self.fixtures[address] = self.free
        self.fixtures.update({0x36D7F57: self.divide, 0x36D7F96: self.copy_children,
            0x36D8619: self.reparent, 0x36D87AD: self.construct,
            0x36D8806: self.query, 0x36D8A63: self.enumerate_children})

    def lookup(self):
        rid = self.cpu.get('rdx')
        self.cpu.put('rax', self.records.get(rid, 0))
        self.events.append(dict(kind='lookup', rid=rid))

    def children(self, rid):
        return self.child_ids.get(rid, ())

    def vector(self, target, values):
        content = b''.join(struct.pack('<Q', value) for value in values)
        start = self.heap if content else 0
        if content:
            self.heap += max(0x100, len(content))
            put_bytes(self.cpu, start, content)
            self.allocations.append(start)
        put_bytes(self.cpu, target, struct.pack('<3Q', start, start+len(content), start+len(content)))
        self.cpu.put('rax', target)

    def copy_children(self):
        rid = self.cpu.read(self.cpu.get('rbx'), 8)
        self.vector(self.cpu.get('rcx'), self.children(rid))

    def enumerate_children(self):
        rid = self.cpu.get('r8')
        self.vector(self.cpu.get('rdx'), self.children(rid))

    def free(self):
        address = self.cpu.get('rdx')
        if address not in self.allocations or address in self.frees:
            raise ValueError(('移动接收器容器释放不匹配', hex(address)))
        self.frees.append(address)

    def reparent(self):
        rid, old, new = self.cpu.get('rdx'), self.cpu.get('r8'), self.cpu.get('r9')
        if self.cpu.read(self.records[rid]+0x20, 8) != old:
            raise ValueError('换父级收到的旧父节点不匹配')
        self.events.append(dict(kind='reparent', rid=rid, old=old, new=new))

    def construct(self):
        put_bytes(self.cpu, self.cpu.get('rcx'), bytes(16))

    def query(self):
        rid = self.cpu.get('rdx')
        put_bytes(self.cpu, self.cpu.get('r8'), self.cpu.bytes(self.records[rid], 0x6C))
        self.cpu.put('al', 1)

    def divide(self):
        dividend = self.cpu.get('rdx')*2**64+self.cpu.get('rax')
        quotient, remainder = divmod(dividend, self.cpu.get('rcx'))
        self.cpu.put('rax', quotient)
        self.cpu.put('rdx', remainder)

    def apply(self, row):
        self.child_ids = {}
        for rid, address in self.records.items():
            self.child_ids.setdefault(self.cpu.read(address+0x20, 8), []).append(rid)
        buckets, sentinel = OUTPUT+0x40000, OUTPUT+0x41000
        for index in range(4):
            self.cpu.write(buckets+index*8, 0, 8)
        self.cpu.write(buckets+3*8, sentinel, 8)
        self.cpu.write(self.manager+0x30, buckets, 8)
        self.cpu.write(self.manager+0x38, 3, 4)
        for index, rid in enumerate(self.records):
            if self.children(rid):
                node = OUTPUT+0x42000+index*0x40
                slot = buckets+(rid % 3)*8
                self.cpu.write(node, rid, 8)
                self.cpu.write(node+0x30, self.cpu.read(slot, 8), 8)
                self.cpu.write(slot, node, 8)
        put_bytes(self.cpu, self.input, struct.pack('<Q7fQBBHB4s', row.rid, *row.position, *row.rotation,
            row.parent, row.mask, row.scale, row.attach_index, row.mirror, row.color))
        self.cpu.reg.update(rsp=STACK+0x80000, rcx=self.manager, rdx=self.input)
        self.cpu.write(self.cpu.get('rsp'), 0, 8)
        self.cpu.steps = 0
        interpreted(self.cpu, 0x36D7EB0, self.fixtures)
        if sorted(self.allocations) != sorted(self.frees):
            raise ValueError('移动接收器容器未全部释放')
        return self.cpu.steps

    def result(self):
        rows = {}
        for rid, address in self.records.items():
            flags = self.cpu.bytes(address+0x60, 4)
            mask = flags[0] | flags[1] << 1 | flags[3] << 2 | flags[2] << 3
            rows[rid] = replace(self.original[rid], parent=self.cpu.read(address+0x20, 8),
                position=struct.unpack('<3f', self.cpu.bytes(address+0x2C, 12)),
                rotation=struct.unpack('<4f', self.cpu.bytes(address+0x3C, 16)),
                scale=self.cpu.read(address+0x38, 1), attach_index=self.cpu.read(address+0x28, 2),
                mirror=self.cpu.read(address+0x64, 4), mask=mask, color=self.cpu.bytes(address+0x68, 4))
        return rows


def rotation(axis, angle):
    length = sqrt(sum(value*value for value in axis))
    return tuple(map(f32, (*(value/length*sin(angle/2) for value in axis), cos(angle/2))))


def decode_move(payload):
    """1000条原生上限包使用独立的一百万指令预算，不修改通用解释器。"""
    cpu = CPU(payload)
    cpu.reg.update(rdx=0x7213, r8=STREAM, r9=1)
    original, steps = interpreter.instruction, 0
    def bounded(address):
        nonlocal steps
        steps += 1
        if steps > 1_000_000:
            raise ValueError('原移动包解码超过一百万指令预算')
        if cpu.steps == 250000:
            cpu.steps = 0
        return original(address)
    interpreter.instruction = bounded
    try:
        status, consumed = cpu.run(0x3BBA900)
    finally:
        interpreter.instruction = original
    return (status-2**32 if status >= 2**31 else status), consumed, steps


if __name__ == '__main__':
    from housing_placement_protocol import EntityCreate
    parent = EntityCreate(0x7E00000000000001, 3021, 0, (87000., 317000., 50000.),
                          rotation((1., 2., 3.), .57), 0, 10, 0, 0, 0, bytes((3, 1, 2, 3)))
    child = replace(parent, rid=parent.rid+1, parent=parent.rid,
                    position=(87100., 317150., 50070.), rotation=rotation((2., 1., 3.), .91),
                    color=bytes((5, 6, 7, 8)))
    moved = replace(parent, position=(87500., 317200., 50050.), rotation=rotation((3., 2., 1.), 1.13))
    receiver = NativeMoveReceiver((parent, child))
    steps = receiver.apply(moved)
    actual = receiver.result()[child.rid]
    delta = placement._rotation_product(moved.rotation, (*(-v for v in parent.rotation[:3]), parent.rotation[3]))
    offset = placement._rotate(delta, tuple(a-b for a, b in zip(child.position, parent.position)))
    analytic_position = tuple(f32(a+b) for a, b in zip(moved.position, offset))
    report = dict(schema='villa-move-receiver-probe-v1', steps=steps,
        native_position=actual.position, analytic_position=analytic_position,
        native_rotation=actual.rotation, analytic_rotation=placement._rotation_product(delta, child.rotation),
        native_color=actual.color.hex(), allocations=len(receiver.allocations), frees=len(receiver.frees))
    path = Path(__file__).with_name('villa_move_receiver_probe_20261204.json')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
