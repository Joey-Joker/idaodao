"""太白原技能高度条件、低空前冲及破军返程的地面核对。"""
import hashlib
import json
import unittest
from functools import partial
from pathlib import Path

import native_taibai_mechanics as tb
import native_taibai_return_owner as returns
from static.skill_semantics import test_taibai_cloud_body as cloud
from static.skill_semantics import test_player_combat_taibai_yanhui as yanhui
from static.world_mobs.test_world_mob_runtime import request


class AirLimits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cloud.TaibaiCloudBodyTests.setUpClass()

    def test_height_callbacks_match_three_canglong_levels_and_yanhui(self):
        data = json.loads(Path(__file__).with_name('taibai_air_limits_source_20261212.json').read_bytes())
        rows = data['logical']['rows']
        limits = {16103001: 300, 16103002: 300, 16103003: 300, 16112001: 600}
        self.assertEqual(data['logical']['decoded'], 594)
        for skill, cm in limits.items():
            row = rows[str(skill)]
            raw = bytes.fromhex(row['callback']['raw_hex'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row['callback']['sha256'])
            frame, = row['NeedsStatusFunc']['frames']
            condition, = frame['conditions']
            operation, = frame['operations']
            self.assertEqual(condition['operation_name'], 'CompareHeight')
            self.assertEqual([a['value'] for a in condition['arguments']], ['EventSource', '>', str(cm)])
            self.assertEqual(operation['operation_name'], 'BlockEvent')
            self.assertEqual([a['value'] for a in operation['arguments']], ['All'])
            root = tb.CANGLONG if row['behavior'] == 161030 else tb.YANHUI
            self.assertEqual(tb.AIR_HEIGHT_LIMITS_CM[root], cm)
        for skill in (tb.TIANFENG, tb.FEIYAN, tb.FENGLEI):
            self.assertIsNone(rows[str(skill)]['NeedsStatusFunc'])
            self.assertEqual(tb.AIR_HEIGHT_LIMITS_CM[skill], 250)

    def airborne(self, height, groups=()):
        g = cloud.TaibaiCloudBodyTests()
        self.addCleanup(g.doCleanups)
        g.ready = partial(cloud.description.CurrentDescriptionTests.ready, g, groups, sword=5)
        return g, *g.fixture(height)

    def test_all_five_air_inputs_start_query_on_press_and_resume_on_first_proved_poll(self):
        for root in (*cloud.ROOTS, tb.YANHUI):
            with self.subTest(root=root):
                g, f, e, scope = self.airborne(150)
                facts = f.c.skill_facts
                before = g.saved(f, e)
                facts.next_at = f.clock() + .6
                raw = g.raw(f, e, root, 6955)
                self.assertEqual(facts.defer_cloud_body(raw), [])
                job = facts.pending
                self.assertEqual(job['scope'], scope)
                self.assertEqual(facts.defer_cloud_body(raw), [])
                self.assertIs(facts.pending, job)
                query, = f.f.terrain.calls
                self.assertEqual((query['id'], query['points'][0]['key']), (job['ticket'], 'skill-ground-proof'))
                self.assertEqual(g.saved(f, e), before)
                g.ground(f)
                f.clock.advance(.15)
                facts.poll(observe_only=True)
                facts.resume_cloud_body(lambda mid, packet: g.dispatch(f, packet))
                self.assertTrue(e.last_result['accepted'], e.last_result)
                self.assertIn((root, 6955), e.seen)
                self.assertEqual(sum(k == 'career_entry_cost_committed' for k, _ in f.events), 1)
                self.assertIsNone(facts.cloud_body_request)
                self.doCleanups()

    def test_yanhui_requires_owned_height_and_defers_one_request_through_600_cm(self):
        for height in (600, 601):
            with self.subTest(height=height):
                g, f, e, scope = self.airborne(height)
                facts = f.c.skill_facts
                raw = g.raw(f, e, tb.YANHUI, 6950)
                before = g.saved(f, e)
                g.dispatch(f, raw)
                self.assertEqual(e.last_result['reason'], 'taibai_cloud_body_height_unavailable')
                self.assertEqual(g.saved(f, e), before)
                self.assertEqual(facts.defer_cloud_body(raw), [])
                self.assertEqual(facts.defer_cloud_body(raw), [])
                self.assertEqual(g.saved(f, e), before)
                g.prove(f, scope, height)
                facts.resume_cloud_body(lambda mid, packet: g.dispatch(f, packet))
                self.assertEqual(facts.resume_cloud_body(lambda *args: self.fail('重复施放')), [])
                if height == 601:
                    self.assertEqual(e.last_result['reason'], 'taibai_cloud_body_height')
                    self.assertEqual(g.saved(f, e), before)
                else:
                    self.assertTrue(e.last_result['accepted'], e.last_result)
                    self.assertEqual(f.effect.powers[9], (0, 5))
                    g.pump(f)
                    motion = e.state['status']['career_motion_issued']
                    self.assertEqual((motion['root'], motion['airborne_height_cm']), (tb.YANHUI, height))
                    self.assertFalse(motion['arrival_verified'])
                self.doCleanups()

    def test_canglong_wuqu_and_qisha_at_251_retain_hit_rewards(self):
        for group in (16103100, 16103200):
            with self.subTest(group=group):
                g, f, e, scope = self.airborne(251, (group,))
                g.prove(f, scope, 251)
                start = f.clock()
                f.r.cooldowns[tb.FENGLEI] = start + 10
                g.dispatch(f, g.raw(f, e, tb.CANGLONG, 6951))
                self.assertTrue(e.last_result['accepted'], e.last_result)
                paid = f.r.cooldowns[tb.CANGLONG]
                g.pump(f)
                self.assertEqual(sum(k == 'dungeon_player_hit' and v['spell'] == tb.CANGLONG for k, v in f.events), 1)
                self.assertEqual(e.state['status']['career_motion_issued']['low_airborne_height_cm'], 251)
                if group == 16103100:
                    self.assertEqual(f.r.cooldowns[tb.CANGLONG], paid - 2)
                    self.assertEqual(f.r.cooldowns[tb.FENGLEI], start + 10)
                else:
                    self.assertEqual(f.r.cooldowns[tb.CANGLONG], paid)
                    self.assertLessEqual(f.r.cooldowns[tb.FENGLEI], f.clock())
                self.doCleanups()

    def test_canglong_300_duel_waits_then_commits_one_hit_and_motion(self):
        g = cloud.TaibaiCloudBodyTests()
        self.addCleanup(g.doCleanups)
        fixture, x = g.player(tb.CANGLONG)
        owner = x.a
        owner.sample = partial(type(owner).sample, owner, height=300, air=True)
        owner.call(owner.sample)
        raw = request(tb.CANGLONG, 6952, x.b.e.actor, actor=owner.e.actor, direction=0.)
        before, hp = owner.state(), x.b.state()['hp'][0]
        self.assertEqual(owner.dispatch(raw), [])
        self.assertEqual(owner.dispatch(raw), [])
        for key in ('entry', 'cooldowns', 'powers', 'file'):
            self.assertEqual(owner.state()[key], before[key])
        g.prove_height(x, tb.CANGLONG, 300)
        g.settle_player(tb.CANGLONG, fixture, x)
        job, = x.service.transfers.jobs.values()
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0], hp)
        entry = owner.state()['entry']
        self.assertIn('canglong_fenglei', entry['career_semantics']['1']['statuses'])
        motion = entry['status']['career_motion_issued']
        self.assertEqual((motion['root'], motion['low_airborne_height_cm'], motion['endpoint'][2]),
                         (tb.CANGLONG, 300, 1500))
        paid = owner.state()['cooldowns'], x.b.state()['hp']
        owner.dispatch(raw)
        x.flush(4)
        self.assertEqual((owner.state()['cooldowns'], x.b.state()['hp']), paid)
        self.assertEqual(len(x.service.transfers.jobs), 1)

    def test_yanhui_knockup_waits_then_clears_at_600_but_not_601(self):
        for height in (600, 601):
            with self.subTest(height=height):
                g = yanhui.YanhuiPlayerTests()
                self.addCleanup(g.doCleanups)
                g.setUp()
                g.heguang()
                x = g.x
                owner = x.b
                owner.sample = partial(type(owner).sample, owner, height=height, air=True)
                owner.call(owner.sample)
                before = owner.state()
                raw = request(tb.YANHUI, 6953, 0, actor=owner.e.actor, direction=0.)
                self.assertEqual(owner.dispatch(raw), [])
                self.assertEqual(owner.dispatch(raw), [])
                self.assertIsNotNone(owner.call(lambda: owner.c.skill_facts.pending))
                self.assertEqual(set(g.live()), {'knockup', 'knockdown'})
                for key in ('cooldowns', 'powers', 'file'):
                    self.assertEqual(owner.state()[key], before[key])
                self.assertTrue(yanhui.answer_height(owner))
                x.flush(3)
                self.assertIsNone(owner.call(lambda: owner.c.skill_facts.cloud_body_request))
                after = owner.state()
                if height == 601:
                    self.assertEqual(set(g.live()), {'knockup', 'knockdown'})
                    for key in ('cooldowns', 'powers', 'file'):
                        self.assertEqual(after[key], before[key])
                    self.assertIn('taibai_cloud_body_height', [row['reason'] for name, row in owner.events
                                  if name == 'player_control_cast_rejected' and row['flow'] == 6953])
                else:
                    self.assertEqual(g.live(), {})
                    self.assertEqual(after['powers'][9], (0, 5))
                    self.assertGreater(after['cooldowns'][tb.YANHUI], x.now)
                    owner.dispatch(raw)
                    x.flush(3)
                    self.assertEqual(owner.state()['cooldowns'], after['cooldowns'])
                    self.assertEqual(owner.state()['powers'][9], (0, 5))
                self.doCleanups()

    def forward(self, height):
        g, f, e, scope = self.airborne(height, (16103300,))
        g.prove(f, scope, height)
        terrain = f.f.terrain
        origin = terrain.point
        g.dispatch(f, g.raw(f, e, tb.CANGLONG, 6954))
        self.assertTrue(e.last_result['accepted'], e.last_result)
        g.ground(f)
        f.clock.advance(.02)
        f.r.accepted(f.skills.poll_replies())
        service = getattr(e, returns.ATTR)
        self.assertEqual(service.cast.origin, origin)
        self.assertEqual(service.cast.ground_origin, (*origin[:2], 1000, origin[3]))
        forward = service.forward.motion.proposal
        self.assertEqual(forward.physical_path[0], origin)
        self.assertEqual(forward.physical_path[-1][0], origin[0] + 1700)
        terrain.point = tuple(forward.physical_path[-1])
        terrain.wire_z = forward.path[-1][2]
        return g, f, service

    def test_pojun_airborne_return_to_proved_ground_once_even_after_save_retry(self):
        from unittest.mock import patch
        for height in (250, 300):
            with self.subTest(height=height):
                g, f, service = self.forward(height)
                hp, paid = f.r.boss['hp'], f.r.cooldowns[tb.CANGLONG]
                f.clock.advance(.02)
                f.r.accepted(f.skills.poll_replies())
                self.assertIsNotNone(service.job)
                self.assertEqual(len(service.job.points), 4)
                g.ground(f)
                f.clock.now = service.forward.due
                disk = f.store.path.read_bytes()
                with patch.object(f.store, '_commit', side_effect=OSError('返身保存失败')):
                    f.r.accepted(f.skills.poll_replies())
                self.assertFalse(service.done)
                self.assertEqual(f.store.path.read_bytes(), disk)
                for _ in range(4):
                    f.clock.advance(.02)
                    f.r.accepted(f.skills.poll_replies())
                self.assertTrue(service.done, f.events[-5:])
                self.assertEqual(service.prepared.physical_path[-1], service.cast.ground_origin)
                self.assertEqual(service.prepared.path[-1][2], 500)
                self.assertEqual(sum(k == 'career_taibai_return_committed' for k, _ in f.events), 1)
                self.assertEqual((f.r.boss['hp'], f.r.cooldowns[tb.CANGLONG]), (hp, paid))
                self.doCleanups()

    def test_pojun_landing_alone_is_not_forward_travel_and_new_floor_is_rejected(self):
        g, f, service = self.forward(300)
        terrain = f.f.terrain
        end = terrain.point
        terrain.point = service.cast.ground_origin
        f.clock.now = service.forward.due
        f.r.accepted(f.skills.poll_replies())
        self.assertIsNone(service.job)
        terrain.point = end
        f.clock.advance(.02)
        f.r.accepted(f.skills.poll_replies())
        job = service.job
        self.assertIsNotNone(job)
        g.ground(f)
        for i, p in enumerate(terrain.results[job.ticket]['points']):
            p.update(physical_z=1000 + 30*i, wire_z=500 + 15*i)
        f.clock.advance(.02)
        f.r.accepted(f.skills.poll_replies())
        self.assertTrue(service.rejected)
        self.assertFalse(service.done)
        self.assertIn('Owned anchor no longer on queried ground',
                      [row['reason'] for k, row in f.events if k == 'career_taibai_return_rejected'])
