"""风水材料原始字段传递；不启用概率或写入正式角色。"""
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import housing_legacy_protocol as protocol


class HouseMaterialWireTests(unittest.TestCase):
    def setUp(self):
        self.mall = SimpleNamespace(actor=123)

    def request(self, mid, body, *, actor=123):
        packet = (struct.pack('>II', 28 + len(body), mid) + bytes(8)
                  + struct.pack('>QI', actor, mid) + body)
        return protocol.handle(self.mall, mid, packet, world=None, identity=None)

    def prefix(self, mid):
        if mid == protocol.HOUSE_BUILD_REQ:
            return struct.pack('>iQ', 1001, 0)
        return struct.pack('>Q', 456)

    def test_original_ui_zero_metadata_preserves_item_and_quantity(self):
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            for item_id in (575003, 575004):
                for quantity in (1, 3):
                    with self.subTest(opcode=hex(mid), item=item_id, quantity=quantity):
                        body = self.prefix(mid) + struct.pack('>B5i', 1, item_id, quantity, 0, 0, 0)
                        expected = dict(use_fs=1, fs_material=dict(
                            item_id=item_id, quantity=quantity, tags=(), quality=0, value_level=0))
                        expected.update(house=1001, land=0) if mid == protocol.HOUSE_BUILD_REQ else expected.update(rid=456)
                        with patch.object(protocol, '_mutate', return_value=[b'reached']) as mutate, patch.object(
                                protocol, '_near_city_clerk', return_value=True):
                            self.assertEqual(self.request(mid, body), [b'reached'])
                        self.assertEqual(mutate.call_args.kwargs, expected)
                        self.assertEqual(len(body), 33 if mid == protocol.HOUSE_BUILD_REQ else 29)

    def test_tag_order_quality_and_value_level_are_retained_as_untrusted_input(self):
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            for tags in ((40002,), (40002, 10000, 40002), tuple(range(16))):
                with self.subTest(opcode=hex(mid), tags=tags):
                    material = struct.pack('>Biii', 1, 575003, 3, len(tags))
                    material += struct.pack(f'>{len(tags) + 2}i', *tags, 5, 160)
                    with patch.object(protocol, '_mutate', return_value=[]) as mutate, patch.object(
                            protocol, '_near_city_clerk', return_value=True):
                        self.request(mid, self.prefix(mid) + material)
                    self.assertEqual(mutate.call_args.kwargs['fs_material'], dict(
                        item_id=575003, quantity=3, tags=tags, quality=5, value_level=160))

    def test_disabled_material_preserves_wire_fields_without_enabling_use(self):
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            with self.subTest(opcode=hex(mid)):
                body = self.prefix(mid) + struct.pack('>B6i', 0, 575004, -3, 1, 40002, 5, 160)
                with patch.object(protocol, '_mutate', return_value=[]) as mutate, patch.object(
                        protocol, '_near_city_clerk', return_value=True):
                    self.request(mid, body)
                self.assertEqual(mutate.call_args.kwargs['use_fs'], 0)
                self.assertEqual(mutate.call_args.kwargs['fs_material'], dict(
                    item_id=575004, quantity=-3, tags=(40002,), quality=5, value_level=160))

    def test_full_width_project_and_land_identifiers_are_preserved(self):
        material = struct.pack('>B5i', 1, 575004, 1, 0, 0, 0)
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            with self.subTest(opcode=hex(mid)):
                identity = 2**64 - 1
                prefix = struct.pack('>iQ', 1001, identity) if mid == protocol.HOUSE_BUILD_REQ else struct.pack('>Q', identity)
                with patch.object(protocol, '_mutate', return_value=[]) as mutate:
                    self.request(mid, prefix + material)
                self.assertEqual(mutate.call_args.kwargs['land' if mid == protocol.HOUSE_BUILD_REQ else 'rid'], identity)

    def test_invalid_use_and_tag_counts_never_reach_transaction(self):
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            for use, tags in ((2, 0), (255, 0), (1, -1), (1, 17), (1, 2**31 - 1)):
                with self.subTest(opcode=hex(mid), use=use, tag_count=tags):
                    body = self.prefix(mid) + struct.pack('>B5i', use, 575003, 1, tags, 0, 0)
                    with patch.object(protocol, '_mutate') as mutate:
                        self.assertEqual(self.request(mid, body), [])
                    mutate.assert_not_called()

    def test_every_truncated_body_is_rejected_before_transaction(self):
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            for tags in ((), (10000, 40002), tuple(range(16))):
                material = struct.pack('>Biii', 1, 575004, 3, len(tags))
                body = self.prefix(mid) + material + struct.pack(f'>{len(tags) + 2}i', *tags, 0, 0)
                for size in range(len(body)):
                    with self.subTest(opcode=hex(mid), tags=len(tags), truncated_size=size):
                        with patch.object(protocol, '_mutate') as mutate:
                            self.assertEqual(self.request(mid, body[:size]), [])
                        mutate.assert_not_called()

    def test_trailing_bytes_are_rejected_before_transaction(self):
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            for suffix in (b'\0', bytes(4), bytes(64)):
                with self.subTest(opcode=hex(mid), trailing=len(suffix)):
                    body = self.prefix(mid) + struct.pack('>B5i', 1, 575003, 1, 0, 0, 0) + suffix
                    with patch.object(protocol, '_mutate') as mutate:
                        self.assertEqual(self.request(mid, body), [])
                    mutate.assert_not_called()

    def test_foreign_actor_is_rejected_before_transaction(self):
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            with self.subTest(opcode=hex(mid)):
                body = self.prefix(mid) + struct.pack('>B5i', 1, 575003, 1, 0, 0, 0)
                with patch.object(protocol, '_mutate') as mutate:
                    self.assertEqual(self.request(mid, body, actor=124), [])
                mutate.assert_not_called()


if __name__ == '__main__':
    unittest.main()
