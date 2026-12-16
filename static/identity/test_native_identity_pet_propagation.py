"""Production propagation + real paid C4F/Store18, temporary files only."""
import copy,struct,sys,unittest,json
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.identity import test_identity_activity_effects as activity_fixture
from static.identity.test_native_identity_contracts import request,ACTOR
from identity_catalog import LEVEL_ENUM
from identity_protocol import decode_snapshot
from native_identity_pets import adoption_record
from native_identity_pet_propagation import Propagation,KEY,validate_state,require_self_propagation,SYS_BUSY,ERRORS
from native_items import NormalItem
from native_purchase_store import PurchaseStore
import identity_hunting_pet_catalog as pets
import identity_pet_propagation as rules
import identity_pet_propagation_catalog as definitions

def error(out):return struct.unpack_from('>i',next(p for p in out if int.from_bytes(p[4:8],'big')==0x48dc),12)[0]
def output_packets(out):return [p for p in out if int.from_bytes(p[4:8],'big')==0x48dd and p[12]==8]

class Production(unittest.TestCase):
 def setUp(self):
  self.activity=activity_fixture.ActivityEffects();self.activity.setUp();self.addCleanup(self.activity.doCleanups);self.f=self.activity.f
  c=self.activity.c;visiting=set()
  def have(t):return next((n['talent_level']for n in self.f.host.state['core']['identities'][0]['talents']if n['talent_id']==t),0)
  def learn(tid,level=1):
   if have(tid)>=level:return
   if(tid,level)in visiting:raise AssertionError('original hunter prerequisite cycle')
   visiting.add((tid,level))
   for rank in range(have(tid)+1,level+1):
    row=c.talent(7,tid,rank);needed=LEVEL_ENUM[row['enIdentityLevel']]
    def stage():return c.level_for_talents(7,{n['talent_id']:n['talent_level']for n in self.f.host.state['core']['identities'][0]['talents']})
    while stage()<needed:
     upgrade=c.levels[(7,stage())]
     for i in range(1,5):
      u=int(upgrade.get('iUpgradeTalentID'+str(i),0));lv=int(upgrade.get('iUpgradeTalentLevel'+str(i),0))
      if u:learn(u,lv)
    prereq=[(int(row.get('iPreTalentID'+str(i),0)),int(row.get('iPreTalentLevel'+str(i),0)))for i in range(1,5)]
    prereq=[p for p in prereq if p[0]]
    if prereq and not any(have(t)>=lv for t,lv in prereq):learn(*prereq[0])
    if(tid,rank)==(26,1):self.before26=copy.deepcopy(self.f.store.state)
    self.activity.learn(7,tid,rank) # Actual paid C4F ->C50/C63 ->strict profile.
   visiting.remove((tid,level))
  learn(26);self.f.clock.now=10000000
  self.rt=self.f.host.pets;self.propagation=self.rt.propagation;self.flow=7000
  p=copy.deepcopy(self.f.store.state);state=self.rt.state;p.items=[];p.wallets.update(silver=5000,bound_silver=5000)
  self.male=self.parent(30101001,0,'test-male');self.female=self.parent(30101002,1,'test-female')
  for row in(self.male,self.female):
   key=str(row['rid']);state['owned'][key]=row;state['origins'][key]=dict(test=True)
  p.identity['activities']['pets']=state;self.f.store._commit(p)
 def parent(self,pid,gender,ticket):
  r=pets.row(pid);lifetime=int(r['original']['iLifeTime']);age=lifetime*(int(r['original']['iChildPercent'])+2)//100
  row=adoption_record(r,3,ticket,int(self.f.clock())-age);row['frozen_time']=int(self.f.clock());row['gender']=gender;row['purity_value']=600 if gender==0 else 800
  return row
 def raw(self,flow=None,male=None,female=None):
  if flow is None:self.flow+=1;flow=self.flow
  return request(0x48db,b'\6'+struct.pack('>QQ',self.male['rid']if male is None else male,self.female['rid']if female is None else female),flow)
 def send(self,raw=None):return self.rt.handle_request(0x48db,self.raw()if raw is None else raw)
 def cages(self):return [i for i in self.f.store.state.items if type(i)is NormalItem and i.subtype==17]
 def state(self):return self.f.host.state['activities'].get(KEY)
 def test_real_paid_original_hunter26_c4f_then_atomic_breed_and_reload(self):
  from types import SimpleNamespace
  self.f.host.tx.team=SimpleNamespace(tongxin_partner_distance=lambda:99999999)
  self.assertTrue(require_self_propagation(self.f.host.state['core']))
  self.assertEqual(self.activity.c.attributes(self.f.host.state['core']['identities'])[30],1)
  self.assertTrue(self.activity.strict);self.assertTrue(all(not v['unresolved']for v in self.activity.strict))
  for flow in range(7001,9000):
   raw=self.raw(flow)
   expected=rules.quote_breed(self.rt.state['owned'],self.male['rid'],self.female['rid'],now=int(self.f.clock()),self_propagation=True,
     free_bag_slots=2,silver_balance=5000,token=self.f.host.tx.token('pet_propagate',raw),actor=ACTOR)
   if len(expected['outputs'])==1 and expected['provenance']['children'][0]['new_child']:break
  else:self.fail('single new-species ticket not found')
  before=copy.deepcopy(self.f.store.state);out=self.send(raw)
  self.assertEqual(error(out),0);self.assertEqual(len(output_packets(out)),1)
  self.assertEqual(self.f.store.state.achievements['counters']['780'],1)
  self.assertNotIn('6615',self.f.store.state.achievements['counters'])  # 当前目录没有成就引用此同心条件。
  self.assertNotIn('781',self.f.store.state.achievements['counters'])
  self.assertEqual(len(self.cages()),1);self.assertEqual(self.f.store.state.wallets['silver'],4000);self.assertEqual(self.f.store.state.wallets['bound_silver'],5000)
  self.assertEqual(self.f.store.state.identity['vitality']['current'],before.identity['vitality']['current'])
  for key,row in before.identity['activities']['pets']['owned'].items():
   after=copy.deepcopy(row);after['propagate_count']+=1;self.assertEqual(self.rt.state['owned'][key],after)
  ticket=next(iter(self.state()['tickets'].values()));self.assertEqual(ticket['status'],'complete');self.assertEqual(ticket['token'],self.f.host.tx.token('pet_propagate',raw))
  self.assertTrue(all(i.count==1 and i.flags==1 and i.pet_pro==dict(invitor_actor=ACTOR,acceptor_actor=ACTOR,purity_value=700)for i in self.cages()))
  self.assertEqual(len({i.guid for i in self.cages()}),len(self.cages()))
  legacy=copy.deepcopy(self.f.store.state);legacy.achievements['counters'].pop('780')
  self.f.store._commit(legacy)
  from achievement_catalog import catalog as achievements
  from achievement_progress import Conditions
  conditions=Conditions(self.f.store.state,self.f.host.role)
  self.assertEqual(conditions.value(achievements()['requirements']['780']),1)
  self.assertEqual(conditions.value(achievements()['requirements']['781']),0)
  loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock);self.assertEqual(loaded.state,self.f.store.state)
  self.assertNotIn('780',loaded.state.achievements['counters'])
  self.assertEqual(Conditions(loaded.state,self.f.host.role).value(achievements()['requirements']['780']),1)
  saved=self.f.path.read_bytes();out=self.send(raw);self.assertEqual(error(out),0);self.assertEqual(output_packets(out),[]);self.assertEqual(saved,self.f.path.read_bytes())
  out=self.send(self.raw());self.assertEqual(error(out),ERRORS['XYERR_PET_PROPAGATION_COUNT_LIMIT']);self.assertEqual(saved,self.f.path.read_bytes())
 def test_failure_reserving_ticket_does_not_even_draw_or_debit(self):
  before=copy.deepcopy(self.f.store.state)
  with patch.object(self.f.store,'_commit',side_effect=OSError('ticket disk failure')):
   with patch.object(rules,'quote_breed',side_effect=AssertionError('draw before durable ticket')):out=self.send()
  self.assertEqual(error(out),SYS_BUSY);self.assertEqual(before,self.f.store.state);self.assertIsNone(self.state())
 def test_settlement_io_failure_pending_seed_survives_new_flow_and_restart(self):
  raw=self.raw();old_commit=self.f.store._commit;calls=[]
  def fail_second(state):
   calls.append(state)
   if len(calls)==2:raise OSError('fee-and-cage disk failure')
   return old_commit(state)
  with patch.object(self.f.store,'_commit',side_effect=fail_second):out=self.send(raw)
  self.assertEqual(error(out),SYS_BUSY);self.assertEqual(len(calls),2)
  ticket=next(iter(self.state()['tickets'].values()));self.assertEqual(ticket['status'],'pending');self.assertEqual(ticket['token'],self.f.host.tx.token('pet_propagate',raw))
  self.assertEqual(self.f.store.state.wallets['silver'],5000);self.assertEqual(self.cages(),[])
  self.assertTrue(all(r['propagate_count']==0 for r in self.rt.state['owned'].values()))
  self.assertNotIn('780',self.f.store.state.achievements.get('counters',{}))
  expected=rules.quote_breed(self.rt.state['owned'],self.male['rid'],self.female['rid'],now=int(self.f.clock()),self_propagation=True,free_bag_slots=2,silver_balance=5000,token=ticket['token'],actor=ACTOR)
  self.f.store.state=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock).state
  # A real favourite flag change cannot buy a new genetic ticket.
  self.rt.handle_request(0x48db,request(0x48db,b'\x09'+struct.pack('>QiB',self.male['rid'],1,1),7999))
  self.rt.propagation=Propagation(self.rt);self.f.clock.now+=1;out=self.send(self.raw())
  self.assertEqual(error(out),0);done=next(iter(self.state()['tickets'].values()));self.assertEqual(done['token'],ticket['token']);self.assertEqual(done['outputs'],expected['outputs'])
  self.assertEqual(self.f.store.state.wallets['silver'],4000);self.assertEqual(len(self.cages()),len(expected['outputs']))
  self.assertEqual(self.f.store.state.achievements['counters']['780'],1)
 def test_real_host_dispatch_twins_mutation_two_cages_one_fee_and_parent_count(self):
  from native_achievements import handle_completion
  from achievement_protocol import build_requirement_value
  from achievement_progress import completed
  claim=request(0x1d6d,struct.pack('>I',340),29000)
  rejected=handle_completion(self.f.host.mall,self.f.c.role,lambda *a,**kw:None,0x1d6d,claim)
  self.assertNotEqual(struct.unpack_from('>i',rejected[0],16)[0],0)
  for flow in range(9000,19000):
   raw=self.raw(flow);token=self.f.host.tx.token('pet_propagate',raw)
   expected=rules.quote_breed(self.rt.state['owned'],self.male['rid'],self.female['rid'],now=int(self.f.clock()),self_propagation=True,
     free_bag_slots=2,silver_balance=5000,token=token,actor=ACTOR)
   if len(expected['outputs'])==2 and any(r['new_child']for r in expected['provenance']['children']):break
  else:self.fail('deterministic original-weight twins+mutation ticket not found')
  commit=self.f.store._commit;calls=[]
  def fail_settlement(draft):
   calls.append(draft)
   if len(calls)==2:
    with patch('native_inventory_store.atomic_replace',side_effect=OSError('twins settlement disk failure')):
     return commit(draft)
   return commit(draft)
  with patch.object(self.f.store,'_commit',side_effect=fail_settlement):
   failed=self.f.host.handle_request(0x48db,raw)
  self.assertEqual(error(failed),SYS_BUSY)
  self.assertEqual(next(iter(self.state()['tickets'].values()))['status'],'pending')
  self.assertNotIn('781',self.f.store.state.achievements['counters'])
  self.assertNotIn('780',self.f.store.state.achievements['counters'])
  self.assertEqual((len(self.cages()),self.f.store.state.wallets['silver']),(0,5000))
  self.f.store.state=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock).state
  raw=self.raw(20000)
  out=self.f.host.handle_request(0x48db,raw);self.assertEqual(error(out),0)
  self.assertEqual(self.f.store.state.achievements['counters'].get('781',0),1)
  self.assertEqual(self.f.store.state.achievements['counters']['780'],1)
  self.assertEqual(len(self.cages()),2);self.assertEqual(len({i.guid for i in self.cages()}),2)
  self.assertEqual(self.f.store.state.wallets['silver'],4000);self.assertTrue(all(p['propagate_count']==1 for p in self.rt.state['owned'].values()))
  notification=output_packets(out)[0];count=struct.unpack_from('>i',notification,13)[0]
  self.assertEqual(count,2);actual=[dict(zip(('item_id','purity_value'),struct.unpack_from('>ii',notification,17+8*i)))for i in range(count)]
  self.assertEqual(actual,expected['outputs']);self.assertEqual(len(self.rt.state['owned']),2) # Not automatically adopted.
  synced=self.f.sync_achievements()
  self.assertIn(build_requirement_value(781,1),synced)
  refreshed={rid for p in synced if int.from_bytes(p[4:8],'big')==0x1d79
             for rid in struct.unpack_from(f'>{struct.unpack_from(">i",p,12)[0]}I',p,16)}
  self.assertIn(781,refreshed)
  saved=self.f.path.read_bytes()
  self.assertEqual(error(self.f.host.handle_request(0x48db,raw)),0)
  self.assertEqual(error(self.send(self.raw(20001))),ERRORS['XYERR_PET_PROPAGATION_COUNT_LIMIT'])
  self.assertEqual(self.f.path.read_bytes(),saved)
  legacy=copy.deepcopy(self.f.store.state);legacy.achievements['counters'].pop('781')
  self.f.store._commit(legacy)
  cold=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock)
  self.assertNotIn('781',cold.state.achievements['counters'])
  from achievement_catalog import catalog as achievements
  from achievement_progress import Conditions
  self.assertEqual(Conditions(cold.state,self.f.host.role).value(achievements()['requirements']['781']),1)
  self.f.store.state=cold.state
  synced=self.f.sync_achievements()
  self.assertIn(build_requirement_value(781,1),synced)
  refreshed={rid for packet in synced if int.from_bytes(packet[4:8],'big')==0x1d79
             for rid in struct.unpack_from(f'>{struct.unpack_from(">i",packet,12)[0]}I',packet,16)}
  self.assertIn(781,refreshed)
  packets=handle_completion(self.f.host.mall,self.f.c.role,lambda *a,**kw:None,0x1d6d,claim)
  self.assertEqual(struct.unpack_from('>i',packets[0],16)[0],0)
  saved=self.f.path.read_bytes()
  handle_completion(self.f.host.mall,self.f.c.role,lambda *a,**kw:None,0x1d6d,claim)
  self.assertEqual(self.f.path.read_bytes(),saved)
  cold=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock)
  self.assertNotIn('781',cold.state.achievements['counters'])
  self.assertEqual(Conditions(cold.state,self.f.host.role).value(achievements()['requirements']['781']),1)
  self.assertIn(340,completed(cold.state))
 def test_two_ordinary_slots_required_even_when_draw_would_be_single(self):
  p=copy.deepcopy(self.f.store.state);p.items=[NormalItem(30101001,500000+i,1,i,flags=1)for i in range(p.bag_slots-1)];self.f.store._commit(p)
  before=self.f.path.read_bytes();out=self.send();self.assertEqual(error(out),ERRORS['XYERR_PET_PROPAGATION_BAG_LEFT']);self.assertEqual(before,self.f.path.read_bytes());self.assertIsNone(self.state())
 def test_unbound_silver_only_no_combined_wallet_fallback(self):
  p=copy.deepcopy(self.f.store.state);p.wallets.update(silver=999,bound_silver=999999);self.f.store._commit(p)
  before=self.f.path.read_bytes();out=self.send();self.assertEqual(error(out),ERRORS['XYERR_PET_PROPAGATION_MONEY']);self.assertEqual(before,self.f.path.read_bytes());self.assertIsNone(self.state())
 def test_unlearned_selected_core_and_foreign_owner_cannot_authorize(self):
  p=copy.deepcopy(self.before26);p.identity['activities']['pets']=copy.deepcopy(self.rt.state);self.f.store._commit(p)
  before=self.f.path.read_bytes();out=self.send();self.assertEqual(error(out),ERRORS['XYERR_PET_PROPAGATION_LIMITED']);self.assertEqual(before,self.f.path.read_bytes())
  raw=self.raw();raw=raw[:16]+(ACTOR+1).to_bytes(8,'big')+raw[24:];self.assertEqual(self.send(raw),[]);self.assertEqual(before,self.f.path.read_bytes())
 def test_original_age_frozen_time_and_status_bit5_not_guessed_elapsed_age(self):
  p=copy.deepcopy(self.f.store.state)
  for row in p.identity['activities']['pets']['owned'].values():
   lifetime=int(pets.row(row['type_id'])['original']['iLifeTime']);row['birth_time']=int(self.f.clock())-lifetime*8//10;row['frozen_time']=row['birth_time']+lifetime//5;row['status_mask']=0
  self.f.store._commit(p);before=copy.deepcopy(self.f.store.state);out=self.send();self.assertEqual(error(out),0)
  self.f.store.state=before
  for row in self.f.store.state.identity['activities']['pets']['owned'].values():row['status_mask']=32
  self.f.store._commit(self.f.store.state);saved=self.f.path.read_bytes();out=self.send();self.assertEqual(error(out),ERRORS['XYERR_PET_PROPAGATION_ADULT']);self.assertEqual(saved,self.f.path.read_bytes())
 def test_gender_model_counts_ownership_and_child_age_return_original_errors(self):
  before=copy.deepcopy(self.f.store.state)
  tests=[('gender',-135025),('model',-135026),('count',-135027),('age',-135028),('missing',-135009)]
  for kind,code in tests:
   self.f.store.state=copy.deepcopy(before);p=copy.deepcopy(before);owned=p.identity['activities']['pets']['owned'];female=owned[str(self.female['rid'])]
   if kind=='gender':female['gender']=0
   elif kind=='model':
    wrong=self.parent(30108001,1,'wrong-model');wrong['rid']=female['rid'];owned[str(female['rid'])]=wrong
   elif kind=='count':female['propagate_count']=1
   elif kind=='age':female['birth_time']=int(self.f.clock())
   elif kind=='missing':del owned[str(self.female['rid'])];del p.identity['activities']['pets']['origins'][str(self.female['rid'])]
   self.f.store._commit(p);saved=self.f.path.read_bytes();out=self.send();self.assertEqual(error(out),code,kind);self.assertEqual(saved,self.f.path.read_bytes(),kind)
 def test_produced_subtype17_adopts_offspring_pool_and_keeps_purity(self):
  self.assertEqual(error(self.send()),0);item=self.cages()[0]
  raw=request(0x3e80,struct.pack('>BBHBIHHHi',3,2,item.position,0,0,1,0,0,77),8000)
  before=set(self.rt.state['owned']);out=self.rt.handle_request(0x3e80,raw);born=set(self.rt.state['owned'])-before;self.assertEqual(len(born),1)
  child=self.rt.state['owned'][born.pop()];self.assertEqual(child['purity_value'],item.pet_pro['purity_value']);self.assertEqual(child['propagate_count'],0)
  pool=set(pets.row(child['type_id'])['arrays']['mCommSkillArray']);self.assertTrue(all(s['skill_id']in pool for s in child['common_skills']))
  self.assertEqual(len([i for i in self.f.store.state.items if i.guid==item.guid]),0)
 def test_malformed_nonprop_tag_and_dead_player_no_side_effect(self):
  self.assertIsNone(self.propagation.handle_request(0x48db,request(0x48db,b'\1'+bytes(4))))
  self.assertIsNone(self.propagation.handle_request(0x123,self.raw()))
  before=self.f.path.read_bytes()
  for body in(b'\6',b'\6'+bytes(15),b'\6'+bytes(17)):
   self.assertEqual(error(self.send(request(0x48db,body))),-135024);self.assertEqual(before,self.f.path.read_bytes())
  p=copy.deepcopy(self.f.store.state);p.powers[0]=(0,p.powers[0][1]);self.f.store._commit(p);before=self.f.path.read_bytes()
  self.assertEqual(error(self.send()),-135024);self.assertEqual(before,self.f.path.read_bytes())
 def test_typed_ticket_actor_generation_output_tamper_and_no_float(self):
  self.send();state=self.state();validate_state(json.loads(json.dumps(state)),actor=ACTOR)
  with self.assertRaises(ValueError):validate_state(state,actor=ACTOR+1)
  for change in('output','generation','token','time'):
   bad=copy.deepcopy(state);key=next(iter(bad['tickets']));t=bad['tickets'][key]
   if change=='output':t['outputs'][0]['purity_value']+=1
   elif change=='generation':t['parents'][0]['purity_value']+=1
   elif change=='token':t['token']='client'
   elif change=='time':t['completed_at']=float(t['completed_at'])
   with self.assertRaises(ValueError):validate_state(bad)

if __name__=='__main__':unittest.main()
