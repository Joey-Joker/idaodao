"""有界解释保存的 x64 指令；不加载客户端。回调仅记录，无原副作用。"""
from pathlib import Path
import math
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mall.emulate_empty_actor import CPU as IntegerCPU, OUTPUT, STACK, instruction
from capstone.x86 import X86_OP_REG
import current_listen_static as native


def bits(value):
    return int.from_bytes(struct.pack('<f', value), 'little')


def f32(value):
    return struct.unpack('<f', (value & 0xffffffff).to_bytes(4, 'little'))[0]


class CPU(IntegerCPU):
    def __init__(self, spans, callbacks=None):
        super().__init__(b'')
        self.spans = spans
        self.callbacks = callbacks or {}
        self.events = []
        self.executed = []
        self.f = dict(z=False, s=False, c=False, o=False, p=False)

    def run(self, start, stops=()):
        at = start
        initial_rsp = self.get('rsp')
        while at and at not in stops:
            if not any(a <= at < b for a, b in self.spans):
                raise ValueError(('unapproved code range', hex(at)))
            self.steps += 1
            if self.steps > 20000:
                raise ValueError('instruction limit')
            ins = instruction(at)
            if not any(a <= ins.address and ins.address + ins.size <= b for a, b in self.spans):
                raise ValueError(('instruction crosses range', hex(at)))
            self.executed.append(at)
            op, name = ins.operands, ins.mnemonic
            at += ins.size
            if name in ('mov', 'movzx', 'movsxd', 'movaps', 'movss', 'movd', 'movq'):
                value = self.value(op[1], ins)
                if name == 'movsxd' and value & (1 << 31):
                    value -= 1 << 32
                if name == 'movss':
                    value &= 0xffffffff
                    if op[0].type == X86_OP_REG:
                        reg = ins.reg_name(op[0].reg)
                        value |= self.get(reg) & ~0xffffffff
                self.store(op[0], ins, value)
            elif name == 'lea':
                self.store(op[0], ins, self.addr(op[1], ins))
            elif name in ('addss', 'subss', 'mulss', 'divss', 'maxss'):
                a, b = f32(self.value(op[0], ins)), f32(self.value(op[1], ins))
                result = (a + b if name == 'addss' else a - b if name == 'subss'
                          else a * b if name == 'mulss' else a / b if name == 'divss'
                          else max(a, b))
                self.store(op[0], ins, (self.value(op[0], ins) & ~0xffffffff) | bits(result))
            elif name in ('comiss', 'ucomiss'):
                a, b = f32(self.value(op[0], ins)), f32(self.value(op[1], ins))
                unordered = math.isnan(a) or math.isnan(b)
                self.f = dict(z=unordered or a == b, c=unordered or a < b,
                              p=unordered, s=False, o=False)
            elif name == 'cvtdq2ps':
                source = self.value(op[1], ins)
                result = 0
                for lane in range(4):
                    value = (source >> (lane * 32)) & 0xffffffff
                    if value & (1 << 31):
                        value -= 1 << 32
                    result |= bits(value) << (lane * 32)
                self.store(op[0], ins, result)
            elif name in ('xorps', 'pxor'):
                self.store(op[0], ins, self.value(op[0], ins) ^ self.value(op[1], ins))
            elif name in ('cmp', 'test'):
                a, b = self.value(op[0], ins), self.value(op[1], ins)
                self.flags(a, b, op[0].size * 8, None if name == 'cmp' else a & b)
            elif name in ('add', 'sub', 'xor', 'and', 'or'):
                a, b = self.value(op[0], ins), self.value(op[1], ins)
                result = (a + b if name == 'add' else a - b if name == 'sub'
                          else a ^ b if name == 'xor' else a & b if name == 'and' else a | b)
                self.store(op[0], ins, result)
                self.flags(a, b, op[0].size * 8, None if name == 'sub' else result)
            elif name == 'inc':
                a = self.value(op[0], ins)
                carry = self.f['c']
                self.store(op[0], ins, a + 1)
                self.flags(a, 1, op[0].size * 8, a + 1)
                self.f['c'] = carry
            elif name == 'imul' and len(op) == 3:
                self.store(op[0], ins, self.value(op[1], ins) * self.value(op[2], ins))
            elif name == 'cqo':
                self.put('rdx', -int(bool(self.get('rax') & (1 << 63))))
            elif name == 'idiv':
                divisor = self.value(op[0], ins)
                if divisor & (1 << 63):
                    divisor -= 1 << 64
                dividend = (self.get('rdx') << 64) | self.get('rax')
                if dividend & (1 << 127):
                    dividend -= 1 << 128
                quotient = abs(dividend) // abs(divisor)
                if (dividend < 0) != (divisor < 0):
                    quotient = -quotient
                if not -(1 << 63) <= quotient < (1 << 63):
                    raise ValueError('idiv quotient overflow')
                self.put('rax', quotient)
                self.put('rdx', dividend - quotient * divisor)
            elif name == 'rep movsb':
                # These consumers run with the Windows ABI's cleared direction flag.
                count = self.get('rcx')
                if count > 256:
                    raise ValueError('bounded rep movsb size')
                for i in range(count):
                    self.write(self.get('rdi') + i, self.read(self.get('rsi') + i, 1), 1)
                self.put('rdi', self.get('rdi') + count)
                self.put('rsi', self.get('rsi') + count)
                self.put('rcx', 0)
            elif name == 'jmp':
                at = self.value(op[0], ins)
            elif name.startswith('j'):
                condition = self.f.get('p', False) if name == 'jp' else self.cond(name[1:])
                if condition:
                    at = self.value(op[0], ins)
            elif name == 'push':
                self.reg['rsp'] -= 8
                self.write(self.get('rsp'), self.value(op[0], ins), 8)
            elif name == 'pop':
                value = self.read(self.get('rsp'), 8)
                self.reg['rsp'] += 8
                self.store(op[0], ins, value)
            elif name == 'call':
                target = self.value(op[0], ins)
                if target in self.callbacks:
                    self.events.append(dict(call_va=hex(ins.address), target=hex(target),
                        rcx=hex(self.get('rcx')), xmm1=f32(self.get('xmm1')),
                        state=self.read(OUTPUT + 0x18, 4)))
                    self.callbacks[target](self)
                else:
                    self.reg['rsp'] -= 8
                    self.write(self.get('rsp'), at, 8)
                    at = target
            elif name == 'ret':
                at = self.read(self.get('rsp'), 8)
                self.reg['rsp'] += 8
            elif name != 'nop':
                raise ValueError(('unsupported instruction', hex(ins.address), name, ins.op_str))
        if not at and self.get('rsp') != initial_rsp + 8:
            raise AssertionError(('unbalanced stack', start, self.get('rsp'), initial_rsp))
        return self.get('rax')

    def invoke(self, start, **registers):
        self.put('rsp', STACK + 0x80000)
        self.write(self.get('rsp'), 0, 8)
        for name, value in registers.items():
            self.put(name, value)
        return self.run(start)


BASE_SPANS = [(0x29f8260, 0x29f8332), (0x29f8500, 0x29f8635),
              (0x29fcf60, 0x29fcf65), (0x18de920, 0x18de926),
              (0x2691930, 0x2691949), (0x2691910, 0x2691929),
              (0x29f8840, 0x29f8866)]


def base_behavior(delay, duration, *, animation=False, rate=1.0, paused=False):
    # Real getter and real constructors/tick; callback substitutes are explicit.
    callbacks = {OUTPUT + 0x1000 + slot: (lambda cpu: None) for slot in (0xc8, 0xd0, 0xd8, 0x28)}
    callbacks[OUTPUT + 0x1088] = lambda cpu: cpu.put('eax', 1)
    cpu = CPU(BASE_SPANS, callbacks)
    cpu.write(STACK + 0x80028, bits(duration), 4)
    # Synthetic RID 0 follows the original no-registry path; no context refcount is modeled.
    cpu.invoke(0x29f8260, rcx=OUTPUT, rdx=0,
               r8=0x2222222222222222, xmm3=bits(delay))
    table = OUTPUT + 0x1000
    cpu.write(OUTPUT, table, 8)
    for slot in (0xc8, 0xd0, 0xd8, 0x88, 0x28):
        cpu.write(table + slot, OUTPUT + 0x1000 + slot, 8)
    cpu.write(table + 0xb0, 0x18de920, 8)
    cpu.write(OUTPUT + 0x38, bits(rate), 4)
    cpu.write(OUTPUT + 0x3d, int(paused), 1)
    cpu.tick_entry = 0x29fcf60 if animation else 0x29f8500
    return cpu


def tick(cpu, delta):
    cpu.invoke(cpu.tick_entry, rcx=OUTPUT, xmm1=bits(delta))
    return dict(state=cpu.read(OUTPUT + 0x18, 4),
        start_remaining=f32(cpu.read(OUTPUT + 0x1c, 4)),
        end_remaining=f32(cpu.read(OUTPUT + 0x20, 4)),
        scaled_elapsed=f32(cpu.read(OUTPUT + 0x28, 4)),
        unscaled_elapsed=f32(cpu.read(OUTPUT + 0x2c, 4)),
        callbacks=list(cpu.events))


def role_pointer(role):
    cpu = CPU([(0x49e5570, 0x49e55d8)])
    result = cpu.invoke(0x49e5570, rcx=OUTPUT, edx=role)
    return dict(role=role, result_offset=hex(result - OUTPUT), steps=cpu.steps)


def select_cooperator(cooperator_type, wire_rid, event57=None):
    # Starts AFTER a successful original caster registry lookup. Getter is a stub.
    getter = OUTPUT + 0x1800
    cpu = CPU([(0x3717f69, 0x3717fe9)],
              {getter: lambda c: c.put('rax', 0x3333333333333333)})
    packet, actor, table = OUTPUT + 0x400, OUTPUT + 0x1000, OUTPUT + 0x1200
    cpu.put('r14', packet)
    cpu.put('r13', 0)
    cpu.put('r12', 0)
    cpu.put('r9', actor)
    cpu.put('r8d', cooperator_type)
    cpu.write(actor, table, 8)
    cpu.write(table + 0x230, getter, 8)
    cpu.write(packet + 0xc, wire_rid, 8)
    cpu.write(packet + 0x219, int(event57 is not None), 1)
    if event57 is not None:
        cpu.write(packet + 0x21a, 57, 1)
        cpu.write(packet + 0x21b, event57[0], 1)
        cpu.write(packet + 0x21c, event57[1], 1)
    cpu.run(0x3717f69, stops=(0x3717fe9,))
    return dict(cooperator_type=cooperator_type, wire_rid=hex(wire_rid), event57=event57,
                selected_rid=hex(cpu.get('r12')), getter_calls=cpu.events,
                steps=cpu.steps, executed=[hex(a) for a in cpu.executed])


SELECT_SPANS = [(0x49f1680, 0x49f1746), (0x49f1750, 0x49f1860),
    (0x49e5570, 0x49e55d8), (0x49e6240, 0x49e6274),
    (0x8599e0, 0x859a07), (0x859a10, 0x859a41),
    (0x780730, 0x78074d), (0x86ab30, 0x86ab64),
    (0x77ed80, 0x77ed8f), (0x77e8d0, 0x77e8de),
    (0xad1ae0, 0xad1b2f), (0x86ab00, 0x86ab2e),
    (0x86edb0, 0x86edd8), (0x49f1870, 0x49f192e),
    (0x49f1560, 0x49f15d3), (0x77ed90, 0x77edb4),
    (0x77ee10, 0x77ee2a)]
ROLES = ('mAttackerInfos', 'mDefenderInfos', 'mPuppetInfos', 'mAffectedInfos')


def select_element(element, *, strike_type=0, sex=0, size=1, strict=False):
    # Original memory layouts, only fields actually read by these consumers.
    # No lookup/case/selection callback is replaced: all selected code is interpreted.
    cpu = CPU(SELECT_SPANS)
    addresses = {}
    for role, key in enumerate(ROLES):
        vector = OUTPUT + int(role_pointer(role)['result_offset'], 16)
        begin = OUTPUT + 0x10000 + role * 0x40000
        strikes = element[key]
        cpu.write(vector, begin, 8)
        cpu.write(vector + 8, begin + len(strikes) * 0x60, 8)
        for i, strike in enumerate(strikes):
            at = begin + i * 0x60
            addresses[at] = i
            cpu.write(at, bits(strike['m_fTime']), 4)
            cpu.write(at + 4, strike['m_eStrikeType'], 4)
            cases = strike['mBehaviorCases']
            case_begin = begin + 0x4000 + i * 0x1000
            cpu.write(at + 0x48, case_begin, 8)
            cpu.write(at + 0x50, case_begin + len(cases) * 0x58, 8)
            for j, case in enumerate(cases):
                ca = case_begin + j * 0x58
                addresses[ca] = j
                cpu.write(ca, case['enSex'], 4)
                for offset, field in enumerate(('bSizeSmall', 'bSizeMedian', 'bSizeLarge'), 4):
                    cpu.write(ca + offset, case[field], 1)
    cpu.invoke(0x49f1680, rcx=OUTPUT, edx=strike_type)
    duration = f32(cpu.get('xmm0'))
    roles = []
    for role, key in enumerate(ROLES):
        selected = cpu.invoke(0x49f1750, rcx=OUTPUT, edx=role,
                              r8d=strike_type, r9b=int(strict))
        case = 0 if selected == 0 else cpu.invoke(0x49f1870, rcx=selected, edx=sex, r8d=size)
        roles.append(dict(role=role, field=key, strike_index=addresses[selected] if selected else None,
                          case_index=addresses[case] if case else None))
    return dict(duration=duration, roles=roles, steps=cpu.steps,
                executed=sorted({hex(a) for a in cpu.executed}),
                fixture='原element/strike/case布局的必要字段；无lookup、角色、Strike或Case替代回调')


def key_event_offset(event_delay, selected_key_time):
    cpu = CPU([(0x2cb7a00, 0x2cb7a13)])
    cpu.put('rax', OUTPUT + 0x100)
    cpu.put('r15', OUTPUT + 0x200)
    cpu.put('rsi', 0)
    cpu.write(OUTPUT + 0x100, OUTPUT + 0x300, 8)
    cpu.write(OUTPUT + 0x30c, bits(event_delay), 4)
    cpu.write(OUTPUT + 0x200, bits(selected_key_time), 4)
    cpu.run(0x2cb7a00, stops=(0x2cb7a13,))
    return dict(event_delay=event_delay, selected_key_time=selected_key_time,
                result=f32(cpu.read(OUTPUT + 0x30c, 4)),
                executed=[hex(a) for a in cpu.executed])
