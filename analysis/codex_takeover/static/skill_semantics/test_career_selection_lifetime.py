"""Actual public multi-phase cast continues without acquiring a new target."""
import copy,unittest
from static.skill_semantics.test_career_area_owner import ActualOwnerTests
from native_dungeon_damage import TYPE_WIRES


class LifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):ActualOwnerTests.setUpClass()
    def ready(self):
        helper=ActualOwnerTests();self.addCleanup(helper.doCleanups);f,w,e=helper.world(3)
        f.skills.update_profile(e.profile)
        target=f.f.target();other=next(a for a in w.state['mobs']if a!=target)
        for actor in(target,other):
            node=w.state['mobs'][actor];maximum=node['hp'][1]
            node['hp']=(1 if actor==target else maximum,maximum);w.entries[node['point_id']]['hp']=node['hp']
            helper.place(w,actor,(*f.f.terrain.pos[:3],f.f.terrain.pos[3]),100,0)
        # Original NPC112 maximum stays untouched; lower the isolated player's
        # actual attack so the second hostile survives the first real hit.
        for index in(7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):e.profile['fight'][index]=1
        draft=copy.deepcopy(w.store.state)
        for index in(0,1):
            draft.powers[index]=(e.profile['powers'][index],e.profile['powers'][index]);f.effect.powers[index]=draft.powers[index]
        w.store._commit(draft)
        f.route(13108001,881);self.assertTrue(e.last_result['accepted'])
        return f,w,e,target,other
    def test_selected_death_does_not_cancel_other_original_area_targets(self):
        f,w,e,target,other=self.ready();f.drain(8)
        self.assertFalse(w.state['mobs'][target]['alive'])
        hits=[v for k,v in f.events if k=='world_mob_hit'and v['actor']==other]
        self.assertGreater(len(hits),1)
        self.assertFalse(any(k=='entry_sequence_cancelled'and v.get('reason')=='world_scope_unavailable'for k,v in f.events))
    def test_original_selected_despawn_retains_only_its_committed_aim(self):
        f,w,e,target,other=self.ready()
        for _ in range(40):
            f.f.clock.now+=.1;w.accepted(f.skills.poll_replies())
            if not w.state['mobs'][target]['alive']:break
        self.assertFalse(w.state['mobs'][target]['alive']);before=w.state['mobs'][other]['hp'][0]
        w._leave(target);self.assertNotIn(target,w.state['mobs'])
        f.drain(8);self.assertLess(w.state['mobs'][other]['hp'][0],before)
        cast=w.casts[(13108001,881)];self.assertEqual(cast['entry_scope']['boss'],target)
        self.assertEqual(cast['request']['selected_target_id'],target)
