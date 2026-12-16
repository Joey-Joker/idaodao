"""Unactivated local candidate; true original learning/quotes, no live game."""
from pathlib import Path
from functools import lru_cache
from types import SimpleNamespace as NS
import copy,json,sys,tempfile,struct,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import identity_music_local_gain as gain
import identity_music as music
import identity_performance as performance
import identity_tools
from identity_core import initial_core,quote
from identity_catalog import IdentityCatalog,LEVEL_ENUM
ACTOR=281475032260659
def token(n):return 'id_'+f'{n:064x}'

@lru_cache(maxsize=64)
def learned_core(song_id,grade=0):
 cfg=gain.SONGS[song_id];iid=cfg['identity'];gender='SEX_FEMALE'if iid==1 else'SEX_MALE'
 c=IdentityCatalog();role=dict(level=130,gender=gender);core=initial_core(130,gender,1000,c)
 core=quote(role,core,dict(action='change',identity_id=iid,identity_index=1),1000,c)['progress']
 core['talent_exp']['exp']=2**31-1 # Test earned budget; every node still follows the real paid quote.
 visiting=set()
 def have(tid):return next((n['talent_level']for n in core['identities'][0]['talents']if n['talent_id']==tid),0)
 def learn(tid,level):
  nonlocal core
  if have(tid)>=level:return
  key=(tid,level)
  if key in visiting:raise AssertionError('original test learning graph cycle')
  visiting.add(key)
  for rank in range(have(tid)+1,level+1):
   row=c.talent(iid,tid,rank);needed=LEVEL_ENUM[row['enIdentityLevel']]
   while c.level_for_talents(iid,{n['talent_id']:n['talent_level']for n in core['identities'][0]['talents']})<needed:
    stage=c.level_for_talents(iid,{n['talent_id']:n['talent_level']for n in core['identities'][0]['talents']})
    upgrade=c.levels[(iid,stage)]
    for i in range(1,5):
     up=int(upgrade.get('iUpgradeTalentID'+str(i),0));lvl=int(upgrade.get('iUpgradeTalentLevel'+str(i),0))
     if up:learn(up,lvl)
   needs=[(int(row.get('iPreTalentID'+str(i),0)),int(row.get('iPreTalentLevel'+str(i),0)))for i in range(1,5)]
   needs=[v for v in needs if v[0]]
   if needs and not any(have(t)>=r for t,r in needs):learn(*needs[0])
   core=quote(role,core,dict(action='learn',identity_id=iid,talent_id=tid,talent_level=rank),1000,c)['progress']
  visiting.remove(key)
 learn(1 if iid==1 else 11,1)
 song_node={1:11,7:12,9:12}[song_id];learn(song_node,1)
 if grade:learn(cfg['talent'],grade)
 return core

def context(song_id=7,grade=0):
 core=copy.deepcopy(learned_core(song_id,grade));tid=4023001 if gain.SONGS[song_id]['identity']==1 else 4024001
 return dict(actor=ACTOR,scene='owned-music-scene',dead=False,core=core,party_members=[ACTOR],
  tool=dict(container=7,position=3,template_id=tid,guid='1234',actions=identity_tools.row(tid)['equipment']['characteristics']))

def running(song_id=7,grade=0,serial=1,start_ms=1000000):
 ctx=context(song_id,grade);rows=performance.owned_music(ctx['core'],[])['rows'];masks=music.prelude_masks(performance.original_song(song_id))
 command=dict(action='music_prelude',count=len(masks),inputs=masks+bytes(16-len(masks)))
 start=music.quote_start(ctx,rows,command,start_ms//1000);producer=gain.CompletionProducer()
 producer.begin(ctx,start,command,start_receipt=token(serial),started_monotonic_ms=start_ms)
 identity=dict(core=ctx['core'],activities=dict(music=copy.deepcopy(start['rows_after'])),
  history={token(serial):dict(operation='music_start',command=gain._command(command),response=[p.hex()for p in start['packets']])})
 return ctx,start,producer,identity

def completed(song_id=7,grade=0,serial=1,start_ms=1000000):
 ctx,start,producer,identity=running(song_id,grade,serial,start_ms)
 end=start_ms+start['duration_sec']*1000
 q=music.quote_complete(ctx,identity['activities']['music'],start,end//1000,start['duration_sec'])
 proof=producer.complete(ctx,identity,q,completion_receipt=token(serial+10000),now_ms=end,monotonic_ms=end)
 return proof,producer,end

class Tests(unittest.TestCase):
 def test_all_original_strengthening_levels_are_frozen_explicit_actual_ids(self):
  for song,cfg in gain.SONGS.items():
   for grade,bid in enumerate(cfg['ids']):
    proof,producer,end=completed(song,grade,serial=song*100+grade)
    q=gain.quote_gain({},proof,duration_ms=600000,now_ms=end,instance_id=grade+1)
    event=q['added_leases'][0]
    self.assertEqual(event['buff_id'],bid);self.assertEqual(event['strengthening_level'],grade)
    self.assertEqual(event['effect_level'],grade+1);self.assertEqual(event['expires_at_ms'],end+600000)
    self.assertFalse(q['official_ttl_recovered']);self.assertTrue(q['candidate_only'])
    self.assertEqual(q['packets'],[]);self.assertEqual(q['grants'],[]);self.assertEqual(q['power_delta'],{})
 def test_no_default_duration_client_completion_or_unlearned_score(self):
  proof,_,end=completed()
  with self.assertRaises(TypeError):gain.quote_gain({},proof,now_ms=end,instance_id=1)
  for bad in(None,0,10000,True,600000.0,1800001):
   with self.assertRaises(ValueError):gain.quote_gain({},proof,duration_ms=bad,now_ms=end,instance_id=1)
  with self.assertRaises(ValueError):gain.quote_gain({},dict(song_id=7,completed=True),duration_ms=600000,now_ms=end,instance_id=1)
  ctx=context();ctx['core']['identities'][0]['talents']=[]
  with self.assertRaises(ValueError):gain._grade(ctx['core'],7)
  with self.assertRaises(ValueError):gain._grade(context()['core'],6)
 def test_real_duration_start_receipt_and_current_score_ownership_required(self):
  ctx,start,p,identity=running()
  with self.assertRaises(ValueError):
   p.complete(ctx,identity,{},completion_receipt=token(9),now_ms=1009999,monotonic_ms=1009999)
  end=1010000;q=music.quote_complete(ctx,identity['activities']['music'],start,1010,10)
  bad=copy.deepcopy(identity);bad['history']={}
  with self.assertRaisesRegex(ValueError,'durable'):p.complete(ctx,bad,q,completion_receipt=token(9),now_ms=end,monotonic_ms=end)
  lost=copy.deepcopy(ctx);lost['core']['identities'][0]['talents']=[];bad=copy.deepcopy(identity);bad['core']=lost['core']
  with self.assertRaises(ValueError):p.complete(lost,bad,q,completion_receipt=token(9),now_ms=end,monotonic_ms=end)
 def test_upgrade_during_performance_does_not_retroactively_grant_high_rank(self):
  ctx,start,p,identity=running(7,0)
  newer=context(7,7);ctx['core']=newer['core'];identity['core']=newer['core']
  q=music.quote_complete(ctx,identity['activities']['music'],start,1010,10)
  proof=p.complete(ctx,identity,q,completion_receipt=token(999),now_ms=1010000,monotonic_ms=1010000)
  out=gain.quote_gain({},proof,duration_ms=1800000,now_ms=1010000,instance_id=1)
  self.assertEqual(out['added_leases'][0]['buff_id'],340022)
  self.assertEqual(out['added_leases'][0]['strengthening_level'],0)
 def test_absolute_deadline_reload_offline_expiry_and_old_receipt_no_refresh(self):
  proof,p,end=completed();q=gain.quote_gain({},proof,duration_ms=600000,now_ms=end,instance_id=1);state=q['state_after'];p.acknowledge(proof)
  restored=json.loads(json.dumps(state));resume=gain.for_scene(restored,actor=ACTOR,scene='next-login-scene',now_ms=end+300000)
  self.assertEqual(list(resume['remaining_ms'].values()),[300000]);self.assertEqual(resume['state_after'],state)
  replay=gain.quote_gain(restored,proof,duration_ms=1800000,now_ms=end+300000,instance_id=99)
  self.assertTrue(replay['replayed']);self.assertEqual(replay['state_after'],state)
  expired=gain.advance(state,actor=ACTOR,now_ms=end+600001)['state_after'];self.assertEqual(expired['leases'],{})
  replay=gain.quote_gain(expired,proof,duration_ms=1800000,now_ms=end+600002,instance_id=99)
  self.assertEqual(replay['state_after']['leases'],{});self.assertEqual(replay['added_leases'],[])
 def test_same_group_replace_water_battle_exclusive_hp_can_coexist(self):
  hp,_,now=completed(1,0,1);state=gain.quote_gain({},hp,duration_ms=600000,now_ms=now,instance_id=1)['state_after']
  water,_,now=completed(7,7,2,now+1000);state=gain.quote_gain(state,water,duration_ms=1800000,now_ms=now,instance_id=2)['state_after']
  self.assertEqual(set(state['leases']),{'340016','340022'})
  battle,_,now=completed(9,4,3,now+1000);q=gain.quote_gain(state,battle,duration_ms=600000,now_ms=now,instance_id=3);state=q['state_after']
  self.assertEqual(set(state['leases']),{'340016','340023'});self.assertEqual(q['removed_leases'][0]['buff_id'],340165)
  lower,_,now=completed(9,0,4,now+1000);q=gain.quote_gain(state,lower,duration_ms=600000,now_ms=now,instance_id=4)
  self.assertEqual(q['added_leases'][0]['buff_id'],340023);self.assertEqual(q['removed_leases'][0]['buff_id'],340050)
 def test_cancellation_future_clock_or_older_unused_completion_cannot_revive(self):
  proof,p,end=completed();p.cancel()
  with self.assertRaises(ValueError):gain.quote_gain({},proof,duration_ms=600000,now_ms=end,instance_id=1)
  first,_,old=completed(7,0,1);new,_,now=completed(7,0,2,old+1000)
  state=gain.quote_gain({},new,duration_ms=600000,now_ms=now,instance_id=1)['state_after']
  q=gain.quote_gain(state,first,duration_ms=1800000,now_ms=now,instance_id=2)
  self.assertEqual(q['added_leases'],[]);self.assertEqual(q['state_after']['leases'],state['leases'])
  changed=gain.advance(state,actor=ACTOR,now_ms=now-1);self.assertTrue(changed['clock_reversed']);self.assertEqual(changed['state_after']['leases'],{})
 def test_producer_retries_keep_first_completion_time_and_no_health_restore(self):
  ctx,start,p,identity=running(1,0);q=music.quote_complete(ctx,identity['activities']['music'],start,1010,10)
  a=p.complete(ctx,identity,q,completion_receipt=token(99),now_ms=1010000,monotonic_ms=1010000)
  b=p.complete(ctx,identity,q,completion_receipt=token(99),now_ms=1015000,monotonic_ms=1015000)
  self.assertIs(a,b);self.assertEqual(a.completed_at_ms,1010000)
  plan=gain.quote_gain({},b,duration_ms=600000,now_ms=1015000,instance_id=1)
  scene=gain.for_scene(plan['state_after'],actor=ACTOR,scene='current',now_ms=1015000)
  self.assertEqual(scene['sources'][0]['fight'][0],700);self.assertEqual(scene['power_delta'],{})
  self.assertEqual(list(scene['remaining_ms'].values()),[595000])
 def test_state_canonical_role_deadline_and_orphan_tampering(self):
  proof,_,end=completed();state=gain.quote_gain({},proof,duration_ms=600000,now_ms=end,instance_id=1)['state_after']
  from cultivation_state import validate_json
  validate_json(state);self.assertEqual(gain.validate_state(json.loads(json.dumps(state)),actor=ACTOR),state)
  with self.assertRaises(ValueError):gain.validate_state(state,actor=ACTOR+1)
  bad=copy.deepcopy(state);next(iter(bad['completed'].values()))['expires_at_ms']+=1
  with self.assertRaises(ValueError):gain.validate_state(bad,actor=ACTOR)
  bad=copy.deepcopy(state);bad['leases']['340016']=token(999)
  with self.assertRaises(ValueError):gain.validate_state(bad,actor=ACTOR)
  bad=copy.deepcopy(state);bad['last_wall_ms']-=1
  with self.assertRaises(ValueError):gain.validate_state(bad,actor=ACTOR)

 def test_same_completion_receipt_cannot_be_reused_for_a_new_start(self):
  proof,_,end=completed();state=gain.quote_gain({},proof,duration_ms=600000,now_ms=end,instance_id=1)['state_after']
  ctx,start,p,identity=running(7,0,serial=2,start_ms=end+1000);now=end+11000
  q=music.quote_complete(ctx,identity['activities']['music'],start,now//1000,10)
  other=p.complete(ctx,identity,q,completion_receipt=proof.completion_receipt,now_ms=now,monotonic_ms=now)
  with self.assertRaisesRegex(ValueError,'collides'):gain.quote_gain(state,other,duration_ms=600000,now_ms=now,instance_id=2)

if __name__=='__main__':unittest.main()
