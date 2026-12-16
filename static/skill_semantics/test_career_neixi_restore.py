import copy,json,unittest
from dataclasses import replace
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_mechanic_dispatch import module
from native_career_mechanic_state import NAMESPACE
import native_career_neixi_restore as owner
from static.skill_semantics import audit_neixi_resource as evidence


class NeixiRestoreTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profiles=load_profiles(130)
 def prepare(self,career=1,*,mp=10,maximum=500,original=None,gate=True,state=None):
  root=16111001 if career==1 else 13106001;p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=gate
  powers={i:(v,v)for i,v in enumerate(p['powers'])if v>0 or i in(0,1)}
  powers.update({0:(100,200),1:(mp,maximum)})
  c=dict(scope=(0x1000000000031,10352,'a'*32,1),powers=powers,now=5,root=root,phase=root,
    flow=302,generation=1,ordinal=0,event_id=f'cast:{root}:302:1',position=(100,100,1000,0),target=0,
    _career_original_powers_before=dict(powers,**{})if original is None else{**powers,1:(original,maximum)})
  s={}if state is None else state;q=module(career).evaluate('cast',p,s,c)
  return p,s,c,q
 def test_saved_native_and_roll_resource_chain_is_exact(self):self.assertEqual(evidence.audit()['mapping']['power_index'],1)
 def test_deficit_clamp_and_other_resources_and_namespace_are_preserved(self):
  for career in(1,3):
   for before,mx in((10,500),(490,500),(500,500),(0,0)):
    p,s,c,q=self.prepare(career,mp=before,maximum=mx);snap=copy.deepcopy((p,s,c,q))
    out=owner.apply('cast',p,s,c,q);delta=out.power_changes();expected=min(mx,before+owner.SOURCES[(career,c['root'])])
    self.assertEqual(delta.get(1,(before,mx)),(expected,mx));self.assertEqual(out.after_namespace,q.after_namespace)
    self.assertEqual({k:v for k,v in delta.items()if k!=1},q.power_changes())
    self.assertFalse(any(a['kind']=='resource_restore'for a in out.actions));self.assertEqual((p,s,c,q),snap)
 def test_fee_is_already_in_context_and_legacy_gain_is_rejected(self):
  p,s,c,q=self.prepare(mp=60,maximum=500,original=100)
  self.assertEqual(owner.apply('cast',p,s,c,q).power_changes()[1],(300,500))
  c['_career_original_powers_before'][1]=(50,500)
  with self.assertRaisesRegex(ValueError,'already gained'):owner.apply('cast',p,s,c,q)
 def test_same_committed_event_and_default_gate_never_grant_twice(self):
  p,s,c,q=self.prepare();out=owner.apply('cast',p,s,c,q);installed=out.install(s)
  c['powers'].update(out.power_changes());q2=module(1).evaluate('cast',p,installed,c)
  self.assertTrue(q2.duplicate);self.assertNotIn(1,owner.apply('cast',p,installed,c,q2).power_changes())
  p,s,c,q=self.prepare(gate=False);self.assertIs(owner.apply('cast',p,s,c,q),q)
 def test_callback_capture_source_drift_and_canonical_cost_reject(self):
  p,s,c,q=self.prepare()
  with patch('native_career_enhancements.resources',return_value={'definitions':{'16111001':{'functions':{}}}}):
   with self.assertRaisesRegex(ValueError,'newly captured'):owner.apply('cast',p,s,c,q)
  row=next(r for r in p['resources']['rows']if r['id']==16111001);row['costMP']=3
  with self.assertRaisesRegex(ValueError,'source drift'):owner.apply('cast',p,s,c,q)
 def test_nongain_decorator_projection_uses_canonical_original_row(self):
  p,s,c,q=self.prepare();row=next(r for r in p['resources']['rows']if r['id']==16111001);base=copy.deepcopy(row)
  row['functions']={'PreCastFunc':{'frames':[{'operations':[{'operation_name':'ModifyEventSkill'}]}]}}
  row['_knack_semantics']={'original_row':base}
  self.assertEqual(owner.apply('cast',p,s,c,q).power_changes()[1],(250,500))
 def test_missing_origin_dead_foreign_snapshot_and_duplicate_owner_fail_closed(self):
  for change in('missing','dead','foreign','other_owner'):
   p,s,c,q=self.prepare()
   if change=='missing':c.pop('_career_original_powers_before')
   if change=='dead':c['powers'][0]=(0,200)
   if change=='foreign':c['scope']=(123,10352,'a'*32,1)
   if change=='other_owner':q=replace(q,changes=(*q.changes,(1,20,500)))
   with self.assertRaises(ValueError):owner.apply('cast',p,s,c,q)


if __name__=='__main__':unittest.main()
