"""影刺·破军在双连接切磋中的实际扣血、减外防与受方重试。"""
import copy
import unittest
from unittest.mock import patch
from native_dungeon_damage import player_from_profile
from native_player_combat_wudu import SHADOW_DEFENSE,MARKS
from static.skill_semantics import test_wudu_black_duel as black
from static.skill_semantics.test_wudu_structured_battlefield_lifetime_20261126 import _LeagueFixture
from static.world_mobs.test_world_mob_runtime import request

BASIC=17100001
SHADOW=17109010
STEALTH=17111001

class ShadowDuelTests(unittest.TestCase):
    def game(self,defender_career=0):
        game=black.BlackMistDuelTests.duel(self,(50404,19002300),defender_career=defender_career)
        a=game.a
        a.call(lambda:setattr(a.c.active[0].wudu_advanced,'clock',a.e.clock))
        return game

    def health(self,b,current):
        def change():
            if b.e.profile['fight'][0]!=1000000:
                profile=copy.deepcopy(b.c.profile);profile['fight'][0]=profile['powers'][0]=1000000
                b.c.sync_shenbing_profile(profile)
            state=copy.deepcopy(b.store.state)
            state.powers[0]=(current,1000000);b.store._commit(state)
            b.effect.powers[0]=state.powers[0];b.sample();b.c.fashion_youyu.publish_current()
        b.call(change)

    def cast(self,game,skill,flow,target):
        a=game.a
        return a.dispatch(request(skill,flow,target,actor=a.e.actor))

    def defense(self,b):
        def read():
            base=player_from_profile(b.e.profile,b.e.actor)
            projected=b.e.modify_combatant(base)
            return base.stats.external_defense,projected.stats.external_defense,base.stats.internal_defense,projected.stats.internal_defense
        return b.call(read)

    def test_impact_hp_threshold_retry_and_defense_expiry(self):
        damage=[];criticals=[]
        for i,(hp,wire) in enumerate(((200001,BASIC),(200000,SHADOW),(199999,SHADOW))):
            with self.subTest(hp=hp):
                g=self.game();a,b=g.a,g.b
                self.health(b,800000);self.cast(g,STEALTH,8150,0)
                a.call(lambda:a.c.world_mobs.cooldowns.update({17102001:g.now+30}))
                self.cast(g,wire,8151,b.e.actor)
                self.assertTrue(a.call(lambda:a.e.last_result.get('accepted')))
                g.now+=.3;a.pump()
                job,=g.service.transfers.jobs.values()
                self.assertEqual(job.request.payload['source']['facts']['target_hp_before'],(800000,1000000))
                self.health(b,hp)
                if i==1:
                    save=b.store._commit;attempted=[]
                    def fail_hp(state):
                        if state.powers[0][0]<hp:
                            attempted.append(state.powers[0][0]);raise OSError('受方保存失败')
                        return save(state)
                    with patch.object(b.store,'_commit',side_effect=fail_hp):b.pump()
                    self.assertEqual(len(attempted),1);self.assertEqual(b.state()['hp'],(hp,1000000))
                    self.assertNotIn(SHADOW_DEFENSE,b.call(lambda:b.e.state['status']))
                    self.assertGreater(a.call(lambda:a.c.world_mobs.cooldowns[17102001]),g.now)
                    g.now+=.26
                    for owner in (a,b):owner.call(owner.sample)
                g.flush(4)
                self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted and job.ack.value['hit'])
                plan=job.ack.value['plan'];self.assertEqual(job.ack.value['target_facts']['target_hp_before'],(hp,1000000))
                loss=hp-b.state()['hp'][0];self.assertEqual(plan['damage'],loss);damage.append(loss)
                criticals.append(plan['hits'][0]['critical'])
                self.assertGreater(loss,0);self.assertLessEqual(a.call(lambda:a.c.world_mobs.cooldowns.get(17102001,0)),g.now)
                until=b.call(lambda:b.e.state['status'][SHADOW_DEFENSE][str(a.e.actor)]['until'])
                self.assertAlmostEqual(until,plan['quoted_at']+15)
                self.assertIn(str(a.e.actor),b.call(lambda:b.e.state['status'][MARKS]))
                self.cast(g,wire,8151,b.e.actor)
                self.assertEqual(b.state()['hp'][0],hp-loss)
                if i==1:
                    g.now=plan['quoted_at']+10
                    for owner in (a,b):
                        owner.call(owner.sample);owner.call(owner.c.fashion_youyu.publish_current)
                    g.advance(.3);g.flush(4)
                    self.assertNotIn(str(a.e.actor),b.call(lambda:b.e.state['status'][MARKS]))
                    ticks=[j for j in g.service.transfers.jobs.values() if j.request.key.startswith('wudu-soul:')]
                    self.assertEqual(len(ticks),1);self.assertTrue(ticks[0].ack.accepted and ticks[0].ack.value['plan']['damage']>0)
                g.now=until-.001
                ext,after,internal,after_internal=self.defense(b)
                self.assertGreater(ext,0);self.assertAlmostEqual(after,ext*.9);self.assertEqual(internal,after_internal)
                g.now=until
                ext,after,_,_=self.defense(b);self.assertEqual(after,ext)
        self.assertEqual(len(criticals),3);self.assertEqual(criticals,[criticals[0]]*3)
        self.assertLessEqual(abs(damage[1]-2*damage[0]),1);self.assertEqual(damage[1],damage[2])

    def test_full_shield_absorption_plants_soul_and_refreshes_phoenix_once(self):
        g=self.game(defender_career=5);a,b=g.a,g.b
        def fill_shield():
            b.effect.powers[9]=(100000,100000)
            b.sample();b.c.fashion_youyu.publish_current()
        b.call(fill_shield)
        b.dispatch(request(17103001,8190,0,actor=b.e.actor))
        # 后撤免伤结束后命中，实际消耗金蝉护体的蜃气。
        g.advance(2.)
        self.cast(g,STEALTH,8191,0)
        a.call(lambda:a.c.world_mobs.cooldowns.update({17102001:g.now+30}))
        before=b.state()['hp']
        self.cast(g,SHADOW,8192,b.e.actor)
        g.advance(.8);g.flush(4)
        job,=[j for j in g.service.transfers.jobs.values() if j.request.key.startswith('player:17100001:8192:')]
        self.assertTrue(job.ack.accepted and job.ack.value['hit'])
        self.assertEqual(job.ack.value['plan']['damage'],0);self.assertEqual(b.state()['hp'],before)
        shield=b.call(lambda:b.effect.powers[9][0]);self.assertTrue(0<shield<100000)
        mark=b.call(lambda:b.e.state['status'][MARKS][str(a.e.actor)]['id'])
        self.assertEqual(mark,job.request.token)
        self.assertIn(str(a.e.actor),b.call(lambda:b.e.state['status'][SHADOW_DEFENSE]))
        self.assertLessEqual(a.call(lambda:a.c.world_mobs.cooldowns.get(17102001,0)),g.now)
        self.cast(g,SHADOW,8192,b.e.actor);g.flush(2)
        self.assertEqual(b.call(lambda:b.effect.powers[9][0]),shield)
        self.assertEqual(b.call(lambda:b.e.state['status'][MARKS][str(a.e.actor)]['id']),mark)
        self.assertEqual(a.call(lambda:list(a.c.player_combat.wudu_souls)),[mark])

    def test_wrong_form_range_and_fresh_target_checked_before_damage(self):
        g=self.game();a,b=g.a,g.b
        initial=b.state()['hp']
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in self.cast(g,SHADOW,8160,b.e.actor)))
        self.cast(g,STEALTH,8161,0)
        def pose(distance):
            b.x=a.x+distance;b.sample();b.c.fashion_youyu.publish_current()
        b.call(lambda:pose(701))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in self.cast(g,SHADOW,8162,b.e.actor)))
        self.assertIn(171113,a.call(lambda:a.c.active[0].wudu_advanced._buffs))
        b.call(lambda:pose(700))
        self.cast(g,SHADOW,8163,b.e.actor)
        self.assertTrue(a.call(lambda:a.e.last_result.get('accepted')))
        g.now+=.3;a.pump();b.call(lambda:pose(701));g.flush(4)
        self.assertEqual(b.state()['hp'],initial)
        self.assertFalse(b.call(lambda:b.e.state['status'].get(SHADOW_DEFENSE)))

class ShadowLeagueTests(_LeagueFixture,unittest.TestCase):
    knack=(50404,19002300)

    def test_league_ally_excluded_and_leaving_guild_revokes_defense(self):
        a,b,ally=self.a,self.b,self.c
        a.call(lambda:setattr(a.c.active[0].wudu_advanced,'clock',a.e.clock))
        self.at(self.x.now);before=self.powers(b)[0];ally_hp=self.powers(ally)[0]
        a.dispatch(request(STEALTH,8170,0,actor=a.e.actor))
        rejected=a.dispatch(request(SHADOW,8171,ally.e.actor,actor=a.e.actor))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
        self.assertIn(171113,a.call(lambda:a.c.active[0].wudu_advanced._buffs))
        a.dispatch(request(SHADOW,8172,b.e.actor,actor=a.e.actor))
        self.x.advance(.8,extra=self.extra);self.x.flush(4,extra=self.extra)
        job,=[j for j in self.x.service.transfers.jobs.values() if j.request.key.startswith('player:17100001:8172:')]
        self.assertTrue(job.status=='settled' and job.target_committed and job.ack.accepted)
        loss=job.ack.value['plan']['damage'];self.assertGreater(loss,0)
        self.assertEqual(before[0]-self.powers(b)[0][0],loss);self.assertEqual(self.powers(ally)[0],ally_hp)
        ext,after,_,_=ShadowDuelTests.defense(self,b);self.assertGreater(ext,0);self.assertAlmostEqual(after,ext*.9)
        self.leave_source('f')
        ext,after,_,_=ShadowDuelTests.defense(self,b);self.assertEqual(after,ext)

if __name__=='__main__':unittest.main()
