"""明确土地的修边只请求权威重建；覆盖旧版本、大水面、权限和保存失败。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from housing_furniture import HousingFurniture
import housing_villa_auction as auction
import housing_villa_dig_protocol as wire
import housing_villa_protocol as scene_wire
import housing_villa_scene as scene
import housing_villa_water_state as state
import native_purchase_store as saves
from static.mall import test_housing_villa_water as fixtures
from static.mall import test_housing_villa_public_water as public_fixtures
from static.mall.test_housing_villa_dig_protocol import land_payload
from static.mall.test_housing_placement_protocol import native_decode, request


def repair(housing, land, **fields):
    values = dict(operation=0, version=0, dirty=1, mode=0, cubes=())
    values.update(fields)
    return request(wire.REQUEST, struct.pack('>i', 1)+land_payload(land, **values),
                   actor=housing.store.actor)


def dispatch(housing, packet):
    return HousingFurniture.handle_request(housing, wire.REQUEST, packet)


class ScopedRepairTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaWaterTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.housing, self.store, self.owner = self.base.housing, self.base.store, self.base.owner
        self.land = self.base.land

    def check_success(self, housing, land, packets):
        _, layouts = state.load(housing.store, auction.world_state(housing.store), scene.area_access(housing.store))
        self.assertEqual(wire.decode_reply(packets[0][12:]),
                         (0, (wire.LandResult(0, layouts[land].get('version', 0), land),)))
        for p in packets:
            mid = int.from_bytes(p[4:8], 'big')
            if mid in (wire.REPLY, 0x71BF, 0x7303, 0x7216):
                self.assertEqual(native_decode(mid, p[12:]), (0, len(p)-12))
        for loaded in housing.villa.surfaces:
            self.assertIn(scene_wire.building_dig_sync(loaded, water=layouts[loaded].get('water')), packets)
            self.assertIn(scene_wire.version_sync(loaded, layouts[loaded].get('version', 0)), packets)

    def corrupt(self):
        self.base.submit()
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['water']['borders'] = []
        self.owner._commit(draft)

    def test_explicit_partner_land_returns_its_version_and_preserves_materials_on_repeat(self):
        self.corrupt()
        inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                       for s in (self.store, self.owner)]
        before = deepcopy(self.owner.state.villa_furniture)
        packet = repair(self.housing, self.land, version=0)
        first = dispatch(self.housing, packet)
        self.check_success(self.housing, self.land, first)
        self.assertEqual(self.owner.state.villa_furniture['version'], before['version']+1)
        self.assertEqual(self.owner.state.villa_furniture['water']['cells'], before['water']['cells'])
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets) for s in (self.store, self.owner)], inventories)
        current = self.base.snapshot()
        self.assertEqual(dispatch(self.housing, packet), first)
        self.assertEqual(self.base.snapshot(), current)

    def test_completion_uses_requested_land_when_multiple_lands_are_loaded(self):
        self.base.submit(self.base.multi())
        before = self.base.snapshot()
        self.check_success(self.housing, self.base.home, dispatch(self.housing, repair(self.housing, self.base.home)))
        self.assertEqual(self.base.snapshot(), before)

    def test_311_borders_recover_from_constant_size_request_and_persist(self):
        draft = deepcopy(self.owner.state)
        cells = [[x, y, 1] for y in range(12) for x in range(47) if y == 0 or x % 2 == 0]
        draft.villa_furniture['water'] = dict(height=self.base.villa.surfaces[self.land], cells=cells, borders=[])
        self.owner._commit(draft)
        packet = repair(self.housing, self.land)
        self.assertEqual(len(packet), 63)
        packets = dispatch(self.housing, packet)
        self.check_success(self.housing, self.land, packets)
        water = self.owner.state.villa_furniture['water']
        self.assertEqual(len(water['borders']), 311)
        self.assertEqual(water['cells'], cells)
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, self.owner.state.villa_furniture)

    def test_unknown_unloaded_and_revoked_land_do_not_change_saves(self):
        self.corrupt()
        before = self.base.snapshot()
        for land in (0x7300000000000007, 1):
            packets = dispatch(self.housing, repair(self.housing, land))
            self.assertEqual(len(packets), 1)
            self.assertEqual(wire.decode_reply(packets[0][12:])[0], -1)
            self.assertEqual(self.base.snapshot(), before)
        with patch.object(self.base.villa, 'surfaces', {self.base.home: 50118.25}):
            self.assertEqual(len(dispatch(self.housing, repair(self.housing, self.land))), 1)
            self.assertEqual(self.base.snapshot(), before)
        world = auction.world_state(self.store); world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.assertEqual(len(dispatch(self.housing, repair(self.housing, self.land))), 1)
        self.assertEqual(self.base.snapshot(), before)

    def test_repair_marker_cannot_carry_edits_or_negative_version(self):
        self.corrupt()
        before = self.base.snapshot()
        for fields in (dict(version=-1), dict(operation=1), dict(mode=1), dict(dirty=2),
                       dict(cubes=((1, 2, 0, 1),)), dict(pools=((1, 1, 1, 1),)),
                       dict(borders=(fixtures.boundary(self.land),))):
            with self.subTest(fields=fields):
                packets = dispatch(self.housing, repair(self.housing, self.land, **fields))
                self.assertEqual(len(packets), 1)
                self.assertEqual(wire.decode_reply(packets[0][12:])[0], -1)
                self.assertEqual(self.base.snapshot(), before)

    def test_failed_save_does_not_report_success_or_publish_snapshot(self):
        self.corrupt()
        _, observer, _ = self.base.base.owner_view()
        before = self.base.snapshot()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('scoped repair save failure')):
            packets = dispatch(self.housing, repair(self.housing, self.land))
        self.assertEqual(wire.decode_reply(packets[0][12:])[0], -1)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x71BF for p in packets))
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(observer.edits, [])

    def test_public_land_is_explicitly_correlated(self):
        fixture = public_fixtures.VillaPublicWaterTests()
        fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.submit(fixture.frame(fixture.seam()))
        packets = dispatch(fixture.housing, repair(fixture.housing, fixture.public))
        self.check_success(fixture.housing, fixture.public, packets)
        self.assertEqual(len(fixture.borders(fixture.public)), 1)
