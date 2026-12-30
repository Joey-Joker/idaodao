"""Native head image personalise gifts, 0x70a9 ownership sync and 0x70aa/0x70ab selection."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import json, struct, sys, tempfile, unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
from native_avatar_frame import (
    BACKGROUND, BACKGROUND_ITEM, DEFAULT_BACKGROUND, FRAME, HEAD_IMAGE_SET_REQUEST,
    HEAD_IMAGE_SET_RESULT, ITEM, REJECTED, SYNC, apply_head_image_gift_rules,
    effective_head_images, head_image_ids, head_image_rules, initial, set_head_image,
    unlock_head_image, validate_head_images,
)
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import (
    HEAD_IMAGE_SAVE_VERSION, ItemPolicy, Offer, PurchaseError, PurchaseStore, VERSION,
)
from static import test_native_gifts as gift_tests
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.test_mall_voucher_exchange import request as native_request

ACTOR = gift_tests.ACTOR
ROLE = gift_tests.ROLE
HEAD_ITEM, HEAD_IMAGE = 45100304, 194
SECOND_ITEM, SECOND_IMAGE = 45100287, 182
REQUESTED = {
    45100304: 194, 45100287: 182, 45100326: 226, 45100255: 142,
    45100263: 159, 45100325: 225, 45100338: 234, 45100112: 27, 18031381: 151,
}


def decode_head_image(packet):
    body = packet[12:]
    decoder = CPU(body)
    assert decoder.run(0x3908b50) == (0, len(body))
    count = decoder.read(OUTPUT, 4)
    shown = decoder.read(OUTPUT + 4, 4)
    records = [(decoder.read(OUTPUT + 8 + i * 8, 4),
                decoder.read(OUTPUT + 12 + i * 8, 4)) for i in range(count)]
    return count, shown, records


def parse_wire_head_image(packet):
    body = packet[12:]
    count, shown = struct.unpack_from('>2i', body, 0)
    records = [struct.unpack_from('>2i', body, 8 + i * 8) for i in range(count)]
    return count, shown, records


class HeadImageRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = head_image_rules()
        cls.catalog = load_catalog()

    def test_batch_rules_cover_every_personalise_head_image_row(self):
        source = json.loads((Path(__file__).resolve().parent / 'gifts/item_gift_rows.json').read_bytes())['items']
        expected = {}
        for key, row in source.items():
            script = row['other_effect']
            if not script.startswith('LuaActorAddPersonaliseData('):
                continue
            notice = script.split("LuaSendNotice('", 1)[-1].rstrip("')")
            if '头像' in notice and '头像框' not in notice:
                expected[int(key)] = script
        self.assertEqual(len(expected), 55)
        self.assertEqual(set(self.rules), set(expected))
        self.assertEqual(len({rule['head_image'] for rule in self.rules.values()}), 55)
        for item, script in expected.items():
            rule = self.rules[item]
            self.assertEqual(rule['script'], script)
            self.assertEqual(rule['mode'], 'native_head_image')
            self.assertEqual(script, f"LuaActorAddPersonaliseData({rule['head_image']},{rule['head_image_seconds']}) "
                                     f"LuaSendNotice('{rule['head_image_notice']}')")
            self.assertIn('头像', rule['head_image_notice'])
            self.assertNotIn('头像框', rule['head_image_notice'])
            self.assertIn('头像', rule['head_image_duplicate'])
            self.assertNotIn('头像框', rule['head_image_duplicate'])
            self.assertEqual(rule['binding'], 2)
            self.assertEqual(rule['grants'], [])
        for item, image in REQUESTED.items():
            self.assertEqual(self.rules[item]['head_image'], image)

    def test_catalog_registers_head_images_without_changing_existing_contract(self):
        for item in self.rules:
            rule = self.catalog['items'][str(item)]
            self.assertEqual(rule['mode'], 'native_head_image')
            self.assertEqual(rule['head_image'], self.rules[item]['head_image'])
            self.assertNotIn(str(item), self.catalog['unsupported'])
        self.assertEqual(self.catalog['items'][str(ITEM)]['mode'], 'native_avatar_frame')
        self.assertEqual(self.catalog['items'][str(ITEM)]['avatar_frame'], FRAME)
        self.assertEqual(self.catalog['items'][str(BACKGROUND_ITEM)]['mode'], 'native_card_background')
        self.assertEqual(self.catalog['items'][str(BACKGROUND_ITEM)]['card_background'], BACKGROUND)
        self.assertEqual(self.catalog['items']['45100106']['mode'], 'native_charm_reward')
        self.assertEqual(self.catalog['items']['45100106']['charm_unlock'], {'background': 7})

    def test_rules_are_not_registered_under_unsupported(self):
        catalog = {'items': {}, 'unsupported': {str(item): {'reason': 'old'} for item in self.rules}}
        apply_head_image_gift_rules(catalog)
        self.assertEqual(set(catalog['items']), {str(item) for item in self.rules})
        self.assertEqual(catalog['unsupported'], {})


class HeadImageGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        cls.gift_catalog = load_catalog()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.now = [1000000.]
        self.events = []

    def tearDown(self):
        self.tmp.cleanup()

    def attach(self, initial_items, actor=ACTOR):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: self.now[0])
        bag = SimpleNamespace(items={(item.container, item.position): item for item in initial_items},
                              effect_handler=effect)
        items = SimpleNamespace(actor=actor, save_path=self.root / f'{actor}.json', bag=bag,
                                transfers=SimpleNamespace(stack_limits={}))
        return Mall(items, 'test-head-image', lambda *a, **k: None, catalog=self.mall_catalog)

    def handler_for(self, mall):
        return Gifts(mall, ROLE, 'test-head-image', lambda event, **kw: self.events.append((event, kw)),
                     catalog=self.gift_catalog, clock=lambda: self.now[0])

    def use(self, handler, tick, slot, actor=ACTOR):
        return handler.handle_request(0x3e80, gift_tests.request(tick, slot, actor))

    def test_45100304_use_unlocks_syncs_and_duplicate_keeps_item(self):
        mall = self.attach([NormalItem(HEAD_ITEM, 51, 2, 7, flags=1)])
        handler = self.handler_for(mall)
        first = self.use(handler, 1, 7)
        self.assertEqual(gift_tests.error(first), 0)
        self.assertIn('恭喜你获得天衣头像·涅槃头像'.encode(), b''.join(first))
        sync, = (packet for packet in first if gift_tests.op(packet) == SYNC)
        self.assertEqual(decode_head_image(sync), (1, 0, [(HEAD_IMAGE, 0)]))
        self.assertEqual(parse_wire_head_image(sync), (1, 0, [(HEAD_IMAGE, 0)]))
        self.assertEqual(mall.store.state.head_images, {'owned': [HEAD_IMAGE], 'shown': 0})
        remaining = next(item for item in mall.store.state.items if item.template_id == HEAD_ITEM)
        self.assertEqual((remaining.count, remaining.position), (1, 7))
        saved = mall.store.path.read_bytes()
        doc = json.loads(saved)
        self.assertEqual(doc['version'], VERSION)
        self.assertEqual(doc['head_images'], {'owned': [HEAD_IMAGE], 'shown': 0})

        self.now[0] += 1
        duplicate = self.use(handler, 2, 7)
        self.assertEqual(gift_tests.error(duplicate), -120008)
        self.assertIn('已解锁头像：天衣头像·涅槃，无法重复使用。'.encode(), b''.join(duplicate))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state.head_images, {'owned': [HEAD_IMAGE], 'shown': 0})
        self.assertEqual(sum(item.count for item in mall.store.state.items if item.template_id == HEAD_ITEM), 1)

        replay = self.use(handler, 1, 7)
        self.assertEqual(gift_tests.error(replay), 0)
        sync, = (packet for packet in replay if gift_tests.op(packet) == SYNC)
        self.assertEqual(decode_head_image(sync), (1, 0, [(HEAD_IMAGE, 0)]))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(sum(item.count for item in mall.store.state.items if item.template_id == HEAD_ITEM), 1)

        restored = self.attach([])
        self.assertEqual(restored.store.state.head_images, {'owned': [HEAD_IMAGE], 'shown': 0})
        login_sync, = initial(restored.store.state, self.now[0])
        self.assertEqual(gift_tests.op(login_sync), SYNC)
        self.assertEqual(decode_head_image(login_sync), (1, 0, [(HEAD_IMAGE, 0)]))
        self.assertEqual(parse_wire_head_image(login_sync), (1, 0, [(HEAD_IMAGE, 0)]))

    def test_0x70aa_0x70ab_selects_owned_image_and_persists(self):
        mall = self.attach([NormalItem(HEAD_ITEM, 51, 1, 7, flags=1),
                            NormalItem(SECOND_ITEM, 52, 1, 8, flags=1)])
        handler = self.handler_for(mall)
        before_use = mall.store.path
        empty_select = self.select(mall, 1, HEAD_IMAGE)
        self.assertEqual(empty_select, (-120008, 0))
        self.assertFalse(before_use.exists())

        self.assertEqual(gift_tests.error(self.use(handler, 1, 7)), 0)
        self.assertEqual(gift_tests.error(self.use(handler, 2, 8)), 0)
        self.assertEqual(mall.store.state.head_images, {'owned': [SECOND_IMAGE, HEAD_IMAGE], 'shown': 0})

        selected = self.select(mall, 3, HEAD_IMAGE)
        self.assertEqual(selected, (0, HEAD_IMAGE))
        self.assertEqual(mall.store.state.head_images['shown'], HEAD_IMAGE)
        saved = mall.store.path.read_bytes()
        self.assertIn(b'"shown": 194', saved)

        self.assertEqual(self.select(mall, 4, HEAD_IMAGE), (0, HEAD_IMAGE))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(self.select(mall, 5, 999), (-120008, HEAD_IMAGE))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(self.select(mall, 6, HEAD_IMAGE, owner=ACTOR + 1), [])
        self.assertEqual(self.select(mall, 7, 0), (0, 0))
        self.assertEqual(mall.store.state.head_images['shown'], 0)
        saved_zero = mall.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated head image selection')):
            self.assertEqual(self.select(mall, 8, HEAD_IMAGE), (-120008, 0))
        self.assertEqual(mall.store.path.read_bytes(), saved_zero)
        self.assertEqual(self.select(mall, 9, SECOND_IMAGE), (0, SECOND_IMAGE))
        self.assertEqual(mall.store.state.head_images['shown'], SECOND_IMAGE)

        restored = self.attach([])
        self.assertEqual(restored.store.state.head_images,
                         {'owned': [SECOND_IMAGE, HEAD_IMAGE], 'shown': SECOND_IMAGE})
        login_sync, = initial(restored.store.state, self.now[0])
        self.assertEqual(decode_head_image(login_sync), (2, SECOND_IMAGE, [(SECOND_IMAGE, 0), (HEAD_IMAGE, 0)]))

    def select(self, mall, flow, value, owner=ACTOR):
        inner = native_request(owner, HEAD_IMAGE_SET_REQUEST, flow, struct.pack('>i', value))
        packets = set_head_image(mall.store, inner)
        if owner != ACTOR:
            return packets
        self.assertEqual(len(packets), 1)
        packet, = packets
        self.assertEqual(gift_tests.op(packet), HEAD_IMAGE_SET_RESULT)
        request_decoder = CPU(struct.pack('>i', value))
        request_decoder.reg.update(rdx=HEAD_IMAGE_SET_REQUEST, r8=STREAM, r9=1)
        self.assertEqual(request_decoder.run(0x3b7e5a0), (0, 4))
        result_decoder = CPU(packet[12:])
        result_decoder.reg.update(rdx=HEAD_IMAGE_SET_RESULT, r8=STREAM, r9=1)
        self.assertEqual(result_decoder.run(0x3b7e5a0), (0, 8))
        return struct.unpack('>ii', packet[12:])

    def test_timed_unlock_expiry_and_permanent_upgrade(self):
        from dataclasses import replace
        state = replace(self.attach([]).store.state)
        now = 1000000
        unlock_head_image(state, HEAD_IMAGE, 3600, now, 'duplicate')
        self.assertEqual(state.head_images, {'owned': [], 'shown': 0, 'timed': {str(HEAD_IMAGE): now + 3600}})
        self.assertEqual(effective_head_images(state.head_images, now), ([], {HEAD_IMAGE: now + 3600}, 0))
        with self.assertRaises(PurchaseError):
            unlock_head_image(state, HEAD_IMAGE, 3600, now + 1, 'duplicate')
        self.assertEqual(state.head_images['timed'][str(HEAD_IMAGE)], now + 3600)
        unlock_head_image(state, HEAD_IMAGE, 7200, now + 3600, 'duplicate')
        self.assertEqual(state.head_images['timed'][str(HEAD_IMAGE)], now + 3600 + 7200)
        unlock_head_image(state, HEAD_IMAGE, 0, now + 3600 + 7201, 'duplicate')
        self.assertEqual(state.head_images, {'owned': [HEAD_IMAGE], 'shown': 0})
        expired = {'owned': [], 'shown': HEAD_IMAGE, 'timed': {str(HEAD_IMAGE): now + 3600}}
        validate_head_images(expired)
        self.assertEqual(effective_head_images(expired, now + 3600), ([], {}, 0))
        header = initial(replace(self.attach([]).store.state, head_images=expired), now + 3600)[0]
        self.assertEqual(decode_head_image(header), (0, 0, []))

    def test_session_routes_0x70aa_and_login_syncs_persisted_selection(self):
        from native_role_store import save_roles
        from static import test_career_session_integration as roles
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        actor = role['actor_id']
        wall, mono = [1700000000], [10000]

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            store.wall_clock = lambda: wall[0]
            store.mono_clock = session.gifts.clock = lambda: mono[0]
            return session, store

        def loaded(session, flow):
            return session.handle_request(0xd47, native_request(actor, 0xd47, flow,
                struct.pack('>III', session.travel.location['map_id'], 0, 0)))

        def select_head(session, flow, value, owner=actor):
            packets = session.handle_request(0x70aa, native_request(owner, 0x70aa, flow, struct.pack('>i', value)))
            if owner != actor:
                self.assertEqual(packets, [])
                return None
            packet, = packets
            self.assertEqual(roles.op(packet), HEAD_IMAGE_SET_RESULT)
            return struct.unpack('>ii', packet[12:])

        session, store = enter()
        proposed = deepcopy(store.state)
        store._deliver(proposed, Offer('fixture.head.image.45100304', HEAD_ITEM, 1, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        item = next(item for item in store.state.items if item.template_id == HEAD_ITEM)
        used = session.handle_request(0x3e80, gift_tests.request(801, item.position, actor))
        self.assertEqual(gift_tests.error(used), 0)
        self.assertEqual(store.state.head_images, {'owned': [HEAD_IMAGE], 'shown': 0})
        sync, = (packet for packet in used if roles.op(packet) == SYNC)
        self.assertEqual(decode_head_image(sync), (1, 0, [(HEAD_IMAGE, 0)]))

        self.assertEqual(select_head(session, 802, HEAD_IMAGE), (0, HEAD_IMAGE))
        self.assertEqual(select_head(session, 803, 999), (-120008, HEAD_IMAGE))
        self.assertIsNone(select_head(session, 804, HEAD_IMAGE, owner=actor + 1))
        session, store = enter()
        sync, = (packet for packet in loaded(session, 805) if roles.op(packet) == SYNC)
        self.assertEqual(decode_head_image(sync), (1, HEAD_IMAGE, [(HEAD_IMAGE, 0)]))
        self.assertEqual(store.state.head_images, {'owned': [HEAD_IMAGE], 'shown': HEAD_IMAGE})


class HeadImagePersistenceTests(unittest.TestCase):
    POLICIES = {HEAD_ITEM: ItemPolicy('normal', 9999), SECOND_ITEM: ItemPolicy('normal', 9999)}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'head_image.mall.json'

    def store(self):
        return PurchaseStore(self.path, ACTOR, self.POLICIES, wall_clock=lambda: 1000.)

    def test_saved_head_images_roundtrip_and_old_save_defaults(self):
        from dataclasses import replace
        store = self.store()
        progress = {'owned': [HEAD_IMAGE], 'shown': HEAD_IMAGE, 'timed': {str(SECOND_IMAGE): 5000}}
        store._commit(replace(store.state, head_images=progress))
        saved = self.path.read_bytes()
        doc = json.loads(saved)
        self.assertEqual(doc['version'], VERSION)
        self.assertEqual(doc['version'], HEAD_IMAGE_SAVE_VERSION)
        self.assertEqual(doc['head_images'], progress)
        loaded = self.store()
        self.assertEqual(loaded.state.head_images, progress)
        self.assertEqual(self.path.read_bytes(), saved)

        doc.pop('head_images')
        doc['version'] = HEAD_IMAGE_SAVE_VERSION - 1
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        old = self.path.read_bytes()
        migrated = self.store()
        self.assertEqual(migrated.state.head_images, {})
        self.assertEqual(self.path.read_bytes(), old)

        latest_without_field = dict(doc, version=VERSION)
        self.path.write_text(json.dumps(latest_without_field), encoding='utf-8')
        original = self.path.read_bytes()
        self.assertEqual(self.store().state.head_images, {})
        self.assertEqual(self.path.read_bytes(), original)

    def test_invalid_saved_head_images_are_rejected_without_rewriting(self):
        from dataclasses import replace
        store = self.store()
        store._commit(replace(store.state, head_images={'owned': [HEAD_IMAGE], 'shown': 0}))
        doc = json.loads(self.path.read_bytes())
        invalid = [
            {'owned': [999], 'shown': 0},
            {'owned': [], 'shown': 0},
            {'owned': [HEAD_IMAGE], 'shown': 0, 'timed': {str(HEAD_IMAGE): 5000}},
            {'owned': [HEAD_IMAGE], 'shown': SECOND_IMAGE},
            {'owned': [HEAD_IMAGE], 'timed': {str(SECOND_IMAGE): 0}, 'shown': 0},
            {'owned': [HEAD_IMAGE], 'timed': {str(SECOND_IMAGE): 2**31}, 'shown': 0},
            {'owned': [HEAD_IMAGE], 'timed': {'0182': 5000}, 'shown': 0},
            {'owned': [HEAD_IMAGE], 'shown': 0, 'extra': 1},
        ]
        for progress in invalid:
            with self.subTest(progress=progress):
                broken = dict(doc, head_images=progress)
                self.path.write_text(json.dumps(broken), encoding='utf-8')
                original = self.path.read_bytes()
                with self.assertRaises(PurchaseError):
                    self.store()
                self.assertEqual(self.path.read_bytes(), original)

    def test_new_save_omits_empty_head_images(self):
        store = self.store()
        store._commit(store.state)
        doc = json.loads(self.path.read_bytes())
        self.assertNotIn('head_images', doc)
        self.assertEqual(self.store().state.head_images, {})


if __name__ == '__main__':
    unittest.main()
