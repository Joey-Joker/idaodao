"""剧情灵犀的临时角色实测，覆盖真实打坐请求、存盘、重登与原任务阅历。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import actor_experience_state as xp
import native_story_quick as quick
import native_story_quick_buffs as buffs
import native_story_quick_effects as effects
import quest_protocol as quest
from phase299_yanyun_chapter_20261211 import verify as prev
from static.world_mobs import test_world_mob_session as world


class LingxiTests(unittest.TestCase):
    def test_original_effects_and_lifetime_scope(self):
        row = buffs.definition(buffs.LINGXI_TIP)
        frame, = row['functions']['SkillOutFunc']['frames']
        condition, = frame['conditions']
        self.assertEqual((condition['operation_name'], [a['value'] for a in condition['arguments']]),
                         ('IsEventSkillAttrib', ['Group', str(buffs.MEDITATION)]))
        self.assertEqual([op['operation_name'] for op in frame['operations']], ['DestructBuff'])
        self.assertFalse(buffs.supported([18009, 0]))
        self.assertFalse(buffs.supported([3003, 60]))
        self.assertFalse(buffs.supported([3001, False]))
        for qid in (1935, 3633, 28804, 27020, 32428, 30607, 36009, 39610, 7240):
            calls = [op['arguments'] for op in effects.programs(qid, 'accept') if op['function'] == 'ActorAddBuff']
            self.assertCountEqual(calls, [[3003, 0]] if qid == 7240 else [[3001, 0], [3017, 0]])
            self.assertFalse(effects.blockers(qid))
        self.assertEqual([op['arguments'] for op in effects.programs(39610, 'complete')
                          if op['function'] == 'ActorAddBuff'], [[18009, 5]])

    def test_meditation_dismisses_only_tip_commit_clears_state_and_credits_original_exp_once(self):
        case = world.WorldSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role, _, _ = case.enter_world(career=5, level=28)
        session = case.session
        mall = session.active[2]
        store = mall.store
        clock, _, _ = case.combat_clock()
        now = int(store.wall_clock())
        store.wall_clock = lambda: now
        draft = deepcopy(store.state)
        prev.previous.prior.Batch.prerequisite(self, draft, 23, role['career'], now)
        draft.story_quick = draft.story_quick or quick.initial()
        draft.story_quick['groups']['1241'] = dict(source=10610019, at=now-1)
        store._commit(draft)
        mall._restore()
        prev.finish_available(session, 1241, until=36008)
        qid = 36009
        service = session.calendar.story.quick_buffs
        before = xp.view(store.state, role)
        def receive(mid, expected):
            packets = prev.previous.quest_request(session, mid, qid)
            rsp = quest.ACCEPT_RSP if mid == quest.ACCEPT_REQ else quest.COMMIT_RSP
            self.assertEqual(prev.previous.prior.code(packets, rsp, qid), expected, case.events[-2:])
            return packets

        def reload_state():
            return type(store)(store.path, store.actor, store.policies, wall_clock=store.wall_clock).state

        def reenter(expected):
            nonlocal session, store, service, clock
            session.close()
            case.session = session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            store.wall_clock = lambda: now
            clock, _, _ = case.combat_clock()
            enter = struct.pack('>IIQQIIII', 40, 0xd47, 1, role['actor_id'], 0xd47, 10011, 0, 0)
            packets = list(session.handle_request(0xd47, enter))
            packets.extend(session.poll_replies())
            case.terrain.complete()
            packets.extend(session.poll_replies())
            service = session.calendar.story.quick_buffs
            self.assertEqual(set(service.active_records()), expected)
            for bid in (3001, 3017):
                self.assertEqual(len(prev.buff_packets(packets, bid, adding=True)), int(str(bid) in expected))

        def meditation(flow):
            cast = world.cast_request(buffs.MEDITATION, flow, 0, actor=role['actor_id'])
            return session.handle_request(0x172, cast)

        packets = receive(quest.ACCEPT_REQ, 0)
        for bid in (3001, 3017):
            packet, = prev.buff_packets(packets, bid, adding=True)
            self.assertEqual(struct.unpack_from('>BI', packet, 40), (1, 0))
        now += 86400
        reenter({'3001', '3017'})
        invalid = world.cast_request(99999999, 4100, 0, actor=role['actor_id'])
        self.assertFalse(prev.buff_packets(session.handle_request(0x172, invalid), 3017, adding=False))
        self.assertEqual(set(service.active_records()), {'3001', '3017'})
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated')) as writer:
            try:
                failed = meditation(4101)
            except OSError:
                failed = []
        writer.assert_called_once()
        self.assertFalse(prev.buff_packets(failed, 3017, adding=False))
        self.assertEqual(saved, store.path.read_bytes())
        self.assertEqual(set(service.active_records()), {'3001', '3017'})
        clock.now += 1
        packets = meditation(4102)
        self.assertEqual(len(prev.buff_packets(packets, 3017, adding=False)), 1, case.events[-2:])
        reenter({'3001'})
        self.assertEqual(xp.view(store.state, role), before)
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated')):
            self.assertFalse(prev.buff_packets(receive(quest.COMMIT_REQ, -1), 3001, adding=False))
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertIn('3001', service.active_records())
        completed = receive(quest.COMMIT_REQ, 0)
        self.assertEqual(len(prev.buff_packets(completed, 3001, adding=False)), 1)
        self.assertFalse(prev.buff_packets(completed, 3017, adding=False))
        expected = int(quick.resources()['tasks'][str(qid)]['attributes']['nExpReward'])
        self.assertEqual(xp.view(store.state, role)['current'] - before['current'], expected)
        self.assertFalse(service.active_records(reload_state()))
        saved = store.path.read_bytes()
        receive(quest.COMMIT_REQ, -1)
        self.assertEqual(store.path.read_bytes(), saved)
