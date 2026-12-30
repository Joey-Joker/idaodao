"""雨落普通/七杀及回风普通/武曲的实际玩家入口和范围结算。"""
import copy
import unittest
from unittest.mock import patch

from native_taibai_mechanics import YULUO, HUIFENG, FEIYAN
from native_dungeon_damage import _raw_node
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_player_combat_guixuan as guild
from static.skill_semantics.test_player_combat_heguang_driver import HeguangDriverTests
from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class TaibaiOrdinaryAreaTests(unittest.TestCase):
    def prepare(self, knack=None, *, public=False, monsters=False, defender=0):
        self.x = x = session.PlayerCombatSessionTests()
        x.setUp(careers=(1, defender))
        self.addCleanup(x.doCleanups)
        self.original_rain_fields = x.a.call(lambda: _raw_node(next(
            row for row in x.a.e.profile['resources']['rows'] if row['id'] == 16113201))['fields'])
        if knack is not None:
            select_knack(x, *knack)
        extra = ()
        if public:
            self.wall, guilds = x.declare_public_war()
            self.roles = [x.a.role, x.b.role]
            rival = guild.GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 160)
            extra = (rival,)
        else:
            x.duel()
        self.mobs = ()
        if monsters:
            area = WujiAreaTests()
            area.x = x
            self.mobs = tuple(area.spawn(((x.a.x + 250, 3000),), hp=50000).values())
        for owner in (x.b, *extra):
            HeguangDriverTests().set_target_health(owner)
        self.deadline = x.now + 30

        def ready():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            packets = x.a.c.sync_shenbing_profile(profile)
            x.a.effect.powers[9] = (0, 5)
            x.a.c.world_mobs.cooldowns[FEIYAN] = self.deadline
            return packets

        for packet in x.a.call(ready):
            x.a.send(packet)
        x.flush(3, extra=extra)
        self.extra = extra
        return x

    def jobs(self, root, flow, *, apply=True):
        prefix = 'taibai-yuluo' if root == YULUO else 'taibai-huifeng'
        return [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'{prefix}:{flow}:')
                and (not apply or not job.request.key.endswith(':contact'))]

    def cast(self, root, flow):
        x = self.x
        raw = request(root, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result.get('accepted'), result.get('spell'), result.get('flow')),
                         (True, root, flow), (result, x.a.events[-6:]))
        x.advance(.9, extra=self.extra)
        x.flush(8, extra=self.extra)
        return raw

    def rain(self, knack=None, *, public=False, monsters=False, retry=False):
        x = self.prepare(knack, public=public, monsters=monsters)
        self.cast(YULUO, 4670)
        first = self.jobs(YULUO, 4670)
        self.assertEqual(len(first), 1 + len(self.extra))
        self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in first))
        original_cd = x.a.state()['cooldowns'][YULUO]
        npc_before = {actor: x.a.state()['mobs']['mobs'][actor]['hp'][0] for actor in self.mobs}
        if retry:
            target = self.extra[-1]
            before = target.state()['hp']
            with patch.object(target.store, '_commit', side_effect=OSError('雨落七杀受方写盘暂缓')):
                raw = self.cast(YULUO, 4671)
                self.assertEqual(target.state()['hp'], before)
                self.assertEqual(sum(j.target_committed for j in self.jobs(YULUO, 4671)), 1)
            first_hp = x.b.state()['hp']
            x.advance(.26, extra=self.extra)
            x.flush(10, extra=self.extra)
            self.assertEqual(x.b.state()['hp'], first_hp)
        else:
            raw = self.cast(YULUO, 4671)
        for _ in range(6):
            if x.a.call(lambda: x.a.c.player_combat.zhenwu_area is None):
                break
            x.flush(4, extra=self.extra)
        self.assertTrue(x.a.call(lambda: x.a.c.player_combat.zhenwu_area is None),
                        x.a.events[-12:])
        jobs = self.jobs(YULUO, 4671)
        self.assertEqual(len(jobs), 1 + len(self.extra))
        scalar = 1.35 if knack else 1.
        single_bonus = 1.5 if not public and not monsters else 1.
        for job in jobs:
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job)
            self.assertEqual(job.ack.value['plan']['skill_id'], 16113201)
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], single_bonus)
            fields = job.request.payload['source']['caster']['skill_catalog']['nodes']['16113201']['fields']
            self.assertEqual(fields['m_nLifeDamageValue'],
                             int(self.original_rain_fields['m_nLifeDamageValue'] * scalar))
            for key in ('m_fLifeDamageFactor', 'm_fLifeDamageParam'):
                self.assertAlmostEqual(fields[key], self.original_rain_fields[key] * scalar, places=5)
            self.assertEqual(job.request.payload['source']['facts']['target_count'],
                             1 + len(self.extra) + len(self.mobs))
        for actor in self.mobs:
            self.assertLess(x.a.state()['mobs']['mobs'][actor]['hp'][0], npc_before[actor])
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertEqual(x.a.state()['cooldowns'][YULUO], original_cd)
        before = [owner.state()['hp'] for owner in (x.b, *self.extra)]
        x.a.dispatch(raw)
        x.flush(3, extra=self.extra)
        self.assertEqual([owner.state()['hp'] for owner in (x.b, *self.extra)], before)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_rain_ordinary_duel_single_hit_keeps_fifty_percent_bonus(self):
        self.rain()

    def test_rain_qisha_duel_single_hit_combines_original_thirty_five_percent(self):
        self.rain((36303, 16113200))

    def test_rain_ordinary_and_qisha_two_players_and_npc_use_actual_total_count(self):
        for knack in (None, (36303, 16113200)):
            with self.subTest(knack=knack):
                self.rain(knack, public=True, monsters=True)
                self.doCleanups()

    def test_rain_qisha_second_receiver_retry_keeps_completed_hit_and_group_factor(self):
        self.rain((36303, 16113200), public=True, retry=True)

    def test_rain_two_candidates_one_actual_hit_gets_single_target_bonus(self):
        x = self.prepare(public=True)
        self.cast(YULUO, 4670)
        rival, = self.extra

        def evade():
            e = rival.e
            e.state['status'].setdefault('career_effect_leases', {})['fixture-evasion'] = dict(
                target=e.actor, scope=e.scope, source=YULUO, kind='stats',
                until=x.now + 10, modifiers={'evasion_add': 1000}, generation=None)
            rival.c.fashion_youyu.publish_current()

        rival.call(evade)
        before = rival.state()['hp']
        raw = self.cast(YULUO, 4671)
        for _ in range(6):
            if x.a.call(lambda: x.a.c.player_combat.zhenwu_area is None):
                break
            x.flush(4, extra=self.extra)
        self.assertTrue(x.a.call(lambda: x.a.c.player_combat.zhenwu_area is None),
                        x.a.events[-12:])
        contacts = [j for j in self.jobs(YULUO, 4671, apply=False)
                    if j.request.key.endswith(':contact')]
        self.assertEqual(len(contacts), 2)
        self.assertEqual({j.request.target.actor: j.ack.value['hit'] for j in contacts},
                         {x.b.e.actor: True, rival.e.actor: False})
        hit, = self.jobs(YULUO, 4671)
        self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'])
        self.assertEqual(hit.ack.value['source_modifiers']['damage_factor'], 1.5)
        self.assertEqual(hit.request.payload['source']['facts']['target_count'], 1)
        self.assertEqual(rival.state()['hp'], before)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        hp = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3, extra=self.extra)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertEqual(rival.state()['hp'], before)

    def huifeng(self, knack=None, *, public=False, retry=False):
        x = self.prepare(knack, public=public, monsters=public)
        before = {owner.e.actor: owner.state()['hp'] for owner in (x.b, *self.extra)}
        npc_before = {actor: x.a.state()['mobs']['mobs'][actor]['hp'][0] for actor in self.mobs}
        if retry:
            with patch.object(x.b.store, '_commit', side_effect=OSError('回风普通受方写盘暂缓')):
                raw = self.cast(HUIFENG, 4680)
                self.assertEqual(x.b.state()['hp'], before[x.b.e.actor])
            x.advance(.26, extra=self.extra)
            x.flush(8, extra=self.extra)
        else:
            raw = self.cast(HUIFENG, 4680)
        jobs = self.jobs(HUIFENG, 4680)
        self.assertEqual(len(jobs), 1 + len(self.extra))
        for job in jobs:
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job)
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 1.)
            self.assertEqual(job.ack.value['plan']['skill_id'], HUIFENG)
        for actor in self.mobs:
            self.assertLess(x.a.state()['mobs']['mobs'][actor]['hp'][0], npc_before[actor])
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline)
        cast_at = x.a.call(lambda: x.a.c.world_mobs.casts[(HUIFENG, 4680)]['created'])
        self.assertAlmostEqual(x.a.state()['cooldowns'][HUIFENG] - cast_at, 5 if knack else 6)
        hp = [owner.state()['hp'] for owner in (x.b, *self.extra)]
        x.a.dispatch(raw)
        x.flush(3, extra=self.extra)
        self.assertEqual([owner.state()['hp'] for owner in (x.b, *self.extra)], hp)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_huifeng_ordinary_and_wuqu_duel_keep_original_cooldown_and_one_sword(self):
        for knack in (None, (36102, 16108100)):
            with self.subTest(knack=knack):
                self.huifeng(knack)
                self.doCleanups()

    def test_huifeng_ordinary_and_wuqu_public_player_npc_damage_and_one_sword(self):
        for knack in (None, (36102, 16108100)):
            with self.subTest(knack=knack):
                self.huifeng(knack, public=True)
                self.doCleanups()

    def test_huifeng_qisha_duel_uses_only_hits_inside_shifted_circle(self):
        for dx, dy, hit in ((1200, 0, True), (1201, 0, False), (0, 500, False)):
            with self.subTest(dx=dx, dy=dy):
                x = self.prepare((36103, 16108200), monsters=True)
                x.b.x, x.b.y = x.a.x + dx, x.a.y + dy
                x.b.call(x.b.sample)
                x.flush(3)
                hp = x.b.state()['hp']
                actor, = self.mobs
                npc = x.a.state()['mobs']['mobs'][actor]['hp'][0]
                raw = self.cast(HUIFENG, 4681)
                jobs = self.jobs(HUIFENG, 4681)
                self.assertEqual(len(jobs), int(hit))
                if hit:
                    job, = jobs
                    self.assertTrue(job.target_committed and job.ack.value['hit'])
                    geometry = job.request.payload['source']['facts']['area_geometry']
                    self.assertEqual((geometry['distanceOffset'], geometry['range'], geometry['height']), (600, 600, 300))
                    self.assertLess(x.b.state()['hp'][0], hp[0])
                else:
                    self.assertEqual(x.b.state()['hp'], hp)
                after = x.a.state()['mobs']['mobs'][actor]['hp'][0]
                self.assertLess(after, npc)
                self.assertEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline if hit else self.deadline-1)
                x.a.dispatch(raw)
                x.flush(4)
                self.assertEqual(x.a.state()['mobs']['mobs'][actor]['hp'][0], after)
                self.assertEqual(x.a.state()['powers'][9], (1, 5))
                self.doCleanups()

    def test_huifeng_pojun_counts_two_players_on_far_and_side_arcs_after_retry(self):
        x = self.prepare((36104, 16108300), public=True)
        peer, = self.extra
        x.b.x = x.a.x + 1200
        peer.x, peer.y = x.a.x + 600, x.a.y + 600
        for target in (x.b, peer):
            target.call(target.sample)
        x.flush(3, extra=self.extra)
        hp = peer.state()['hp']
        with patch.object(peer.store, '_commit', side_effect=OSError('回风圆弧受方暂缓保存')):
            raw = self.cast(HUIFENG, 4682)
            self.assertEqual(peer.state()['hp'], hp)
            self.assertEqual(sum(j.target_committed for j in self.jobs(HUIFENG, 4682)), 1)
            self.assertEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline)
        first_hp = x.b.state()['hp']
        x.advance(.26, extra=self.extra)
        x.flush(8, extra=self.extra)
        self.assertLess(peer.state()['hp'][0], hp[0])
        self.assertEqual(x.b.state()['hp'], first_hp)
        self.assertEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline-2)
        x.a.dispatch(raw)
        x.flush(3, extra=self.extra)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline-2)

    def test_huifeng_ordinary_receiver_retry_does_not_repeat_cast_sword(self):
        self.huifeng(retry=True)


if __name__ == '__main__':
    unittest.main()

