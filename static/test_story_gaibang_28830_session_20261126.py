"""28830临时真实Store/Session验收；Session仅在指定测试的setUp内加载。"""
import copy
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import native_purchase_store as purchase
import quest_protocol as q
import story_opening as main
from static import test_story_gaibang_28830_child_restore as cold


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/story_gaibang_28830_session_20261126'
CHILDREN = (28840, 28841)
CARRY = 'gaibang_28830_carry'
REPORT = 'gaibang_28830_reported'


class Gaibang28830ColdStoreTests(cold.Gaibang28830StoreTests):
    def setUp(self):
        # 复用已冻结的两方法、各8旧态；只改变本次临时文件落点。
        with patch.object(cold, 'OUT', OUT):
            super().setUp()
        self.assertTrue(self.path.resolve().is_relative_to(OUT))


class Gaibang28830SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening

        self.assertEqual(tuple(main.STAGES[28830]), CHILDREN)
        self.flow = opening.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        flow = self.flow
        self.assertTrue(flow.fixture.root.resolve().is_relative_to(OUT))
        self.addCleanup(lambda: flow.session.close())
        flow.start(3)
        # 默认创建等级；不调用GM升级，不启用战斗规则，也不回放前章。
        school = main.SCHOOLS[3]
        self.assertIn(0x3fd, map(self.op, flow.session.travel.story_transfer(
            school['transfer'], school['destination'])))
        self.load(10003)
        self.template = json.loads(flow.store.path.read_bytes())
        self.story = flow.session.calendar.force_quick.story

    @staticmethod
    def op(packet):
        return int.from_bytes(packet[4:8], 'big')

    def load(self, map_id):
        return self.flow.send(0xd47, struct.pack('>III', map_id, 0, 0))

    def reload(self, row=None, *, hangzhou=False):
        from build_scene_probe import decode_scene
        from native_travel_catalog import tables, transfer_location

        flow = self.flow
        flow.session.close()
        if row is not None:
            # 唯一直接写档入口：自建临时检查点，不是前章战斗或原服成功证据。
            self.assertTrue(flow.store.path.resolve().is_relative_to(OUT))
            doc = copy.deepcopy(self.template)
            doc['story_opening'] = row
            if hangzhou:
                doc['travel']['location'] = transfer_location(tables()[1][1031])
            flow.store.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session, flow.role)
        scene = decode_scene(next(p for p in packets if self.op(p) == 0x3fd))
        flow.role = flow.session.role
        flow.store = flow.session.active[2].store
        packets += self.load(scene['map_id'])
        self.story = flow.session.calendar.force_quick.story
        self.accepts(packets)
        return packets

    def accepts(self, packets, expected=()):
        for qid in (*CHILDREN, 28830):
            self.assertEqual(packets.count(q.build_result(q.ACCEPT_RSP, qid, 0)),
                             expected.count(qid))

    def no_success(self, packets):
        self.accepts(packets)
        self.assertNotIn(q.EVENT_NOTIFY, map(self.op, packets))
        for qid in (28829, *CHILDREN, 28830):
            self.assertNotIn(q.build_result(q.COMMIT_RSP, qid, 0), packets)

    def unchanged(self, action):
        store = self.flow.store
        live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
        with patch.object(purchase, '_replace_purchase_bytes',
                          wraps=purchase._replace_purchase_bytes) as write:
            packets = action()
        write.assert_not_called()
        self.assertIs(store.state, live)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.no_success(packets)
        return packets

    def fail_save(self, action, *, raises=False):
        flow = self.flow
        store = flow.store
        live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
        digest, role = store.persisted_sha256, copy.deepcopy(flow.session.role)
        same_session = flow.session
        with patch.object(purchase, '_replace_purchase_bytes',
                          side_effect=OSError('28830 session atomic replace failure')) as write:
            if raises:
                with self.assertRaises(OSError):
                    action()
                packets = []
            else:
                packets = action()
        write.assert_called_once()
        self.assertIs(flow.session, same_session)
        self.assertIs(store.state, live)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assertEqual(store.persisted_sha256, digest)
        self.assertEqual(flow.session.role, role)
        self.no_success(packets)

    def snapshot(self, packets, child=None, counts=(), prior=0):
        packet = next(p for p in reversed(packets) if self.op(p) == q.SNAPSHOT)
        total = struct.unpack_from('>i', packet, 24)[0]
        offset, rows = 28, {}
        for _ in range(total):
            header = struct.unpack_from('>IIiIBB8i', packet, offset)
            rows[header[0]] = header[1], header[6:]
            offset += 75
        self.assertEqual(rows[28830], (1003, (1,) * prior + (0,) * (8 - prior)))
        self.assertEqual(set(rows) & set(CHILDREN), set() if child is None else {child})
        if child is not None:
            self.assertEqual(rows[child], (901003, (*counts, *(0,) * (8 - len(counts)))))
        for index, qid in enumerate(CHILDREN):
            self.assertEqual(bool(packet[offset + qid // 8] & (1 << (qid % 8))), index < prior)
        self.assertFalse(packet[offset + 28830 // 8] & (1 << (28830 % 8)))

    def talk(self, index, slot):
        from npc_protocol import build_npc_talk_response

        flow = self.flow
        world = flow.session.npcs
        target = main.SCHOOL_TARGETS[28840][index]
        point = world.points[str(slot)]
        self.assertEqual((point['instance_id'], point['template_id']), (slot, target['target']))
        self.assertEqual((point['x'], point['y'], point['layer']),
                         (target['x'], target['y'], target['layer']))
        x, y, z, layer = point['x'], point['y'], 12260, point['layer']
        sample = dict(position=(x, y, z // 2, layer), physical_position=(x, y, z), z_factor=2)
        world.height_details[str(slot)] = dict(wire_z=z // 2, physical_z=z, z_factor=2)
        world.visible.add(point['actor'])
        # 仅替换客户端位置采样；NPC交谈、目标判定、请求分发和存盘均为真实实现。
        world.position = sample['position']
        world.physical_position = sample['physical_position']
        with patch.object(world, '_refresh_native_position', return_value=sample):
            self.assertIn(build_npc_talk_response(point['actor'], (), npc_type=1),
                          flow.send(0xcdc, struct.pack('>Q', point['actor'])))
            return flow.send(q.NPC_TALK_REQ, struct.pack('>IQi', 28840, point['actor'], index))

    def area(self, dx=0, dy=0, layer=0):
        with self.flow.area_sample(137680 + dx, 85739 + dy, 10082, layer):
            return self.story.poll()

    def child_commit(self, qid, *, fail=False):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        same_session = flow.session
        if fail:
            self.fail_save(lambda: flow.submit(qid, -1))
        packets = flow.submit(qid)
        self.assertIs(flow.session, same_session)
        self.accepts(packets, (28841,) if qid == 28840 else ())
        after = flow.store.state
        for field in ('wallets', 'items', 'equipped', 'actor_experience', 'travel'):
            self.assertEqual(getattr(after, field), getattr(before, field))
        self.assertEqual(after.story_opening['receipt'], before.story_opening['receipt'])
        self.unchanged(lambda: flow.submit(qid, -1))
        return packets

    def to_hangzhou(self, *, fail=False):
        from native_travel_catalog import tables, transfer_location

        flow = self.flow
        store = flow.store
        before = copy.deepcopy(store.state)
        self.assertEqual(before.story_opening['quest'], 28841)
        token = self.story.transfer_token(before.story_opening)
        target = transfer_location(tables()[1][1031])
        origin = copy.deepcopy(flow.session.travel.location)
        deadline = flow.session.travel.deadline
        if fail:
            self.fail_save(self.story.poll, raises=True)
            self.assertEqual(flow.session.travel.location, origin)
            self.assertEqual(flow.session.travel.deadline, deadline)
        same_session = flow.session
        packets = self.story.poll()
        self.assertIs(flow.session, same_session)
        self.assertIn(0x3fd, map(self.op, packets))
        self.accepts(packets)
        self.assertNotIn(q.EVENT_NOTIFY, map(self.op, packets))
        pending = store.state.travel['pending']
        self.assertEqual((pending['teleport_id'], pending['target'], pending['token'], pending['costs']),
                         (1031, target, token, {}))
        self.assertEqual(pending['origin']['map_id'], 10003)
        self.assertNotEqual(store.state.travel['history'].get(token), 'complete')
        self.assertEqual(store.state.travel['location'], before.travel['location'])
        self.assertEqual(store.state.story_opening, before.story_opening)
        self.assertEqual(json.loads(store.path.read_bytes())['travel']['pending'], pending)
        self.assertFalse(flow.session.scene_ready)
        self.unchanged(self.story.poll)
        self.unchanged(lambda: flow.submit(28841, -1))
        self.unchanged(lambda: self.load(10003))  # 原图的过期ACK不得落地或结算。
        self.assertEqual(store.state.travel['pending'], pending)
        arrived = self.load(10010)
        self.accepts(arrived)
        self.assertTrue(flow.session.scene_ready)
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(store.state.travel['location'], target)
        self.assertEqual(store.state.travel['history'][token], 'complete')
        self.assertEqual(store.state.story_opening, before.story_opening)
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.items, before.items)
        return arrived

    def parent_reward_once(self, *, fail=False):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        self.assertEqual((before.story_opening['quest'], before.story_opening['bits']), (28830, 0))
        self.assertIs(before.story_opening[REPORT], True)
        self.assertNotIn(CARRY, before.story_opening)
        self.assertEqual(main.SCHOOL_TARGETS[28830], [])
        wanted = copy.deepcopy(before)
        main.actor_experience_state.credit(wanted, flow.session.role, 160)
        same_session = flow.session
        if fail:
            self.fail_save(lambda: flow.submit(28830, -1))
        self.accepts(flow.submit(28830))
        self.assertIs(flow.session, same_session)
        flow.role = flow.session.role
        after = flow.store.state
        self.assertEqual((after.story_opening['quest'], after.story_opening['route']), (5414, 3))
        self.assertNotIn(REPORT, after.story_opening)
        self.assertNotIn(CARRY, after.story_opening)
        self.assertEqual(after.wallets['bound_silver'], before.wallets.get('bound_silver', 0) + 30)
        self.assertEqual({k: v for k, v in after.wallets.items() if k != 'bound_silver'},
                         {k: v for k, v in before.wallets.items() if k != 'bound_silver'})
        self.assertEqual(after.actor_experience, wanted.actor_experience)
        self.assertEqual(after.items, before.items)
        self.assertEqual(after.equipped, before.equipped)
        tokens = main.reward_tokens(before.story_opening)
        self.assertEqual(main.reward_tokens(after.story_opening)[:-1], tokens)
        self.assertEqual(len(main.reward_tokens(after.story_opening)), len(tokens) + 1)
        self.unchanged(lambda: flow.submit(28830, -1))
        saved = copy.deepcopy(flow.store.state)
        self.reload()
        self.assertEqual(flow.store.state, saved)
        for qid in (*CHILDREN, 28830):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))

    def test_predecessor_submit_ordered_talks_transfer_ack_strict_area_empty_parent_reward_once(self):
        flow = self.flow
        self.reload(cold.progress(28829, main.EVENT_END[28829]))
        self.assertEqual(flow.store.state.story_opening['quest'], 28829)
        entered = flow.submit(28829)  # 真正交前置；不是直接把当前任务写成28840。
        self.accepts(entered)
        self.snapshot(entered, 28840, (0, 0))
        self.unchanged(lambda: flow.submit(28829, -1))
        for qid in (*CHILDREN, 28830):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
        self.unchanged(lambda: self.talk(1, 36))
        self.assertIn(q.build_events([(1, (28840, 0, 1, None))]), self.talk(0, 35))
        self.unchanged(self.story.poll)
        self.snapshot(self.reload(), 28840, (1, 0))
        self.assertIn(q.build_events([(1, (28840, 1, 1, None))]), self.talk(1, 36))
        self.unchanged(self.story.poll)  # 两谈话完成也不能绕过正式交28840。
        for qid in (28841, 28830):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
        self.snapshot(self.child_commit(28840), 28841, (0,), 1)
        self.snapshot(self.reload(), 28841, (0,), 1)
        self.snapshot(self.to_hangzhou(), 28841, (0,), 1)
        self.unchanged(lambda: flow.submit(28841, -1))
        self.unchanged(lambda: self.area(layer=1))
        for dx, dy in ((3000, 0), (-3000, 0), (0, 3000), (0, -3000), (3000.25, 0)):
            with self.subTest(dx=dx, dy=dy):
                self.unchanged(lambda dx=dx, dy=dy: self.area(dx, dy))
        with patch.object(flow.session.npcs, 'map_id', 10003):
            self.unchanged(self.area)
        with patch.object(flow.session.npcs, '_refresh_native_position', return_value=None):
            self.unchanged(self.story.poll)
        self.assertIn(q.build_events([(1, (28841, 0, 1, None))]), self.area(2999.75))
        self.unchanged(self.area)
        self.snapshot(self.reload(), 28841, (1,), 1)
        self.unchanged(lambda: flow.submit(28830, -1))
        self.snapshot(self.child_commit(28841), prior=2)
        self.unchanged(self.story.poll)
        self.parent_reward_once()

    def test_actual_replace_failures_roll_back_each_step_then_retry_same_session(self):
        flow = self.flow
        self.reload(cold.progress(28829, main.EVENT_END[28829]))
        self.fail_save(lambda: flow.submit(28829, -1))
        self.snapshot(flow.submit(28829), 28840, (0, 0))
        for index, slot in ((0, 35), (1, 36)):
            self.fail_save(lambda index=index, slot=slot: self.talk(index, slot))
            self.assertIn(q.build_events([(1, (28840, index, 1, None))]), self.talk(index, slot))
        self.snapshot(self.child_commit(28840, fail=True), 28841, (0,), 1)
        self.to_hangzhou(fail=True)
        self.fail_save(self.area, raises=True)
        self.assertIn(q.build_events([(1, (28841, 0, 1, None))]), self.area())
        self.snapshot(self.child_commit(28841, fail=True), prior=2)
        self.parent_reward_once(fail=True)

    def test_legacy_reverse_talk_and_future_area_carry_survive_cold_load_and_failed_commit(self):
        flow = self.flow
        old = cold.progress(28830, 6)
        self.snapshot(self.reload(old), 28840, (0, 1))
        self.assertEqual(flow.store.state.story_opening[CARRY], 1)
        self.assertEqual(flow.store.state.story_opening['since'], old['since'])
        self.assertEqual(flow.store.state.story_opening['receipt'], old['receipt'])
        self.unchanged(lambda: self.talk(1, 36))
        self.assertIn(q.EVENT_NOTIFY, map(self.op, self.talk(0, 35)))
        before = copy.deepcopy(flow.store.state)
        self.snapshot(self.reload(), 28840, (1, 1))
        self.assertEqual(flow.store.state, before)
        self.snapshot(self.child_commit(28840, fail=True), 28841, (1,), 1)
        self.assertNotIn(CARRY, flow.store.state.story_opening)
        self.snapshot(self.reload(), 28841, (1,), 1)
        self.snapshot(self.to_hangzhou(), 28841, (1,), 1)
        self.unchanged(self.area)  # 旧区域事实已随成功交28840消费，无需重复进区。
        self.snapshot(self.child_commit(28841), prior=2)
        self.parent_reward_once()

    def test_legacy_all_done_cold_parent_has_no_child_accept_replay_and_rewards_once(self):
        flow = self.flow
        old = cold.progress(28830, 7)
        self.snapshot(self.reload(old, hangzhou=True), prior=2)
        before = copy.deepcopy(flow.store.state)
        self.assertEqual(before.story_opening['since'], old['since'])
        self.assertEqual(before.story_opening['receipt'], old['receipt'])
        self.snapshot(self.reload(), prior=2)
        self.assertEqual(flow.store.state, before)
        for qid in CHILDREN:
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
        self.parent_reward_once()


if __name__ == '__main__':
    unittest.main()
