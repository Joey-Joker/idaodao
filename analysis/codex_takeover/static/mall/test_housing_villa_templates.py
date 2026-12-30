"""别业模板协议边界与本地重建详情。"""
from copy import deepcopy
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest

import housing_template_books as templates
from native_purchase_store import PurchaseStore
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU, STREAM
from static.mall.test_housing_placement_protocol import request


class VillaTemplateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.actor = 0x10000034fa031
        self.store = PurchaseStore(store_path(Path(temporary.name), self.actor), self.actor, {},
                                   wall_clock=lambda: 1796055312)
        draft = deepcopy(self.store.state)
        draft.villa_templates = [5, 6, 7]
        draft.furniture = {3021: 3}
        self.store._commit(draft)
        self.housing = SimpleNamespace(store=self.store, nonce='villa-template-boundary',
            mall=SimpleNamespace(_restore=lambda: None, snapshot_packets=lambda: []))

    def decode(self, mid, body):
        cpu = CPU(body)
        cpu.reg.update(rdx=mid, r8=STREAM)
        self.assertEqual(cpu.run(0x3bac610), (0, len(body)))
        return cpu

    def apply_body(self, template, access=b'\0'):
        return (struct.pack('>iQiQ', 1, template, 1, 0x7300000000000001)
                + struct.pack('>I', len(access)) + access + struct.pack('>i', 3))

    def test_all_local_templates_return_successful_native_decodable_details(self):
        before = self.store.path.read_bytes()
        for template in (1, 5, 6, 7):
            body = struct.pack('>iiQ', 1, 1, template)
            self.decode(templates.TEMPLATE_QUERY, body)
            packet, = templates.reconstructed_request(self.store, self.housing,
                templates.TEMPLATE_QUERY, request(templates.TEMPLATE_QUERY, body, actor=self.actor))
            self.decode(templates.TEMPLATE_QUERY_REPLY, packet[12:])
            self.assertEqual(struct.unpack_from('>ii', packet, 12), (0, 1))
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_apply_without_owned_loaded_land_fails_without_saving(self):
        before = self.store.path.read_bytes()
        body = self.apply_body(5)
        self.decode(templates.TEMPLATE_APPLY, body)
        replies = templates.reconstructed_request(self.store, self.housing,
            templates.TEMPLATE_APPLY, request(templates.TEMPLATE_APPLY, body, actor=self.actor))
        self.assertEqual(len(replies), 2)
        self.assertEqual(struct.unpack_from('>iiQ', replies[0], 12), (-1, 1, 5))
        self.decode(templates.TEMPLATE_APPLY_REPLY, replies[0][12:])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_access_code_boundary_does_not_crash_or_apply_the_template(self):
        before = self.store.path.read_bytes()
        for access in (b'\0', b'x'*63+b'\0'):
            body = self.apply_body(5, access)
            self.decode(templates.TEMPLATE_APPLY, body)
            replies = templates.reconstructed_request(self.store, self.housing,
                templates.TEMPLATE_APPLY, request(templates.TEMPLATE_APPLY, body, actor=self.actor))
            self.assertEqual(len(replies), 2)
        for access in (b'', b'x', b'\0x\0', b'x'*64+b'\0'):
            body = self.apply_body(5, access)
            self.assertEqual(templates.reconstructed_request(self.store, self.housing,
                templates.TEMPLATE_APPLY, request(templates.TEMPLATE_APPLY, body, actor=self.actor)), [])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_truncation_trailing_fields_and_wrong_actor_are_rejected(self):
        before = self.store.path.read_bytes()
        for mid, body in ((templates.TEMPLATE_QUERY, struct.pack('>iiQ', 1, 1, 5)),
                          (templates.TEMPLATE_APPLY, self.apply_body(5))):
            for size in range(len(body)):
                self.assertEqual(templates.reconstructed_request(self.store, self.housing, mid,
                    request(mid, body[:size], actor=self.actor)), [])
            self.assertEqual(templates.reconstructed_request(self.store, self.housing, mid,
                request(mid, body+b'\0', actor=self.actor)), [])
            self.assertEqual(templates.reconstructed_request(self.store, self.housing, mid,
                request(mid, body, actor=self.actor+1)), [])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_empty_and_multiple_land_requests_are_rejected(self):
        for count in (0, 2):
            body = (struct.pack('>iQi', 1, 5, count)
                    + b''.join(struct.pack('>Q', 0x7300000000000001+i) for i in range(count))
                    + struct.pack('>I', 1)+b'\0'+struct.pack('>i', 0))
            self.decode(templates.TEMPLATE_APPLY, body)
            self.assertEqual(templates.reconstructed_request(self.store, self.housing,
                templates.TEMPLATE_APPLY, request(templates.TEMPLATE_APPLY, body, actor=self.actor)), [])


if __name__ == '__main__':
    unittest.main()
