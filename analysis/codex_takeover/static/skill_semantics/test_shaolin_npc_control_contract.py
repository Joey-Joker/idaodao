"""少林霸体/阵法通过真实 NPC 入伤和原控制安装事务的合同。"""
import copy
import unittest
from unittest.mock import patch
from static.dungeons import test_document_control as document_fixture
from static.dungeons import test_jiangshan_career as jiangshan_fixture
from static.skill_semantics import audit_description_forms as audit
import native_career_incoming as incoming
import native_shaolin_mechanics as shaolin


class ShaolinNpcControlTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):document_fixture.ActualCareerControlTests.setUpClass()

 def case(self,root):
  h=document_fixture.ActualCareerControlTests();self.addCleanup(h.doCleanups);x=h.case(6,3)
  if root==shaolin.KING:
   audit.route(x,shaolin.STANCE,7900);audit.pump(x,2)
   self.assertTrue(x.skills.entry_skills.last_result['accepted'])
  return x

 def water(self,x):
  r=x.r;o=next(o for o in r._phase_attack_choices()if o['skill_id']==66610)
  job=dict(root=66610,index=0,open=False,cooldown_ms=o['cooldown_ms'],next_skill_index=0,stages=o['stages'])
  r.boss['battle_sequence']=job;r._open_boss_stage(r.boss,job,x.f.terrain.point,x.clock())
  x.clock.advance(.701)

 def hit(self,x):
  out=x.r._attack(x.f.terrain.point)
  if x.r.document_control.ground is not None:
   for q in x.f.terrain.calls:
    x.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,wire_z=10,physical_z=1000)for p in q['points']])
   out=x.r._attack(x.f.terrain.point)
  return out

 def test_paid_king_and_array_stop_actual_ordinary_water_control(self):
  for root in(shaolin.KING,shaolin.ARRAY):
   with self.subTest(root=root):
    x=self.case(root);self.water(x);audit.route(x,root,7901)
    e=x.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
    hp=x.store.state.powers[0];seen=[];original=incoming.Controller._facts
    def facts(controller,*a,**kw):
     value=original(controller,*a,**kw)
     if not kw.get('preview'):seen.append(value)
     return value
    with patch.object(incoming.Controller,'_facts',new=facts),patch.object(x.store,'_commit',wraps=x.store._commit)as saves:
     out=self.hit(x)
    self.assertTrue(out);self.assertEqual(saves.call_count,1)
    self.assertTrue(any(c.get('incoming_control_ordinary')is True for c in seen))
    self.assertEqual(x.r.document_control.stagger_until,0)
    self.assertFalse(any(k=='dungeon_control_installed'for k,v in x.events))
    self.assertEqual(x.store.state.powers[0]==hp,root==shaolin.ARRAY)

 def test_failed_payment_never_grants_ordinary_control_protection(self):
  for root in(shaolin.KING,shaolin.ARRAY):
   with self.subTest(root=root):
    x=self.case(root);self.water(x);e=x.skills.entry_skills
    before=copy.deepcopy((e.state,x.store.state,x.effect.powers,x.r.cooldowns));disk=x.store.path.read_bytes()
    with patch.object(x.store,'_commit',side_effect=OSError('少林免控支付失败')):audit.route(x,root,7902)
    self.assertFalse(e.last_result['accepted'])
    self.assertEqual((e.state,x.store.state,x.effect.powers,x.r.cooldowns),before)
    self.assertEqual(x.store.path.read_bytes(),disk);self.assertTrue(self.hit(x))
    self.assertGreater(x.r.document_control.stagger_until,x.clock())

 def test_failed_incoming_store_preserves_paid_lease_and_retry(self):
  for root in(shaolin.KING,shaolin.ARRAY):
   with self.subTest(root=root):
    x=self.case(root);self.water(x);audit.route(x,root,7903);e=x.skills.entry_skills
    self.assertTrue(e.last_result['accepted'],e.last_result)
    before=copy.deepcopy((e.state,x.store.state,x.effect.powers,x.r.flow));disk=x.store.path.read_bytes()
    with patch.object(x.store,'_commit',side_effect=OSError('少林入伤存档失败')):
     with self.assertRaises(OSError):self.hit(x)
    self.assertEqual((e.state,x.store.state,x.effect.powers,x.r.flow),before)
    self.assertEqual(x.store.path.read_bytes(),disk);self.assertEqual(x.r.document_control.stagger_until,0)
    with patch.object(x.store,'_commit',wraps=x.store._commit)as saves:self.assertTrue(self.hit(x))
    self.assertEqual(saves.call_count,1);self.assertEqual(x.r.document_control.stagger_until,0)

 def test_king_expiry_and_array_outside_do_not_stop_actual_water(self):
  for root in(shaolin.KING,shaolin.ARRAY):
   with self.subTest(root=root):
    x=self.case(root);audit.route(x,root,7904);e=x.skills.entry_skills
    self.assertTrue(e.last_result['accepted'],e.last_result)
    if root==shaolin.KING:x.clock.advance(.601)
    else:
     p=x.f.terrain.point;x.f.terrain.point=(p[0]-501,*p[1:])
    self.water(x);self.assertTrue(self.hit(x))
    self.assertGreater(x.r.document_control.stagger_until,x.clock())

 def test_jiangshan_special_suppression_is_not_ordinary_control(self):
  for root in(shaolin.KING,shaolin.ARRAY):
   with self.subTest(root=root):
    h=jiangshan_fixture.JiangshanCareerTests();self.addCleanup(h.doCleanups);x,r,e,m=h.case(6)
    if root==shaolin.KING:audit.route(x,shaolin.STANCE,7905);audit.pump(x,2)
    m._begin_attack('technique');x.clock.advance(1.001);audit.route(x,root,7906)
    self.assertTrue(e.last_result['accepted'],e.last_result);seen=[];original=incoming.Controller._facts
    def facts(controller,*a,**kw):
     value=original(controller,*a,**kw)
     if not kw.get('preview'):seen.append(value)
     return value
    with patch.object(incoming.Controller,'_facts',new=facts):out=m._impact(x.f.terrain.point)
    self.assertTrue(out);self.assertTrue(seen)
    self.assertTrue(all(c.get('incoming_control_ordinary')is False for c in seen))
    self.assertGreater(r.document_control.stagger_until,x.clock())
    self.assertEqual(r.document_control.label,'怒扫乾坤压制')


if __name__=='__main__':unittest.main(verbosity=2)
