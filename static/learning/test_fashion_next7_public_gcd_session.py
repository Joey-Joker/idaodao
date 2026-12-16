"""真实动作书、公共地图与单连接 socket 验证揽月的公共和自身冷却。"""
from contextlib import contextmanager
from pathlib import Path
import copy
import json
import sys
import traceback
import unittest
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]

from static.learning import test_fashion_bonfire_gcd_session as session_helpers
import test_fashion_next6_cross_groups as cross
import test_skill_books as books
import fashion_white_egret_resources as egret
from native_items import NormalItem
from skill_protocol import decode_learn_all

opcode = session_helpers.opcode
LANYUE = cross.LANYUE
CooldownRow = cross.CooldownRow


class PublicGcdSocketSessionTests(unittest.TestCase):
    setUp = session_helpers.BonfireGcdSessionTests.setUp
    fresh = session_helpers.BonfireGcdSessionTests.fresh
    owned = session_helpers.BonfireGcdSessionTests.owned
    ready = session_helpers.BonfireGcdSessionTests.ready
    pump = session_helpers.BonfireGcdSessionTests.pump
    received = session_helpers.BonfireGcdSessionTests.received
    cast = cross.CrossGroupSessionTests.cast
    queue = cross.CrossGroupSessionTests.queue
    answer = cross.CrossGroupSessionTests.answer
    finish = cross.CrossGroupSessionTests.finish

    def sample(self, *, battle=False):
        session_helpers.BonfireGcdSessionTests.sample(self, self.player, battle=battle)
        self.sequence = self.player.sequence

    def learned_session(self):
        self.player = player = self.fresh()
        self.c = player.c
        role = self.c.roles.roles[0]
        role['model'] = '00000001' + role['model'][8:]
        self.ready(player, role)
        self.owner = self.c.role['actor_id']
        self.e = self.c.active[0].entry_skills
        self.s = self.c.fashion_spatial
        self.m = self.c.fashion_summons
        self.mall = self.c.world_mobs.mall
        self.store = self.mall.store
        self.terrain, self.sent = player.terrain, player.sent
        for owner in (self.e, self.s, self.m, self.c.white_egret_summons,
                      self.c.world_mobs, self.c.dungeon, self.c.travel):
            owner.clock = lambda: self.now
        # 只推进技能时钟，资源恢复时钟固定；真实职业 tick 仍正常执行。
        self.c.active[1].power4.clock = lambda: 100.
        self.c.active[1].power4.reset()
        self.sample()
        self.received(player, 'ready_public_map')
        self.assertTrue(self.store.path.is_relative_to(self.f.root))
        self.assertTrue(self.c.world_mobs.active())
        self.assertIsNone(self.store.state.travel.get('instance'))
        self.assertIs(self.c.connection, player.server)
        self.assertNotEqual(self.c.npcs.map_id, egret.MAP)

        roots = (egret.ROOT, LANYUE)
        original_books = cross.spatial.material()['books']
        self.learned_books = [next(book for book, row in original_books.items()
                                   if root in row['learns']) for root in roots]
        draft = copy.deepcopy(self.store.state)
        positions = []
        used = {item.position for item in draft.items}
        for book in self.learned_books:
            position = next(pos for pos in range(draft.bag_slots) if pos not in used)
            used.add(position)
            positions.append(position)
            draft.items.append(NormalItem(book, draft.next_guid, 1, position, flags=1))
            draft.next_guid += 1
        self.store._commit(draft)
        self.mall._restore()
        for index, (root, position) in enumerate(zip(roots, positions, strict=True)):
            replies = self.c.handle_request(0x3e80, books.use(
                position, flow=index + 30, actor=self.owner))
            packets = self.received(player, 'learn_book_' + str(root), replies)
            result, = [packet for packet in packets if opcode(packet) == 0x3e81]
            self.assertEqual(int.from_bytes(result[13:17], 'big', signed=True), 0)
            learned, = [packet for packet in packets if opcode(packet) == 0x187]
            actor, entries = decode_learn_all(learned)
            self.assertEqual(actor, self.owner)
            self.assertIn(root, {entry.skill_id for entry in entries})
            self.assertIn(root, self.c.profile['_literal_book_skills'])
            self.assertFalse(any(item.position == position for item in self.store.state.items))
        self.received(player, 'after_learning')
        self.assertEqual(self.m.cooldowns, {})
        self.assertEqual(self.c.white_egret_summons.cooldowns, {})
        self.assertNotIn(cross.binding(LANYUE)['cd_id'], self.c.world_mobs.cooldowns)
        return player

    def ledgers(self):
        return copy.deepcopy((self.m.cooldowns, self.m.shared_group_records, self.m.performance_gcd,
                              self.c.world_mobs.cooldowns, self.c.white_egret_summons.cooldowns))

    @contextmanager
    def request_commits(self):
        original_commit = self.store._commit
        requests = Mock(wraps=original_commit)
        tick_path = CORE / 'native_career_tick_owner.py'

        def observed_commit(proposed):
            stack = traceback.extract_stack()
            tick = next((frame for frame in reversed(stack)
                         if frame.name == 'commit' and Path(frame.filename).resolve() == tick_path), None)
            if tick is None:
                return requests(proposed)
            # 主方已定位的独立同状态提交仍真实落盘，不能算作技能消费。
            self.assertEqual(proposed, self.store.state, '职业后台提交发生了实际状态变化')
            before = self.ledgers()
            result = original_commit(proposed)
            self.assertEqual(self.ledgers(), before)
            print('BACKGROUND_STORE_COMMIT ' + json.dumps(dict(
                source=str(tick_path), function=tick.name, line=tick.lineno,
                same_state=True, stack=[dict(file=frame.filename, function=frame.name, line=frame.lineno)
                                       for frame in stack]), sort_keys=True), flush=True)
            return result

        with patch.object(self.store, '_commit', side_effect=observed_commit):
            yield requests

    def test_real_egret_group0_blocks_public_lanyue_then_deadlines_keep_original_receipts(self):
        player = self.learned_session()
        self.assertEqual([(group['id'], int(group['duration_ms']))
                          for group in cross.binding(LANYUE)['groups']], [(0, 600), (9, 700)])
        self.assertEqual(cross.binding(LANYUE)['native_cd_ms'], 10000)
        with self.request_commits() as commits:
            started = self.received(player, 'egret_starts_group0', self.cast(egret.ROOT, 60))
        self.assertCountEqual(cross.rows(started), [CooldownRow(1, egret.ROOT, 300000, 300000),
                                                   CooldownRow(0, 0, 1000, 1000)])
        self.assertIn(0x58d, map(opcode, started))
        self.assertIn(egret.ROOT, self.c.white_egret_summons.groups)
        portal = self.c.white_egret_summons.groups[egret.ROOT]
        group0_deadline = self.m.cooldowns[(self.owner, 0)]
        self.assertEqual(group0_deadline, 101.)
        self.assertEqual(self.m.performance_gcd, (self.owner, group0_deadline, 1000))
        self.assertEqual(self.c.white_egret_summons.cooldowns[(self.owner, egret.ROOT)], 400.)

        self.now = group0_deadline - .0625
        self.sample()
        before, disk, state = self.ledgers(), self.store.path.read_bytes(), copy.deepcopy(self.store.state)
        with self.request_commits() as commits:
            self.queue(LANYUE, 61)
            denied = self.received(player, 'lanyue_denied_by_live_group0', self.finish())
            idle = self.received(player, 'after_denial_poll')
        commits.assert_not_called()
        self.assertIn(0x17d, map(opcode, denied))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, [*denied, *idle])))
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertTrue(any(term in self.e.last_result['reason'] for term in ('冷却', 'cooldown')),
                        self.e.last_result)
        self.assertNotIn((LANYUE, 61), self.e.seen)
        self.assertIsNone(self.s.pending)
        self.assertEqual(self.ledgers(), before)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), disk)

        self.now = group0_deadline
        self.sample()
        with self.request_commits() as commits:
            expired = self.received(player, 'group0_expired_without_resubmission')
        commits.assert_not_called()
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, expired)))
        self.assertEqual(self.ledgers(), before)
        self.assertEqual(self.store.path.read_bytes(), disk)
        with self.request_commits() as commits:
            self.queue(LANYUE, 61)
            accepted = self.received(player, 'same_denied_flow_at_group0_deadline', self.finish())
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertNotIn(0x17d, map(opcode, accepted))
        visuals = [packet for packet in accepted
                   if opcode(packet) == 0x15f and int.from_bytes(packet[12:16], 'big') == LANYUE]
        self.assertTrue(visuals)
        visual = visuals[0]
        self.assertEqual(int.from_bytes(visual[12:16], 'big'), LANYUE)
        own_cd = cross.binding(LANYUE)['cd_id']
        expected = [CooldownRow(1, own_cd, 10000, 10000),
                    CooldownRow(0, 0, 600, 600), CooldownRow(0, 9, 700, 700)]
        self.assertCountEqual(cross.rows(accepted), expected)
        own_deadline = self.c.world_mobs.cooldowns[own_cd]
        self.assertEqual(own_deadline, 111.)
        self.assertEqual(self.m.cooldowns, {(self.owner, 0): 101.6, (self.owner, 9): 101.7})
        self.assertEqual(self.m.performance_gcd, (self.owner, 101.6, 600))
        self.assertEqual(self.m.shared_group_records, {(self.owner, 9): (101.7, 700)})
        self.assertIn((LANYUE, 61), self.e.seen)
        self.assertIs(self.c.white_egret_summons.groups[egret.ROOT], portal)

        before, disk, queries = self.ledgers(), self.store.path.read_bytes(), len(self.sent)
        with self.request_commits() as commits:
            self.assertEqual(self.cast(LANYUE, 61), [])
            duplicate = self.received(player, 'accepted_flow_never_replays')
        commits.assert_not_called()
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, duplicate)))
        self.assertEqual(len(self.sent), queries)
        self.assertEqual(self.ledgers(), before)
        self.assertEqual(self.store.path.read_bytes(), disk)

        synced = self.received(player, 'original_group0_and9_sync', self.m.sync_cooldown())
        self.assertEqual([row for row in cross.rows(synced) if row.type == 0], expected[1:])
        self.now = self.m.cooldowns[(self.owner, 9)] - .0625
        self.assertGreater(self.now, self.m.cooldowns[(self.owner, 0)])
        self.sample()
        synced = self.received(player, 'group9_outlives_group0', self.m.sync_cooldown())
        self.assertEqual([row for row in cross.rows(synced) if row.type == 0], [CooldownRow(0, 9, 63, 700)])
        self.now = self.m.cooldowns[(self.owner, 9)]
        self.sample()
        synced = self.received(player, 'both_shared_groups_expired', self.m.sync_cooldown())
        self.assertEqual([row for row in cross.rows(synced) if row.type == 0], [])
        with self.request_commits() as commits:
            self.queue(LANYUE, 62)
            own_denied = self.received(player, 'lanyue_denied_only_by_own_cd', self.finish())
        commits.assert_not_called()
        self.assertIn(0x17d, map(opcode, own_denied))
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, own_denied)))
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertTrue(any(term in self.e.last_result['reason'] for term in ('冷却', 'cooldown')),
                        self.e.last_result)
        self.assertNotIn((LANYUE, 62), self.e.seen)
        self.assertEqual(self.ledgers(), before)
        self.assertEqual(self.store.path.read_bytes(), disk)

        self.now = own_deadline
        self.sample()
        with self.request_commits() as commits:
            self.assertEqual(self.cast(LANYUE, 61), [])
            duplicate = self.received(player, 'accepted_flow_stays_deduplicated_after_cd')
        commits.assert_not_called()
        self.assertTrue({0x15f, 0x58d, 0x161, 0x4269}.isdisjoint(map(opcode, duplicate)))
        self.assertEqual(self.ledgers(), before)
        with self.request_commits() as commits:
            self.queue(LANYUE, 62)
            renewed = self.received(player, 'same_own_cd_denied_flow_at_own_deadline', self.finish())
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertNotIn(0x17d, map(opcode, renewed))
        self.assertCountEqual(cross.rows(renewed), expected)
        self.assertEqual(self.c.world_mobs.cooldowns[own_cd], own_deadline + 10.)
        self.assertEqual(self.m.cooldowns[(self.owner, 0)], own_deadline + .6)
        self.assertEqual(self.m.shared_group_records[(self.owner, 9)], (own_deadline + .7, 700))
        self.assertTrue(self.c.world_mobs.active())
        self.assertIsNone(self.store.state.travel.get('instance'))
        self.assertIs(self.c.connection, player.server)
        print('SOCKET_VERIFIED ' + json.dumps(dict(
            actor=self.owner, map_id=self.c.npcs.map_id, books=self.learned_books,
            egret_skill=egret.ROOT, lanyue_skill=LANYUE, group0_deadline=group0_deadline,
            root_cooldown_ms=10000, group0_ms=600, group9_ms=700,
            own_cd_deadline=own_deadline, own_cd_retried_at=self.now), sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
