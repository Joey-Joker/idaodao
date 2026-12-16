"""原批量洗练请求、角色事务、非空候选和重登回归。"""
import copy
import json
import struct
import unittest
from unittest.mock import patch

import affix_protocol as p
import test_affix_refine as single

base = single.base


def draw(count, *, guid=5, position=7, tick=1, **kwargs):
    return base.request(0x4377, struct.pack('>BHQi', 2, position, guid, count), tick=tick, **kwargs)


def operate(guid, position, index, choose=True, *, tick=2, **kwargs):
    return base.request(0x4379, struct.pack('>BHQiB', 2, position, guid, index, choose), tick=tick, **kwargs)


def query(engine):
    return single.result(engine.handle_request(0x437b, base.request(0x437b, bytes(4))), 0x437c)


class RepeatedRefineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        single.RefineTests.setUpClass()

    def setUp(self):
        self.roles = single.RefineTests()
        self.roles.setUp()
        self.addCleanup(self.roles.doCleanups)

    def test_ten_draws_consume_materials_and_one_source_then_replace_selected_result(self):
        mall, engine = self.roles.attach(count=2, materials=10)
        packet = draw(10)
        selected = single.result(engine.handle_request(0x4377, packet), 0x4378)
        status, container, slot, guid, length = struct.unpack_from('>iBHQi', selected, 12)
        self.assertEqual((status, container, length), (0, 2, 10))
        self.assertNotEqual(guid, 5)
        attrs = struct.unpack_from('>10i', selected, 31)
        tids = struct.unpack_from('>10i', selected, 71)
        self.assertEqual(attrs, tuple(self.roles.data['items'][str(tid)]['iAffixAttrId'] for tid in tids))
        self.assertEqual(len(selected), 111 + 400)
        self.assertFalse(any(item.template_id == 150241 for item in mall.store.state.items))
        self.assertEqual({item.guid: (item.count, item.flags) for item in mall.store.state.items},
                         {5: (1, 0), guid: (1, 1)})
        before = mall.store.path.read_bytes()
        cold, engine = self.roles.attach(count=2, materials=10)
        cache = query(engine)
        self.assertEqual(cache[12:96], selected[27:111])
        self.assertEqual(struct.unpack_from('>QBH', cache, 96), (guid, 2, slot))
        self.assertEqual(single.result(engine.handle_request(0x4377, packet), 0x437c), cache)
        self.assertEqual(cold.store.path.read_bytes(), before)
        replace = operate(guid, slot, 9)
        ack = single.result(engine.handle_request(0x4379, replace), 0x437a)
        self.assertEqual(struct.unpack_from('>iBHQBIii', ack, 12), (0, 2, slot, guid, 1, attrs[9], tids[9], 9))
        self.assertEqual(struct.unpack_from('>9i', ack, 40 + 36), tids[:9])
        self.assertEqual(next(i for i in cold.store.state.items if i.guid == guid).template_id, tids[9])
        self.assertEqual(next(i for i in cold.store.state.items if i.guid == 5).template_id, 500010020)
        self.assertEqual(single.result(engine.handle_request(0x4379, replace), 0x437c), query(engine))
        cleared = single.result(engine.handle_request(0x4379, operate(guid, slot, 0, False, tick=3)), 0x437a)
        self.assertEqual(struct.unpack_from('>iBHQBIii', cleared, 12), (0, 2, slot, guid, 0, 0, 0, 0))
        self.assertEqual(query(engine), p.empty_repeated_result())
        self.assertEqual(next(i for i in cold.store.state.items if i.guid == guid).template_id, tids[9])
        self.assertEqual(single.result(engine.handle_request(0x4377, packet), 0x437c), p.empty_repeated_result())

    def test_high_grade_buildup_and_guarantee_use_shared_single_draw_rules(self):
        mall, engine = self.roles.attach(500010100, materials=3, luck=199)
        ack = single.result(engine.handle_request(0x4377, draw(3)), 0x4378)
        self.assertEqual(struct.unpack_from('>iBHQi', ack, 12), (0, 2, 7, 5, 1))
        target = struct.unpack_from('>i', ack, 35)[0]
        self.assertEqual(self.roles.data['items'][str(target)]['QualityLv'], 11)
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['2:10'], 1)
        self.assertFalse(any(item.template_id == 150242 for item in mall.store.state.items))
        self.assertEqual(single.error(engine.handle_request(0x4379, operate(5, 7, 0)), 0x437a), 0)
        self.assertEqual(query(engine), p.empty_repeated_result())
        self.assertEqual(next(i for i in mall.store.state.items if i.guid == 5).template_id, target)

    def test_every_mall_reachable_ordinary_card_can_batch_draw_and_select(self):
        audit = json.loads((single.ROOT/'static/mall/usage_audit_store59_20261118.json').read_bytes())
        roots = [item for item in audit['item_details'] if 'batch_refine' in item.get('pending_operations', ())]
        self.assertEqual(len(roots), 1412)
        for entry in roots:
            tid = entry['id']
            with self.subTest(template=tid):
                grade = self.roles.data['items'][str(tid)]['QualityLv']
                stage = self.roles.refine['stages'][grade]
                mall, engine = self.roles.attach(tid, name=str(tid), materials=2 * stage['material_count'],
                                                luck=stage['luck_limit'] - int(grade > 9))
                reply = single.result(engine.handle_request(0x4377, draw(2)), 0x4378)
                status, container, slot, guid, count = struct.unpack_from('>iBHQi', reply, 12)
                self.assertEqual((status, container, slot, guid), (0, 2, 7, 5))
                self.assertEqual(count, 1 if grade > 9 else 2)
                reward = struct.unpack_from('>i', reply, 31 + 4 * count)[0]
                self.assertIn(reward, entry['refine_rewards'])
                self.assertEqual(self.roles.data['items'][str(reward)]['QualityLv'], grade + 1)
                self.assertFalse(any(i.template_id == stage['material_id'] for i in mall.store.state.items))
                self.assertEqual(single.error(engine.handle_request(0x4379, operate(5, 7, 0)), 0x437a), 0)
                self.assertEqual(next(i for i in mall.store.state.items if i.guid == 5).template_id, reward)

    def test_reroll_failure_preserves_paid_candidates_and_success_replaces_them(self):
        mall, engine = self.roles.attach(materials=3)
        self.assertEqual(single.error(engine.handle_request(0x4377, draw(1)), 0x4378), 0)
        snapshot = query(engine)
        before = mall.store.path.read_bytes()
        for packet in (draw(3, tick=2), draw(1, guid=6, tick=2)):
            self.assertLess(single.error(engine.handle_request(0x4377, packet), 0x4378), 0)
        for packet in (operate(6, 7, 0), operate(5, 7, -1), operate(5, 7, 1, False)):
            self.assertLess(single.error(engine.handle_request(0x4379, packet), 0x437a), 0)
        with patch('native_purchase_store.os.replace', side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):
                engine.handle_request(0x4377, draw(2, tick=3))
        self.assertEqual(mall.store.path.read_bytes(), before)
        self.assertEqual(query(engine), snapshot)
        self.assertEqual(single.error(engine.handle_request(0x4377, draw(2, tick=3)), 0x4378), 0)
        self.assertEqual(struct.unpack_from('>i', query(engine), 12)[0], 2)

    def test_other_card_assembly_and_unload_preserve_luck_and_batch(self):
        mall, engine = self.roles.attach()
        self.assertEqual(single.error(engine.handle_request(0x4377, draw(1)), 0x4378), 0)
        before = query(engine)
        state = copy.deepcopy(mall.store.state)
        tid = 500010010
        state.items.append(single.NormalItem(tid, 80, 1, 9))
        mall.store._commit(state)
        mall._restore()
        luck = copy.deepcopy(state.cultivation['affix']['luck'])
        self.assertEqual(base.error(engine.handle_request(0x45dd, base.load(9, 0, 0))), 0)
        self.assertEqual(base.error(engine.handle_request(0x45e3, base.unload(0, 0))), 0)
        self.assertEqual(query(engine), before)
        self.assertEqual(mall.store.state.cultivation['affix']['luck'], luck)

    def test_normal_coordinator_moves_pending_source_and_resolves_by_guid(self):
        import test_career_session_integration as career
        from gm_core import execute

        case = career.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = case.session.roles.roles[0]
        role['level'] = 130
        actor = role['actor_id']
        case.select(case.session, role)
        mall = case.session.active[2]
        execute(mall, dict(action='grant', template_id=500010020, count=1, bound=0), 'b'*32)
        execute(mall, dict(action='grant', template_id=150241, count=2, bound=1), 'c'*32)
        source = next(i for i in mall.store.state.items if i.template_id == 500010020)
        packet = draw(2, guid=source.guid, position=source.position, actor=actor)
        self.assertEqual(single.error(case.session.handle_request(0x4377, packet), 0x4378), 0)
        used = {i.position for i in mall.store.state.items}
        slot = next(i for i in range(mall.store.state.bag_slots) if i not in used)
        body = struct.pack('>BBHBHHi', 1, 2, source.position, 2, slot, 1, 77)
        transfer = base.request(0x3e80, body, tick=2, actor=actor)
        moved = single.result(case.session.handle_request(0x3e80, transfer), 0x3e81)
        self.assertEqual(struct.unpack_from('>i', moved, 13)[0], 0)
        pending = base.request(0x437b, bytes(4), actor=actor)
        response = single.result(case.session.handle_request(0x437b, pending), 0x437c)
        self.assertEqual(struct.unpack_from('>QBH', response, len(response)-11), (source.guid, 2, slot))
        old = operate(source.guid, source.position, 0, actor=actor)
        self.assertLess(single.error(case.session.handle_request(0x4379, old), 0x437a), 0)
        replacement = operate(source.guid, slot, 0, actor=actor)
        self.assertEqual(single.error(case.session.handle_request(0x4379, replacement), 0x437a), 0)

    def test_source_identity_bounded_packet_and_old_save_checks(self):
        from cultivation_state import default_progress, migrate_progress

        for packet in (draw(0), draw(11), draw(3)[:-1], operate(5, 7, 0)[:-1],
                       operate(5, 7, 0)[:-1] + b'\x02'):
            with self.assertRaises(ValueError):
                p.decode_request(packet, base.fixtures.ACTOR)
        with self.assertRaises(ValueError):
            p.decode_request(draw(1), base.fixtures.ACTOR + 1)
        progress = default_progress()
        self.assertEqual(migrate_progress(progress, 65), progress)
        progress['affix'] = dict(slots={}, repeated=dict(guid=5, template_id=500010020, candidates=[500010010]))
        with self.assertRaisesRegex(ValueError, 'schema66'):
            migrate_progress(progress, 65)
        self.assertEqual(migrate_progress(progress, 66), progress)
