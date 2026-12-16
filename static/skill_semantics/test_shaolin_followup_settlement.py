"""已接受的少林二段延迟结算，不能随两秒临时状态丢失身份。"""
import copy
import unittest
from unittest.mock import patch
from static.skill_semantics import test_shaolin_description_contract as fixture
from static.skill_semantics import audit_description_forms as audit
import native_shaolin_mechanics as s
import native_career_phase_bridge as phase
import native_career_action_owner as actions


class ShaolinFollowupSettlementTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.ShaolinDescriptionTests.setUpClass();cls.profiles=fixture.ShaolinDescriptionTests.profiles
 ready=fixture.ShaolinDescriptionTests.ready

 def test_luohan_accepted_second_still_knocks_down_after_two_seconds(self):
  f,r,e=self.ready();audit.route(f,s.LUOHAN,7980);audit.pump(f,1)
  deadline=r.cooldowns[s.LUOHAN];audit.route(f,s.LUOHAN,7981)
  self.assertTrue(r.casts[(s.LUOHAN,7981)]['accepted'])
  self.assertEqual(e.pending['plan']['stages'][0]['skill'],11009201)
  f.clock.advance(2.1);hp=r.boss['hp'][0];audit.pump(f,1)
  self.assertLess(r.boss['hp'][0],hp);self.assertEqual(r.cooldowns[s.LUOHAN],deadline)
  self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockdown')

 def test_luohan_accepted_wusheng_empower_survives_delayed_settlement(self):
  f,r,e=self.ready();audit.route(f,s.WUSHENG,7982);audit.pump(f,1)
  audit.route(f,s.LUOHAN,7983);audit.pump(f,1)
  audit.route(f,s.LUOHAN,7984);self.assertTrue(r.casts[(s.LUOHAN,7984)]['accepted'])
  self.assertNotIn('luohan_empower',e.state['career_semantics']['6']['statuses'])
  f.clock.advance(2.1);seen=[];original=phase.quote_player
  def capture(p,*args,**kw):
   q=original(p,*args,**kw);seen.append((p,q));return q
  with patch.object(phase,'quote_player',side_effect=capture):audit.pump(f,1)
  self.assertTrue(seen);self.assertTrue(all(p.issued['skill']==11009201 for p,q in seen))
  self.assertTrue(all(abs(p.math.damage_factor-1.5)<1e-9 for p,q in seen))

 def test_bodhi_accepted_second_keeps_drinking_after_two_seconds(self):
  f,r,e=self.ready();audit.route(f,s.BODHI,7985);audit.pump(f,1)
  maximum=r.boss['hp'][1];r.boss['hp']=(maximum//5,maximum)
  draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp'])
  r.store._commit(draft);audit.route(f,s.BODHI,7986)
  self.assertTrue(r.casts[(s.BODHI,7986)]['accepted']);f.clock.advance(2.1)
  r.rng.seed(1);seen=[];original=phase.quote_player
  def capture(p,*args,**kw):
   q=original(p,*args,**kw);seen.append(q);return q
  with patch.object(phase,'quote_player',side_effect=capture):audit.pump(f,1)
  self.assertEqual(len(seen),1);self.assertTrue(seen[0]['career_drinking']['stage_eligible'])
  self.assertTrue(seen[0]['career_drinking']['current_force_critical'])
  self.assertTrue(all(hit['critical']for hit in seen[0]['hits']))

 def test_bodhi_qisha_late_first_hit_cannot_create_second_or_assist(self):
  f,r,e=self.ready(11003013);audit.route(f,s.BODHI,7987)
  self.assertTrue(r.casts[(s.BODHI,7987)]['accepted']);hp=r.boss['hp'][0]
  f.clock.advance(2.1);seen=[];original=actions.prepare_actions
  def capture(*args,**kw):
   p=original(*args,**kw);seen.extend(p.quotes);return p
  with patch.object(actions,'prepare_actions',side_effect=capture):audit.pump(f,1)
  self.assertEqual(seen,[]);self.assertLess(r.boss['hp'][0],hp)
  hp=r.boss['hp'][0];audit.route(f,s.BODHI,7988);audit.pump(f,1)
  self.assertEqual(r.boss['hp'][0],hp)
  self.assertFalse(r.casts.get((s.BODHI,7988),{}).get('charged'))


if __name__=='__main__':unittest.main(verbosity=2)
