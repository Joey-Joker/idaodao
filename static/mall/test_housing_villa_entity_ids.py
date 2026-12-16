"""不同角色的本地计数器相同时，共建场景也必须保留两块地上的实体。"""
from copy import deepcopy
from dataclasses import replace
import struct
from types import SimpleNamespace
import unittest

import housing_template_books as books
import housing_villa_placement as place
from housing_placement_protocol import VILLA_CREATE, pack_create_entity
from housing_villa_scene import VillaScene
from static.mall.test_housing_placement_protocol import native_decode, request
from static.mall import test_housing_villa_multi_apply as fixtures


class VillaEntityIdentityTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaMultiApplyTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.home, self.other = self.base.base.home, self.base.base.other
        self.assertEqual(self.store.state.next_guid, self.owner.state.next_guid)
        fixture = self.base.base.fixture
        fixture.terrain.take.return_value = {'points': [
            dict(key=str(land), ok=True, physical_z=50117.375) for land in (self.home, self.other)]}
        villa = self.base.housing.villa
        villa.loaded(None)
        self.assertEqual(villa.poll(fixture.travel), [])
        self.assertTrue(villa.poll(fixture.travel))

    def test_multi_owner_restore_has_distinct_ids_in_save_packets_and_scene_registry(self):
        self.base.save()
        replies = self.base.submit()
        local = set(place.entities(self.store.state.villa_furniture))
        remote = set(place.entities(self.owner.state.villa_furniture))
        self.assertFalse(local & remote)
        scene = VillaScene(self.base.housing)
        scene.remember(replies)
        self.assertEqual(set(scene.entities), local | remote)
        self.assertEqual(len(scene.entities), 2)

    def test_separate_owners_create_distinct_ids_with_equal_next_guid(self):
        actual = []
        for source, land, original in ((self.store, self.home, self.base.base.row),
                                      (self.owner, self.other, self.base.base.fixture.entity)):
            draft = deepcopy(source.state)
            draft.travel = deepcopy(self.store.state.travel)
            draft.travel['instance']['id'] = land
            source._commit(draft)
            row = replace(original, rid=0x7500000000000001)
            version = source.state.villa_furniture['version']
            body = (struct.pack('>ii', 7, 1)+pack_create_entity(row)
                +struct.pack('>BHBH', 2, row.template, 0, 1)+bytes(6)
                +struct.pack('>BQi', 1, land, version))
            self.assertEqual(native_decode(VILLA_CREATE, body), (0, len(body)))
            mall = SimpleNamespace(store=source, actor=source.actor, emit=lambda *args, **kwargs: None)
            housing = SimpleNamespace(store=source, mall=mall, nonce='identity-'+str(land))
            replies = place.edit_land(housing, VILLA_CREATE, request(VILLA_CREATE, body, actor=source.actor))
            self.assertEqual(struct.unpack_from('>ii', replies[0], 12), (7, 0))
            actual.append(struct.unpack_from('>Q', replies[0], 32)[0])
        self.assertEqual(len(set(actual)), 2)

    def test_rebuilt_templates_for_separate_plots_do_not_share_scene_ids(self):
        generated = []
        for source, land in ((self.store, self.home), (self.owner, self.other)):
            draft = deepcopy(source.state)
            layout = books._template_rows(source, land, 1, 50117.375, draft, 0)
            generated.extend(place.entities(layout))
        self.assertEqual(len(generated), 4)
        self.assertEqual(len(set(generated)), 4)

    def test_all_128_plots_have_separate_namespaces_and_existing_ids_are_skipped(self):
        before = self.store.path.read_bytes()
        allocated = []
        for land in place.catalog.local_lands():
            draft = deepcopy(self.store.state)
            rid = place.allocate_entity_guid(self.store, draft, land, set())
            self.assertTrue(0 < rid < 2**64)
            self.assertNotIn(rid, (land, place.floor_rid(land)))
            allocated.append(rid)
        self.assertEqual(len(set(allocated)), 128)
        draft = deepcopy(self.store.state)
        skipped = place.allocate_entity_guid(self.store, draft, self.home, {allocated[0]})
        self.assertNotEqual(skipped, allocated[0])
        self.assertEqual(self.store.path.read_bytes(), before)
