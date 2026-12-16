"""飞雀夺怀·破军在选定地面上的真实双连接和联赛命中。"""
import struct
import unittest

from static.skill_semantics import test_wudu_player_vulnerability as fixtures
from static.world_mobs.test_world_mob_runtime import request


class FeiquePlayerTests(unittest.TestCase):
    ground_steps=fixtures.WuduBaohunPlayerTests.advance_baohun
    place=fixtures.WuduBaohunPlayerTests.place

    def fire(self,center,flow,extra=(),*,hover=0):
        from cooldown_protocol import decode_cooldown
        a=self.a
        sent=self.x.sent.setdefault(a.e.actor,[])
        cursor=len(sent)
        rows=[]
        point=struct.pack('>4i',0,center,a.y,32767)
        raw=request(17104404,flow,hover,actor=a.e.actor,target_type=2,target_raw=point)
        a.call(lambda:a.c.world_mobs.cooldowns.update({17111001:self.x.now+60,17101001:self.x.now+12}))
        a.dispatch(raw)
        self.control_times={}
        before=None
        for tick in range(16):
            if tick<15:self.ground_steps(1,extra)
            else:self.x.flush(16,extra=extra)
            if before is None and a.call(lambda:17104001 in a.c.world_mobs.cooldowns):
                before=a.state()['cooldowns']
            for packet in sent[cursor:]:
                if int.from_bytes(packet[4:8],'big')==0x4269:
                    rows.extend((self.x.now,row) for row in decode_cooldown(packet)[1])
            cursor=len(sent)
            for peer in (self.b,*extra):
                if peer.e.actor not in self.control_times and peer.call(lambda:str(peer.e.actor) in peer.e.state['status'].get('career_controls',{})):
                    self.control_times[peer.e.actor]=self.x.now
        self.assertTrue(a.call(lambda:a.e.last_result.get('accepted')),a.events[-6:])
        jobs=[j for j in self.x.service.transfers.jobs.values() if j.request.key.startswith('wudu-feique:')
              and j.request.payload.get('pojun_apply')]
        landed={j.request.target.actor for j in jobs if j.target_committed and j.ack.value['hit']}
        after=a.state()['cooldowns']
        for root in (17104001,17111001):
            self.assertAlmostEqual(before[root]-after[root],min(10,3*len(landed)))
        if landed:
            for root,total in ((17104001,30000),(17111001,90000)):
                updates=[(when,row) for when,row in rows if row.id==root and 0<row.left<total]
                self.assertEqual(len(updates),1,(root,rows))
                when,row=updates[0]
                self.assertAlmostEqual(row.left,(after[root]-when)*1000,delta=1)
                self.assertEqual(row.total,total,(root,row))
        if len(landed)<2:self.assertEqual(before[17101001],after[17101001])
        else:self.assertLessEqual(after[17101001],self.x.now)
        hp=[o.state()['hp'] for o in (self.b,*extra)]
        a.dispatch(raw)
        self.x.flush(3,extra=extra)
        self.assertEqual(after,a.state()['cooldowns'])
        self.assertEqual(hp,[o.state()['hp'] for o in (self.b,*extra)])
        return jobs

    def test_duel_at_outer_ground_boundary_and_no_multiple_player_reward(self):
        fixtures.start_players(self,50404,19002300)
        a,b=self.a,self.b
        center=a.x+2500
        self.place(b,center+600)
        before=b.state()['hp']
        jobs=self.fire(center,8451)
        self.assertEqual(len(jobs),1)
        job,=jobs
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        self.assertLess(b.state()['hp'][0],before[0])
        self.assertEqual(job.request.payload['source']['facts']['target_player_count'],1)
        self.assertEqual(job.request.payload['source']['facts']['position'][:2],(center,a.y))
        control=b.state()['entry']['status']['career_controls'][str(b.e.actor)]
        self.assertEqual(control['control'],'hit_stun')
        self.assertAlmostEqual(control['until']-self.control_times[b.e.actor],2,places=2)
        self.assertFalse(any(lease['source']==17104001 for lease in a.state()['entry']['status'].get('career_effect_leases',{}).values()))

    def test_league_two_enemy_hits_reset_baohun_once_and_grant_five_seconds_of_armor(self):
        import family_league as league
        from native_player_combat_control import superarmor
        fixtures.start_players(self,50404,19002300,duel=False)
        a,b=self.a,self.b
        third,week,wall,*_=self.x.prepare_league(third_is_opponent=True)
        wall[0]=week+league.FIRST_START
        self.x.advance(.5,extra=(third,))
        center=a.x+1800
        for peer,delta in ((b,-500),(third,600)):
            self.place(peer,center+delta)
        jobs=self.fire(center,8453,(third,))
        self.assertEqual({job.request.target.actor for job in jobs},{b.e.actor,third.e.actor})
        for job in jobs:
            self.assertTrue(job.target_committed and job.ack.value['hit'])
            source=job.request.payload['source']
            self.assertEqual(source['facts']['target_player_count'],2)
            self.assertAlmostEqual(source['career']['damage_factor'],1.2)
        armor,=(r for r in a.state()['entry']['status']['career_effect_leases'].values()
                if r['source']==17104001 and r['kind']=='superarmor')
        self.assertEqual(armor['target'],a.e.actor)
        self.assertTrue(a.call(lambda:superarmor(a.e,a.e.state,a.e.scope,armor['until']-.001)))
        self.assertFalse(a.call(lambda:superarmor(a.e,a.e.state,a.e.scope,armor['until'])))
        self.assertAlmostEqual(armor['until']-max(self.control_times.values()),5,delta=.31)

    def public_group(self,players):
        from static.skill_semantics import test_player_combat_session as session
        fixtures.start_players(self,50404,19002300,duel=False)
        x,a,b=self.x,self.a,self.b
        roles=[dict(b.role,actor_id=b.e.actor+i,name=f'飞雀目标{i}') for i in range(1,players)]
        session.save_roles(x.f.root/'offline_roles.json',[a.role,b.role,*roles])
        extra=[]
        for role in roles:
            peer=session.ConnectionOwner(x,role,a.x+200)
            self.addCleanup(peer.close)
            extra.append(peer)
        wall,guilds=x.declare_public_war()
        for i,peer in enumerate(extra,2):
            peer.call(lambda:setattr(peer.store,'wall_clock',lambda:wall[0]))
            peer.call(lambda:peer.c.social.join_alliance(peer.e.actor,5))
            token=str(i)*64
            b.call(lambda:b.c.social.invite_to_family(peer.e.actor,token))
            peer.call(lambda:peer.c.social.answer_family_invitation(b.e.actor,guilds[1],True,token))
        x.flush(3,extra=extra)
        def ready():
            a.e.profile['fight'][37]=100000
            a.c.player_combat.host.rng.seed(0)
            a.c.fashion_youyu.publish_current()
        a.call(ready)
        center=a.x+1200
        for i,peer in enumerate((b,*extra)):
            self.place(peer,center+i*70)
        jobs=self.fire(center,8460+players,extra)
        self.assertEqual({j.request.target.actor for j in jobs},{p.e.actor for p in (b,*extra)})
        for job in jobs:
            self.assertTrue(job.target_committed and job.ack.value['hit'])
            self.assertEqual(job.request.payload['source']['facts']['target_player_count'],players)
            self.assertAlmostEqual(job.request.payload['source']['career']['damage_factor'],1+.2*(players-1))

    def test_three_distinct_players_reduce_both_cooldowns_nine_seconds(self):
        self.public_group(3)

    def test_four_distinct_players_cap_both_cooldowns_at_ten_seconds(self):
        self.public_group(4)

    def test_five_distinct_players_keep_the_ten_second_cap(self):
        self.public_group(5)

    def test_full_shield_counts_once_only_after_receiver_save(self):
        from unittest.mock import patch
        from static.skill_semantics.test_wudu_black_duel import BlackMistDuelTests
        self.x=BlackMistDuelTests.duel(self,(50404,19002300),defender_career=5)
        self.a,self.b=a,b=self.x.a,self.x.b
        b.call(lambda:b.effect.powers.update({9:(100000,100000)}))
        b.dispatch(request(17103001,8455,0,actor=b.e.actor))
        self.x.advance(2.)
        center=a.x+1400
        self.place(b,center)
        hp=b.state()['hp']
        shield=b.call(lambda:b.effect.powers[9][0])
        original_pump=b.pump
        attempted=[]
        def fail_first_save():
            for job in self.x.service.transfers.jobs.values():
                if attempted or not job.request.payload.get('pojun_apply') or job.target_committed:continue
                attempted.append(job.request.token)
                cds=a.state()['cooldowns']
                with patch.object(b.store,'_commit',side_effect=OSError('飞雀受方保存失败')) as save:
                    b.call(lambda:b.c.player_combat.poll())
                    save.assert_called_once()
                self.assertFalse(job.target_committed)
                self.assertEqual(b.call(lambda:b.effect.powers[9][0]),shield)
                self.assertEqual(cds,a.state()['cooldowns'])
            return original_pump()
        with patch.object(b,'pump',side_effect=fail_first_save):
            job,=self.fire(center,8456)
        self.assertEqual(attempted,[job.request.token])
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        self.assertEqual(job.ack.value['plan']['damage'],0)
        self.assertEqual(b.state()['hp'],hp)
        self.assertLess(b.call(lambda:b.effect.powers[9][0]),shield)

    def test_duel_one_player_and_one_monster_only_reduce_three_seconds(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        fixtures.start_players(self,50404,19002300)
        a,b=self.a,self.b
        center=a.x+1600
        area=WujiAreaTests()
        area.x=self.x
        mob,=area.spawn(((center,3000),),hp=100000).values()
        self.place(b,center+200)
        hp=a.state()['mobs']['mobs'][mob]['hp'][0]
        job,=self.fire(center,8454,hover=b.e.actor)
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        self.assertEqual(job.request.payload['source']['facts']['target_player_count'],1)
        self.assertEqual(job.request.payload['source']['career']['damage_factor'],1)
        self.assertLess(a.state()['mobs']['mobs'][mob]['hp'][0],hp)
        self.assertFalse(any(lease['source']==17104001 for lease in a.state()['entry']['status'].get('career_effect_leases',{}).values()))

    def test_duel_one_centimeter_outside_ground_circle(self):
        fixtures.start_players(self,50404,19002300)
        a,b=self.a,self.b
        center=a.x+1800
        self.place(b,center+601)
        before=b.state()['hp']
        self.assertEqual(self.fire(center,8452,hover=b.e.actor),[])
        self.assertEqual(b.state()['hp'],before)
        self.assertNotIn(str(b.e.actor),b.state()['entry']['status'].get('career_controls',{}))
