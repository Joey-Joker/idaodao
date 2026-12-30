"""原切磋双Coordinator、各自socket/临时Store上的道生主击。"""
import copy,unittest
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics import test_player_combat_weiming as weiming_fixture
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import DAOSHENG
from native_player_combat_daosheng import RECEIPT
import native_player_combat_control as control


class PlayerDaoshengTests(unittest.TestCase):
    def setUp(self,*,careers=(0,0)):
        fixture.PlayerCombatSessionTests.setUp(self,careers=careers)
        for owner in(self.a,self.b):
            def bind(owner=owner):
                owner.c.active[1].power4.clock=lambda:self.now
                owner.c.active[1].reset_power4()
            owner.call(bind)

    flush=fixture.PlayerCombatSessionTests.flush
    advance=fixture.PlayerCombatSessionTests.advance
    duel=fixture.PlayerCombatSessionTests.duel
    create_league_guild=fixture.PlayerCombatSessionTests.create_league_guild
    declare_public_war=fixture.PlayerCombatSessionTests.declare_public_war
    ground=weiming_fixture.PlayerWeimingTests.ground

    def cast(self,flow=901):
        raw=request(DAOSHENG,flow,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.)
        self.a.dispatch(raw)
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']),self.a.events[-8:])
        return raw

    def settle(self,flow=None):
        for _ in range(20):
            self.ground();self.flush()
            jobs=[j for j in self.service.transfers.jobs.values()
                if j.request.payload['source']['facts']['root']==DAOSHENG
                and(flow is None or j.request.payload['source']['facts']['flow']==flow)]
            if jobs and jobs[-1].status=='settled':
                self.assertTrue(jobs[-1].ack.accepted,jobs[-1].ack)
                return jobs[-1]
            self.advance(.1)
        self.fail(('道生未完成',[(j.status,j.ack)for j in self.service.transfers.jobs.values()],
            self.a.events[-8:],self.b.events[-8:]))

    def target_hp(self,current,maximum=100000):
        def change():
            profile=copy.deepcopy(self.b.c.profile)
            profile['fight'][0]=maximum;profile['powers'][0]=maximum
            packets=self.b.c.sync_shenbing_profile(profile)
            draft=copy.deepcopy(self.b.store.state);draft.powers[0]=(current,maximum)
            self.b.store._commit(draft);self.b.c.active[2]._restore()
            self.b.c.fashion_youyu.publish_current()
            return packets
        for packet in self.b.call(change):self.b.send(packet)

    def test_original_motion_single_hit_and_ten_yin_after_ack(self):
        from native_dungeon_packets import _cast_layout
        from common_motion_protocol import _one
        from static.mall.emulate_empty_actor import CPU
        self.b.x = self.a.x + 700
        self.b.call(self.b.sample)
        self.duel();before=self.a.state();self.cast()
        self.assertEqual(len(self.service.transfers.jobs),0)
        self.assertEqual(self.a.state()['powers'][9],before['powers'][9])
        job=self.settle();plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit']);self.assertEqual(len(plan['hits']),1)
        self.assertFalse(plan[RECEIPT]['qualified'])
        self.assertEqual(self.a.state()['powers'][9][0],before['powers'][9][0]+10)
        movement=self.a.call(lambda:self.a.e.state['status']['career_motion_issued'])
        self.assertEqual(movement['root'],DAOSHENG);self.assertFalse(movement['arrival_verified'])
        packet, = [packet for packet in self.sent[self.a.e.actor]
                   if packet[4:8] == bytes.fromhex('0000015f')
                   and int.from_bytes(packet[12:16], 'big') == DAOSHENG
                   and 31 in _cast_layout(packet)[3]]
        _, count_at, _, tags = _cast_layout(packet)
        offset = count_at + 1
        for tag in tags:
            end = offset+3+18*packet[offset+2] if tag == 37 else offset+2 if tag == 13 else _one(packet, offset)
            if tag == 31:
                event = packet[offset:end]
                break
            offset = end
        self.assertEqual(event[4], 2)
        self.assertEqual(tuple(int.from_bytes(event[i:i+3], 'big') for i in (15, 18, 21)),
                         tuple(movement['endpoint'][:3]))
        self.assertGreater(movement['endpoint'][0], self.a.x)
        self.assertEqual(CPU(packet[12:]).run(0x3BEFEF0), (0, len(packet) - 12))
        self.assertFalse(plan['killed'])
        after=self.a.state();other=self.b.state();self.flush(3)
        self.assertEqual(self.a.state()['powers'],after['powers'])
        self.assertEqual(self.b.state()['hp'],other['hp'])

    def test_exact_twenty_percent_forces_crit_and_post_hit_suppression_without_float_buff(self):
        self.target_hp(20000)
        self.b.call(lambda:self.b.effect.powers.update({3:(1,110)}))
        self.duel();self.cast();job=self.settle();plan=job.ack.value['plan']
        self.assertTrue(plan[RECEIPT]['qualified']);self.assertTrue(plan[RECEIPT]['triggered'])
        self.assertTrue(plan['hits'][0]['critical']);self.assertFalse(plan['hits'][0]['blocked'])
        self.assertEqual(plan['hits'][0]['block_chance'],0.)
        from native_player_combat_drinking import FIELDS
        before=job.request.payload['source']['caster']['skill_catalog']['nodes'][str(DAOSHENG)]['fields']
        after=plan['hits'][0]['original_fields']
        self.assertEqual(after,{k:v*2 if k in FIELDS else v for k,v in before.items()})
        def owned():
            e=self.b.e
            return control.controlled(e,state=e.state,scope=e.scope,now=e.clock()),copy.deepcopy(e.state)
        active,state=self.b.call(owned)
        self.assertTrue(active)
        self.assertEqual(state['status']['career_controls'][str(self.b.e.actor)]['control'],'suppression')
        self.assertNotIn('1004',state.get('buffs',{}).get(str(self.b.e.actor),{}))
        self.advance(2.01)
        self.assertFalse(self.b.call(owned)[0])

    def test_wudu_feique_immunity_resists_real_player_daosheng_suppression(self):
        from native_wudu_mechanics import FEIQUE
        self.setUp(careers=(0,5))
        self.duel()

        def ready_feique():
            owner=self.b;e=owner.e
            owner.c.profile['_description_semantics_enabled']=True
            e.profile['_description_semantics_enabled']=True
            dp=owner.effect.powers[3][1];pool=owner.effect.powers[9][1]
            owner.effect.powers.update({3:(1,dp),9:(pool,pool)})

        self.b.call(ready_feique)
        self.b.dispatch(request(FEIQUE,9200,0,actor=self.b.e.actor))
        result=self.b.call(lambda:self.b.c.active[0].wudu_advanced.last_result)
        self.assertTrue(result['accepted'],(result,self.b.events[-8:]))
        active=self.b.state()['entry']['career_semantics']['5']['statuses']['feique_control_immunity']
        self.assertGreater(active['until'],self.now)
        before=self.b.state()['hp']
        self.cast(9200)
        job=self.settle(9200)
        plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertTrue(plan['target_dingli_broken'])
        self.assertLess(self.now,active['until'])
        self.assertLess(self.b.state()['hp'][0],before[0])
        state=self.b.state()['entry']
        self.assertNotIn('suppression',state.get('status',{}).get('player_control_layers',{}))


class DaoshengBreakStateTests(unittest.TestCase):
    def setUp(self):
        self.duel=PlayerDaoshengTests();self.duel.setUp(careers=(0,1))
        self.addCleanup(self.duel.doCleanups)
        self.duel.b.call(lambda:self.duel.b.effect.powers.update({3:(1,self.duel.b.effect.powers[3][1])}))
        self.duel.duel()

    def break_state(self):
        from native_entry_world import snapshot
        from native_career_self_conditions import facts
        owner=self.duel.b
        def read():
            context=snapshot(owner.c.world_mobs,dict(spell=0,flow=0,target=0,observe_only=True))
            current=facts(owner.e,context)
            return current['source_dingli_empty'],current['source_dingli_broken']
        return owner.call(read)

    def break_with_heguang(self):
        from native_player_combat_skills import HEGUANG
        duel=self.duel
        duel.a.dispatch(request(HEGUANG,9100,duel.b.e.actor,actor=duel.a.e.actor))
        duel.advance(.65);duel.flush(5)
        self.assertEqual(self.break_state(),(True,True))
        until=duel.a.call(lambda:duel.a.c.fashion_summons.cooldowns[(duel.a.e.actor,0)])
        duel.advance(max(0,until-duel.now)+.01)

    def daosheng(self,*,was_broken,broken):
        duel=self.duel;hp=duel.b.state()['hp'][0]
        duel.cast(9102);job=duel.settle(9102)
        plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertLess(duel.b.state()['hp'][0],hp)
        self.assertIs(job.ack.value['target_facts']['target_dingli_broken'],was_broken)
        self.assertIs(plan['target_dingli_broken'],broken)
        layers=duel.b.state()['entry']['status'].get(control.LAYERS,{})
        self.assertEqual('suppression' in layers,broken)

    def test_ordinary_hit_suppresses_while_actual_break_is_active(self):
        self.break_with_heguang()
        self.daosheng(was_broken=True,broken=True)

    def test_ordinary_hit_does_not_suppress_after_yanhui_clears_break_at_zero_dingli(self):
        from native_taibai_mechanics import YANHUI
        self.break_with_heguang()
        duel=self.duel
        duel.b.dispatch(request(YANHUI,9101,0,actor=duel.b.e.actor))
        duel.advance(.1);duel.flush(4)
        self.assertEqual(self.break_state(),(True,False))
        self.daosheng(was_broken=False,broken=False)

    def test_empty_dingli_without_actual_break_does_not_suppress(self):
        owner=self.duel.b
        owner.call(lambda:owner.effect.powers.update({3:(0,owner.effect.powers[3][1])}))
        self.assertEqual(self.break_state(),(True,None))
        self.daosheng(was_broken=None,broken=False)

    def test_ordinary_hit_that_breaks_dingli_also_suppresses(self):
        self.assertEqual(self.break_state(),(False,False))
        self.daosheng(was_broken=False,broken=True)
        self.assertEqual(self.break_state(),(True,True))


if __name__=='__main__':unittest.main()
