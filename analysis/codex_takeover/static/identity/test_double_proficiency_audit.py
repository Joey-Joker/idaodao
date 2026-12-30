"""Read-only audit with temporary paid-learning and craft IO-gap replay.

Tests intentionally verify CURRENT rejection/uncorrected RNG gap. They do not
authorize/unlock new talents or modify production source or actual user data.
"""
import copy,json,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.identity import test_identity_activity_effects as activity_fixture
from static.identity import audit_double_proficiency as audit
from static.identity.test_native_identity_contracts import request
from identity_catalog import IdentityCatalog
from identity_protocol import attributes,decode_snapshot
from native_items import NormalItem
import identity_core,identity_craft_catalog,identity_activity_effects

class Evidence(unittest.TestCase):
 def test_exact_original35_and89_different_units_and_no_registered_consumer(self):
  c=IdentityCatalog();d=audit.report();self.assertEqual(len(d['rows']),45)
  self.assertEqual((c.attribute_indices[audit.KINDS[0]],c.attribute_indices[audit.KINDS[1]]),(35,89))
  self.assertEqual(c.attribute_rules[audit.KINDS[0]]['iUpperBound'],'100');self.assertEqual(c.attribute_rules[audit.KINDS[1]]['iUpperBound'],'10000')
  for level in range(1,6):
   for iid,tid in audit.TARGETS[:-1]:
    row=c.talent(iid,tid,level);self.assertEqual(int(row['iAttrEffect1Param1']),level);self.assertNotIn('%',row['szEffectDesc'])
   row=c.talent(11,12,level);self.assertEqual(int(row['iAttrEffect1Param1']),level*500);self.assertIn(str(level*5)+'%',row['szEffectDesc']);self.assertIn('配方熟练度',row['szEffectDesc'])
  for kind in audit.KINDS:self.assertNotIn(kind,identity_activity_effects.SUPPORTED_ACTIVITY_ATTRS)
 def test_c63_transport_raw35_and89_not_silently_normalized(self):
  c=IdentityCatalog()
  # Attribute serialization fixture only, NOT a production learned/saved core.
  rows=[dict(identity_id=11,identity_state=2,talents=[dict(talent_id=12,talent_level=1),dict(talent_id=22,talent_level=5)])]
  out=c.attributes(rows);self.assertEqual(out[89],500);self.assertEqual(out[35],5)
  decoded=decode_snapshot(attributes(out));self.assertEqual(decoded['attributes'][89],500);self.assertEqual(decoded['attributes'][35],5)
 def test_original_prerequisites_are_recorded_without_blanket_new_unlock(self):
  d=audit.report();by={(p['identity_id'],p['talent_id']):p for p in d['paths']}
  self.assertEqual([r['talent_id']for r in by[(11,12)]['original_first_or_paid_quote_steps']],[10,48,12])
  self.assertEqual(by[(7,24)]['first_current_activity_blocker']['current_activity_blockers'],['ITAE_DOUBLE_PROF_RATE'])
  self.assertEqual(by[(11,22)]['first_current_activity_blocker']['current_activity_blockers'],['ITAE_COOK_DOUBLE_PROF_RATIO'])
  for p in d['paths']:self.assertFalse(p['production_authorized'])

class TemporaryProductionProof(unittest.TestCase):
 def setUp(self):
  self.a=activity_fixture.ActivityEffects();self.a.setUp();self.addCleanup(self.a.doCleanups);self.f=self.a.f
 def test_real_paid_c4f_predecessors_reachable_target35_and89_reject_without_charge(self):
  for iid,tid in((7,24),(11,12)):
   # Separate original selected identity on the temporary test role only.
   if iid==11:
    p=copy.deepcopy(self.f.store.state);core=identity_core.initial_core(130,'SEX_MALE',1000,self.a.c)
    p.identity['core']=identity_core.quote(dict(level=130,gender='SEX_MALE'),core,dict(action='change',identity_id=11,identity_index=1),1000,self.a.c)['progress']
    p.identity['core']['talent_exp']['exp']=1000000;p.identity['activities'].pop('identity_credits',None)
    self.f.store._commit(p)
   path=audit.original_path(iid,tid)['original_first_or_paid_quote_steps']
   for step in path[:-1]:
    record=next(r for r in self.f.host.state['core']['identities']if r['identity_id']==iid)
    if any(n['talent_id']==step['talent_id']and n['talent_level']>=step['level']for n in record['talents']):continue
    self.a.learn(iid,step['talent_id'],step['level']) # Real paid C4F and strict profile.
   before=self.f.path.read_bytes();core=copy.deepcopy(self.f.host.state['core']);self.a.flow+=1
   raw=request(0xc4f,bytes((iid,tid,1)),self.a.flow);out=self.f.host.handle_request(0xc4f,raw)
   ack=next(p for p in out if int.from_bytes(p[4:8],'big')==0xc50)
   self.assertNotEqual(ack[-4:],bytes(4));self.assertEqual(before,self.f.path.read_bytes());self.assertEqual(core,self.f.host.state['core'])
   index=35 if iid==7 else 89;self.assertEqual(self.a.c.attributes(core['identities'])[index],0)
   self.assertTrue(any(e=='identity_rejected'and ('ITAE_DOUBLE_PROF_RATE'if iid==7 else'ITAE_COOK_DOUBLE_PROF_RATIO')in detail['reason']for e,detail in self.f.events))
 def test_current_mutable_rng_redraws_after_failed_commit_same_or_new_flow(self):
  c=identity_craft_catalog.catalog();mats=c.material_requirements(16000);p=copy.deepcopy(self.f.store.state)
  p.items=[NormalItem(v['template_id'],987000+i,v['amount']*3,i)for i,v in enumerate(mats)];p.wallets['silver']=10000;self.f.store._commit(p)
  base=copy.deepcopy(self.f.store.state)
  body=struct.pack('>ii',16000,len(mats))+b''.join(struct.pack('>iii',1,i,v['amount'])for i,v in enumerate(mats))+bytes(8)
  for retry_flow in(5001,5002):
   self.f.store._commit(copy.deepcopy(base));first=request(0x45cf,body,5001);second=request(0x45cf,body,retry_flow)
   rng=Mock();rng.randrange.side_effect=[69,70]
   with patch.object(self.f.host,'rng',rng):
    saved=self.f.path.read_bytes();before=copy.deepcopy(self.f.store.state)
    with patch.object(self.f.store,'_commit',side_effect=OSError('audit temp disk failure')):
     with self.assertRaises(OSError):self.f.host.handle_request(0x45cf,first)
    self.assertEqual(before,self.f.store.state);self.assertEqual(saved,self.f.path.read_bytes())
    out=self.f.host.handle_request(0x45cf,second)
    self.assertEqual(next(p for p in out if int.from_bytes(p[4:8],'big')==0x45d0)[-4:],bytes(4))
    self.assertEqual(rng.randrange.call_count,2) # CURRENT gap: no durable frozen first ticket69.
    self.assertEqual(sum(i.count for i in self.f.store.state.items if i.template_id==9002038),1)
    self.assertEqual(sum(i.count for i in self.f.store.state.items if i.template_id==520051),0)
    self.assertEqual(self.f.host.state['craft']['proficiency']['16']['exp'],20);self.assertEqual(self.f.store.state.wallets['silver'],9900)
    saved=self.f.path.read_bytes();self.f.host.handle_request(0x45cf,second);self.assertEqual(saved,self.f.path.read_bytes());self.assertEqual(rng.randrange.call_count,2)

if __name__=='__main__':unittest.main()
