"""本地重建别业模板的协议、材料结算、旋转和重放验证。"""
from copy import deepcopy
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest

import housing_template_books as templates
import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_placement as placement
from native_purchase_store import PurchaseStore
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_placement_protocol import native_decode, request


class ReconstructedVillaTemplateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.actor = 0x10000034fa031
        self.now = [1796055312]
        self.store = PurchaseStore(store_path(self.root, self.actor), self.actor, {},
                                    initial_wallets={'silver': 10_000_000},
                                    wall_clock=lambda: self.now[0])
        if self.store.persisted_sha256 is None:
            self.store._commit(deepcopy(self.store.state))
        self.mall = SimpleNamespace(store=self.store, actor=self.actor, emit=lambda *a, **k: None,
                                    _restore=lambda: None, snapshot_packets=lambda: [])
        self.land = next(iter(catalog.local_lands()))
        auction.world_state(self.store, open_today=True)
        self.now[0] += 600
        self.assertEqual(auction.bid(self.mall, self.land, 500_000, level=100), 0)
        self.now[0] = auction.world_state(self.store)['lots'][str(self.land)][3]
        draft = deepcopy(self.store.state)
        origin = dict(map_id=10010, x=165600, y=66883, z=300, layer=0, direction=0.)
        target = dict(origin, map_id=catalog.MAP, x=86400, y=316800, z=50117)
        draft.travel.update(location=origin, instance=dict(id=self.land, plane_id=catalog.PLANE,
            map_id=catalog.MAP, origin=origin, location=target, created=self.now[0],
            phase='active', session='template-test', hp={}, dead=[], casts=[]))
        draft.villa_templates = [5, 6, 7]
        draft.villa_schemes = dict(slots={}, receipts={}, applications={})
        draft.furniture = {502: 1, 601: 1, 506: 1, 569: 1, 508: 1, 586: 1, 507: 1, 577: 1}
        self.store._commit(draft)
        self.housing = SimpleNamespace(store=self.store, mall=self.mall, nonce='template-test',
            villa=SimpleNamespace(ready=(self.land, 'template-scene'), surface_z=50117.375,
                                  edits=[]))

    def apply_body(self, template, rotation):
        return (struct.pack('>iQiQ', 1, template, 1, self.land)
                + struct.pack('>I', 1) + b'\0' + struct.pack('>i', rotation))

    def apply(self, template, rotation):
        body = self.apply_body(template, rotation)
        return templates.reconstructed_request(
            self.store, self.housing, templates.TEMPLATE_APPLY,
            request(templates.TEMPLATE_APPLY, body, actor=self.actor))

    def test_all_rebuilt_templates_apply_and_settle_real_catalog_materials(self):
        for version, (template, rotation) in enumerate(((1, 0), (5, 1), (6, 2), (7, 3)), 1):
            with self.subTest(template=template):
                replies = self.apply(template, rotation)
                self.assertEqual(struct.unpack_from('>iiQ', replies[0], 12), (0, 1, template))
                rows = tuple(placement.entities(self.store.state.villa_furniture).values())
                self.assertEqual(len(rows), 2)
                self.assertTrue(all(row.parent == self.land for row in rows))
                for actual, expected in zip(rows[0].rotation, ((0., 0., 0., 1.),
                        (0., 0., -2**-.5, 2**-.5), (0., 0., -1., 0.),
                        (0., 0., -2**-.5, -2**-.5))[rotation]):
                    self.assertAlmostEqual(actual, expected, places=6)
                self.assertEqual(self.store.state.villa_furniture['version'], version)
                for packet in replies:
                    mid = int.from_bytes(packet[4:8], 'big')
                    if mid == 0x7211:
                        self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
                    elif mid == 0x7292:
                        cpu = CPU(packet[12:])
                        cpu.reg.update(rdx=mid, r8=STREAM)
                        self.assertEqual(cpu.run(0x3bac610), (0, len(packet)-12))
                expected = templates.TEMPLATE_RULES[template]['furniture']
                self.assertEqual({row.template for row in rows}, set(expected))

    def test_template_detail_has_native_shape_and_local_material_summary(self):
        body = struct.pack('>iiQ', 1, 1, 5)
        packet, = templates.reconstructed_request(
            self.store, self.housing, templates.TEMPLATE_QUERY,
            request(templates.TEMPLATE_QUERY, body, actor=self.actor))
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), templates.TEMPLATE_QUERY_REPLY)
        cpu = CPU(packet[12:])
        cpu.reg.update(rdx=templates.TEMPLATE_QUERY_REPLY, r8=STREAM)
        self.assertEqual(cpu.run(0x3bac610), (0, len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT, 4), 0)
        self.assertEqual(cpu.read(OUTPUT+4, 4), 1)

    def test_local_template_materials_match_each_native_style_family(self):
        styles = {1: 'E_TAG_SUSHI', 5: 'E_TAG_HUIPAI', 6: 'E_TAG_GUGONG', 7: 'E_TAG_PASTORAL'}
        for template, style in styles.items():
            with self.subTest(template=template):
                self.assertEqual({catalog.furniture()[tid]['eTagType']
                                  for tid in templates.TEMPLATE_RULES[template]['furniture']}, {style})

    def test_replay_is_ack_only_and_rolls_back_on_missing_material(self):
        body = self.apply_body(5, 0)
        packet = request(templates.TEMPLATE_APPLY, body, actor=self.actor)
        first = templates.reconstructed_request(self.store, self.housing,
                                                templates.TEMPLATE_APPLY, packet)
        before = self.store.path.read_bytes()
        self.assertEqual(templates.reconstructed_request(self.store, self.housing,
                         templates.TEMPLATE_APPLY, packet), [first[0]])
        self.assertEqual(self.store.path.read_bytes(), before)

        draft = deepcopy(self.store.state)
        draft.villa_furniture = {}
        draft.furniture = {506: 0, 569: 0}
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        failed = self.apply(5, 0)
        self.assertEqual(struct.unpack_from('>iiQ', failed[0], 12), (-1, 1, 5))
        self.assertEqual(self.store.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
