import copy
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))
sys.path.insert(0, str(ROOT / 'static/mall'))

import child_adoption
import child_protocol as child
import child_state
import native_partner_growth
import partner_protocol as partner
import partner_state
from native_children import NativeChildren
from native_partners import NativePartners
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore
from test_child_protocol import decode as child_decode
from test_partner_protocol import decode as partner_decode

ACTOR = 0x100000010001
POLICIES = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for tid in (1090135, 1090146, 3330221, 3330200, 3330203)}


def request(mid, body, seq=1, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, seq, actor, mid) + body


def result(packets, mid):
    packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid)
    return struct.unpack_from('>i', packet, 12)[0]


class OfflineProgressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'companion.json'
        self.now = 1795130000
        self.role = dict(actor_id=ACTOR, level=120, career=5)
        self.events = []

    def services(self, items=(), wallets=None):
        store = PurchaseStore(self.path, ACTOR, POLICIES, initial_items=items,
                              initial_wallets=wallets or {}, wall_clock=lambda: self.now, mono_clock=lambda: self.now)
        mall = SimpleNamespace(store=store, nonce='companion-test', _restore=lambda: None,
                               snapshot_packets=lambda: [])
        emit = lambda *a, **kw: self.events.append((a, kw))
        return store, NativeChildren(mall, self.role, emit), NativePartners(mall, self.role, emit)

    def adopt(self, service, name='小师妹', seq=1):
        raw = request(child.ADOPT_REQ, child._text(name) + child._text('师兄') + struct.pack('>3i', 3, 6, 9), seq)
        return service.handle_request(child.ADOPT_REQ, raw)

    def test_adoption_native_model_slots_costs_replay_and_restart(self):
        store, service, _ = self.services(wallets={'bound_points': 9000})
        replies = self.adopt(service)
        self.assertEqual(result(replies, child.ADOPT_RSP), 0)
        self.assertEqual(store.state.achievements.get('counters', {}).get('2646', 0), 1)
        for p in replies:
            _, status, consumed = child_decode(int.from_bytes(p[4:8], 'big'), p[12:])
            self.assertEqual((status, consumed), (0, len(p) - 12))
        first = store.state.children['children'][0]
        self.assertEqual(struct.unpack_from('>iii', bytes.fromhex(first['model'])), (2, 201, 201))
        self.assertEqual((first['growth'], first['level'], first['powers'][5][0], first['powers'][8][0]),
                         ([1, 0, 1, 1], 1, 10, 10))
        child_state.validate(store.state.children)
        saved = self.path.read_bytes()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(result(self.adopt(service, '师妹二', 2), child.ADOPT_RSP), 0)
        self.assertEqual(store.state.achievements['counters']['2646'], 2)
        self.assertEqual(store.state.wallets['bound_points'], 9000)
        proposed = copy.deepcopy(store.state)
        proposed.wallets['bound_points'] = 7999
        store._commit(proposed)
        saved = self.path.read_bytes()
        self.assertEqual(result(self.adopt(service, '师妹三', 3), child.ADOPT_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        proposed = copy.deepcopy(store.state)
        proposed.wallets['bound_points'] = 9000
        store._commit(proposed)
        self.assertEqual(result(self.adopt(service, '师妹三', 3), child.ADOPT_RSP), 0)
        self.assertEqual(store.state.achievements['counters']['2646'], 3)
        self.assertEqual(store.state.wallets['bound_points'], 1000)
        saved = self.path.read_bytes()
        self.assertEqual(result(self.adopt(service, '师妹四', 4), child.ADOPT_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded, _, _ = self.services()
        self.assertEqual(reloaded.state.children, store.state.children)
        self.assertEqual(reloaded.state.achievements['counters']['2646'], 3)
        self.assertEqual(len({row['rid'] for row in reloaded.state.children['children']}), 3)

    def test_adoption_level_distance_stale_and_failed_save_never_charge(self):
        store, service, _ = self.services(items=[NormalItem(1090146, 1, 1, 0, flags=1)])
        self.role['level'] = 82
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), -120008)
        self.assertFalse(self.path.exists())
        self.role['level'] = 83
        service.world = SimpleNamespace(by_actor={})
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), -120008)
        service.world = None
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), -120008)
        self.assertEqual(store.state.children['children'], [])
        self.assertNotIn('2646', store.state.achievements.get('counters', {}))
        self.assertEqual(store.state.items[0].count, 1)
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        saved = self.path.read_bytes()
        self.assertEqual(result(self.adopt(service, '师妹二', 2), child.ADOPT_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        self.role['level'] = 120
        _, stale, _ = self.services()
        self.assertEqual(result(self.adopt(service, '师妹二', 2), child.ADOPT_RSP), 0)
        self.assertEqual(result(self.adopt(stale, '师妹三', 3), child.ADOPT_RSP), -120008)
        self.assertEqual(result(self.adopt(service, '师妹三', 3), child.ADOPT_RSP), 0)
        self.assertEqual(store.state.items, [])
        self.assertEqual(store.state.wallets.get('bound_points', 0), 0)

    def test_thirty_lesson_batches_graduate_once_and_survive_restart(self):
        store, service, _ = self.services()
        self.adopt(service)
        first = store.state.children['children'][0]
        for day in range(1, 31):
            # 原课程22为休息课，避免疲劳限制掩盖生命周期边界。
            raw = request(child.LESSON_REQ, struct.pack('>7i', first['index'], *([22] * 6)), day + 10)
            self.assertEqual(result(service.handle_request(child.LESSON_REQ, raw), child.LESSON_RSP), 0)
            self.now += 1050
            service.poll_lessons()
            self.assertEqual(store.state.children['children'][0]['growth'][1], day - 1)
            self.now += 1
            if day == 30:
                saved = self.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                    self.assertEqual(service.poll_lessons(), [])
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertNotIn('2647', store.state.achievements['counters'])
                self.now += 1
            replies = service.poll_lessons()
            self.assertTrue(replies)
            saved = self.path.read_bytes()
            self.assertEqual(service.poll_lessons(), [])
            self.assertEqual(self.path.read_bytes(), saved)
            self.assertEqual(store.state.children['children'][0]['growth'][1], day)
            self.assertEqual(store.state.achievements['counters'].get('2647', 0), int(day == 30))
            if day == 3:
                unlock = request(child.SKILL_UNLOCK_REQ, struct.pack('>3i', 1, 1, 0), 95)
                self.assertEqual(result(service.handle_request(child.SKILL_UNLOCK_REQ, unlock), child.SKILL_UNLOCK_RSP), 0)
                self.assertEqual(store.state.children['children'][0]['passive_slots'][0], 1)
            if day == 15:
                store, service, _ = self.services()
        row = store.state.children['children'][0]
        self.assertEqual(row['growth'], [2, 30, 0, 0])
        # 原夹具从07:13开始，第三轮跨过08:01时信任度4按原分档扣2。
        self.assertEqual(row['powers'][10][0], 58)
        raw = request(child.LESSON_REQ, struct.pack('>7i', first['index'], *([22] * 6)), 90)
        self.assertEqual(result(service.handle_request(child.LESSON_REQ, raw), child.LESSON_RSP), -120008)
        cold, _, _ = self.services()
        self.assertEqual(cold.state.children, store.state.children)
        self.assertEqual(cold.state.achievements['counters']['2647'], 1)

    def test_session_adoption_and_shop_training_use_default_projection(self):
        import achievement_protocol as achievements
        from achievement_progress import completed
        from test_career_session_integration import CareerSessionTests, CANDIDATE
        from career_session import create_career_handlers
        from native_role_store import save_roles
        from native_movement_state import MovementState
        from npc_terrain import TerrainBridge
        from test_native_mall import request as checkout
        from npc_protocol import build_npc_talk_response

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=120)
        save_roles(case.root / 'offline_roles.json', [role])
        actor = role['actor_id']

        def enter():
            session = create_career_handlers(CANDIDATE, lambda *a, **kw: None, terrain=TerrainBridge())[0]
            self.addCleanup(session.close)
            case.login(session)
            case.select(session, role)
            session.active[2].store.wall_clock = lambda: 1795120000
            session.handle_request(0xd47, request(0xd47,
                struct.pack('>III', session.travel.location['map_id'], 0, 0), 89, actor))
            return session

        session = enter()
        raw = request(child.ADOPT_REQ, child._text('新师妹') + child._text('师兄') + struct.pack('>3i', 3, 6, 9), actor=actor)
        self.assertEqual(result(session.handle_request(child.ADOPT_REQ, raw), child.ADOPT_RSP), -120008)
        world = session.npcs
        world.scene_ready(10012)
        move = MovementState(actor, (256487, 97679, 1917, 0))
        move.sampled = True
        world.observe_movement(move)
        guide = world.points['5213']
        self.assertIsNotNone(world.interaction_point(guide['actor']))
        self.assertIn(build_npc_talk_response(guide['actor'], functions=[child_adoption.ADOPT_MENU], npc_type=1),
                      world._talk_response(guide['actor']))
        replies = session.handle_request(child.ADOPT_REQ, raw)
        self.assertEqual(result(replies, child.ADOPT_RSP), 0)
        self.assertIn(child.FULL_SYNC, [int.from_bytes(p[4:8], 'big') for p in replies])
        mall = session.active[2]
        store = mall.store
        self.assertEqual(store.state.achievements['counters']['2646'], 1)
        packets = session.achievements.sync(force=True)
        self.assertIn(achievements.build_requirement_value(2646, 1), packets)
        refreshed = {rid for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
        self.assertIn(2646, refreshed)
        packets = session.handle_request(0x1d6d, request(0x1d6d, struct.pack('>I', 7300), 90, actor))
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        proposed = copy.deepcopy(store.state)
        proposed.wallets['bound_points'] = 5000
        proposed.wallets['bound_silver'] = 1500
        guid = max((i.guid for i in proposed.items), default=0) + 1
        used = {i.position for i in proposed.items if i.container == 2}
        slot = next(i for i in range(32) if i not in used)
        proposed.items.append(NormalItem(3330221, guid, 30, slot, flags=1))
        used.add(slot)
        slot = next(i for i in range(32) if i not in used)
        proposed.items.append(NormalItem(10101077, guid + 1, 1, slot, flags=1))
        proposed.next_guid = guid + 2
        store._commit(proposed)
        mall._restore()
        rename = request(child.NAME_REQ, struct.pack('>i', 1) + child._text('新名字'), 2, actor)
        packets = session.handle_request(child.NAME_REQ, rename)
        self.assertEqual(result(packets, child.NAME_RSP), 0)
        self.assertIn(0x3e82, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(store.state.wallets['bound_silver'], 500)
        self.assertFalse(any(i.template_id == 10101077 for i in store.state.items))
        packets = session.handle_request(partner.UNLOCK_REQ, request(partner.UNLOCK_REQ, struct.pack('>i', 1), actor=actor))
        self.assertEqual(result(packets, partner.UNLOCK_RSP), 0)
        self.assertIn(0x3e82, [int.from_bytes(p[4:8], 'big') for p in packets])
        packets = session.handle_request(0x3a6b, checkout([(10784, 1, 500, 1)], tick=10, actor=actor))
        self.assertEqual(result(packets, 0x3a6c), 0)
        raw = request(partner.TRAINING_REQ, struct.pack('>5i', 1, 5, 1, 3330203, 1), 11, actor)
        self.assertEqual(result(session.handle_request(partner.TRAINING_REQ, raw), partner.TRAINING_RSP), 0)
        self.assertEqual(store.state.partners['owned']['1']['level'], 6)
        self.assertEqual(store.state.wallets['bound_points'], 4500)
        self.assertFalse(any(i.template_id in (3330221, 3330203) for i in store.state.items))
        saved = store.path.read_bytes()
        self.assertEqual(result(session.handle_request(partner.TRAINING_REQ, raw), partner.TRAINING_RSP), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        raw = request(child.ABANDON_REQ, struct.pack('>i', 1), 91, actor)
        self.assertEqual(result(session.handle_request(child.ABANDON_REQ, raw), child.ABANDON_RSP), 0)
        self.assertEqual(store.state.achievements['counters']['2648'], 1)
        packets = session.achievements.sync(force=True)
        self.assertIn(achievements.build_requirement_value(2648, 1), packets)
        refreshed = {rid for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
        self.assertIn(2648, refreshed)
        packets = session.handle_request(0x1d6d, request(0x1d6d, struct.pack('>I', 7302), 92, actor))
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        saved = store.path.read_bytes()
        self.assertEqual(result(session.handle_request(child.ABANDON_REQ, raw), child.ABANDON_RSP), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        cold = enter().active[2].store.state
        self.assertEqual((cold.children, cold.partners, cold.wallets),
                         (store.state.children, store.state.partners, store.state.wallets))
        self.assertEqual([cold.achievements['counters'][rid] for rid in ('2646', '2648')], [1, 1])
        self.assertTrue({7300, 7302} <= completed(cold).keys())

    def test_partner_invalid_materials_cap_and_stale_session_preserve_save(self):
        store, _, service = self.services(items=[NormalItem(3330221, 1, 30, 0), NormalItem(3330203, 2, 2, 1)])
        service.unlock(1)
        _, _, stale = self.services()
        for seq, body in enumerate((struct.pack('>3i', 1, 5, 0),
                struct.pack('>5i', 1, 5, 1, 3330203, 3),
                struct.pack('>5i', 1, 5, 1, 1090146, 1),
                struct.pack('>5i', 1, 5, 1, 3330203, -1),
                struct.pack('>7i', 1, 5, 2, 3330203, 1, 3330203, 1)), 10):
            saved = self.path.read_bytes()
            replies = service.handle_request(partner.TRAINING_REQ, request(partner.TRAINING_REQ, body, seq))
            self.assertEqual(result(replies, partner.TRAINING_RSP), -120008)
            self.assertEqual(self.path.read_bytes(), saved)
        raw = request(partner.TRAINING_REQ, struct.pack('>5i', 1, 5, 1, 3330203, 1), 20)
        self.assertEqual(result(service.handle_request(partner.TRAINING_REQ, raw), partner.TRAINING_RSP), 0)
        saved = self.path.read_bytes()
        self.assertEqual(result(stale.handle_request(partner.TRAINING_REQ, raw), partner.TRAINING_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        capped = copy.deepcopy(store.state)
        capped.partners['owned']['1'].update(level=200, exp=0)
        store._commit(capped)
        saved = self.path.read_bytes()
        raw = request(partner.TRAINING_REQ, struct.pack('>5i', 1, 5, 1, 3330203, 1), 21)
        self.assertEqual(result(service.handle_request(partner.TRAINING_REQ, raw), partner.TRAINING_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_partner_training_consumes_once_carries_experience_and_reloads(self):
        store, _, service = self.services(items=[NormalItem(3330221, 1, 30, 0),
            NormalItem(3330203, 2, 2, 1), NormalItem(3330203, 3, 1, 2, flags=1)])
        service.unlock(1)
        raw = request(partner.TRAINING_REQ, struct.pack('>5i', 1, 5, 1, 3330203, 1), 2)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            saved = self.path.read_bytes()
            self.assertEqual(result(service.handle_request(partner.TRAINING_REQ, raw), partner.TRAINING_RSP), -120008)
            self.assertEqual(self.path.read_bytes(), saved)
        replies = service.handle_request(partner.TRAINING_REQ, raw)
        self.assertEqual(result(replies, partner.TRAINING_RSP), 0)
        p = replies[-1]
        _, status, consumed = partner_decode(0x3b9d970, p[8:])
        self.assertEqual((status, consumed), (0, len(p) - 8))
        progression = store.state.partners['owned']['1']
        self.assertEqual((progression['level'], progression['exp']), (6, 0))
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 3330200), 70)
        self.assertEqual([(i.count, i.flags) for i in store.state.items], [(2, 0), (70, 1)])
        saved = self.path.read_bytes()
        self.assertEqual(result(service.handle_request(partner.TRAINING_REQ, raw), partner.TRAINING_RSP), 0)
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded = PurchaseStore(self.path, ACTOR, store.policies)
        mall = SimpleNamespace(store=reloaded, nonce='training-reconnect', _restore=lambda: None,
                               snapshot_packets=lambda: [])
        restored = NativePartners(mall, self.role, lambda *a, **kw: None)
        self.assertEqual(result(restored.handle_request(partner.TRAINING_REQ, raw), partner.TRAINING_RSP), 0)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(reloaded.state.partners['owned']['1'], progression)
        free = request(partner.TRAINING_REQ, struct.pack('>5i', 1, 5, 1, 3330200, 70), 3)
        self.assertEqual(result(service.handle_request(partner.TRAINING_REQ, free), partner.TRAINING_RSP), 0)
        self.assertEqual((store.state.partners['owned']['1']['level'], store.state.partners['owned']['1']['exp']), (10, 5000))
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 3330200), 0)
        service.set_formation([1, 0, 0, 0, 0, 0, 0])
        service.set_infight(1)
        cold, _, reloaded = self.services()
        self.assertEqual(cold.state.partners, store.state.partners)
        p = reloaded.initial()
        _, status, consumed = partner_decode(0x3b9d970, p[8:])
        self.assertEqual((status, consumed), (0, len(p) - 8))

    def test_partner_training_caps_at_owner_level_and_converts_excess_books(self):
        store, _, service = self.services(items=[NormalItem(3330221, 1, 30, 0),
            NormalItem(3330203, 2, 10, 1)])
        service.unlock(1)
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1'].update(level=100, exp=0)
        store._commit(draft)
        self.role['level'] = 101
        raw = request(partner.TRAINING_REQ, struct.pack('>5i', 1, 5, 1, 3330203, 10), 70)

        packets = service.handle_request(partner.TRAINING_REQ, raw)

        self.assertEqual(result(packets, partner.TRAINING_RSP), 0)
        self.assertEqual((store.state.partners['owned']['1']['level'], store.state.partners['owned']['1']['exp']),
                         (101, 0))
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 3330203), 0)
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 3330200), 870)
        saved = self.path.read_bytes()
        blocked = request(partner.TRAINING_REQ, struct.pack('>5i', 1, 1, 1, 3330200, 870), 71)
        self.assertEqual(result(service.handle_request(partner.TRAINING_REQ, blocked), partner.TRAINING_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_partner_all_original_records_and_growth_are_encodable(self):
        import native_partner_catalog as catalog
        for pid in catalog.partners():
            row = native_partner_growth.project_record(pid, partner_state.new_partner())
            upgraded = native_partner_growth.project_record(pid, dict(partner_state.new_partner(), level=200))
            self.assertGreater(upgraded['zhanli'], row['zhanli'])
            p = partner.build_training(-120008, row)
            _, status, consumed = partner_decode(0x3b9d970, p[8:])
            self.assertEqual((status, consumed), (0, len(p) - 8))


if __name__ == '__main__':
    unittest.main()
