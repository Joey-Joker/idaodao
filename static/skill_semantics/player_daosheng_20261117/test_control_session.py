"""和光末道浮空/击倒及普通道生压制命中同一玩家，验证原控制层并存。"""
import copy,unittest
from static.skill_semantics.player_daosheng_20261117 import test_main as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request,CHONGYING
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import HEGUANG
import native_player_combat_control as control


class ControlSessionTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerDaoshengTests();self.x.setUp();self.addCleanup(self.x.doCleanups)
        self.x.target_hp(1000000,1000000);self.x.duel()

    def live(self):
        x=self.x
        return x.b.call(lambda:{r['control']:copy.deepcopy(r)for _,r in control._lives(x.b.e,x.b.e.state,x.b.e.scope,x.now)})

    def heguang(self):
        x=self.x
        x.a.dispatch(arm_request(971,0,x.a.e.actor));x.flush(2)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(CHONGYING,971)]['charged']))
        # 道生留下9组500毫秒，冲盈只重写0组200毫秒。
        group9=x.a.call(lambda:x.a.c.fashion_summons.cooldowns.get((x.a.e.actor,9),0))
        x.advance(max(.2,group9-x.now))
        x.a.dispatch(request(HEGUANG,972,x.b.e.actor,actor=x.a.e.actor,direction=0.));x.flush(3)
        for dt in (.8,.8,.01):
            x.advance(dt);x.flush(3)
        jobs=[j for j in x.service.transfers.jobs.values()if j.request.payload['source']['facts']['root']==HEGUANG]
        self.assertEqual(len(jobs),3);self.assertTrue(all(j.status=='settled'and j.ack.accepted for j in jobs))
        self.assertIn('knockup',self.live())

    def test_knockup_then_daosheng_preserves_float_and_expire_independently(self):
        x=self.x;self.heguang();first=self.live()['knockup'];x.advance(.2)
        x.b.call(lambda:x.b.effect.powers.update({3:(1,110)}))
        x.cast(973);job=x.settle(973);self.assertTrue(job.ack.accepted)
        self.assertEqual(job.ack.value['plan']['expected_dingli'],(1,110))
        self.assertEqual(job.ack.value['plan']['new_dingli'],(0,110))
        active=self.live();self.assertEqual(set(active),{'knockup','knockdown','suppression'})
        self.assertEqual(active['knockup'],first)
        self.assertEqual(active['knockdown']['source_event'],first['source_event'])
        self.assertAlmostEqual(active['knockdown']['until']-first['until'],1.23)
        self.assertGreater(active['suppression']['until'],first['until'])
        buff=x.b.state()['entry']['buffs'][str(x.b.e.actor)]['1004']
        self.assertEqual(buff['serial'],first['buff_serial'])
        for until in sorted({row['until'] for row in active.values()}):
            x.advance(until-x.now+.01)
            self.assertEqual(self.live(),{kind:row for kind,row in active.items()if row['until']>x.now})

    def test_daosheng_then_knockup_liyuan_clears_both_installed_sources(self):
        x=self.x;x.b.call(lambda:x.b.effect.powers.update({3:(1,110)}))
        x.cast(974);x.advance(.35);x.settle();first=self.live()['suppression'];self.heguang()
        active=self.live();self.assertEqual(set(active),{'knockup','knockdown','suppression'})
        self.assertEqual(active['suppression'],first)
        x.b.dispatch(request(18106001,975,0,actor=x.b.e.actor,direction=0.));x.flush(3)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']),x.b.events[-8:])
        self.assertEqual(self.live(),{})
        self.assertNotIn('1004',x.b.state()['entry'].get('buffs',{}).get(str(x.b.e.actor),{}))
        self.assertNotIn('1001',x.b.state()['entry'].get('buffs',{}).get(str(x.b.e.actor),{}))
        self.assertFalse(x.b.call(lambda:hasattr(x.b.e,control.ATTR)))
        self.assertFalse(x.b.call(lambda:hasattr(x.b.e,control.SUPPRESSION_ATTR)))
        self.assertFalse(x.b.call(lambda:hasattr(x.b.e,control.CONTROL_ATTRS[control.COUNTER_DOWN])))

    def test_chongying_can_arm_while_suppressed_and_knocked_up(self):
        x=self.x
        x.b.call(lambda:x.b.effect.powers.update({3:(1,110),10:(3,3)}))
        x.cast(974);x.advance(.35);x.settle();self.heguang()
        self.assertEqual(set(self.live()),{'suppression','knockup','knockdown'})
        x.b.dispatch(arm_request(975,x.a.e.actor,x.b.e.actor));x.flush(2)
        cast=x.b.call(lambda:x.b.c.world_mobs.casts.get((CHONGYING,975)))
        self.assertTrue(cast and cast['charged'],x.b.events[-8:])
        self.assertIn('chongying_armed',x.b.state()['entry']['career_semantics']['0']['statuses'])
        self.assertEqual(x.b.state()['powers'][10],(3,3))
        self.assertEqual(set(self.live()),{'suppression','knockup','knockdown'})

    def test_chongying_cannot_arm_after_launch_expires_while_down_remains(self):
        x=self.x;self.heguang()
        x.advance(self.live()['knockup']['until']-x.now+.01)
        self.assertEqual(set(self.live()),{'knockdown'})
        raw=arm_request(976,x.a.e.actor,x.b.e.actor)
        self.assertTrue(x.b.call(lambda:control.cast_request(x.b.c,0x172,raw)))
        x.b.dispatch(raw);x.flush(2)
        cast=x.b.call(lambda:x.b.c.world_mobs.casts.get((CHONGYING,976)))
        self.assertFalse(cast and cast['charged'])
        self.assertNotIn('chongying_armed',x.b.state()['entry'].get('career_semantics',{}).get('0',{}).get('statuses',{}))


if __name__=='__main__':unittest.main()
