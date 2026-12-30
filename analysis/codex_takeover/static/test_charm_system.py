"""临时角色验证原魅力协议、奖励事务、分类门槛和冷重登。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_catalog import catalog as achievements
from charm_catalog import catalog, level, values
import charm_protocol as wire
import charm_snapshots as photos
from charm_state import validate
from native_charm import Charm
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, State
import native_inventory_store
from native_items import NormalItem
from wardrobe_achievements import role_charm, rules as wardrobe_rules

ACTOR = 0x1000000000064


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 123, actor, mid) + body


class CharmProtocolTests(unittest.TestCase):
    def test_original_decoders_validate_nonempty_fields_and_every_truncation(self):
        from jingmai.select_codec import select
        from mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        state.wardrobe_achievements = {23520: 1795266416}
        state.charm = dict(progress=[1], levels={'1': 2}, pins={'1': [23520]})
        state.charm['snapshots'] = {'53': dict(key='local/photo.png', shown=1)}
        packets = [(wire.PROGRESS, struct.pack('>iii', 2, 1, 2)),
                   (wire.LEVEL, struct.pack('>i', 1)), (wire.PIN, struct.pack('>ii', 23520, 1))]
        packets.extend((int.from_bytes(p[4:8], 'big'), p[12:]) for p in (
            wire.progress_result(0, [1, 2]), wire.level_result(0, 1, 2),
            wire.pin_result(0, 23520, 1), wire.info(state), photos.initial(state)))
        packets.extend([(photos.SAVE, struct.pack('>i', 53) + photos.string('local/photo.png')),
                        (photos.SAVE + 1, struct.pack('>ii', 0, 53) + photos.string('local/photo.png')),
                        (photos.SWITCH, struct.pack('>iB', 53, 1)),
                        (photos.SWITCH + 1, struct.pack('>iiB', 0, 53, 1)),
                        (photos.QUERY, struct.pack('>Q', ACTOR)),
                        (photos.QUERY + 1, struct.pack('>iQi', 0, ACTOR, 0))])
        for mid, body in packets:
            with self.subTest(mid=hex(mid)):
                decoder = select(mid, start=0x3B69EB0)[1]
                cpu = CPU(body)
                if mid == photos.QUERY:
                    cpu.reg.update(rcx=STREAM, rdx=OUTPUT)
                self.assertEqual(cpu.run(decoder), (0, len(body)))
                for length in range(len(body)):
                    truncated = CPU(body[:length])
                    if mid == photos.QUERY:
                        truncated.reg.update(rcx=STREAM, rdx=OUTPUT)
                    self.assertNotEqual(truncated.run(decoder)[0], 0)
                if mid == wire.INFO:
                    self.assertEqual(cpu.read(OUTPUT, 4), 1)
                    self.assertEqual(cpu.read(OUTPUT + 4, 4), 1)
                    self.assertEqual(cpu.read(OUTPUT + 0x7D4, 4), 5)
                    self.assertEqual(cpu.read(OUTPUT + 0x7D8 + 64 + 4, 8), 125)
                    self.assertEqual(cpu.read(OUTPUT + 0x7D8 + 64 + 24, 4), 23520)

    def test_request_boundary_rejects_actor_count_trailing_data_and_pin_flag(self):
        cases = [(wire.LEVEL, struct.pack('>i', 1), ACTOR + 1),
                 (wire.PROGRESS, struct.pack('>i', 51), ACTOR),
                 (wire.PROGRESS, struct.pack('>i', -1), ACTOR),
                 (wire.PROGRESS, struct.pack('>ii', 0, 1), ACTOR),
                 (wire.PIN, struct.pack('>ii', 23520, 2), ACTOR)]
        for mid, body, actor in cases:
            with self.subTest(mid=mid, body=body):
                with self.assertRaises(ValueError):
                    wire.decode(mid, request(mid, body, actor), ACTOR)

    def test_series_and_main_thresholds_are_both_required(self):
        for kind in range(5):
            base = next(r for r in catalog()[1] if r['nCharmType'] == kind and r['nLevel'] == 1)
            main = [0] * 5
            main[kind] = base['nCharmValue']
            series = {base['nSubCharmType']: base['nSubCharmValue']}
            self.assertEqual(level(kind, main, series)['nLevel'], 2)
            main[kind] -= 1
            self.assertEqual(level(kind, main, series)['nLevel'], 1)
            main[kind] += 1
            series[base['nSubCharmType']] -= 1
            self.assertEqual(level(kind, main, series)['nLevel'], 1)


class CharmTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'bag.json'
        self.store = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: 1795266416.)
        self.mall = SimpleNamespace(actor=ACTOR, store=self.store, _restore=lambda: None, snapshot_packets=lambda: [])
        self.coordinator = SimpleNamespace(active=[None, None, self.mall], scene_ready=True,
                                           cultivation=SimpleNamespace(_condition_state_sent=True))
        self.service = Charm(self.coordinator, lambda *a, **kw: None)

    def send(self, mid, *args):
        body = struct.pack(f'>{len(args)}i', *args)
        return self.service.handle(mid, request(mid, body))

    def total(self, amount):
        draft = deepcopy(self.store.state)
        draft.wallets['family_salary_charm'] = amount
        self.store._commit(draft)

    def test_progress_exact_boundary_dedup_cold_reload_and_foreign_role(self):
        self.total(99)
        self.assertNotEqual(struct.unpack_from('>i', self.send(wire.PROGRESS, 1, 1)[0], 12)[0], 0)
        self.assertFalse(self.store.state.items)
        self.total(100)
        self.assertEqual(struct.unpack_from('>i', self.send(wire.PROGRESS, 2, 1, 1)[0], 12)[0], 0)
        self.assertEqual([(i.template_id, i.count, i.flags) for i in self.store.state.items], [(2020147, 1, 1)])
        self.assertEqual(self.store.state.charm['progress'], [1])
        before = self.path.read_bytes()
        self.send(wire.PROGRESS, 1, 1)
        self.assertEqual(self.path.read_bytes(), before)
        cold = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(cold.state.charm, self.store.state.charm)
        with self.assertRaises(ValueError):
            PurchaseStore(self.path, ACTOR + 1, self.policies)

    def test_failed_disk_save_and_mixed_ineligible_batch_deliver_nothing(self):
        self.total(100)
        before = self.path.read_bytes()
        self.send(wire.PROGRESS, 2, 1, 2)
        self.assertEqual(self.path.read_bytes(), before)
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture failed save')):
            response = self.send(wire.PROGRESS, 1, 1)
        self.assertNotEqual(struct.unpack_from('>i', response[0], 12)[0], 0)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.store.state.items)
        self.assertFalse(self.store.state.charm)
        self.send(wire.PROGRESS, 1, 1)
        self.assertEqual(self.store.state.charm['progress'], [1])

    def test_every_original_progress_reward_delivers_correct_item_and_quantity(self):
        self.total(72000)
        for rid, row in catalog()[0].items():
            draft = deepcopy(self.store.state)
            draft.items.clear()
            self.store._commit(draft)
            response = self.send(wire.PROGRESS, 1, rid)
            self.assertEqual(struct.unpack_from('>i', response[0], 12)[0], 0, rid)
            self.assertEqual(sum(i.count if type(i) is NormalItem else 1
                                 for i in self.store.state.items if i.template_id == row['nRewardItemId']),
                             row['nRewardItemNum'], rid)
        cold = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(set(cold.state.charm['progress']), set(catalog()[0]))

    def test_category_level_rewards_and_pin_survive_cold_login(self):
        from charm_state import ensure
        draft = deepcopy(self.store.state)
        for aid in wardrobe_rules():
            draft.wardrobe_achievements[aid] = 1795266416
        # 原印染成就在通用记录中，与衣柜完成记录一同投影。
        import achievement_state
        progress = achievement_state.ensure(draft)
        for key, row in achievements()['definitions'].items():
            if row['eAchvType'] == 13 and any(k == 10 for k, a, b in row['rewards']):
                progress['completed'][key] = 1795266416
        self.store._commit(draft)
        for kind in range(5):
            response = self.send(wire.LEVEL, kind)
            self.assertEqual(struct.unpack_from('>iii', response[0], 12), (0, kind, 2))
        self.assertEqual({i.template_id for i in self.store.state.items}, set(range(2491191, 2491196)))
        for kind in range(5):
            self.send(wire.LEVEL, kind)
        self.assertEqual(sum(i.count for i in self.store.state.items), 5)
        self.send(wire.PIN, 23520, 1)
        self.send(wire.PIN, 23520, 1)
        cold = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(cold.state.charm['pins'], {'1': [23520]})
        self.assertEqual(cold.state.charm['levels'], {str(k): 2 for k in range(5)})
        main, series = values(cold.state)
        self.assertEqual(sum(main), role_charm(cold.state))
        self.send(wire.PIN, 23520, 0)
        self.assertEqual(self.store.state.charm['pins'], {'1': []})

    def test_old_save_loads_without_writing_and_unknown_claim_is_rejected(self):
        self.total(0)
        data = json.loads(self.path.read_bytes())
        data['version'] = 248
        self.path.write_text(json.dumps(data), encoding='utf8')
        before = self.path.read_bytes()
        cold = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertFalse(cold.state.charm)
        self.assertEqual(self.path.read_bytes(), before)
        self.mall.store = cold
        self.send(wire.PROGRESS, 1, 999)
        self.assertEqual(self.path.read_bytes(), before)

    def test_full_bag_stale_session_pin_limit_and_invalid_saved_lists(self):
        self.total(72000)
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(2020147, 1000 + pos, 9999, pos, flags=1)
                       for pos in range(draft.bag_slots)]
        self.store._commit(draft)
        before = self.path.read_bytes()
        response = self.send(wire.PROGRESS, 1, 1)
        self.assertNotEqual(struct.unpack_from('>i', response[0], 12)[0], 0)
        self.assertEqual(self.path.read_bytes(), before)
        newer = PurchaseStore(self.path, ACTOR, self.policies)
        updated = deepcopy(newer.state)
        updated.items.clear()
        newer._commit(updated)
        before = self.path.read_bytes()
        self.assertNotEqual(struct.unpack_from('>i', self.send(wire.PROGRESS, 1, 1)[0], 12)[0], 0)
        self.assertEqual(self.path.read_bytes(), before)
        self.mall.store = self.store = newer
        ids = [aid for aid in wardrobe_rules()
               if achievements()['definitions'][str(aid)]['eAchvType'] == 11
               and any(k == 10 for k, a, b in achievements()['definitions'][str(aid)]['rewards'])][:11]
        self.assertEqual(len(ids), 11)
        self.assertNotEqual(struct.unpack_from('>i', self.send(wire.PIN, ids[0], 1)[0], 12)[0], 0)
        draft = deepcopy(self.store.state)
        draft.wardrobe_achievements.update(dict.fromkeys(ids, 1795266416))
        self.store._commit(draft)
        for aid in ids[:10]:
            self.assertEqual(struct.unpack_from('>i', self.send(wire.PIN, aid, 1)[0], 12)[0], 0)
        before = self.path.read_bytes()
        self.assertNotEqual(struct.unpack_from('>i', self.send(wire.PIN, ids[10], 1)[0], 12)[0], 0)
        self.assertEqual(self.path.read_bytes(), before)
        for progress, pins in (([[]], {}), ([], {'1': [[]]}), ([True], {})):
            bad = deepcopy(self.store.state)
            bad.charm = dict(progress=progress, levels={}, pins=pins)
            with self.assertRaises(ValueError):
                validate(bad)

    def test_snapshot_save_switch_query_rollback_and_cold_reload(self):
        import charm_images
        from test_charm_images import png
        images = charm_images.ImageServer(self.path.parent / 'images', lambda *a, **kw: None)
        self.addCleanup(images.close)
        configured = patch.object(charm_images, 'server', images)
        configured.start()
        self.addCleanup(configured.stop)
        key = f'temp/collector_box_card_temp/{ACTOR}/{ACTOR}_temp_image_fashion_set_53.png'
        images.put(key, png())
        body = struct.pack('>i', 53) + photos.string(key)
        saved = self.service.handle(photos.SAVE, request(photos.SAVE, body))
        self.assertEqual(saved[0][12:], struct.pack('>ii', 0, 53) + photos.string(key))
        before = self.path.read_bytes()
        self.service.handle(photos.SAVE, request(photos.SAVE, body))
        self.assertEqual(self.path.read_bytes(), before)
        changed = request(photos.SWITCH, struct.pack('>iB', 53, 1))
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture failed save')):
            denied = self.service.handle(photos.SWITCH, changed)
        self.assertEqual(struct.unpack_from('>i', denied[0], 12)[0], -120008)
        self.assertEqual(self.path.read_bytes(), before)
        self.service.handle(photos.SWITCH, changed)
        cold = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(cold.state.charm['snapshots'], {'53': dict(key=key, shown=1)})
        own = self.service.handle(photos.QUERY, request(photos.QUERY, struct.pack('>Q', ACTOR)))
        self.assertEqual(own[0][12:], struct.pack('>iQi', 0, ACTOR, 0))
        foreign = self.service.handle(photos.QUERY, request(photos.QUERY, struct.pack('>Q', ACTOR + 1)))
        self.assertEqual(foreign[0][12:], struct.pack('>iQi', -120008, ACTOR + 1, 0))
        before = self.path.read_bytes()
        for mid, payload in ((photos.SAVE, body + b'x'), (photos.SAVE, struct.pack('>iI', 53, 258) + b'x'*257 + b'\0'),
                             (photos.SWITCH, struct.pack('>iB', 53, 2))):
            self.assertEqual(self.service.handle(mid, request(mid, payload)), [])
        self.assertEqual(self.path.read_bytes(), before)


class CharmSessionTests(unittest.TestCase):
    def setUp(self):
        import test_career_session_integration as fixture
        self.fixture = fixture.CareerSessionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.session = self.fixture.session
        self.role = self.session.roles.roles[0]
        self.actor = self.role['actor_id']
        self.fixture.select(self.session, self.role)
        self.store = self.session.active[2].store
        self.flow = 100

    def send(self, mid, body, session=None, actor=None):
        from test_mall_voucher_exchange import request as packet
        self.flow += 1
        return (session or self.session).handle_request(mid, packet(actor or self.actor, mid, self.flow, body))

    def loaded(self, session):
        return self.send(0xd47, struct.pack('>III', session.travel.location['map_id'], 0, 0), session)

    def test_photo_sign_http_and_save_through_session(self):
        import charm_images
        import http.client
        from test_charm_images import png, key, sign_body, strings
        images = charm_images.ImageServer(self.store.path.parent / 'photos', lambda *a, **kw: None)
        self.addCleanup(images.close)
        configured = patch.object(charm_images, 'server', images)
        configured.start()
        self.addCleanup(configured.stop)
        self.loaded(self.session)
        resource = charm_images.PREFIX + key(self.actor) + '!123'
        packets = self.send(charm_images.SIGN, sign_body(resource=resource))
        signed, = [p for p in packets if int.from_bytes(p[4:8], 'big') == charm_images.SIGN + 1]
        returned, signature = strings(signed, 16)
        self.assertEqual(returned, resource)
        connection = http.client.HTTPConnection('127.0.0.1', images.port, timeout=5)
        try:
            connection.request('PUT', resource.split('!')[0], png(), {'Authorization': signature, 'Content-Type': 'image/jpeg'})
            result = connection.getresponse()
            self.assertEqual(result.status, 200)
            result.read()
        finally:
            connection.close()
        saved = self.send(photos.SAVE, struct.pack('>i', 53) + photos.string(key(self.actor)))
        reply, = [p for p in saved if int.from_bytes(p[4:8], 'big') == photos.SAVE + 1]
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
        cold = PurchaseStore(self.store.path, self.actor, self.store.policies)
        self.assertEqual(cold.state.charm['snapshots']['53'], dict(key=key(self.actor), shown=0))

    def test_charm_shop_direct_purchase_limits_and_cold_relogin_through_session(self):
        import charm_shop
        from test_career_session_integration import op
        from test_mall_voucher_exchange import request as packet
        from test_native_market import error
        self.loaded(self.session)
        draft = deepcopy(self.store.state)
        draft.items = []
        draft.wallets['bound_silver'] = 10**12
        draft.wallets['family_salary_charm'] = 26999
        self.store._commit(draft)
        self.session.active[2]._restore()
        body = struct.pack('>BQIiI', 2, 0, charm_shop.SHOP, 19200, 1)
        saved = self.store.path.read_bytes()
        self.assertNotEqual(error(self.send(0x37de, body)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        draft = deepcopy(self.store.state)
        draft.wallets['family_salary_charm'] = 27000
        self.store._commit(draft)
        self.session.active[2]._restore()
        before = self.store.state.wallets['bound_silver']
        self.flow += 1
        purchase = packet(self.actor, 0x37de, self.flow, body)
        self.assertEqual(error(self.session.handle_request(0x37de, purchase)), 0)
        row = charm_shop.catalog()['shelves']['19200']
        self.assertEqual(self.store.state.wallets['bound_silver'], before-row['costs'][0]['cost_param1'])
        item, = self.store.state.items
        self.assertEqual(item.template_id, row['item_id'])
        saved = self.store.path.read_bytes()
        self.assertEqual(error(self.session.handle_request(0x37de, purchase)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertNotEqual(error(self.send(0x37de, body)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        opened = self.send(0x37de, struct.pack('>BQI', 1, 0, charm_shop.SHOP))
        stock = next(p for p in opened if op(p) == 0x37dd and p[12] == 1)
        self.assertEqual(struct.unpack_from('>QIiB', stock, 13), (0, charm_shop.SHOP, 0, 1))
        self.session.close()
        cold = self.fixture.fresh()
        self.addCleanup(cold.close)
        self.fixture.login(cold)
        self.fixture.select(cold, self.role)
        self.loaded(cold)
        limits = self.send(0x37de, struct.pack('>Bi', 7, 0), cold)
        limit_packets = [p for p in limits if op(p) == 0x37dd and p[12] == 7]
        self.assertEqual(len(limit_packets), 1)
        limit_packet, = limit_packets
        count, = struct.unpack_from('>i', limit_packet, 13)
        self.assertEqual(len(limit_packet), 17 + 20*count)
        rows = {sid: (bought, refresh) for sid, bought, refresh, _, _ in
                struct.iter_unpack('>iIiii', limit_packet[17:])}
        self.assertEqual(rows[19200], (1, charm_shop.next_refresh(cold.active[2].store.wall_clock())))
        self.assertIn(24506, rows)
        expected = {int(sid) for sid, definition in charm_shop.catalog()['shelves'].items()
                    if definition['source']['personal_limit']}
        self.assertTrue(expected <= rows.keys())
        self.assertEqual(cold.active[2].store.state.items, self.store.state.items)
        self.assertNotEqual(error(self.send(0x37de, body, cold)), 0)

    def test_login_collection_claim_updates_sync_and_cold_relogin(self):
        from test_career_session_integration import op
        initial = self.loaded(self.session)
        self.assertIn(wire.INFO, [op(p) for p in initial])
        self.assertEqual(next(p for p in initial if op(p) == wire.INFO), wire.info(self.store.state))
        draft = deepcopy(self.store.state)
        draft.fashion_owned.update({1758: 0, 1511: 0})
        self.store._commit(draft)
        self.session.active[2]._restore()
        # 原风华·听冰成就同时要求头饰和配套冠饰，奖励125魅力。
        claimed = self.send(0x1d6d, struct.pack('>I', 23520))
        self.assertIn(0x11f6, [op(p) for p in claimed])
        self.assertEqual(values(self.store.state)[0][1], 125)
        self.assertEqual(self.session.charm.sync(force=True)[0], wire.info(self.store.state))
        denied = self.send(wire.PROGRESS, struct.pack('>ii', 1, 1), actor=self.actor + 1)
        self.assertEqual(denied, [])
        rewards = self.send(wire.PROGRESS, struct.pack('>ii', 1, 1))
        self.assertEqual(struct.unpack_from('>i', rewards[0], 12)[0], 0)
        self.assertIn(wire.INFO, [op(p) for p in rewards])
        self.send(wire.PIN, struct.pack('>ii', 23520, 1))
        self.session.close()
        cold = self.fixture.fresh()
        self.fixture.login(cold)
        self.fixture.select(cold, self.role)
        packets = self.loaded(cold)
        state = cold.active[2].store.state
        self.assertEqual(next(p for p in packets if op(p) == wire.INFO), wire.info(state))
        self.assertEqual(state.charm['progress'], [1])
        self.assertEqual(state.charm['pins'], {'1': [23520]})
        saved = cold.active[2].store.path.read_bytes()
        self.send(wire.PROGRESS, struct.pack('>ii', 1, 1), cold)
        self.assertEqual(cold.active[2].store.path.read_bytes(), saved)
        cold.close()

    def test_original_reward_consumers_unlock_and_restore_titles_prints_fashion_and_palettes(self):
        from test_career_session_integration import op
        from charm_catalog import reward_uses
        import native_avatar_frame as backgrounds
        import native_head_print as prints
        import wardrobe_title
        from test_mall_voucher_exchange import request as use_packet
        self.loaded(self.session)
        rules = self.session.gifts.catalog['items']
        self.store.mono_clock = self.session.gifts.clock = lambda: 1000.
        expected_titles, expected_fashions = set(), set()
        for key, rule in sorted(rules.items(), key=lambda row: int(row[0])):
            if int(key) not in set(map(int, reward_uses()['items'])):
                continue
            if rule.get('mode') not in ('native_charm_reward', 'native_head_print', 'native_hair_palette'):
                continue
            gender = int.from_bytes(bytes.fromhex(self.role['model'])[:4], 'big')
            if gender not in rule.get('charm_genders', [0, 1, 2]):
                continue
            draft = deepcopy(self.store.state)
            draft.items = [NormalItem(int(key), self.store.allocate_guid(draft, self.store.inventory_guids(draft)), 1, 0, flags=1)]
            self.store._commit(draft)
            self.session.active[2]._restore()
            body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77)
            self.flow += 1
            inner = use_packet(self.actor, 0x3e80, self.flow, body)
            used = self.session.gifts.handle_request(0x3e80, inner)
            result = next(p for p in used if op(p) == 0x3e81)
            self.assertEqual(struct.unpack_from('>i', result, 13)[0], 0, (key, rule['name']))
            self.assertFalse(self.store.state.items, key)
            if 'head_print' in rule:
                self.assertIn(rule['head_print'], self.store.state.head_print['owned'])
                self.assertIn(prints.SYNC, map(op, used))
            if 'hair_palette' in rule:
                self.assertIn(rule['hair_palette'], self.store.state.fashion_palettes.values())
            unlock = rule.get('charm_unlock', {})
            expected_titles.update([unlock['title']] if 'title' in unlock else [])
            expected_fashions.update(unlock.get('fashions', []))
            saved = self.store.path.read_bytes()
            replay = self.session.gifts.handle_request(0x3e80, inner)
            self.assertEqual(struct.unpack_from('>i', next(p for p in replay if op(p) == 0x3e81), 13)[0], 0)
            self.assertNotIn(wardrobe_title.ACQUIRED, map(op, replay))
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state.head_print['owned'], list(range(9266, 9271)))
        self.assertTrue(expected_titles <= wardrobe_title.owned(self.store.state))
        self.assertTrue(all(self.store.state.fashion_owned.get(fid) == 0 for fid in expected_fashions))
        self.assertEqual(self.store.state.card_background['owned'], [7])
        selected = self.send(backgrounds.BACKGROUND_SET_REQUEST, struct.pack('>i', 7))
        self.assertEqual(struct.unpack_from('>ii', selected[0], 12), (0, 7))
        for style in range(9266, 9271):
            selected = self.send(prints.SET_REQUEST, struct.pack('>ii', 0, style))
            self.assertEqual(struct.unpack_from('>i', selected[0], 12)[0], 0)
        selected = self.send(wardrobe_title.SELECT, struct.pack('>8H', 1000, *([0] * 7)))
        self.assertIn(wardrobe_title.SELECTED, map(op, selected))
        before = deepcopy(self.store.state)
        self.session.close()
        cold = self.fixture.fresh()
        self.fixture.login(cold)
        self.fixture.select(cold, self.role)
        initial = self.loaded(cold)
        state = cold.active[2].store.state
        for field in ('fashion_owned', 'fashion_palettes', 'head_print', 'card_background'):
            self.assertEqual(getattr(state, field), getattr(before, field))
        self.assertTrue(expected_titles <= wardrobe_title.owned(state))
        self.assertEqual(wardrobe_title.selected(state)[0], 1000)
        for mid in (prints.SYNC, backgrounds.SYNC, wardrobe_title.INITIAL):
            self.assertIn(mid, map(op, initial))
        cold.close()


if __name__ == '__main__':
    unittest.main()
