"""临时真实角色档验证别业方案保存、原协议查询和改名。"""
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
import housing_villa_schemes as schemes
from housing_villa_scene import VillaScene
from housing_villa_auction import SAVE_FAILED
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE
from housing_template_books import snapshot
from native_purchase_store import PurchaseError
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_placement_protocol import request
from static.mall import test_housing_villa_placement as fixtures


class VillaSchemeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.VillaPlacementTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.store = self.fixture.store
        self.housing = self.fixture.housing
        self.housing.emit = self.housing.mall.emit
        self.housing.villa = VillaScene(self.housing)
        self.land = self.fixture.land
        created = self.fixture.submit(VILLA_CREATE, self.fixture.frame(VILLA_CREATE))[0]
        rid, = struct.unpack_from('>Q', created, 32)
        self.item = replace(self.fixture.item, rid=rid)

    def decode(self, mid, payload):
        cpu = CPU(payload)
        cpu.reg.update(rdx=mid, r8=STREAM)
        self.assertEqual(cpu.run(0x3bac610), (0, len(payload)))
        return cpu

    def client(self, name='临溪旧筑', photo=b'\xff\xd8\xff\xd9', timestamp=1795840000):
        desc = name.encode()+b'\0'
        return struct.pack('>I', len(photo))+photo+struct.pack('>I', len(desc))+desc+struct.pack('>ii', timestamp, 0)

    def save(self, index=0, *, land=None, client=None):
        payload = struct.pack('>iiiQ', 0, index, 1, self.land if land is None else land)
        payload += self.client() if client is None else client
        return self.packet(schemes.SAVE, payload)

    def packet(self, mid, payload):
        self.decode(mid, payload)
        return request(mid, payload, actor=self.store.actor)

    def submit(self, mid, packet, *, housing=None, error=0):
        replies = schemes.handle(self.housing if housing is None else housing, mid, packet)
        for reply in replies:
            opcode = int.from_bytes(reply[4:8], 'big')
            if opcode in (schemes.RENAME_REPLY, schemes.DETAIL_REPLY, schemes.SAVE_REPLY, 0x728A):
                cpu = self.decode(opcode, reply[12:])
                if opcode != 0x728A:
                    self.assertEqual(cpu.read(OUTPUT, 4), error & 0xffffffff)
        return replies

    def test_save_reload_batch_query_and_rename_preserve_real_layout_and_inventory(self):
        inventory = (deepcopy(self.store.state.items), deepcopy(self.store.state.furniture))
        command = self.save(3)
        saved = self.submit(schemes.SAVE, command)
        self.assertEqual(struct.unpack_from('>iiiiQQ', saved[0], 12), (0, 0, 4, 1, self.land, 4))
        cpu = self.decode(0x728A, saved[1][12:])
        self.assertEqual(cpu.read(OUTPUT, 4), 4)
        self.assertEqual([cpu.read(OUTPUT+4+i*8, 8) for i in range(4)], [0, 0, 0, 4])
        record = deepcopy(self.store.state.villa_schemes['slots']['3'])
        self.assertEqual(placement.entities(record['layout']), {self.item.rid: self.item})
        self.assertEqual(record['layout']['receipts'], {})
        self.assertEqual((self.store.state.items, self.store.state.furniture), inventory)
        disk = self.store.path.read_bytes()
        self.assertEqual(self.submit(schemes.SAVE, command), [saved[0]])
        self.assertEqual(self.store.path.read_bytes(), disk)

        moved = replace(self.item, position=(88000., 318000., 23000.))
        self.fixture.submit(VILLA_MOVE, self.fixture.frame(VILLA_MOVE, rows=(moved,), version=1))
        self.assertNotEqual(placement.entities(self.store.state.villa_furniture), placement.entities(record['layout']))
        self.assertEqual(self.store.state.villa_schemes['slots']['3'], record)
        reopened = self.fixture.reopen()
        self.assertEqual(reopened.state.villa_schemes, self.store.state.villa_schemes)
        self.housing.store = reopened
        self.store = reopened
        query = self.packet(schemes.DETAIL, struct.pack('>ii4Q', 0, 4, 0, 0, 0, 4))
        replies = self.submit(schemes.DETAIL, query)
        self.assertEqual(len(replies), 1)
        cpu = self.decode(schemes.DETAIL_REPLY, replies[0][12:])
        self.assertEqual(cpu.read(OUTPUT+8, 8), 4)
        self.assertEqual(cpu.read(OUTPUT+20, 8), self.store.actor)
        self.assertEqual(cpu.read(OUTPUT+36, 4), 1)
        self.assertEqual(cpu.read(OUTPUT+40, 8), self.land)
        self.assertEqual(cpu.read(OUTPUT+0x1e05c, 4), 1)
        self.assertEqual((cpu.read(OUTPUT+0x1e060, 2), cpu.read(OUTPUT+0x1e062, 2)), (3021, 1))

        renamed = self.packet(schemes.RENAME, struct.pack('>iQ', 0, 4)+self.client('新名', photo=b'', timestamp=0))
        before = deepcopy(self.store.state.villa_furniture)
        replies = self.submit(schemes.RENAME, renamed)
        self.assertEqual(struct.unpack_from('>iiQ', replies[0], 12), (0, 0, 4))
        after = self.store.state.villa_schemes['slots']['3']
        photo, desc, stamp = schemes.client_info(bytes.fromhex(after['client']))
        self.assertEqual((photo, desc, stamp), (b'\xff\xd8\xff\xd9', '新名'.encode()+b'\0', 1795840000))
        self.assertEqual(after['layout'], record['layout'])
        self.assertEqual(self.store.state.villa_furniture, before)
        self.assertEqual((self.store.state.items, self.store.state.furniture), inventory)

    def test_save_failure_rolls_back_and_retry_then_replay_does_not_overwrite_newer_scheme(self):
        command = self.save()
        before = self.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk full')):
            reply = self.submit(schemes.SAVE, command, error=SAVE_FAILED)
        self.assertIn(b'disk full', reply[1])
        self.assertEqual(self.store.state.villa_schemes, {})
        self.assertEqual(self.store.path.read_bytes(), before)
        first = self.submit(schemes.SAVE, command)[0]
        self.submit(schemes.SAVE, self.save(client=self.client('第二版')))
        state = deepcopy(self.store.state.villa_schemes)
        disk = self.store.path.read_bytes()
        self.assertEqual(self.submit(schemes.SAVE, command), [first])
        self.assertEqual(self.store.state.villa_schemes, state)
        self.assertEqual(self.store.path.read_bytes(), disk)

    def test_measured_surface_is_frozen_renamed_and_validated_with_layout(self):
        self.housing.villa.ready = (self.land, 'measured-source-scene')
        self.housing.villa.surface_z = 22900.125
        self.submit(schemes.SAVE, self.save())
        record = deepcopy(self.store.state.villa_schemes['slots']['0'])
        self.assertEqual(record['surface_z'], 22900.125)
        self.housing.villa.surface_z = 24000.
        command = self.packet(schemes.RENAME, struct.pack('>iQ', 0, 1)+self.client('改名'))
        self.submit(schemes.RENAME, command)
        renamed = self.store.state.villa_schemes['slots']['0']
        self.assertEqual((renamed['surface_z'], renamed['layout']), (22900.125, record['layout']))
        self.assertEqual(self.fixture.reopen().state.villa_schemes, self.store.state.villa_schemes)
        before = self.store.path.read_bytes()
        for invalid in (True, None, '22900', float('nan'), float('inf'), 1e39, -1e39):
            draft = deepcopy(self.store.state)
            draft.villa_schemes['slots']['0']['surface_z'] = invalid
            with self.assertRaises(PurchaseError):
                self.store._commit(draft)
            self.assertEqual(self.store.path.read_bytes(), before)

    def test_other_land_measurement_is_not_attached_to_scheme(self):
        other = next(land for land in placement.catalog.local_lands() if land != self.land)
        self.housing.villa.ready = (other, 'different-scene')
        self.housing.villa.surface_z = 22900.125
        self.submit(schemes.SAVE, self.save())
        self.assertNotIn('surface_z', self.store.state.villa_schemes['slots']['0'])

    def test_foreign_land_or_departed_scene_cannot_capture_layout(self):
        other = next(land for land in placement.catalog.local_lands() if land != self.land)
        before = self.store.path.read_bytes()
        self.submit(schemes.SAVE, self.save(land=other), error=placement.NOT_LOADED)
        self.assertEqual(self.store.path.read_bytes(), before)
        draft = deepcopy(self.store.state)
        draft.travel['instance'] = None
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        self.submit(schemes.SAVE, self.save(), error=placement.NOT_LOADED)
        self.assertEqual(self.store.state.villa_schemes, {})
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_malformed_client_fields_truncation_and_wrong_actor_never_save(self):
        payload = self.save()[28:]
        before = self.store.path.read_bytes()
        for size in range(len(payload)):
            self.assertEqual(schemes.handle(self.housing, schemes.SAVE,
                request(schemes.SAVE, payload[:size], actor=self.store.actor)), [])
        for bad in (payload+b'\0', payload[:20]+self.client()+b'\0',
                    payload[:20]+self.client(name='a'*32),
                    payload[:20]+struct.pack('>II', schemes.MAX_PHOTO+1, 0),
                    payload[:20]+struct.pack('>II', 0, 3)+b'a\0\0'+bytes(8),
                    payload[:20]+self.client()[:-4]+struct.pack('>i', 1)):
            self.assertEqual(schemes.handle(self.housing, schemes.SAVE,
                request(schemes.SAVE, bad, actor=self.store.actor)), [])
        self.assertEqual(schemes.handle(self.housing, schemes.SAVE,
            request(schemes.SAVE, payload, actor=self.store.actor+1)), [])
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.villa_schemes, {})

    def test_saved_scheme_survives_empty_warehouse_and_invalid_saved_layout_is_rejected(self):
        self.submit(schemes.SAVE, self.save())
        draft = deepcopy(self.store.state)
        draft.villa_furniture = {}
        draft.furniture = {}
        self.store._commit(draft)
        self.assertEqual(self.fixture.reopen().state.villa_schemes, self.store.state.villa_schemes)
        before = self.store.path.read_bytes()
        for mutate in (
                lambda state: state['slots']['0']['layout']['entities'].append('00'),
                lambda state: state['slots']['0'].update(client='00'),
                lambda state: state['slots'].update({'9': state['slots']['0']}),
                lambda state: state['receipts'].update({'bad': '00'})):
            bad = deepcopy(self.store.state)
            mutate(bad.villa_schemes)
            with self.assertRaises(PurchaseError):
                self.store._commit(bad)
            self.assertEqual(self.store.path.read_bytes(), before)

    def test_version259_remains_readable_without_rewriting_and_stale_session_cannot_rename(self):
        original = json.loads(self.store.path.read_bytes())
        original['version'] = 259
        original.pop('villa_schemes', None)
        self.store.path.write_text(json.dumps(original), encoding='utf8')
        before = self.store.path.read_bytes()
        reopened = self.fixture.reopen()
        self.assertEqual(reopened.state.villa_schemes, {})
        self.assertEqual(self.store.path.read_bytes(), before)
        self.store = self.housing.store = reopened
        self.submit(schemes.SAVE, self.save())
        stale = self.fixture.reopen()
        self.submit(schemes.RENAME, self.packet(schemes.RENAME,
                    struct.pack('>iQ', 0, 1)+self.client('较新名称')))
        before = self.store.path.read_bytes()
        old_housing = deepcopy(self.housing)
        old_housing.store = stale
        self.submit(schemes.RENAME, self.packet(schemes.RENAME,
                    struct.pack('>iQ', 0, 1)+self.client('过时名称')), housing=old_housing, error=SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
