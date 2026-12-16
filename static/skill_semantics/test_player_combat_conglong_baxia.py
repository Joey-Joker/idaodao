"""霸下斩真实帮战、神威受方霸气和同击实际命中数。"""
import math
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_conglong_taotie as fixtures
from static.world_mobs.test_world_mob_runtime import request


class BaxiaPlayerTests(unittest.TestCase):
    def exercise(self, knack, *, players=1, career=2, npc=False, retry=False, rage=57, outside=None,
                 direction=0., first_position=None):
        fixture=fixtures.ConglongTaotiePlayerTests()
        self.addCleanup(fixture.doCleanups)
        x,extra=fixture.pojun_combat(players,target_career=career,knack=knack)
        peers=(x.b,*extra)
        if first_position is not None:
            x.b.x,x.b.y=x.a.x+first_position[0],x.a.y+first_position[1]
            x.b.call(x.b.sample)
        hit_peers=peers
        if outside is not None:
            last=extra[-1]
            last.x,last.y=x.a.x+outside[0],x.a.y+outside[1]
            last.call(last.sample)
            hit_peers=peers[:-1]
        target=x.b.e.actor
        if npc:
            from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
            area=WujiAreaTests();area.x=x
            target=next(iter(area.spawn(((x.a.x+200,3000),),hp=50000).values()))
            npc_before=x.a.state()['mobs']['mobs'][target]['hp'][0]
        for peer in peers:
            def set_rage(peer=peer):
                peer.effect.powers[9]=(rage,103)
                peer.c.fashion_youyu.publish_current()
            peer.call(set_rage)
        # 瞬击避免前摇期间自然回复掩盖本次资源差值。
        x.a.call(lambda:x.a.effect.powers.update({9:(40,100)}))
        spell=11119001;flow=60521
        raw=request(spell,flow,target,actor=x.a.e.actor,direction=direction)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda:x.a.e.last_result.get('accepted')),x.a.events[-3:])
        for _ in range(35):
            if x.a.call(lambda:x.a.c.player_combat.zhenwu_area is not None):break
            x.advance(.1,extra=extra)
        self.assertIsNotNone(x.a.call(lambda:x.a.c.player_combat.zhenwu_area))
        src=x.a.state()
        before={peer.e.actor:peer.state() for peer in peers}
        def applies():
            return [job for job in x.service.transfers.jobs.values()
                    if job.request.key.startswith('conglong-baxia:') and job.request.payload.get('pojun_apply')]
        if retry:
            for _ in range(25):
                x.a.pump()
                if applies():break
                x.b.pump()
            job,=applies()
            with patch.object(x.b.store,'_commit',side_effect=OSError('霸气写入测试')):
                x.b.pump()
            self.assertFalse(job.target_committed)
            self.assertEqual(x.b.state()['hp'],before[x.b.e.actor]['hp'])
            self.assertEqual(x.b.state()['powers'][9],before[x.b.e.actor]['powers'][9])
            x.now+=.26
            for peer in (x.a,*peers):peer.call(peer.sample)
        x.flush(30,extra=extra)
        self.assertEqual({j.request.target.actor for j in applies()},{p.e.actor for p in hit_peers},x.a.events[-4:])
        count=len(hit_peers)+int(npc)
        factor=1.
        if knack==60502 and count==1:factor=1.3
        if knack==60504:factor+=min(.5,.1*(count-1))
        for job in applies():
            self.assertTrue(job.target_committed and job.ack.value['hit'])
            source=job.request.payload['source']
            self.assertEqual(source['facts']['target_count'],count)
            self.assertEqual(source['facts']['area_geometry']['length'],1000 if knack==60503 else 2000)
            self.assertAlmostEqual(source['career']['damage_factor'],factor*1.5)
        for peer in peers:
            old=before[peer.e.actor]
            cur,mx=old['powers'][9]
            if peer not in hit_peers:
                self.assertEqual(peer.state()['hp'],old['hp'])
                self.assertEqual(peer.state()['powers'][9],(cur,mx))
                continue
            loss=mx//10 if knack==60502 and career==2 and count==1 else 0
            self.assertEqual(peer.state()['powers'][9],(max(0,cur-loss),mx))
            self.assertLess(peer.state()['hp'][0],old['hp'][0])
        after=x.a.state()
        self.assertEqual(after['powers'][9][0]-src['powers'][9][0],50 if knack==60504 and len(hit_peers)>=2 else 0)
        self.assertEqual(after['cooldowns'][spell],src['cooldowns'][spell])
        if npc:self.assertLess(after['mobs']['mobs'][target]['hp'][0],npc_before)
        fixture.assert_pojun_replay(x,extra,raw)

    def test_wuqu_single_shenwei_rage_with_store_retry(self):
        self.exercise(60502,retry=True)

    def test_wuqu_shenwei_with_npc_keeps_rage(self):
        self.exercise(60502,npc=True)

    def test_wuqu_single_other_career_keeps_resource(self):
        self.exercise(60502,career=0)

    def test_wuqu_two_shenwei_keep_rage_and_lose_single_target_bonus(self):
        self.exercise(60502,players=2)

    def test_wuqu_can_empty_low_rage(self):
        self.exercise(60502,rage=4)

    def test_qisha_player_uses_player_damage(self):
        self.exercise(60503,players=2,outside=(1001,0))

    def test_wuqu_north_facing_side_edge_counts_only_enemy_on_front_line(self):
        self.exercise(60502,players=2,direction=math.pi/2,first_position=(200,0),outside=(200,-1))

    def test_wuqu_outside_front_rectangle_preserves_single_hit(self):
        self.exercise(60502,players=2,outside=(150,201))

    def test_pojun_two_players_and_npc_restore50_once(self):
        self.exercise(60504,players=2,npc=True)

    def test_pojun_one_player_and_npc_get_no_reward(self):
        self.exercise(60504,npc=True)
