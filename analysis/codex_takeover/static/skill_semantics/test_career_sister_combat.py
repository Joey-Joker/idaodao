"""Actual paid original DEFAULT + original damage + temporary Store."""
import copy,sys,unittest,random
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import test_career_sister_owner as fxt
import native_career_sister_combat as combat

class SisterCombatTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fxt.SisterOwnerTests.setUpClass();cls.profiles=fxt.SisterOwnerTests.profiles
 start=fxt.SisterOwnerTests.start;proof=fxt.SisterOwnerTests.proof;prepare=fxt.SisterOwnerTests.prepare;commit=fxt.SisterOwnerTests.commit;present=fxt.SisterOwnerTests.present
 def phase(self):
  f,e,s,tx,rx,c=self.present();f.effect.powers[10]=(0,100)
  import native_career_cast_bridge as cast
  real=cast.augment
  def facts(owner,ctrl,context,**kw):return s.augment(real(owner,ctrl,context,**kw))
  with patch.object(cast,'augment',side_effect=facts):f.route(11141018,88)
  found=[]
  for _ in range(15):
   packets=f.skills.poll_replies();found=[p for p in packets if(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.clock.advance(.1)
  self.assertTrue(found,e.last_result);raw=found[0];phase=e.authorize(raw)
  c.update(scope=s.scope,root=phase['root'],flow=phase['flow'],generation=phase['generation'],ordinal=phase['ordinal'],target=f.r.boss['actor'],now=f.clock(),powers={**f.effect.powers,**f.store.state.powers})
  return f,e,s,raw,phase,c
 def test_actual_single_leaf_quote_is_pure_then_same_store_installs_once(self):
  f,e,s,raw,phase,c=self.phase();before=copy.deepcopy((f.store.state,e.state,f.r.boss));rng=f.r.rng.getstate()
  p=combat.prepare(s,raw,c)
  self.assertEqual((f.store.state,e.state,f.r.boss),before);self.assertEqual(f.r.rng.getstate(),rng)
  self.assertEqual(p.quote['caster'],s.ledger()['entity']['actor']);self.assertEqual(p.quote['target'],f.r.boss['actor'])
  self.assertEqual(p.quote['skill_id'],phase['skill']);self.assertGreater(p.quote['damage'],0)
  combat.validate(p);p=combat.bind_store(p,p.base.after_store_state)
  f.store._commit(p.base.after_store_state);out=combat.install_after_store(p,committed_store=f.store.state)
  self.assertEqual(f.r.boss['hp'],tuple(p.quote['new_hp']));self.assertEqual(f.r.rng.getstate(),p.rng_after)
  self.assertEqual(f.store.state.powers[0],before[0].powers[0]);self.assertEqual(out['power_changes'][10][0],10)
  self.assertIsNone(combat.prepare(s,raw,c))
  with self.assertRaises(ValueError):combat.install_after_store(p,committed_store=f.store.state)
 def test_io_failure_keeps_hp_shadow_rng_and_entry_then_retry_same_quote(self):
  f,e,s,raw,phase,c=self.phase();p=combat.prepare(s,raw,c);p=combat.bind_store(p,p.base.after_store_state)
  before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate()
  with patch('native_purchase_store.os.replace',side_effect=OSError('coattack IO')):
   with self.assertRaises(OSError):f.store._commit(p.base.after_store_state)
  self.assertEqual((f.store.state,e.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
  combat.validate(p);f.store._commit(p.base.after_store_state);combat.install_after_store(p,committed_store=f.store.state)
  self.assertEqual(f.r.boss['hp'],tuple(p.quote['new_hp']))
 def test_real_target_cas_and_consumed_phase_reject_without_install(self):
  for mode in('hp','respawn','phase','scene'):
   f,e,s,raw,phase,c=self.phase();p=combat.prepare(s,raw,c)
   if mode=='hp':f.r.boss['hp']=(f.r.boss['hp'][0]-1,f.r.boss['hp'][1])
   elif mode=='respawn':f.r.boss=copy.deepcopy(f.r.boss)
   elif mode=='phase':phase['done']=True
   else:f.c.npcs.scene='b'*32
   with self.assertRaises(ValueError):combat.validate(p)
 def primary(self,f,e,s,phase,c):
  from native_dungeon_damage import quote_attack,POLICY
  from native_career_action_owner import _coefficient
  from native_career_phase_sources import caster
  _,leaf,actual,_,catalog=_coefficient(e,dict(kind='followup_damage',coefficient_from_root=phase['root'],authorized_leaf=phase['skill']),c,phase['root'])
  rng=random.Random();rng.setstate(f.r.rng.getstate())
  player,_,_=caster(e,f.r._player(c['position']),e.stage_row(phase['root'],phase['skill']))
  q=quote_attack(phase['skill'],player,f.r._npc(),policy=POLICY,rng=rng,catalog_data=catalog,resolved_spell=leaf,aggregate_combo=False,now=f.clock())
  return q,rng.getstate()
 def test_original_primary_and_sister_reuse_one_rng_flow_and_same_store_hp(self):
  f,e,s,raw,phase,c=self.phase();q,after=self.primary(f,e,s,phase,c);draft=copy.deepcopy(f.store.state)
  draft.travel['instance']['hp'][str(f.r.boss['actor'])]=list(q['new_hp'])
  p=combat.prepare(s,raw,c,primary_quote=q,store_draft=draft,rng_continuation=after)
  self.assertEqual(p.quote['expected_hp'],q['new_hp']);self.assertEqual(p.quote['expected_dingli'],q['new_dingli'])
  self.assertEqual(p.base.after_store_state.travel['instance']['hp'][str(f.r.boss['actor'])],list(p.quote['new_hp']))
  p=combat.bind_store(p,p.base.after_store_state);f.store._commit(p.base.after_store_state)
  # Main phase may have installed the exact original primary already.
  f.r.boss['hp']=tuple(q['new_hp']);f.r.boss['dingli']=tuple(q['new_dingli'])
  combat.install_after_store(p,committed_store=f.store.state)
  self.assertEqual(f.r.boss['hp'][0],p.original_hp[0]-q['damage']-p.quote['damage'])
  self.assertEqual(f.r.rng.getstate(),p.rng_after)
 def test_changed_staged_primary_or_store_hp_rejected(self):
  f,e,s,raw,phase,c=self.phase();q,after=self.primary(f,e,s,phase,c);draft=copy.deepcopy(f.store.state)
  draft.travel['instance']['hp'][str(f.r.boss['actor'])]=list(q['new_hp'])
  bad=copy.deepcopy(q);bad['expected_hp']=(q['expected_hp'][0]-1,q['expected_hp'][1])
  with self.assertRaises(ValueError):combat.prepare(s,raw,c,primary_quote=bad,store_draft=draft,rng_continuation=after)
  p=combat.prepare(s,raw,c,primary_quote=q,store_draft=draft,rng_continuation=after)
  draft=copy.deepcopy(p.base.after_store_state);draft.travel['instance']['hp'][str(f.r.boss['actor'])][0]+=1
  with self.assertRaises(ValueError):combat.bind_store(p,draft)
 def common(self):
  from native_career_mechanic_dispatch import Builder
  import native_career_action_owner as actions
  f,e,s,raw,phase,c=self.phase();q,after=self.primary(f,e,s,phase,c)
  facts=s.augment(dict(c,damage_source_actor=e.actor));builder=Builder(e.profile,e.state,facts)
  builder.add('before_damage');builder.add('hit',hit=True,damage=q['damage'],killed=q['killed'],target_is_elite=False,drinking_triggered=False)
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=list(q['new_hp'])
  co=combat.prepare(s,raw,dict(facts,powers=dict(builder.powers)),state=builder.state,store_draft=draft,primary_quote=q,rng_continuation=after)
  draft=combat.absorb(co,builder)
  ctx=dict(facts,powers=dict(builder.powers),store_draft=draft,_career_original_rng_after=co.rng_after)
  action=actions.prepare_actions(f.r,e,builder.actions,builder.state,ctx,cooldowns=f.r.cooldowns)
  action=combat.compose_action(co,action)
  return f,e,s,co,action,builder
 def test_same_common_action_owner_installs_parent_and_sister_without_old_namespace_overwrite(self):
  import native_career_action_owner as actions
  f,e,s,co,action,builder=self.common();before=copy.deepcopy((f.store.state,e.state,f.r.boss));rng=f.r.rng.getstate()
  actions.validate(action,cooldowns=f.r.cooldowns);actions.validate_store_draft(action,action.after_store_state)
  with patch('native_purchase_store.os.replace',side_effect=OSError('combined IO')):
   with self.assertRaises(OSError):f.store._commit(action.after_store_state)
  self.assertEqual((f.store.state,e.state,f.r.boss),before);self.assertEqual(f.r.rng.getstate(),rng)
  f.store._commit(action.after_store_state);out=actions.install_after_store(action,cooldowns=f.r.cooldowns,committed_store=f.store.state)
  self.assertEqual(f.r.boss['hp'],tuple(co.quote['new_hp']));self.assertEqual(f.r.rng.getstate(),co.rng_after)
  self.assertEqual(e.state['career_semantics'],builder.state['career_semantics'])
  self.assertEqual(e.state['career_sister_owner'],co.base.state['career_sister_owner'])
  self.assertTrue(out['quotes'][0]['actual_sister_source']);self.assertEqual(out['quotes'][0]['damage_plan']['caster'],s.ledger()['entity']['actor'])
  self.assertIsNone(combat.prepare(s,co.raw,dict(builder.context,powers=builder.powers)))

if __name__=='__main__':unittest.main(verbosity=2)
