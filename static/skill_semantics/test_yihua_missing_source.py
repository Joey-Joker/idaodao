"""Actual Shuyu C2S/issued phase/quote/Store/follow;no fabricated hit facts."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics.test_career_image_owner import ImageOwnerTests
from native_entry_runtime import _snapshot
from native_yihua_missing_source import project_plan,selected_only,MARKER,ROOT,DONOR,source
import native_career_sequence as sequence
import native_career_area_owner as area
import native_career_phase_bridge as phase
import native_career_cast_bridge as cast
import native_career_image_follow as follow
import native_career_image_runtime as runtime

class MissingSourceTests(ImageOwnerTests):
 def plan(self,f,e,root=ROOT):
  ctx=_snapshot(f.r,dict(spell=root,flow=801,target=f.r.boss['actor']));return sequence.base_plan(e,root,801,0.,ctx),ctx
 def test_projection_uses_current_learned_native_peer_without_new_root_behavior_or_cost(self):
  f,e,b,tx,rx,ctx=self.start();original,ctx=self.plan(f,e);before=copy.deepcopy((e.state,e.serial,e.generation,f.store.state,e.profile));out=project_plan(e,original,ctx)
  row=out['stages'][0]['row'];self.assertEqual(out['spell'],ROOT);self.assertEqual(out['stages'][0]['skill'],ROOT);self.assertEqual(row['behaviorID'],original['stages'][0]['row']['behaviorID']);self.assertEqual(row['selection'],original['stages'][0]['row']['selection']);self.assertEqual(out['costs'],original['costs']);self.assertEqual(row['words'][24:29],source()['words'][24:29]);self.assertNotIn(DONOR,e.profile['skills']);self.assertFalse(row[MARKER]['original_callback_restored']);self.assertEqual(project_plan(e,out,ctx),out)
  self.assertEqual((e.state,e.serial,e.generation,f.store.state,e.profile),before);self.assertTrue(selected_only(e,dict(root=ROOT,skill=ROOT),row))
 def run_shuyu(self,f,e,b,*,fail=False):
  original_finish=phase.finish;plans=[];commits=[]
  def finish(*args,**kw):
   c=original_finish(*args,**kw)
   if c is not None:
    p=c.image;plans.append(p);commits.append(c)
   return c
  with patch.object(phase,'finish',side_effect=finish):
   from static.world_mobs.test_world_mob_runtime import request
   raw=request(ROOT,802,f.r.boss['actor'],actor=e.actor,direction=__import__('math').pi)
   pre=f.r.preflight(0x172,raw);initial=f.skills.handle_request(0x172,raw)or[]if pre is None else pre
   if fail:
    with patch.object(f.store,'_commit',side_effect=OSError('real immediate Shuyu phase disk failure')):f.r.accepted(initial)
   else:f.r.accepted(initial)
   self.assertTrue(e.last_result['accepted'],e.last_result)
   pending=copy.deepcopy(e.pending['plan']);packets=[]
   for _ in range(20):
    if fail:
     with patch.object(f.store,'_commit',side_effect=OSError('real Shuyu phase disk failure')):ps=f.skills.poll_replies();out=f.r.accepted(ps)
    else:ps=f.skills.poll_replies();out=f.r.accepted(ps)
    packets.extend(ps)
    if commits:break
    f.clock.advance(.05)
  return plans,commits,pending,packets
 def test_actual_shuyu_borrowed_original_primary_positive_yuling30_and_real_follow_no_lease_refresh(self):
  f,e,b,tx,rx,ctx,*_=self.active();f.clock.advance(1.01);old=b.augment(ctx)['image'];maximum=f.effect.powers[9][1];f.effect.powers[9]=(max(0,maximum-40),maximum);before_hp=f.r.boss['hp'][0];before_pool=f.effect.powers[9][0]
  plans,commits,pending,packets=self.run_shuyu(f,e,b);self.assertEqual(len(plans),1);self.assertIsNotNone(plans[0]);self.assertEqual(plans[0].event,'follow');self.assertLess(f.r.boss['hp'][0],before_hp);self.assertEqual(f.effect.powers[9][0],min(maximum,before_pool+30));self.assertEqual(pending['spell'],ROOT);self.assertEqual(pending['stages'][0]['skill'],ROOT)
  row=e.state['career_image_owner']['entities']['dayin'];self.assertEqual(row['until'],old['until']);self.assertEqual(row['actor'],old['actor']);self.assertEqual(row['parent_cast'],old['parent_cast']);self.assertEqual(row['phase'],'ground');self.answer(f,plans[0]);out=self.settle(f,e,runtime.next_prepare(f.r,e));packet=out['packets'][0];self.assertEqual(packet[44],2);b.send_packet(tx,packet);rx.recv(4096);self.settle(f,e,runtime.next_prepare(f.r,e));self.assertEqual(b.augment(ctx)['image']['until'],old['until'])
  hp=f.r.boss['hp'];pool=f.effect.powers[9];f.r.accepted(packets);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers[9],pool)
 def test_actual_shuyu_failed_primary_store_never_moves_image_or_consumes_hit_gain(self):
  f,e,b,tx,rx,ctx,*_=self.active();f.clock.advance(1.01);before=copy.deepcopy((f.r.boss,f.effect.powers[9],e.state['career_image_owner'],f.r.rng.getstate()));plans,commits,pending,packets=self.run_shuyu(f,e,b,fail=True)
  self.assertTrue(plans);self.assertIsNotNone(plans[0]);self.assertEqual((f.r.boss,f.effect.powers[9],e.state['career_image_owner'],f.r.rng.getstate()),before);self.assertFalse(b.pending_outbox())
 def test_no_donor_permission_or_changed_nonzero_source_never_fabricates_leaf(self):
  f,e,b,tx,rx,ctx=self.start();plan,context=self.plan(f,e);e.profile['skills']=[x for x in e.profile['skills']if x!=ROOT]
  with self.assertRaises(ValueError):project_plan(e,plan,context)
  e.profile['skills'].append(ROOT);bad=copy.deepcopy(plan);bad['stages'][0]['row'][MARKER]={'policy':'forged'}
  with self.assertRaises(ValueError):project_plan(e,bad,context)
 def test_real_original_taxue_precast_retreat_retires_only_index0_after_same_store(self):
  f,e,b,tx,rx,ctx,*_=self.active();f.clock.advance(1.01);original=cast.prepare_commit;proposals=[]
  def prepare(*args,**kw):
   c=original(*args,**kw);p=c.image;proposals.append(p)
   return c
  with patch.object(cast,'prepare_commit',side_effect=prepare):f.route(20004001,803)
  self.assertTrue(e.last_result['accepted'],e.last_result);p=proposals[-1];self.assertIsNotNone(p);self.assertEqual(p.packets[0][44],0);self.assertIsNone(b.augment(ctx).get('image'));self.assertFalse(p.handled_actions[0]['original_return_animation_executed'])

def load_tests(loader,tests,pattern):return unittest.TestSuite(MissingSourceTests(name)for name in MissingSourceTests.__dict__ if name.startswith('test_'))
if __name__=='__main__':unittest.main()
