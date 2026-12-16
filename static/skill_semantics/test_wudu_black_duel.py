"""黑雾刀法经本地双连接切磋入口，结算到受方角色。"""
import copy
import math
import struct
import unittest
from unittest.mock import patch

from native_player_combat_skills import WUDU_BLACK
from native_player_combat_wudu import KEY, MARKS
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class BlackMistDuelTests(unittest.TestCase):
    def duel(self, knack=None, *, dingli=(20, 110), defender_career=0):
        game = session.PlayerCombatSessionTests()
        self.addCleanup(game.doCleanups)
        game.setUp(careers=(5, defender_career))
        a, b = game.a, game.b
        def prepare():
            profile = copy.deepcopy(a.c.profile)
            profile['_description_semantics_enabled'] = True
            a.c.sync_shenbing_profile(profile)
        a.call(prepare)
        if knack:
            select_knack(game, *knack, owner=a)
        if knack not in ((50203, 19001200), (50204, 19001300)):
            a.dispatch(a.raw(0xc, struct.pack('>iiiB', a.x, a.y, 1500, 0)))
        b.call(lambda: b.effect.powers.update({3: dingli}))
        for owner in (a, b):
            owner.call(owner.sample)
            owner.call(owner.c.fashion_youyu.publish_current)
        game.flush(2)
        game.duel()
        return game

    def cast(self, game, flow=9078, direction=0.):
        a, b = game.a, game.b
        return a.dispatch(request(WUDU_BLACK, flow, b.e.actor, actor=a.e.actor, direction=direction))

    def settled(self, game):
        job, = game.service.transfers.jobs.values()
        self.assertEqual(job.status, 'settled')
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        return job.ack.value['plan']

    def test_ordinary_and_qisha_equal_player_damage_with_one_receiver_knockdown(self):
        results = []
        for knack in (None, (50203, 19001200)):
            with self.subTest(knack=knack):
                game = self.duel(knack)
                a, b = game.a, game.b
                hp = b.state()['hp'][0]
                self.cast(game)
                self.assertTrue(a.call(lambda: a.e.last_result.get('accepted')))
                game.advance(.8)
                game.flush(4)
                plan = self.settled(game)
                state = b.state()
                self.assertEqual(hp - state['hp'][0], plan['damage'])
                self.assertGreater(plan['damage'], 0)
                self.assertEqual(plan['expected_dingli'], (20, 110))
                self.assertEqual(tuple(plan['new_dingli']), (0, 110))
                control, = state['entry']['status']['career_controls'].values()
                self.assertEqual((control['control'], control['source'], control['source_flow']),
                                 ('knockdown', WUDU_BLACK, 9078))
                self.assertNotIn(MARKS, state['entry']['status'])
                self.assertNotIn(KEY, state['entry']['status'])
                results.append((plan['damage'], plan['hits'][0]['rolls']))
                game.doCleanups()
        self.assertEqual(*results)

    def test_pojun_requires_broken_dingli_and_keeps_the_original_cast_time(self):
        game = self.duel((50204, 19001300), dingli=(10000, 10000))
        self.cast(game)
        self.assertEqual(game.a.call(lambda: game.a.e.pending['plan']['stages'][0]['delay']), 260)
        game.advance(.8)
        game.flush(4)
        plan = self.settled(game)
        self.assertGreater(plan['new_dingli'][0], 0)
        self.assertGreater(plan['damage'], 0)
        self.assertNotIn(str(game.b.e.actor), game.b.state()['entry']['status'].get('career_controls', {}))

    def test_wuqu_hit_opens_the_followup_when_target_is_already_broken(self):
        game = self.duel((50202, 19001100), dingli=(0, 110))
        self.cast(game)
        game.advance(.8)
        game.flush(4)
        plan = self.settled(game)
        self.assertEqual(tuple(plan['expected_dingli']), (0, 110))
        control, = game.b.state()['entry']['status']['career_controls'].values()
        self.assertEqual(control['control'], 'knockdown')
        mechanics = game.a.state()['entry']['career_semantics']['5']
        self.assertGreater(mechanics['statuses']['launch_ready']['until'], game.now)

    def test_receiver_rechecks_facing_after_source_has_issued_hit(self):
        game = self.duel((50203, 19001200))
        a, b = game.a, game.b
        before = b.state()
        self.cast(game)
        a.pump()
        game.now += .26
        a.pump()
        job, = game.service.transfers.jobs.values()
        b.y += 201
        b.call(b.sample)
        b.call(b.c.fashion_youyu.publish_current)
        game.flush(4)
        self.assertFalse(job.target_committed)
        self.assertFalse(job.ack.accepted)
        self.assertIn('矩形', job.ack.error)
        self.assertEqual(b.state()['hp'], before['hp'])
        self.assertNotIn(str(b.e.actor), b.state()['entry']['status'].get('career_controls', {}))

    def test_qisha_facing_target_leaving_rectangle_and_retry_after_store_failure(self):
        game = self.duel((50203, 19001200))
        a, b = game.a, game.b
        before = b.state()
        self.cast(game, 9080, math.pi)
        self.assertTrue(any(k=='player_combat_preflight_rejected' and '矩形' in v['reason'] for k,v in a.events))
        self.assertFalse(game.service.transfers.jobs)
        self.cast(game, 9081)
        self.assertTrue(a.call(lambda: a.e.last_result.get('accepted')))
        original_y = b.y
        b.y += 201
        b.call(b.sample)
        b.call(b.c.fashion_youyu.publish_current)
        game.advance(.8)
        game.flush(3)
        self.assertEqual(b.state()['hp'], before['hp'])
        self.assertNotIn(str(b.e.actor), b.state()['entry']['status'].get('career_controls', {}))
        b.y = original_y
        game.advance(6.)
        game.flush(2)
        self.cast(game, 9082)
        self.assertTrue(a.call(lambda: a.e.last_result.get('accepted')), a.events[-5:])
        a.pump()  # 先发送原地起手，260毫秒后才轮到命中段。
        game.now += .26
        for owner in (a, b):
            owner.call(owner.sample)
        a.pump()
        def poll_receiver():
            for packet in b.call(b.c.player_combat.poll):
                b.send(packet)
        with patch.object(b.store, '_commit', side_effect=OSError('temporary receiver write failure')) as writer:
            poll_receiver()
            self.assertEqual(writer.call_count, 1, (a.events[-12:], b.events[-8:],
                [(j.status, str(j.ack)[:320]) for j in game.service.transfers.jobs.values()]))
        self.assertEqual(b.state()['hp'], before['hp'])
        self.assertNotIn(str(b.e.actor), b.state()['entry']['status'].get('career_controls', {}))
        game.now += .26
        for owner in (a,b):
            owner.call(owner.sample)
        with patch.object(b.store, '_commit', wraps=b.store._commit) as writer:
            poll_receiver()
            self.assertEqual(writer.call_count, 1)
        game.flush(4)
        hit, = [j for j in game.service.transfers.jobs.values() if j.target_committed]
        self.assertTrue(hit.ack.accepted and hit.ack.value['hit'])
        self.assertEqual(before['hp'][0]-b.state()['hp'][0], hit.ack.value['plan']['damage'])
        control, = b.state()['entry']['status']['career_controls'].values()
        self.assertEqual((control['control'],control['source_flow']),('knockdown',9082))
