"""Real paid multi-stage Entry completion and actual miss,temporary Store."""
from pathlib import Path
from dataclasses import replace
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as audit
import native_career_phase_bridge as bridge
import native_career_sequence_hits as hits


class SequenceHitTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def case(self):
  p=copy.deepcopy(self.profiles[3]);p['_description_semantics_enabled']=True
  f=audit.RouteCase(p);self.addCleanup(f.close);return f,f.skills.entry_skills
 def default(self,f,e):
  for _ in range(8):
   if e.pending:f.clock.advance(max(0,e.pending['next_at']-f.clock())+.001)
   rows=f.skills.poll_replies()
   if any(e.authorize(raw)and e.authorize(raw)['kind']=='default'for raw in rows):return rows
   f.r.accepted(rows)
  self.fail('No actual default phase')
 def test_all_authored_hits_reward50_only_after_last_and_duplicate_no_gain(self):
  f,e=self.case();f.route(13115001,811);self.assertEqual(f.effect.powers[10][0],0)
  first=self.default(f,e);f.r.accepted(first);self.assertEqual(f.effect.powers[10][0],0)
  last=self.default(f,e);f.r.accepted(last);self.assertEqual(f.effect.powers[10][0],50)
  saved=copy.deepcopy((e.state,f.effect.powers,f.r.rng.getstate(),f.store.state))
  f.r.accepted(last);self.assertEqual((e.state,f.effect.powers,f.r.rng.getstate(),f.store.state),saved)
 def test_late_stage_without_settled_first_has_no_full_hit_reward(self):
  f,e=self.case();f.route(13115001,812)
  first=self.default(f,e) # deliberately not delivered to the existing accept owner
  self.assertTrue(first);last=self.default(f,e);f.r.accepted(last)
  self.assertEqual(f.effect.powers[10][0],0)
  ledgers=list(e.state['status'].get('career_sequence_hits',{}).values())
  self.assertTrue(all('1'not in ledger['stages']for ledger in ledgers))
  self.assertTrue(any(v.get('reason')for k,v in f.events if k=='career_entry_phase_committed'))
 def test_actual_miss_does_not_grant_full_hit_resource_reward(self):
  f,e=self.case();f.route(13115001,813);original=bridge.quote_player;plans=[]
  def miss_first(p,owner,skill,caster,target,**kw):
   if p.issued['ordinal']==1:
    caster=replace(caster,stats=replace(caster.stats,hit_rate=0))
    target=replace(target,level=caster.level,stats=replace(target.stats,evasion_rate=1))
   result=original(p,owner,skill,caster,target,**kw);plans.append((p.issued['ordinal'],result));return result
  with patch.object(bridge,'quote_player',side_effect=miss_first):f.drain()
  first=[p for ordinal,p in plans if ordinal==1];later=[p for ordinal,p in plans if ordinal>1]
  self.assertTrue(first);self.assertTrue(all(p['damage']==0 for p in first));self.assertTrue(any(p['damage']>0 for p in later))
  self.assertEqual(f.effect.powers[10][0],0)
 def test_hit_budget_cache_still_detects_mutable_profile_and_sequence_changes(self):
  f,e=self.case();f.route(13115001,814);packets=self.default(f,e)
  phase=next(e.authorize(p)for p in packets if e.authorize(p)and e.authorize(p)['kind']=='default')
  f.r.accepted(packets);context=dict(scope=e.scope)
  with patch.object(hits,'can_damage',wraps=hits.can_damage)as damage:
   hits.record(e,phase,copy.deepcopy(e.state),context,None)
   self.assertEqual(damage.call_count,0)
   row=next(r for r in e.profile['resources']['rows']if r['id']not in phase['career_sequence'].sequence.source_rows)
   row['costMP']=row.get('costMP',0)+1
   hits.record(e,phase,copy.deepcopy(e.state),context,None)
   self.assertEqual(damage.call_count,len(phase['career_sequence'].sequence.plan['stages']))
   phase['career_sequence'].sequence.plan['stages'][0]['row']['words'][24]^=1
   with self.assertRaisesRegex(ValueError,'source binding changed'):
    hits.record(e,phase,copy.deepcopy(e.state),context,None)
 def test_projected_rows_remain_detached_and_follow_nested_source_changes(self):
  f,e=self.case();sid=13115001;first=e.row(sid);second=e.row(sid)
  self.assertEqual(second,first)
  second['selection']['distanceMax']=12345
  self.assertEqual(e.row(sid),first)
  current=next(r for r in e.profile['resources']['rows']if r['id']==sid)
  current['costMP']=current.get('costMP',0)+1
  self.assertEqual(e.row(sid)['costMP'],current['costMP'])
  e.rows[sid]['behaviorID']+=1
  current.pop('behaviorID',None)
  self.assertEqual(e.row(sid)['behaviorID'],e.rows[sid]['behaviorID'])


if __name__=='__main__':unittest.main()
