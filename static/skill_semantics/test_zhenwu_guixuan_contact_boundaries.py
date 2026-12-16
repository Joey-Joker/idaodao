"""归玄实际多目标、等待地形和五波霸体跟随的补充验证。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_zhenwu_guixuan_contact as contact
from static.skill_semantics import test_zhenwu_guixuan_gather as gather
from static.skill_semantics import audit_description_forms as audit
import native_career_target_motion_bridge as bridge


class GuixuanContactBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):contact.GuixuanContactTests.setUpClass()

    def ready(self,**kwargs):
        helper=contact.GuixuanContactTests()
        self.addCleanup(helper.doCleanups)
        return helper.first_wave(**kwargs)

    def test_mixed_floor_and_armored_target_queries_only_movable_target(self):
        f,r,e,raw=self.ready(floor=True)
        unit=copy.deepcopy(r.boss)
        unit.update(actor=r.boss['actor']+1,superarmor=True,target_is_boss=False,aggro=False)
        unit['row'].pop('hp_floor')
        r.dungeon_units[unit['actor']]=unit
        draft=copy.deepcopy(r.store.state)
        draft.travel['instance']['hp'][str(unit['actor'])]=list(unit['hp'])
        r._commit(draft)
        hp=r.boss['hp'];other_hp=unit['hp'];position=unit['physical']
        f.effect.powers[9]=(0,100)
        calls=len(r.terrain.calls)
        self.assertEqual(r.accepted(raw),[])
        pending,=[row['pending']for row in getattr(e,bridge.ATTR)[id(r)].rows.values()]
        requests={q.target.actor:q for q in pending.job.requests}
        self.assertEqual(set(requests),{r.boss['actor'],unit['actor']})
        self.assertIsNotNone(requests[r.boss['actor']].ticket)
        self.assertIsNone(requests[unit['actor']].ticket)
        self.assertEqual(len(r.terrain.calls)-calls,1)
        from native_zhenwu_guixuan_gather import prefetch_ground,ATTR
        from npc_terrain import TerrainBridge
        area=next(iter(getattr(e,ATTR).values())).area
        terrain=TerrainBridge(clock=f.clock);sent=[];terrain.bind(sent.append)
        tickets=[]
        prefetch_ground(terrain,area,tickets)
        prefetch_ground(terrain,area,tickets)
        self.assertEqual(len(sent),1)
        self.assertEqual(tickets,[sent[0]['payload']['request_id']]*2)
        self.assertEqual(len(sent[0]['payload']['points']),4)
        gather.GuixuanGatherTests.answer(self,r,pending)
        self.assertEqual(e.poll(),raw)
        self.assertTrue(r.accepted(raw))
        self.assertEqual(r.boss['hp'],hp)
        self.assertLess(unit['hp'][0],other_hp[0])
        self.assertEqual(unit['physical'],position)
        self.assertEqual(f.effect.powers[9],(10,100))
        self.assertEqual(set(getattr(e,bridge.ATTR)[id(r)].service.active),{r.boss['actor']})
        after=copy.deepcopy((r.boss,unit,r.store.state,e.state))
        r.accepted(raw)
        self.assertEqual((r.boss,unit,r.store.state,e.state),after)

    def test_superarmor_acquired_while_waiting_keeps_hit_without_movement(self):
        f,r,e,raw=self.ready()
        self.assertEqual(r.accepted(raw),[])
        pending,=[row['pending']for row in getattr(e,bridge.ATTR)[id(r)].rows.values()]
        gather.GuixuanGatherTests.answer(self,r,pending)
        r.boss['superarmor']=True
        hp=r.boss['hp'][0];position=r.boss['physical']
        f.effect.powers[9]=(0,100)
        self.assertEqual(e.poll(),raw)
        packets=r.accepted(raw)
        self.assertTrue(packets)
        self.assertLess(r.boss['hp'][0],hp)
        self.assertEqual(r.boss['physical'],position)
        self.assertEqual(f.effect.powers[9],(10,100))
        owner=getattr(e,bridge.ATTR)[id(r)]
        self.assertFalse(owner.rows)
        self.assertFalse(owner.service.active)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==7 for p in packets))

    def test_expired_armor_and_false_alias_allow_actual_floor_gather(self):
        f,r,e,raw=self.ready(floor=True)
        r.boss.update(superarmor=False,super_armor=False,super_armor_until=f.clock())
        self.assertEqual(r.accepted(raw),[])
        pending,=[row['pending']for row in getattr(e,bridge.ATTR)[id(r)].rows.values()]
        gather.GuixuanGatherTests.answer(self,r,pending)
        self.assertEqual(e.poll(),raw)
        self.assertTrue(r.accepted(raw))
        self.assertEqual(set(getattr(e,bridge.ATTR)[id(r)].service.active),{r.boss['actor']})

    def test_superarmor_alias_keeps_five_double_hits_and_fifty_yin_without_gather(self):
        from native_career_phase_bridge import quote_player
        f,r,e,raw=self.ready(armor='superarmor')
        f.effect.powers[9]=(0,100)
        factors=[]
        def observe(p,*args,**kwargs):
            plan=quote_player(p,*args,**kwargs)
            if p.issued['root']==18112101:factors.append(p.math.hp_damage_factor)
            return plan
        with patch('native_career_phase_bridge.quote_player',side_effect=observe):
            self.assertTrue(r.accepted(raw))
            x,y,z,layer=r.boss['physical']
            r.boss.update(physical=(x+1200,y,z,layer),wire=(x+1200,y,z/2,layer),step=None)
            audit.pump(f)
        self.assertEqual(factors,[2.]*5)
        self.assertEqual(f.effect.powers[9],(50,100))
        self.assertEqual(sum(k=='dungeon_player_hit'for k,v in f.events),5)
        self.assertFalse(getattr(e,bridge.ATTR)[id(r)].service.active)
        motions=[v for k,v in f.events if k=='career_target_motion_committed']
        self.assertEqual(len(motions),5)
        self.assertTrue(all(v['skipped']==[dict(actor=r.boss['actor'],reason='explicit_existing_NPC_control_immunity')]for v in motions))


class SharedGuixuanArmorBoundary(unittest.TestCase):
    def test_superarmor_added_by_owner_store_blocks_shared_gather_once(self):
        from static.skill_semantics.test_longshou_party_combat import SharedGuixuanTests
        helper=SharedGuixuanTests();self.addCleanup(helper.doCleanups);helper.setUp()
        before,raw=helper.guixuan(2867,knack=18112200);actor=before['actor']
        for _ in range(25):
            helper.advance(.2)
            job=helper.a.call(lambda:helper.a.c.shared_npc.encounter.combat_active)
            if job and job['status']=='prepared'and 'target_motion'in job['payload']:break
        else:self.fail('未取得原共享归玄位移提案')
        self.assertEqual(job['payload']['target_motion']['reason'],'')
        position=helper.a.dungeon_state()['boss']['physical']
        commit=helper.a.store._commit;injected=[]
        def armored_commit(state):
            commit(state)
            if job['status']=='target_committing':
                helper.a.c.dungeon.boss['superarmor']=True;injected.append(True)
        with patch.object(helper.a.store,'_commit',side_effect=armored_commit):
            helper.record(helper.a,helper.a.pump())
        helper.flush(3)
        self.assertEqual(injected,[True])
        after=helper.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(after['physical'],position)
        self.assertIsNone(after['step'])
        self.assertFalse(helper.moves(helper.a,actor))
        self.assertFalse(helper.moves(helper.b,actor))
        motions=[v for k,v in helper.a.events if k=='career_target_motion_committed'and v['target']==actor]
        self.assertEqual([v['skipped']for v in motions],[['latest_explicit_immunity']])
        helper.record(helper.b,helper.b.dispatch(raw));helper.flush(3)
        self.assertEqual(helper.a.dungeon_state()['boss']['hp'],after['hp'])
        self.assertEqual(len([v for k,v in helper.a.events if k=='career_target_motion_committed'and v['target']==actor]),1)


if __name__=='__main__':unittest.main(verbosity=2)
