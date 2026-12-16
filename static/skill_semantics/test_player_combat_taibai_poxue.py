"""破穴真人外防减益走双连接与受方 Store。"""
import copy
import random
import struct
import unittest
from unittest.mock import patch

from native_player_combat_skills import HEGUANG,TAIBAI_POXUE
from native_taibai_mechanics import WUHEN as TAIBAI_WUHEN
from native_taibai_player_poxue import DEFENSE,DURATION,tag
from native_dungeon_damage import player_from_profile
from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request
from skill_support import build_cast_failure


class TaibaiPoxuePlayerTests(unittest.TestCase):
    def setUp(self):
        self.x=session.PlayerCombatSessionTests()
        self.x.setUp(careers=(1,0))
        self.addCleanup(self.x.doCleanups)
        self.x.duel()
        x=self.x

        def prepare_source():
            profile=copy.deepcopy(x.a.c.profile)
            profile['fight'][37]=100000
            return x.a.c.sync_shenbing_profile(profile)

        def prepare_target():
            profile=copy.deepcopy(x.b.c.profile)
            profile['fight'][0]=profile['powers'][0]=1000000
            target_packets=x.b.c.sync_shenbing_profile(profile)
            draft=copy.deepcopy(x.b.store.state)
            draft.powers[0]=(800000,1000000)
            x.b.store._commit(draft)
            x.b.effect.powers[0]=draft.powers[0]
            return target_packets

        source_packets=x.a.call(prepare_source)
        target_packets=x.b.call(prepare_target)
        for packet in source_packets:x.a.send(packet)
        for packet in target_packets:x.b.send(packet)
        x.flush(2)

    def cast(self,flow):
        x=self.x;a=x.a
        raw=request(TAIBAI_POXUE,flow,x.b.e.actor,actor=a.e.actor,direction=0.)
        a.dispatch(raw)
        x.advance(.9);x.flush(5)
        jobs=[job for job in x.service.transfers.jobs.values()
              if job.request.key.startswith(f'player:{TAIBAI_POXUE}:{flow}:')]
        self.assertEqual(len(jobs),1,(a.events[-10:],x.b.events[-10:]))
        return raw,jobs[0]

    def empower(self,flow):
        x=self.x;a=x.a
        raw=request(TAIBAI_WUHEN,flow,0,actor=a.e.actor,direction=0.)
        a.dispatch(raw)
        x.flush(3)
        self.assertIn('wuhen',a.state()['entry']['career_semantics']['1']['statuses'])
        until=a.call(lambda:a.c.fashion_summons.cooldowns[(a.e.actor,0)])
        x.advance(max(0.,until-x.now)+.01)

    def test_hit_commits_external_defense_and_expiry_restores_base(self):
        x=self.x;a=x.a;b=x.b;actor=b.e.actor
        _,job=self.cast(1201)
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertTrue(job.ack.value['hit'],job.ack.value['plan'])
        lease=b.state()['entry']['status']['career_effect_leases'][tag(actor)]
        self.assertEqual(lease['source'],TAIBAI_POXUE)
        self.assertEqual(lease['modifiers'],{'external_defense_multiplier':DEFENSE})
        self.assertEqual(lease['until'],job.ack.value['plan']['quoted_at']+DURATION)

        from native_taibai_player_poxue_effects import tag as condition_tag
        from native_career_speed_owner import decode,_baseline
        conditions=b.state()['entry']['status']['career_effect_leases'][condition_tag(actor)]
        self.assertEqual(conditions['modifiers'],{'speed_multiplier':.7})
        self.assertEqual(conditions['until'],job.ack.value['plan']['quoted_at']+3)
        baseline=b.call(lambda:decode(_baseline(b.e._career_cast_owner,b.e,b.e.scope)))
        speed_packets=[decode(packet)for packet in x.sent[actor]
            if len(packet)==32 and packet[4:8]==b'\0\0\x0d\xa3'and packet[22]==11]
        self.assertTrue(speed_packets)
        self.assertEqual((speed_packets[-1]['walk'],speed_packets[-1]['back']),
                         (round(baseline['walk']*.7),round(baseline['back']*.7)))
        from static.movement.test_native_jump_cleanup import frame
        denied=b.dispatch(frame(1105013,actor,12010))
        self.assertIn(build_cast_failure(1105013,12010),denied)

        base=player_from_profile(b.c.profile,actor)
        defended=b.call(lambda:b.e.modify_combatant(base))
        self.assertEqual(defended.stats.external_defense,base.stats.external_defense*DEFENSE)
        x.advance(conditions['until']-x.now+.01);x.flush(3)
        speed_packets=[decode(packet)for packet in x.sent[actor]
            if len(packet)==32 and packet[4:8]==b'\0\0\x0d\xa3'and packet[22]==11]
        self.assertEqual((speed_packets[-1]['walk'],speed_packets[-1]['back']),
                         (baseline['walk'],baseline['back']))
        self.assertNotIn(condition_tag(actor),b.state()['entry']['status'].get('career_effect_leases',{}))
        b.dispatch(frame(1105013,actor,12011))
        jump_result=b.call(lambda:dict(b.e.last_result))
        self.assertTrue(jump_result['accepted'],b.events[-10:])
        self.assertEqual((jump_result['spell'],jump_result['flow']),(1105013,12011))
        x.advance(max(0.,lease['until']-x.now+.01));x.flush(3)
        restored=b.call(lambda:b.e.modify_combatant(base))
        self.assertEqual(restored.stats.external_defense,base.stats.external_defense)

    def test_miss_does_not_grant_external_defense(self):
        x=self.x;a=x.a

        def make_inaccurate():
            profile=copy.deepcopy(a.c.profile)
            profile['fight'][37]=0
            return a.c.sync_shenbing_profile(profile)

        for packet in a.call(make_inaccurate):a.send(packet)
        x.flush(2)
        _,job=self.cast(1202)
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertFalse(job.ack.value['hit'],job.ack.value['plan'])
        self.assertNotIn(tag(x.b.e.actor),x.b.state()['entry']['status'].get('career_effect_leases',{}))
        from native_taibai_player_poxue_effects import tag as condition_tag
        self.assertNotIn(condition_tag(x.b.e.actor),x.b.state()['entry']['status'].get('career_effect_leases',{}))

    def test_failed_receiver_store_retries_once_and_replay_does_not_extend(self):
        x=self.x;a=x.a;b=x.b;flow=1203
        self.empower(12030)
        raw=request(TAIBAI_POXUE,flow,b.e.actor,actor=a.e.actor,direction=0.)
        a.dispatch(raw)
        with patch.object(b.store,'_commit',side_effect=OSError('Poxue receiver write')) as save:
            x.advance(.9);x.flush(4)
            save.assert_called()
            self.assertNotIn(tag(b.e.actor),b.state()['entry']['status'].get('career_effect_leases',{}))
            from native_taibai_player_poxue_effects import tag as condition_tag
            self.assertNotIn(condition_tag(b.e.actor),b.state()['entry']['status'].get('career_effect_leases',{}))
            self.assertIsNone(b.call(lambda:getattr(b.e,'_player_taibai_poxue_seal',None)))
            job,=[job for job in x.service.transfers.jobs.values()
                  if job.request.key.startswith(f'player:{TAIBAI_POXUE}:{flow}:')]
            self.assertFalse(job.target_committed)
        x.advance(.3);x.flush(5)
        lease=b.state()['entry']['status']['career_effect_leases'][tag(b.e.actor)]
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertEqual(job.ack.value['hit'],True)
        committed_until=lease['until']
        seal_until=b.state()['entry']['status']['career_controls'][str(b.e.actor)]['until']
        self.assertAlmostEqual(seal_until,x.now+4)
        a.dispatch(raw);x.advance(.2);x.flush(3)
        self.assertEqual(b.state()['entry']['status']['career_effect_leases'][tag(b.e.actor)]['until'],
                         committed_until)
        self.assertEqual(b.state()['entry']['status']['career_controls'][str(b.e.actor)]['until'],seal_until)

    def test_empowered_hit_seals_player_cast_and_movement_for_four_seconds(self):
        x=self.x;a=x.a;b=x.b;flow=1204
        self.empower(12040)
        _,job=self.cast(flow)
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertTrue(job.ack.value['hit'],job.ack.value['plan'])
        row=b.state()['entry']['status']['career_controls'][str(b.e.actor)]
        self.assertEqual(row['control'],'seal_move_and_skills')
        self.assertAlmostEqual(row['until'],job.ack.value['plan']['quoted_at']+4)

        from native_player_combat_skills import HEGUANG
        self.assertIn(build_cast_failure(HEGUANG,1205),
            b.dispatch(request(HEGUANG,1205,a.e.actor,actor=b.e.actor,direction=0.)))
        point=struct.pack('>iiiB',b.x+100,b.y,1500,0)
        move=struct.pack('>i',1)+point+struct.pack('>IBfIiB',2,0,0.,200,0,0)
        before_position=b.call(lambda:b.c.movement.position)
        for mid,body in ((4,move),(0xc,point)):
            self.assertTrue(any(packet[4:8]==b'\0\0\0\x07'for packet in b.request(mid,body)))
            self.assertEqual(b.call(lambda:b.c.movement.position),before_position)
        x.advance(4.1)
        self.assertEqual(b.request(0xc,point),[])
        self.assertIsNone(b.call(lambda:getattr(b.e,'_player_taibai_poxue_seal',None)))
        b.dispatch(request(HEGUANG,1207,a.e.actor,actor=b.e.actor,direction=0.))
        x.advance(.9);x.flush(4)
        self.assertTrue(any(job.target_committed and job.ack.accepted
            for job in x.service.transfers.jobs.values()
            if job.request.key.startswith(f'player:{HEGUANG}:1207:')))

    def test_ordinary_store_failure_has_no_slow_packet_retry_and_replay_keep_one_lifetime(self):
        from native_taibai_player_poxue_effects import tag as condition_tag
        x=self.x;a=x.a;b=x.b;actor=b.e.actor;flow=12080
        raw=request(TAIBAI_POXUE,flow,actor,actor=a.e.actor,direction=0.)
        before=len(x.sent[actor]);a.dispatch(raw)
        with patch.object(b.store,'_commit',side_effect=OSError('ordinary Poxue receiver write'))as save:
            x.advance(.9);x.flush(3)
            save.assert_called()
            self.assertNotIn(condition_tag(actor),b.state()['entry']['status'].get('career_effect_leases',{}))
            speed=[p for p in x.sent[actor][before:]if len(p)==32 and p[4:8]==b'\0\0\x0d\xa3'and p[22]==11]
            self.assertEqual(speed,[])
            job,=[job for job in x.service.transfers.jobs.values()
                  if job.request.key.startswith(f'player:{TAIBAI_POXUE}:{flow}:')]
            self.assertFalse(job.target_committed)
        x.advance(.3);x.flush(5)
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],job.ack)
        conditions=b.state()['entry']['status']['career_effect_leases'][condition_tag(actor)]
        self.assertAlmostEqual(conditions['until'],job.ack.value['plan']['quoted_at']+3)
        a.dispatch(raw);x.advance(.2);x.flush(3)
        self.assertEqual(b.state()['entry']['status']['career_effect_leases'][condition_tag(actor)],conditions)

    def test_empowered_target_immunity_keeps_external_defense_but_resists_seal(self):
        x=self.x;a=x.a;b=x.b
        self.empower(12050)

        def make_immune():
            state=copy.deepcopy(b.e.state)
            scope=tuple(b.e.scope)
            state.setdefault('status',{}).setdefault('career_effect_leases',{})['poxue_test_immunity']=dict(
                target=b.e.actor,until=x.now+30,scope=scope,kind='stats',
                modifiers={'immune_control':True})
            b.e.state=state

        b.call(make_immune)
        _,job=self.cast(1206)
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertTrue(job.ack.value['hit'],job.ack.value['plan'])
        lease=b.state()['entry']['status']['career_effect_leases'][tag(b.e.actor)]
        self.assertEqual(lease['modifiers'],{'external_defense_multiplier':DEFENSE})
        self.assertEqual(lease['until'],job.ack.value['plan']['quoted_at']+DURATION)
        self.assertNotEqual(b.state()['entry']['status'].get('career_controls',{}).get(str(b.e.actor),{}).get('control'),
                            'seal_move_and_skills')

    def test_other_player_followup_attack_uses_committed_external_defense(self):
        from native_role_store import save_roles
        import native_player_combat_damage as damage

        x=self.x;a=x.a;b=x.b
        role=dict(b.role,actor_id=b.e.actor+1,name='破穴后续攻击者')
        save_roles(x.f.root/'offline_roles.json',[a.role,b.role,role])
        helper=session.ConnectionOwner(x,role,10030)
        self.addCleanup(helper.close)
        wall,guilds=x.declare_public_war()
        helper.call(lambda:setattr(helper.store,'wall_clock',lambda:wall[0]))
        helper.call(lambda:helper.c.social.join_alliance(helper.e.actor,5))
        a.call(lambda:a.c.social.invite_to_family(helper.e.actor,'b'*64))
        helper.call(lambda:helper.c.social.answer_family_invitation(a.e.actor,guilds[0],True,'c'*64))

        def prepare_helper():
            profile=copy.deepcopy(helper.c.profile)
            profile['fight'][37]=100000
            return helper.c.sync_shenbing_profile(profile)

        for packet in helper.call(prepare_helper):helper.send(packet)
        x.flush(3,extra=(helper,))
        seen=[];original=damage.quote
        def capture(relation,owner,skill,caster,target,**kwargs):
            result=original(relation,owner,skill,caster,target,**kwargs)
            if relation.source.actor==helper.e.actor and relation.target.actor==b.e.actor:
                seen.append((target.stats.external_defense,result))
            return result

        rng_state=random.Random(37).getstate()
        def set_rng():
            helper.c.world_mobs.rng=random.Random()
            helper.c.world_mobs.rng.setstate(rng_state)
        helper.call(set_rng)
        before_target=b.state()
        with patch.object(damage,'quote',side_effect=capture):
            helper.dispatch(request(HEGUANG,1207,b.e.actor,actor=helper.e.actor,direction=0.))
            x.advance(.9,extra=(helper,));x.flush(5,extra=(helper,))
        baseline,=seen
        self.assertGreater(baseline[0],0)

        def restore_target():
            draft=copy.deepcopy(b.store.state)
            draft.powers[0]=before_target['hp']
            b.store._commit(draft)
            b.c.active[2]._restore()
            b.effect.powers=copy.deepcopy(before_target['powers'])
        b.call(restore_target)
        x.flush(3,extra=(helper,))
        x.advance(max(0.,helper.state()['cooldowns'][HEGUANG]-x.now+.01),extra=(helper,))
        x.flush(3,extra=(helper,))
        helper.call(set_rng)
        _,poxue=self.cast(1208)
        self.assertTrue(poxue.target_committed and poxue.ack.accepted,poxue.ack)
        lease=b.state()['entry']['status']['career_effect_leases'][tag(b.e.actor)]
        hp=b.state()['hp'][0]
        with patch.object(damage,'quote',side_effect=capture):
            helper.dispatch(request(HEGUANG,1209,b.e.actor,actor=helper.e.actor,direction=0.))
            x.advance(.9,extra=(helper,));x.flush(5,extra=(helper,))
        followups=[job for job in x.service.transfers.jobs.values()
            if job.request.key.startswith(f'player:{HEGUANG}:1209:')]
        self.assertEqual(len(followups),1,(helper.events[-15:],b.events[-15:]))
        followup,=followups
        self.assertTrue(followup.target_committed and followup.ack.accepted,followup.ack)
        self.assertEqual(len(seen),2,(helper.events[-12:],b.events[-12:]))
        actual=seen[1]
        self.assertAlmostEqual(actual[0],baseline[0]*DEFENSE)
        self.assertLess(actual[1]['quoted_at'],lease['until'])
        self.assertEqual(actual[1]['hits'][0]['rolls'],baseline[1]['hits'][0]['rolls'])
        self.assertGreater(actual[1]['damage'],baseline[1]['damage'])
        self.assertEqual(hp-b.state()['hp'][0],followup.ack.value['plan']['damage'])

    def test_ordinary_poxue_debuff_denies_control_output_without_denial_of_damage(self):
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        from native_player_combat_control import _lives
        from native_taibai_player_poxue_effects import tag as condition_tag
        x=self.x;a=x.a;b=x.b
        def raise_source_health():
            profile=copy.deepcopy(a.c.profile)
            profile['fight'][0]=profile['powers'][0]=1000000
            packets=a.c.sync_shenbing_profile(profile)
            draft=copy.deepcopy(a.store.state)
            draft.powers[0]=(800000,1000000)
            a.store._commit(draft)
            a.effect.powers[0]=draft.powers[0]
            return packets
        for packet in a.call(raise_source_health):a.send(packet)
        def prepare_attacker():
            profile=copy.deepcopy(b.c.profile)
            profile['fight'][37]=100000
            packets=b.c.sync_shenbing_profile(profile)
            b.effect.powers[10]=(3,3)
            return packets
        for packet in b.call(prepare_attacker):b.send(packet)
        x.flush(2)
        b.dispatch(arm_request(12100,0,b.e.actor));x.flush(2)
        _,job=self.cast(1210)
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],job.ack)
        condition=b.state()['entry']['status']['career_effect_leases'][condition_tag(b.e.actor)]
        before_hp=a.state()['hp'][0]
        b.dispatch(request(HEGUANG,1211,a.e.actor,actor=b.e.actor,direction=0.))
        x.advance(2.1);x.flush(5)
        attacks=[job for job in x.service.transfers.jobs.values()
                 if job.request.key.startswith(f'player:{HEGUANG}:1211:')]
        self.assertEqual(len(attacks),3,(b.events[-12:],a.events[-12:]))
        self.assertTrue(all(job.target_committed and job.ack.accepted and job.ack.value['hit']for job in attacks))
        self.assertTrue(all(job.request.payload['source']['facts']['zhenwu_empowered_heguang']for job in attacks))
        self.assertLess(a.state()['hp'][0],before_hp)
        self.assertFalse(a.call(lambda:bool(_lives(a.e,a.e.state,a.e.scope,a.e.clock()))))
        x.advance(max(0.,condition['until']-x.now+.05));x.flush(2)
        cds=b.state()['cooldowns']
        x.advance(max(0.,max(cds[HEGUANG],cds[18109001])-x.now+.01));x.flush(2)
        b.call(lambda:b.effect.powers.update({10:(3,3)}))
        b.dispatch(arm_request(12102,0,b.e.actor));x.flush(2)
        until=b.call(lambda:b.c.fashion_summons.cooldowns[(b.e.actor,0)])
        x.advance(max(0.,until-x.now)+.01)
        b.dispatch(request(HEGUANG,1213,a.e.actor,actor=b.e.actor,direction=0.))
        x.advance(2.1);x.flush(5)
        restored=[job for job in x.service.transfers.jobs.values()
                  if job.request.key.startswith(f'player:{HEGUANG}:1213:')]
        self.assertEqual(len(restored),3,(b.events[-12:],a.events[-12:]))
        self.assertTrue(all(job.target_committed and job.ack.accepted and job.ack.value['hit']for job in restored))
        self.assertTrue(a.call(lambda:any(row['control']=='knockup'for _,row in _lives(a.e,a.e.state,a.e.scope,a.e.clock()))))


if __name__=='__main__':
    unittest.main()
