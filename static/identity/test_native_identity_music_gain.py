"""Approved10min production adapter on real temporary store/profile sources.

No real role/process/UI. The profile preflight is the real compose_profile and
clamped_powers path, not a fabricated Buff icon or a fake stat increment.
"""
import copy,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_identity import Identity
from native_identity_music import Music,GAIN_KEY,GAIN_DURATION_MS
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from native_items import EquipmentItem,response,build_update
from career_profiles import load_profiles
from native_growth_profile import compose_profile
from progression_state import clamped_powers
from build_full_attr_cache_probe import build_cache_sync
from static.identity.test_native_identity_contracts import Clock
from static.identity.test_identity_music_local_gain import ACTOR,learned_core
import identity_music as rules
import identity_music_local_gain as gain
import identity_performance as performance
from static.protocol.buff_codec_oracle import decode_remove

def request(mid,body,flow=1):return struct.pack('>IIQQI',28+len(body),mid,flow,ACTOR,mid)+body
def mids(packets):return [int.from_bytes(p[4:8],'big')for p in packets]
def buffs(packets,mid=0x161):
 out=[]
 for p in packets:
  if int.from_bytes(p[4:8],'big')!=mid:continue
  target,count=struct.unpack_from('>Qi',p,12)
  assert target==ACTOR and count==1
  if mid==0x161:
   bid,source,instance,flag,remaining,stack,typ,param=struct.unpack_from('>IQIBIHBB',p,24)
   out.append(dict(buff_id=bid,source=source,instance=instance,remaining_ms=remaining))
  else:
   out.extend(dict(buff_id=row['buff_id'],instance=row['instance']) for row in decode_remove(p)['records'])
 return out

class GainTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.policies=MallCatalog().policies;cls.base=load_profiles(130)[5]
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)/'role.json';self.clock=Clock()
  self.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
  mall=NS(actor=ACTOR,store=self.store,_restore=lambda:None,money=lambda:response(99,bytes(4)))
  mall.snapshot_packets=lambda:[build_update(self.store.state.items)]
  self.c=NS(active=[NS(),NS(),mall],role=dict(career=5,level=130,model='00000000'),session_nonce='approved-music-gain',scene_ready=True,npcs=NS(scene='owned-scene'))
  self.prepared=[];self.synced=[];self.events=[]
  def prepare(state,*,now_ms):
   profile=compose_profile(self.base,state,music_now_ms=now_ms)
   powers=clamped_powers(self.store.state.powers,profile);self.prepared.append((now_ms,copy.deepcopy(profile),copy.deepcopy(powers)))
   return profile,powers
  def sync(profile):self.synced.append(copy.deepcopy(profile));return [build_cache_sync(profile.get('primary_cache',profile['primary']),profile['fight'])]
  self.c.prepare_music_profile=prepare;self.c.sync_shenbing_profile=sync
  self.h=Identity(self.c,lambda e,**k:self.events.append((e,k)),clock=self.clock)
  self.adapter=Music(self.h,monotonic=self.clock);self.flow=1;self.install(7,0)
 def install(self,song,grade=0):
  self.song=song;self.c.role['model']='00000001'if gain.SONGS[song]['identity']==1 else'00000000'
  p=copy.deepcopy(self.store.state);p.identity['core']=copy.deepcopy(learned_core(song,grade))
  p.identity['activities']['music']=performance.owned_music(p.identity['core'],p.identity['activities']['music'])['rows']
  p.equipped=[i for i in p.equipped if(i.container,i.position)!=(7,3)]
  tid=4023001 if gain.SONGS[song]['identity']==1 else 4024001
  p.equipped.append(EquipmentItem(tid,1234,3,self.policies[tid].durability,container=7))
  profile=compose_profile(self.base,p,music_now_ms=int(self.clock()*1000));p.powers={0:(123,profile['powers'][0]),1:(17,profile['powers'][1])}
  self.store._commit(p);self.flow+=1;self.adapter.handle_request(0x4fa7,request(0x4fa7,b'\1',self.flow))
 def play(self):
  masks=rules.prelude_masks(performance.original_song(self.song));self.flow+=1
  self.last=request(0x4fa9,b'\0'+bytes((len(masks),))+masks+bytes(16-len(masks)),self.flow)
  out=self.adapter.handle_request(0x4fa9,self.last);self.assertIsNotNone(self.adapter.active)
  return out
 def finish(self):self.clock.now+=10;return self.adapter.poll_replies()
 def state(self):return self.h.state['activities'].get(GAIN_KEY,{})
 def prof(self):return next(r['proficiency']for r in self.h.state['activities']['music']if r['id']==self.song)
 def test_real_full_duration_receipt_profile_and_original_strength_no_heal(self):
  self.install(1,2);before=compose_profile(self.base,self.store.state,music_now_ms=1000000);powers=copy.deepcopy(self.store.state.powers)
  out=self.play();self.assertNotIn(0x161,mids(out));self.clock.now+=9.999
  self.assertNotIn(0x161,mids(self.adapter.poll_replies()));self.assertEqual(self.prof(),0)
  self.clock.now+=.001;out=self.adapter.poll_replies();added=buffs(out)
  self.assertEqual(added[0]['buff_id'],340030);self.assertEqual(added[0]['remaining_ms'],600000)
  self.assertTrue(0x6D000000<=added[0]['instance']<=0x6DFFFFFF);self.assertEqual(self.prof(),100)
  self.assertEqual(self.synced[-1]['fight'][0],before['fight'][0]+1100)
  self.assertEqual(self.store.state.powers[0][0],powers[0][0]);self.assertEqual(self.store.state.powers[1][0],powers[1][0])
  self.assertEqual(self.prepared[-1][0],1010000);self.assertEqual(self.state()['completed'][next(iter(self.state()['leases'].values()))]['completed_at_ms'],1010000)
  history=self.h.state['history'][self.h.tx.token('music_complete',self.last)]
  self.assertNotIn(0x161,mids([bytes.fromhex(p)for p in history['response']]))
 def test_io_failure_prof_source_icon_atomic_and_retry_keeps_first_deadline(self):
  self.play();self.clock.now+=10;old=self.path.read_bytes();powers=copy.deepcopy(self.store.state.powers)
  with patch.object(self.store,'_commit',side_effect=OSError('temp disk failure')):out=self.adapter.poll_replies()
  self.assertEqual(out,[]);self.assertEqual(self.path.read_bytes(),old);self.assertEqual(self.prof(),0);self.assertEqual(self.state(),{})
  self.assertEqual(self.store.state.powers,powers);self.assertEqual(self.synced,[]);self.assertIsNotNone(self.adapter.active)
  self.clock.now+=5;out=self.adapter.poll_replies();self.assertEqual(buffs(out)[0]['remaining_ms'],595000);self.assertEqual(self.prof(),100)
  deadline=next(iter(self.state()['completed'].values()))['expires_at_ms'];self.assertEqual(deadline,1610000)
  saved=self.path.read_bytes();self.adapter.handle_request(0x4fa9,self.last);self.adapter.poll_replies()
  self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(next(iter(self.state()['completed'].values()))['expires_at_ms'],deadline)
 def test_upgrade_during_actual_play_freezes_start_grade(self):
  self.play();p=copy.deepcopy(self.store.state);p.identity['core']=copy.deepcopy(learned_core(7,7));self.store._commit(p)
  out=self.finish();self.assertEqual(buffs(out)[0]['buff_id'],340022)
  event=next(iter(self.state()['completed'].values()));self.assertEqual(event['strengthening_level'],0)
 def test_same_group_lower_replaces_water_battle_excludes_hp_coexists(self):
  self.install(7,7);self.play();a=buffs(self.finish())[0];self.assertEqual(a['buff_id'],340165)
  self.install(7,0);self.play();out=self.finish();b=buffs(out)[0];self.assertEqual(b['buff_id'],340022)
  self.assertEqual(buffs(out,0x162),[dict(buff_id=a['buff_id'],instance=a['instance'])]);self.assertNotEqual(a['instance'],b['instance'])
  self.install(1,0);self.play();out=self.finish();hp=buffs(out)[0];self.assertEqual(set(self.state()['leases']),{'340016','340022'})
  self.install(9,4);self.play();out=self.finish();self.assertEqual(buffs(out)[0]['buff_id'],340050)
  self.assertEqual(buffs(out,0x162),[dict(buff_id=b['buff_id'],instance=b['instance'])]);self.assertEqual(set(self.state()['leases']),{'340016','340023'})
  self.assertIn((hp['buff_id'],hp['instance']),self.adapter._gain_presented)
 def test_close_relogin_keeps_role_deadline_replays_only_remaining_no_heal(self):
  self.play();self.finish();deadline=next(iter(self.state()['completed'].values()))['expires_at_ms'];powers=copy.deepcopy(self.store.state.powers)
  self.assertEqual(self.adapter.close(),[]);self.assertTrue(self.state()['leases']);self.assertEqual(self.adapter._gain_presented,{})
  self.clock.now+=300;reload=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock);self.store.state=reload.state
  # Same adapter survives real Coordinator.transfer_scene(close->initial).
  self.c.npcs.scene='relogin-map';out=self.adapter.initial()
  self.assertEqual(buffs(out)[0]['remaining_ms'],300000);self.assertEqual(next(iter(self.state()['completed'].values()))['expires_at_ms'],deadline)
  self.assertEqual(self.store.state.powers[0][0],powers[0][0]);self.assertEqual(self.store.state.powers[1][0],powers[1][0])
  saved=self.path.read_bytes();self.assertEqual(self.adapter.initial(),[]);self.assertEqual(saved,self.path.read_bytes())
  self.clock.now+=301;out=self.adapter.poll_replies();self.assertEqual(len(buffs(out,0x162)),1);self.assertEqual(self.state()['leases'],{})
  self.assertEqual(self.store.state.powers[0][0],powers[0][0]);self.assertEqual(self.store.state.powers[1][0],powers[1][0])
  saved=self.path.read_bytes();self.assertEqual(self.adapter.poll_replies(),[]);self.assertEqual(saved,self.path.read_bytes())
 def test_expired_while_offline_never_adds_and_expiry_failure_no_premature_remove(self):
  self.install(1,0);self.play();out=self.finish();power=copy.deepcopy(self.store.state.powers);self.clock.now+=601
  with patch.object(self.store,'_commit',side_effect=OSError('temp expiry disk failure')):self.assertEqual(self.adapter.poll_replies(),[])
  self.assertTrue(self.state()['leases']);self.assertEqual(self.store.state.powers,power)
  self.adapter=Music(self.h,monotonic=self.clock);out=self.adapter.initial()
  self.assertEqual(buffs(out),[]);self.assertEqual(len(buffs(out,0x162)),1);self.assertEqual(self.state()['leases'],{})
  self.assertEqual(self.store.state.powers[0][0],123)
  self.assertEqual(self.store.state.powers[0][1],power[0][1]-700)
 def test_cancel_real_performance_no_new_award_keep_already_committed_lease(self):
  self.play();self.finish();before=copy.deepcopy(self.state());self.play();self.clock.now+=5
  out=self.adapter.handle_request(0x4faf,request(0x4faf,b'\0',99));self.assertNotIn(0x162,mids(out));self.clock.now+=10
  self.assertNotIn(0x161,mids(self.adapter.poll_replies()));self.assertEqual(self.prof(),100);self.assertEqual(self.state(),before)
  for mode in('dead','scene','tool'):
   self.flow+=1;self.adapter.handle_request(0x4fa7,request(0x4fa7,b'\1',self.flow));self.play();saved=copy.deepcopy(self.store.state)
   if mode=='dead':self.store.state.powers[0]=(0,self.store.state.powers[0][1])
   elif mode=='scene':self.c.npcs.scene='changed'
   else:self.store.state.equipped=[]
   self.clock.now+=10;out=self.adapter.poll_replies();self.assertNotIn(0x161,mids(out));self.assertEqual(self.prof(),100)
   self.assertEqual(self.state(),before);self.store.state=saved;self.c.npcs.scene='owned-scene'
 def test_missing_authoritative_profile_never_emits_fake_gain_or_awards_prof(self):
  self.play();self.clock.now+=10;before=self.path.read_bytes();del self.c.prepare_music_profile
  out=self.adapter.poll_replies();self.assertNotIn(0x161,mids(out));self.assertEqual(self.prof(),0);self.assertEqual(self.state(),{})
  self.assertEqual(before,self.path.read_bytes());self.assertIsNone(self.adapter.active)
 def test_real_host_dispatches_original_request_to_gain_adapter(self):
  self.h.music=self.adapter;self.install(1,0)
  masks=rules.prelude_masks(performance.original_song(1));self.flow+=1
  raw=request(0x4fa9,b'\0'+bytes((len(masks),))+masks+bytes(16-len(masks)),self.flow)
  out=self.h.handle_request(0x4fa9,raw);self.assertEqual(mids(out)[:3],[0x4fb3,0x4faa,0x4fac])
  self.assertNotIn(0x161,mids(out));self.clock.now+=10;out=self.h.music.poll_replies()
  self.assertEqual(buffs(out)[0]['buff_id'],340016);self.assertEqual(buffs(out)[0]['remaining_ms'],600000)
 def test_initial_presents_saved_lease_without_write_or_ttl_refresh(self):
  self.play();self.finish();self.clock.now+=300;old=self.path.read_bytes();before=copy.deepcopy(self.store.state)
  lease=copy.deepcopy(self.state());row=next(iter(lease['completed'].values()));self.adapter=Music(self.h,monotonic=self.clock)
  with patch.object(self.store,'_commit',side_effect=AssertionError('login presentation must not write'))as commit, \
       patch.object(self.store,'assert_current_save',wraps=self.store.assert_current_save)as check:
   out=self.adapter.initial();self.assertEqual(mids(out),[0x161]);self.assertEqual(buffs(out)[0]['remaining_ms'],300000)
   self.assertEqual(self.adapter._gain_presented,{(row['buff_id'],row['instance_id']):row})
   self.assertEqual(self.path.read_bytes(),old);self.assertEqual(self.state(),lease)
   self.clock.now+=5;self.assertEqual(self.adapter.close(),[]);out=self.adapter.initial()
   self.assertEqual(mids(out),[0x161]);self.assertEqual(buffs(out)[0]['remaining_ms'],295000)
   self.assertEqual(self.adapter._gain_presented,{(row['buff_id'],row['instance_id']):row})
  commit.assert_not_called();self.assertEqual(check.call_count,2)
  self.assertEqual(self.store.state,before);self.assertEqual(self.state(),lease);self.assertEqual(self.path.read_bytes(),old)

if __name__=='__main__':unittest.main()
