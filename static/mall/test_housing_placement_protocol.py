"""Exercise furniture edit packets against the retained native decoders."""

import json
from pathlib import Path
import struct
import unittest

from housing_placement_protocol import (
    ENTITY_ADD, ENTITY_MOVE, ENTITY_REMOVE, ENTITY_STATUS, ENTITY_INTERACT, INTERACT_CREATE,
    SUMERU_CREATE, SUMERU_ENTER, SUMERU_EXIT, SUMERU_MOVE, SUMERU_RECYCLE,
    VILLA_ACTOR_LAND_QUERY, VILLA_CREATE, VILLA_ENTER, VILLA_MOVE, VILLA_RECYCLE,
    decode_edit, decode_enter, decode_exit, edit_reply, enter_reply, entity_update, exit_reply, owner_sync,
)
from static.mall.emulate_empty_actor import CPU, STREAM


ACTOR = 0x10000034FA033
LOCAL = 0x7200000000000101
REAL = 0x7200000000000201
LAND = 0x7200000000000001
CONTRACT = Path(__file__).with_name('housing_placement_native_contract_20261119.json')


def request(mid, payload, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(payload), mid, 1, actor, mid) + payload


def native_decode(mid, payload):
    cpu = CPU(payload)
    cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
    if mid in (ENTITY_ADD, ENTITY_MOVE, ENTITY_REMOVE, ENTITY_STATUS, ENTITY_INTERACT, 0x7216):
        dispatcher = 0x3BBA900
    elif mid in (INTERACT_CREATE, INTERACT_CREATE+1, VILLA_ENTER, VILLA_ENTER+1,
                 VILLA_ACTOR_LAND_QUERY, VILLA_ACTOR_LAND_QUERY+1, 0x7279, 0x727A,
                 0x72C0, 0x72C1, 0x72F6, 0x7303, 0x7304):
        dispatcher = 0x3BAC610
    else:
        dispatcher = 0x3BB73C0 if mid >= 0x7100 else 0x3B74C50
    status, consumed = cpu.run(dispatcher)
    return (status - 2**32 if status >= 2**31 else status), consumed


class HousingPlacementProtocolTests(unittest.TestCase):
    def test_original_create_samples(self):
        data = json.loads(CONTRACT.read_bytes())['native_packets']
        expected = {VILLA_CREATE: (7, ((LAND, 12),)), SUMERU_CREATE: (None, ())}
        for row in data:
            mid = int(row['message'], 16)
            native = bytes.fromhex(row['body'])
            if mid in expected:
                with self.subTest(mid=mid):
                    cmd = decode_edit(mid, ACTOR, request(mid, native))
                    self.assertEqual(native_decode(mid, native), (0, len(native)))
                    self.assertEqual((cmd.operation, cmd.lands), expected[mid])
                    entity, = cmd.entities
                    self.assertEqual((entity.rid, entity.template, entity.parent), (LOCAL, 3021, 0))
                    self.assertEqual(entity.position, (67140.0, 100910.0, 42366.0))
                    self.assertEqual(entity.rotation, (0.0, 0.0, 0.0, 1.0))
                    self.assertEqual((entity.scale, entity.attach_index), (10, 0))
                    self.assertEqual(cmd.merged, ())
                    self.assertEqual(cmd.sources, ((0, ()),) if mid == VILLA_CREATE else ())
            elif mid == VILLA_CREATE + 1:
                error, = struct.unpack_from('>i', native, 4)
                fields = dict(operation=7, error=error)
                if not error:
                    fields.update(mappings=((LOCAL, REAL),), lands=((LAND, 13),))
                self.assertEqual(edit_reply(VILLA_CREATE, **fields)[12:], native)
                self.assertEqual(native_decode(mid, native), (0, len(native)))
            elif mid == SUMERU_CREATE + 1:
                self.assertEqual(edit_reply(SUMERU_CREATE, mappings=((LOCAL, REAL),))[12:], native)
                self.assertEqual(native_decode(mid, native), (0, len(native)))

    def test_villa_create_preserves_bag_warehouse_and_merge(self):
        place = struct.pack('>QiQ7fBBHBB4B', LOCAL, 3427, LAND,
                            67140., 100910., 42366., 0., 0., 0., 1.,
                            7, 20, 12, 2, 1, 8, 9, 10, 11)
        other = LAND + 27
        merged = struct.pack('>Qi4f', other, 3428, 0., 0., 1., 0.)
        payload = struct.pack('>ii', 12, 2) + place * 2
        payload += struct.pack('>BBHBHBH', 1, 2, 17, 2, 3427, 7, 2)
        payload += struct.pack('>i', 1) + merged + struct.pack('>BBBQi', 1, 1, 1, LAND, 33)
        self.assertEqual(native_decode(VILLA_CREATE, payload), (0, len(payload)))
        edit = decode_edit(VILLA_CREATE, ACTOR, request(VILLA_CREATE, payload))
        self.assertEqual(edit.sources, ((1, (2, 17)), (2, (3427, 7, 2))))
        self.assertEqual(edit.merged, ((other, 3428, 0., 0., 1., 0.),))
        self.assertEqual((edit.create_first, edit.use_unbound_only, edit.lands), (1, 1, ((LAND, 33),)))
        self.assertEqual((edit.entities[0].mask, edit.entities[0].color), (7, bytes((8, 9, 10, 11))))
        self.assertEqual(native_decode(VILLA_CREATE, payload[:-1])[0], -2)
        with self.assertRaisesRegex(ValueError, 'Truncated'):
            decode_edit(VILLA_CREATE, ACTOR, request(VILLA_CREATE, payload[:-1]))

    def test_move_recycle_and_replies_match_both_native_dispatchers(self):
        movement = struct.pack('>iQ7fQBBHB4s', 1, REAL, 67400., 101200., 42366.,
                               0., 0., 1., 0., LAND, 2, 15, 3, 1, b'\x12\x23\x34\x45')
        recycle = struct.pack('>iQ', 1, REAL)
        merged = struct.pack('>iQi4f', 1, LAND+24, 3021, 0., 0., 1., 0.)
        land = struct.pack('>BQi', 1, LAND, 13)
        for mid, payload in (
            (SUMERU_MOVE, movement + merged),
            (SUMERU_RECYCLE, recycle + merged),
            (VILLA_MOVE, struct.pack('>i', 17) + movement + merged + land),
            (VILLA_RECYCLE, struct.pack('>i', 18) + recycle + merged + land),
        ):
            with self.subTest(mid=mid):
                self.assertEqual(native_decode(mid, payload), (0, len(payload)))
                cmd = decode_edit(mid, ACTOR, request(mid, payload))
                self.assertEqual(cmd.merged, ((LAND+24, 3021, 0., 0., 1., 0.),))
                entity, = cmd.entities
                if mid in (SUMERU_MOVE, VILLA_MOVE):
                    self.assertEqual((entity.rid, entity.parent), (REAL, LAND))
                    self.assertEqual(entity.position, (67400., 101200., 42366.))
                    self.assertEqual((entity.mask, entity.scale, entity.attach_index, entity.mirror), (2, 15, 3, 1))
                else:
                    self.assertEqual(entity, REAL)
                reply = edit_reply(mid, operation=cmd.operation, lands=cmd.lands)[12:]
                self.assertEqual(native_decode(mid+1, reply), (0, len(reply)))
                self.assertNotEqual(native_decode(mid, payload[:-1])[0], 0)
                with self.assertRaisesRegex(ValueError, 'Truncated'):
                    decode_edit(mid, ACTOR, request(mid, payload[:-1]))
                with self.assertRaisesRegex(ValueError, 'Trailing'):
                    decode_edit(mid, ACTOR, request(mid, payload+b'\0'))

    def test_owner_identity_room_entry_and_edit_bounds(self):
        target = struct.pack('>Q', ACTOR)
        self.assertEqual(decode_enter(ACTOR, request(SUMERU_ENTER, target)), ACTOR)
        decode_exit(ACTOR, request(SUMERU_EXIT, b'\0'))
        for mid, payload in ((SUMERU_ENTER, target), (SUMERU_ENTER+1, enter_reply(ACTOR)[12:]),
                             (0x3568, owner_sync(ACTOR, -.2652)[12:]),
                             (SUMERU_EXIT, b'\0'), (SUMERU_EXIT+1, exit_reply()[12:])):
            self.assertEqual(native_decode(mid, payload), (0, len(payload)))
            self.assertNotEqual(native_decode(mid, payload[:-1])[0], 0)
        with self.assertRaisesRegex(ValueError, 'actor mismatch'):
            decode_enter(ACTOR, request(SUMERU_ENTER, target, actor=ACTOR+1))
        with self.assertRaisesRegex(ValueError, 'Invalid Sumeru exit'):
            decode_exit(ACTOR, request(SUMERU_EXIT, b'\1'))
        with self.assertRaisesRegex(ValueError, 'actor mismatch'):
            decode_edit(SUMERU_RECYCLE, ACTOR, request(SUMERU_RECYCLE, bytes(8), actor=ACTOR+1))
        for mid, prefix, limit in ((SUMERU_RECYCLE, b'', 100), (VILLA_RECYCLE, bytes(4), 500)):
            for count in (-1, limit+1):
                payload = prefix + struct.pack('>i', count)
                self.assertNotEqual(native_decode(mid, payload)[0], 0)
                with self.assertRaisesRegex(ValueError, 'count'):
                    decode_edit(mid, ACTOR, request(mid, payload))

    def test_world_entity_updates_retain_original_transform_and_status_counts(self):
        place = struct.pack('>iQiQ7fBBHBB4s', 1, REAL, 3427, LAND,
                            67140., 100910., 42366., 0., 0., 0., 1.,
                            7, 20, 12, 2, 1, bytes((8, 9, 10, 11)))
        move = struct.pack('>iQ7fQBBHB4s', 1, REAL,
                           67150., 100950., 42366., 0., 0., 0., 1.,
                           LAND, 7, 20, 12, 1, bytes((8, 9, 10, 11)))
        recycle = struct.pack('>iQ', 1, REAL)
        merged = ((LAND+24, 3428, 0., 0., 0., 1.),)
        tail = struct.pack('>iQi4f', 1, *merged[0])
        for action, notification, rows in (
            (SUMERU_CREATE, ENTITY_ADD, place),
            (SUMERU_MOVE, ENTITY_MOVE, move),
            (SUMERU_RECYCLE, ENTITY_REMOVE, recycle),
        ):
            with self.subTest(notification=notification):
                wire = request(action, rows+tail)
                current = decode_edit(action, ACTOR, wire)
                payload = entity_update(notification, current.entities, merged=merged)[12:]
                self.assertEqual(payload, rows+tail+(bytes(8) if notification == ENTITY_ADD else b''))
                self.assertEqual(native_decode(notification, payload), (0, len(payload)))
                self.assertNotEqual(native_decode(notification, payload[:-1])[0], 0)


if __name__ == '__main__':
    unittest.main()
