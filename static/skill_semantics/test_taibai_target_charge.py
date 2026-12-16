"""太白对怪锁定技按本段实际射程验距，失败不写临时存档。"""
import copy,unittest
import native_taibai_mechanics as tb
from native_skill_cooldowns import binding
from skill_support import build_cast_failure
from static.skill_semantics import test_taibai_current_description as private
from static.skill_semantics import test_taibai_current_area as public

LOCKED=((tb.FENGLEI,500),(tb.POXUE,400),(tb.TIANFENG,300))

class TargetChargeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  private.CurrentDescriptionTests.setUpClass()
  public.CurrentAreaTests.setUpClass()
 def setUp(self):
  self.g=private.CurrentDescriptionTests()
  self.addCleanup(self.g.doCleanups)
 def reject_then_cast(self,f,e,root,reach,flow,*,height=0):
  x,y,z,l=f.f.terrain.point
  def place(dx):
   f.r.boss.update(physical=(x+dx,y,z+height,l),wire=(x+dx,y,10+height/2,l))
  def snapshot():
   return copy.deepcopy((e.generation,e.state,f.effect.powers,f.r.cooldowns,
                         f.r.c.fashion_summons.cooldowns,f.r.boss['hp'],f.store.path.read_bytes()))
  place(reach+1)
  before=snapshot()
  self.assertEqual(f.route(root,flow),[build_cast_failure(root,flow)])
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual(e.last_result['reason'],'target_out_of_range')
  self.assertEqual(snapshot(),before)
  place(reach)
  self.g.cast(f,e,root,flow+1)
  self.g.pump(f,.9)
  self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
 def test_base_outside_does_not_pay_or_delay_exact_boundary(self):
  for root,reach in LOCKED:
   with self.subTest(root=root):
    f,e=self.g.ready(sword=2)
    self.reject_then_cast(f,e,root,reach,801)
    self.assertEqual(len(self.g.hits(f,root)),1)
 def test_wuhen_preserved_until_valid_fenglei_or_poxue(self):
  for root,reach,sword in ((tb.FENGLEI,1000,3),(tb.POXUE,400,5)):
   with self.subTest(root=root):
    f,e=self.g.ready(sword=2)
    self.g.cast(f,e,tb.WUHEN,810)
    self.g.pump(f,.4)
    self.reject_then_cast(f,e,root,reach,811)
    self.assertEqual(len(self.g.hits(f,root)),1)
    self.assertEqual(f.effect.powers[9],(sword,5))
    self.assertNotIn('wuhen',e.state['career_semantics']['1']['statuses'])
 def test_wuqu_canglong_wuhen_use_combined_distance_once(self):
  f,e=self.g.ready((16107100,))
  self.g.cast(f,e,tb.CANGLONG,820)
  self.g.pump(f,.5)
  self.g.cast(f,e,tb.WUHEN,821)
  self.g.pump(f,.4)
  self.reject_then_cast(f,e,tb.FENGLEI,1700,822)
  self.assertEqual(len(self.g.hits(f,tb.FENGLEI)),1)
 def test_fenglei_qisha_invalid_recast_keeps_second_use_and_first_cd(self):
  f,e=self.g.ready((16107200,))
  f.r.boss['super_armor']=True
  self.g.cast(f,e,tb.FENGLEI,830)
  self.g.pump(f,1)
  cd=binding(tb.FENGLEI)['cd_id']
  end=f.r.cooldowns[cd]
  self.reject_then_cast(f,e,tb.FENGLEI,500,831)
  self.assertEqual(f.r.cooldowns[cd],end)
  self.assertEqual(len(self.g.hits(f,tb.FENGLEI)),2)
 def test_tianfeng_all_five_inputs_reject_before_feiyan_reduction(self):
  f,e=self.g.ready(sword=2)
  self.g.cast(f,e,tb.WUHEN,840)
  self.g.pump(f,.4)
  f.r.cooldowns[tb.FEIYAN]=130
  for i,end in enumerate((129,128,127,126,123.5)):
   self.reject_then_cast(f,e,tb.TIANFENG,300,841+i*2)
   self.assertEqual(f.r.cooldowns[tb.FEIYAN],end)
  self.assertEqual([h['resolved']for h in self.g.hits(f,tb.TIANFENG)],
                   [16101101,16101201,16101301,16101401,16101501])
 def test_poxue_uses_three_dimensional_distance(self):
  f,e=self.g.ready()
  self.reject_then_cast(f,e,tb.POXUE,320,855,height=240)
  self.assertEqual(len(self.g.hits(f,tb.POXUE)),1)
 def test_public_mob_rejects_before_payment_then_hits_at_limit(self):
  h=public.CurrentAreaTests()
  self.addCleanup(h.doCleanups)
  for root,reach in LOCKED:
   with self.subTest(root=root):
    f,w,e,place=h.ready()
    target=f.f.target()
    place(w,target,f.f.terrain.pos,reach+1,0)
    raw=public.spatial.public.fixture.request(root,860,target,direction=0.)
    self.assertIsNone(w.preflight(0x172,raw))
    def snapshot():
     return copy.deepcopy((e.generation,e.state,f.effect.powers,w.cooldowns,w.store.path.read_bytes()))
    before=snapshot()
    self.assertEqual(f.skills.handle_request(0x172,raw),[build_cast_failure(root,860)])
    self.assertFalse(e.last_result['accepted'])
    self.assertEqual(e.last_result['reason'],'target_out_of_range')
    self.assertEqual(snapshot(),before)
    place(w,target,f.f.terrain.pos,reach,0)
    h.cast(f,w,e,root,861)
    h.pump(f,w,1)
    self.assertEqual([v['actor'] for v in h.hits(f,root)],[target])
