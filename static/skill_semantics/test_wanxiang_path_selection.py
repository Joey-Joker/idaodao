"""Real public casts/prepared terrain/path sweep/primary Store,not arrival."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_area_owner as fixture
import native_career_area_owner as area

class WanxiangPathTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ActualOwnerTests.setUpClass()
 def world(self,offset=0):
  h=fixture.ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(13);f.skills.update_profile(e.profile)
  f.c.npcs.scene='a'*32;f.f.spawn()
  for i in(0,1):f.effect.powers[i]=(e.profile['powers'][i],e.profile['powers'][i])
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(draft)
  actors=sorted(w.state['mobs']);origin=tuple(f.f.terrain.pos)
  h.place(w,actors[0],origin,100,0);h.place(w,actors[1],origin,900,offset)
  return f,w,e,actors
 def answer(self,f,e):
  b=getattr(e,'_career_motion_bridge',None)
  if not b:return
  for row in b.rows.values():
   j=row['pending'].job
   if row['prepared']is None:f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**q,ok=True,physical_z=j.begin['physical_position'][2],wire_z=j.begin['position'][2])for q in j.points])
 def pump(self,f,w,e):
  for _ in range(160):
   self.answer(f,e);w.accepted(f.skills.poll_replies());f.f.clock.now+=.025
   if not e.pending and not f.skills.pending:break
 def test_actual_grounded_zong_single_and_dash_multiple_registered_path_enemies(self):
  for root in(11160301,11163501):
   f,w,e,actors=self.world();before=copy.deepcopy(w.state);seen=[];original=area.select_targets
   def select(*a,**kw):
    p=original(*a,**kw)
    if p and p.source_geometry['shape']=='LOCAL_actual_ground_path_capsule':seen.append(p)
    return p
   with patch.object(area,'select_targets',side_effect=select):f.route(root,3301);self.pump(f,w,e)
   self.assertTrue(e.last_result['accepted'],e.last_result);self.assertTrue(seen)
   wanted=actors[:1]if root==11160301 else actors
   self.assertEqual(set(seen[0].actors),set(wanted));self.assertTrue(all(w.state['mobs'][a]['hp'][0]<before['mobs'][a]['hp'][0]for a in wanted))
   if root==11160301:self.assertEqual(w.state['mobs'][actors[1]]['hp'],before['mobs'][actors[1]]['hp'])
   self.assertFalse(seen[0].source_geometry['native_arrival_verified'])
 def test_actual_path_off_corridor_target_never_receives_primary(self):
  f,w,e,actors=self.world(350);before=copy.deepcopy(w.state);f.route(11163501,3302);self.pump(f,w,e)
  self.assertLess(w.state['mobs'][actors[0]]['hp'][0],before['mobs'][actors[0]]['hp'][0]);self.assertEqual(w.state['mobs'][actors[1]]['hp'],before['mobs'][actors[1]]['hp'])
 def test_new_spawn_generation_inside_path_is_excluded_from_old_paid_cast(self):
  f,w,e,actors=self.world();f.route(11163501,3303)
  # Current original spawn identity changes after the genuine accepted cast.
  node=w.state['mobs'][actors[1]];node['generation']+=1;w.entries[node['point_id']]['generation']=node['generation']
  before=tuple(node['hp']);self.pump(f,w,e);self.assertEqual(w.state['mobs'][actors[1]]['hp'],before)

if __name__=='__main__':unittest.main()
