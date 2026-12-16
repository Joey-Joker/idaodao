"""保存原decoder校验机关交互字段；不进入游戏、不授予任务进度。"""
from pathlib import Path
import struct
import sys
import unittest
from dataclasses import replace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT
import entity_protocol as p

ACTOR = 0x10000034fa033
ENTITY = 0x3000000001234


def request(body, actor=ACTOR):
    return struct.pack('>IIIIQI', 28 + len(body), p.ACTIVATE_REQ, 0, 1, actor, p.ACTIVATE_REQ) + body


class EntityProtocol(unittest.TestCase):
    def test_original_player_collect_start_interrupt_finish_targets_and_duration(self):
        for phase in (2, 0x200, 0x400):
            packet = p.build_collect_phase(900202, ACTOR, ENTITY, phase, 3000)
            cpu = CPU(packet[12:])
            from emulate_empty_actor import STREAM
            cpu.reg.update(rdx=0x15f, r8=STREAM)
            self.assertEqual(cpu.run(0x3bf2080), (0, len(packet) - 12))
            self.assertEqual(cpu.read(OUTPUT, 4), 900202)
            self.assertEqual(cpu.read(OUTPUT + 4, 8), ACTOR)
            self.assertEqual(cpu.read(OUTPUT + 0x14, 1), 1)
            self.assertEqual(cpu.read(OUTPUT + 0x15, 8), ENTITY)
            self.assertEqual(cpu.read(OUTPUT + 0x217, 2), phase)
            self.assertEqual(cpu.read(OUTPUT + 0x219, 1), int(phase == 2))
            if phase == 2:
                self.assertEqual(cpu.read(OUTPUT + 0x21a, 1), 2)
                self.assertEqual(cpu.read(OUTPUT + 0x21b, 4), 3000)

    def test_original_update_uses_full_entity_decoder_and_lock_owner_fields(self):
        entity = p.InteractEntity(2430014, ENTITY, 40944, 292166, 259182, 10100,
                                  pos_type=0, owners=(ACTOR,), locked=True)
        packet = p.build_update(entity)
        cpu = CPU(struct.pack('>I', p.UPDATE) + packet[12:])
        self.assertEqual(cpu.run(0x3c3c6f0), (0, len(packet) - 8))
        self.assertEqual(cpu.read(OUTPUT + 4 + 0xf0, 1), 1)
        self.assertEqual(cpu.read(OUTPUT + 4 + 0xf5, 1), 1)
        self.assertEqual(cpu.read(OUTPUT + 4 + 0xf6, 8), ACTOR)
        packet = p.build_update(replace(entity, locked=False))
        cpu = CPU(packet[12:]); cpu.run(0x3954bf0)
        self.assertEqual(cpu.read(OUTPUT + 0xf0, 1), 0)

    def test_original_enter_type11_decoder_and_full_field_offsets(self):
        entity = p.InteractEntity(2430014, ENTITY, 40944, 292166, 259182, 10100,
                                  pos_type=0, layer=2, direction=0.25, name='线索#45485', title='机关',
                                  resource='local', owners=(ACTOR,))
        wire = p.build_enter(entity)
        cpu = CPU(wire[12:])
        self.assertEqual(cpu.run(0x3954bf0), (0, len(wire) - 12))
        self.assertEqual(cpu.read(OUTPUT, 4), 2430014)
        self.assertEqual(cpu.read(OUTPUT + 4, 8), ENTITY)
        for offset, size, expected in ((0x5c, 4, 40944), (0x60, 4, 292166), (0x64, 4, 259182),
                (0x68, 4, 10100), (0x6c, 1, 2), (0x6d, 4, 0x3e800000), (0x71, 4, 11),
                (0xed, 4, 0), (0xf1, 4, 0), (0xf5, 1, 1), (0xf6, 8, ACTOR),
                (0x236, 8, 0), (0x23e, 8, 0), (0x246, 1, 0)):
            self.assertEqual(cpu.read(OUTPUT + offset, size), expected, hex(offset))
        for offset, text in ((0xc, entity.name), (0x2c, entity.title), (0x4c, entity.resource)):
            raw = text.encode('utf-8') + b'\0'
            self.assertEqual(bytes(cpu.read(OUTPUT + offset + i, 1) for i in range(len(raw))), raw)
        p.build_enter(replace(entity, name='a' * 31))
        for changes in (dict(name='a' * 32), dict(title='a\0b'), dict(resource='a' * 16), dict(owners=(ACTOR,) * 41)):
            with self.assertRaises(ValueError):
                p.build_enter(replace(entity, **changes))

    def test_original_activate_decoder_zero_single_and_maximum(self):
        for count in (0, 1, 20):
            entities = tuple(ENTITY + i for i in range(count))
            body = struct.pack('>i', count) + struct.pack('>' + 'Q' * count, *entities) + struct.pack('>Q', ACTOR)
            self.assertEqual(p.decode_activate(request(body), ACTOR), entities)
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x3955860), (0, len(body)))
            self.assertEqual(cpu.read(OUTPUT, 4), count)
            self.assertEqual(tuple(cpu.read(OUTPUT + 4 + i * 8, 8) for i in range(count)), entities)
            self.assertEqual(cpu.read(OUTPUT + 0xa4, 8), ACTOR)

    def test_original_activation_and_leave_notify_decoders(self):
        wire = p.build_activate_notify(ENTITY, ACTOR, 0)
        cpu = CPU(wire[12:])
        self.assertEqual(cpu.run(0x38ee8b0), (0, 20))
        self.assertEqual([cpu.read(OUTPUT + offset, size) for offset, size in ((0, 8), (8, 8), (16, 4))], [ENTITY, ACTOR, 0])
        wire = p.build_leave(ENTITY)
        # Primitive38E8430 has stream/output args reversed; exercise the actual scene mux.
        cpu = CPU(struct.pack('>I', p.LEAVE) + wire[12:])
        self.assertEqual(cpu.run(0x3c3c6f0), (0, 12))
        self.assertEqual(cpu.read(OUTPUT + 4, 8), ENTITY)

    def test_rejects_foreign_actor_bad_count_trailing_and_wrong_selector(self):
        body = struct.pack('>iQQ', 1, ENTITY, ACTOR)
        good = request(body)
        wrong_selector = good[:24] + struct.pack('>I', p.ACTIVATE_NOTIFY) + good[28:]
        for wire in (request(body, ACTOR + 1), request(body[:-8] + struct.pack('>Q', ACTOR + 1)),
                     request(struct.pack('>iQ', -1, ACTOR)), request(struct.pack('>iQ', 21, ACTOR)),
                     good[:-1], request(body + b'\0'), wrong_selector):
            with self.subTest(wire=wire.hex()), self.assertRaises(ValueError):
                p.decode_activate(wire, ACTOR)


if __name__ == '__main__':
    unittest.main()
