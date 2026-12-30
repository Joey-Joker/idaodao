"""Real typed original Cast/Entry/ActionOwner/temporary Store and native SYNC1."""
import copy,json,struct,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import route
from native_skill_cooldowns import binding


def sync1(packets,actor):
 out=[]
 for p in packets:
  if len(p)<28 or int.from_bytes(p[4:8],'big')!=0xDA3 or int.from_bytes(p[12:20],'big')!=actor or p[22]!=26:continue
  mask=int.from_bytes(p[23:27],'big');off=28
  for i in range(15):
   if mask&(1<<i):
    pair=struct.unpack_from('>ii',p,off);off+=8
    if i==1:out.append(pair)
 return out


class NeixiProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,career,mp,*,gate=True):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=gate
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  mx=f.effect.powers[1][1];mp=mx if mp=='full'else min(mp,mx)
  f.effect.powers[1]=(mp,mx);proposed=copy.deepcopy(f.store.state);proposed.powers[1]=(mp,mx);f.store._commit(proposed)
  return f,e
 def test_both_paid_roots_restore_exact_deficit_once_sync_and_disk(self):
  for career,root,amount in((1,16111001,240),(3,13106001,120)):
   with self.subTest(career=career):
    f,e=self.ready(career,10);before=f.effect.powers[1];xp=f.effect.powers.get(4)
    with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:packets=route(f,root,930)
    self.assertTrue(e.last_result['accepted'],e.last_result);expected=(min(before[1],before[0]+amount),before[1])
    # 烟霞在同一回复中分别保存付款和首段，只有付款恢复内息。
    self.assertEqual([call.args[0].powers[1] for call in saves.call_args_list],[expected]*(2 if career==1 else 1))
    self.assertEqual(f.effect.powers[1],expected);self.assertEqual(f.store.state.powers[1],expected)
    self.assertEqual(sync1(packets,e.actor),[expected]);self.assertEqual(f.effect.powers.get(4),xp)
    saved=json.loads(f.store.path.read_text(encoding='utf8'));self.assertEqual(tuple(saved['powers']['1']),expected)
    restored=type(f.store)(f.store.path,e.actor,f.store.policies);self.assertEqual(restored.state.powers[1],expected)
    deferred=[a for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())]
    self.assertFalse(any(a.get('kind')=='resource_restore'for a in deferred))
    route(f,root,930);self.assertEqual(f.effect.powers[1],expected)
 def test_full_cap_no_extra_sync_and_no_other_power_substitution(self):
  for career,root in((1,16111001),(3,13106001)):
   with self.subTest(career=career):
    f,e=self.ready(career,'full');before=copy.deepcopy(f.effect.powers);out=route(f,root,931)
    self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[1],before[1]);self.assertEqual(sync1(out,e.actor),[])
    self.assertEqual(f.effect.powers.get(4),before.get(4))
 def test_store_io_restores_nothing_and_same_original_request_retry_is_atomic(self):
  for career,root,amount in((1,16111001,240),(3,13106001,120)):
   with self.subTest(career=career):
    f,e=self.ready(career,10);before=copy.deepcopy((f.store.state,e.state,f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=OSError('Neixi original Cast Store')):out=route(f,root,932)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((f.store.state,e.state,f.effect.powers,f.r.cooldowns),before)
    self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(sync1(out,e.actor),[])
    out=route(f,root,932);self.assertTrue(e.last_result['accepted'],e.last_result)
    expected=(min(before[2][1][1],10+amount),before[2][1][1]);self.assertEqual(sync1(out,e.actor),[expected])
 def test_taibai_other_cooldowns_clear_own_remains_and_gaibang_dingli_unaffected(self):
  f,e=self.ready(1,10);cd=binding(16105001);key=cd['cd_id']if cd else 16105001
  f.r.cooldowns[key]=f.clock()+100;route(f,16111001,933);self.assertTrue(e.last_result['accepted'])
  self.assertLessEqual(f.r.cooldowns[key],f.clock());own=binding(16111001);ownkey=own['cd_id']if own else 16111001
  self.assertGreater(f.r.cooldowns[ownkey],f.clock())
  f,e=self.ready(3,10);old=f.effect.powers.get(3)
  if old is not None:f.effect.powers[3]=(0,old[1])
  route(f,13106001,934);self.assertTrue(e.last_result['accepted'],e.last_result)
  if old is not None:self.assertEqual(f.effect.powers[3],(old[1],old[1]))
 def test_default_gate_does_not_enable_local_restore(self):
  for career,root in((1,16111001),(3,13106001)):
   f,e=self.ready(career,10,gate=False);before=f.effect.powers[1];route(f,root,935)
   self.assertEqual(f.effect.powers[1],before)
 def test_legacy_defaultoff_positive_fee_still_has_one_sync(self):
  f,e=self.ready(5,10,gate=False);next(r for r in e.profile['resources']['rows']if r['id']==17102001)['costMP']=3
  out=route(f,17102001,938);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[1][0],7);self.assertEqual(sync1(out,e.actor),[f.effect.powers[1]])
 def test_power_encoding_failure_is_before_original_store(self):
  f,e=self.ready(1,10);before=copy.deepcopy((f.store.state,e.state,f.effect.powers));disk=f.store.path.read_bytes()
  with patch('native_entry_runtime.build_unit_powers',side_effect=ValueError('Neixi wire encoding')):
   with patch.object(f.store,'_commit',wraps=f.store._commit)as writes:
    try:route(f,16111001,939)
    except ValueError:pass
    self.assertEqual(writes.call_count,0)
  self.assertEqual((f.store.state,e.state,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertFalse(e.last_result['accepted'])
 def test_real_public_both_roots_same_store_single_sync_and_failed_retry(self):
  from static.combat import test_entry_world as public
  public.WorldEntryTests.setUpClass()
  for career,root,amount in((1,16111001,240),(3,13106001,120)):
   with self.subTest(career=career):
    p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
    f=public.WorldEntryTests()
    with patch.object(public.fixture.RuntimeTests,'profile',p):f.setUp()
    self.addCleanup(f.doCleanups);e=f.skills.entry_skills;store=f.w.store
    f.c.npcs.scene='a'*32;f.w.scene_loaded(10011);f.w.poll_replies();f.f.terrain.complete();f.w.poll_replies()
    mx=f.effect.powers[1][1];f.effect.powers[1]=(10,mx);draft=copy.deepcopy(store.state);draft.powers[1]=(10,mx);store._commit(draft)
    before=copy.deepcopy((store.state,e.state,f.effect.powers,f.w.state));disk=store.path.read_bytes()
    with patch('native_entry_world.build_unit_powers',side_effect=ValueError('public Neixi wire encoding')):
     with patch.object(store,'_commit',wraps=store._commit)as writes:
      try:f.route(root,937)
      except ValueError:pass
      self.assertEqual(writes.call_count,0)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((store.state,e.state,f.effect.powers,f.w.state),before)
    self.assertEqual(store.path.read_bytes(),disk)
    with patch.object(store,'_commit',side_effect=OSError('public Neixi cast')):packets=f.route(root,936)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((store.state,e.state,f.effect.powers,f.w.state),before)
    self.assertEqual(store.path.read_bytes(),disk);self.assertEqual(sync1(packets,e.actor),[])
    with patch.object(store,'_commit',wraps=store._commit)as writes:packets=f.route(root,936)
    self.assertTrue(e.last_result['accepted'],e.last_result);expected=(min(mx,10+amount),mx)
    self.assertEqual([call.args[0].powers[1] for call in writes.call_args_list],[expected]*(2 if career==1 else 1))
    self.assertEqual(f.effect.powers[1],expected);self.assertEqual(store.state.powers[1],expected);self.assertEqual(sync1(packets,e.actor),[expected])


if __name__=='__main__':unittest.main()
