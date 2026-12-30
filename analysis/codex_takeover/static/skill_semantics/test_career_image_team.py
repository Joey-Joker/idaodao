"""真实双socket、已付款镜像和源方Store；队友只接实体视图。"""
import copy,socket,threading,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from static.skill_semantics.test_career_team_effects import TeamEffectTests
from static.skill_semantics.test_career_image_owner import ImageOwnerTests
from static.skill_semantics.test_career_image_damage import ImageDamageTests
from native_entry_runtime import _snapshot
from native_local_server import wire
import native_career_image_runtime as images
import native_career_image_team as team_images
from native_career_image_owner import POLICY


class ImageTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  TeamEffectTests.setUpClass();cls.profiles=load_profiles(200)
 def peer(self,*args,**kwargs):
  original=socket.socketpair;created=[]
  def pair(*a,**kw):
   value=original(*a,**kw);created.append(value);return value
  with patch.object(socket,'socketpair',side_effect=pair):value=TeamEffectTests.peer(self,*args,**kwargs)
  self.sockets[value[2].actor]=created[-1];created[-1][1].settimeout(.05)
  return value
 def ready(self,*,fusion=False,active=True,failed=False):
  self.sockets={};TeamEffectTests.ready(self,source_career=9,career=1)
  f,w,e=self.source;f.c.role.update(career=9,model='00000000');root=20013001
  if fusion:
   from native_fusion import quote
   from native_career_description_gate import project
   p=quote(dict(actor_id=e.actor,career=9,level=200),project(self.profiles[9]),{},dict(action='merge',serial=10,op=0))['prepared_profile']
   f.c.profile=p;f.skills.update_profile(p);root=20013011
  for pf,pw,pe in(self.source,self.target):
   x,y,z,l=pw.boss['physical'];pf.f.terrain.point=(x-100,y,z,l);pw.c.team.refresh_effects()
  context=_snapshot(w,dict(spell=0,observe_only=True))
  self.owner=images.attach(w,e,w.c.connection,context,local_mapping_policy=POLICY)
  self.context=context
  p,_,_=ImageOwnerTests.route(self,f,e,self.owner,root,fail=failed)
  if failed:self.assertFalse(e.last_result['accepted']);w.c.team.refresh_effects();return
  self.assertTrue(e.last_result['accepted'],e.last_result);self.ground=p
  w.c.team.refresh_effects()
  if active:self.activate()
 def activate(self):
  f,w,e=self.source;ImageOwnerTests.answer(self,f,self.ground)
  out=ImageOwnerTests.settle(self,f,e,images.next_prepare(w,e))
  packet=out['packets'][0];self.owner.send_packet(w.c.connection,packet)
  self.assertEqual(self.sockets[e.actor][1].recv(8192),wire(packet))
  ImageOwnerTests.settle(self,f,e,images.next_prepare(w,e));w.c.team.refresh_effects()
 def packets(self):return self.target[1].c.team.poll_replies()
 def deliver(self,packets=None):
  c=self.target[1].c;rx=self.sockets[self.target[2].actor][1];out=[]
  for p in self.packets()if packets is None else packets:
   if team_images.send_owned_response(c,c.connection,p):
    out.append(p);self.assertEqual(rx.recv(8192),wire(p))
  return out
 def test_actual_source_only_published_after_original_transport_ack(self):
  self.ready(active=False)
  self.assertFalse(self.packets());self.activate()
  before=copy.deepcopy((self.source[1].boss,self.target[1].boss))
  packets=self.packets();self.assertEqual([p[22]for p in packets],[9,26])
  actor=self.owner.augment(self.context)['image']['actor']
  self.assertEqual(int.from_bytes(packets[0][24:32],'big'),actor)
  self.assertEqual(int.from_bytes(packets[0][32:40],'big'),self.source[2].actor)
  c=self.target[1].c;delivery=getattr(c,team_images.ATTR)
  self.assertFalse(delivery.delivered);self.deliver(packets);self.assertEqual(len(delivery.delivered),1)
  self.assertEqual(next(iter(delivery.delivered.values()))['hp'],self.source[1].boss['hp'])
  self.assertEqual((self.source[1].boss,self.target[1].boss),before);self.assertEqual(self.packets(),[])
 def test_actual_fusion_source_and_full_peer_scope_are_retained(self):
  self.ready(fusion=True);self.deliver();delivery=getattr(self.target[1].c,team_images.ATTR)
  row=next(iter(delivery.delivered.values()))['offer']
  self.assertEqual(row['source_root'],20013011);self.assertEqual(row['source_scope'],self.owner.scope)
  self.assertNotEqual(row['source_scope'][2],self.target[1].c.npcs.scene)
  self.assertEqual(row['subject_identity'],id(self.source[1].boss))
  self.assertNotEqual(row['subject_identity'],id(self.target[1].boss))
 def test_source_store_failure_has_no_peer_offer_or_frame(self):
  self.ready(failed=True);self.assertFalse(self.packets())
  peer=self.target[1].c.team.registry.combat_peers(self.target[1].c.team.lease)[0]
  self.assertNotIn(team_images.KEY,peer)
 def test_send_failure_retains_pending_and_does_not_mark_delivery(self):
  self.ready();packets=self.packets();c=self.target[1].c;delivery=getattr(c,team_images.ATTR)
  with patch.object(socket.socket,'sendall',side_effect=OSError('真实发送入口失败')):
   with self.assertRaises(OSError):team_images.send_owned_response(c,c.connection,packets[0])
  self.assertFalse(delivery.delivered);self.assertIn(packets[0],delivery.pending)
  self.deliver(packets);self.assertEqual(len(delivery.delivered),1)
 def test_leave_before_send_drops_queued_spawn_and_hp(self):
  self.ready();packets=self.packets();c=self.target[1].c
  self.registry.leave(self.source[1].c.team.lease)
  for p in packets:self.assertTrue(team_images.send_owned_response(c,c.connection,p))
  self.assertFalse(getattr(c,team_images.ATTR).delivered)
  with self.assertRaises(socket.timeout):self.sockets[self.target[2].actor][1].recv(8192)
 def test_leave_after_delivery_removes_only_real_mirror_once(self):
  self.ready();self.deliver();c=self.target[1].c;before=copy.deepcopy(self.target[1].boss)
  self.registry.leave(self.source[1].c.team.lease)
  packets=self.packets();mirrors=[p for p in packets if int.from_bytes(p[4:8],'big')==0xda3]
  self.assertEqual(len(mirrors),1);self.assertEqual(mirrors[0][44],0);self.deliver(mirrors)
  self.assertFalse(getattr(c,team_images.ATTR).delivered);self.assertEqual(self.target[1].boss,before)
  self.assertEqual(self.packets(),[])
 def test_stale_expired_outside_or_other_layer_source_removes_view(self):
  for mode in('stale','expired','outside','layer','not_ready','replaced_subject'):
   with self.subTest(mode=mode):
    self.ready();self.deliver();f,w,e=self.target
    if mode in('stale','expired'):TeamEffectTests.advance(self,1.01 if mode=='stale'else 5.01,publish=False)
    elif mode=='outside':x,y,z,l=f.f.terrain.point;f.f.terrain.point=(x+6000,y,z,l)
    elif mode=='layer':x,y,z,l=f.f.terrain.point;f.f.terrain.point=(x,y,z,l+1)
    elif mode=='not_ready':self.source[1].c.scene_ready=False;self.source[1].c.team.refresh_effects()
    else:self.source[1].boss=copy.deepcopy(self.source[1].boss);self.source[1].c.team.refresh_effects()
    packets=self.packets();self.assertEqual(len(packets),1);self.assertEqual(packets[0][44],0)
    self.deliver(packets);self.assertFalse(getattr(w.c,team_images.ATTR).delivered);self.doCleanups()
 def test_role_or_scene_change_consumes_old_queued_frames_without_send(self):
  for mode in('scene','nonce'):
   self.ready();packets=self.packets();c=self.target[1].c
   if mode=='scene':c.npcs.scene='c'*32
   else:c.session_nonce='new-session'
   for p in packets:self.assertTrue(team_images.send_owned_response(c,c.connection,p))
   with self.assertRaises(socket.timeout):self.sockets[self.target[2].actor][1].recv(8192)
   self.doCleanups()
 def test_successful_packets_are_consumed_on_replay_without_second_send(self):
  self.ready();packets=self.deliver();c=self.target[1].c
  for p in packets:self.assertTrue(team_images.send_owned_response(c,c.connection,p))
  with self.assertRaises(socket.timeout):self.sockets[self.target[2].actor][1].recv(8192)
 def test_actual_source_hit_updates_peer_mirror_hp_without_local_npc_change(self):
  from static.dungeons.test_dungeon_runtime import request
  self.ready();self.deliver();f,w,e=self.source;before=copy.deepcopy(self.target[1].boss)
  f.clock.advance(1.01);self.target[0].clock.advance(1.01);self.now+=1.01
  actor=self.owner.augment(self.context)['image']['actor']
  ImageDamageTests.run_hit(self,f,e,self.owner,request(20002001,703,actor))
  w.c.team.refresh_effects();packets=self.packets()
  self.assertEqual(len(packets),1);self.assertEqual(packets[0][22],26);self.deliver(packets)
  self.assertEqual(self.target[1].boss,before)
  row=next(iter(getattr(self.target[1].c,team_images.ATTR).delivered.values()))
  self.assertEqual(row['hp'],w.boss['hp'])
 def test_foreign_thread_cannot_send_receiver_owned_frame(self):
  self.ready();packet=self.packets()[0];c=self.target[1].c
  worker=threading.Thread(target=team_images.send_owned_response,args=(c,c.connection,packet))
  worker.start();worker.join();self.assertFalse(getattr(c,team_images.ATTR).delivered)
  with self.assertRaises(socket.timeout):self.sockets[self.target[2].actor][1].recv(8192)
 def test_original_coordinator_and_replay_sender_deliver_and_suppress_replay(self):
  from static.test_career_session_integration import CareerSessionTests,CANDIDATE
  from native_local_server import ReplaySession
  self.ready();f,w,e=self.target;case=CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
  coordinator=case.session;coordinator.__dict__.update(vars(w.c))
  coordinator.team.c=coordinator;w.c=coordinator;f.c=coordinator;f.f.c=coordinator
  replay=ReplaySession(CANDIDATE,[coordinator]);packets=self.packets()
  for packet in packets:
   self.assertTrue(replay.send_owned_response(coordinator.connection,packet))
   self.assertEqual(self.sockets[e.actor][1].recv(8192),wire(packet))
  for packet in packets:self.assertTrue(replay.send_owned_response(coordinator.connection,packet))
  with self.assertRaises(socket.timeout):self.sockets[e.actor][1].recv(8192)
 def test_profile_separation_revokes_published_fusion_image_and_peer_delivery(self):
  from native_fusion import quote
  self.ready(fusion=True);self.deliver();f,w,e=self.source
  profile=quote(dict(actor_id=e.actor,career=9,level=200),e.profile,dict(version=1,selected_serial=10,backup=[]),dict(action='separate',serial=10,op=1))['prepared_profile']
  w.store._commit(copy.deepcopy(w.store.state));w.c.profile=profile;f.skills.update_profile(profile)
  w.c.team.refresh_effects();packets=self.packets()
  self.assertEqual(len(packets),1);self.assertEqual(packets[0][44],0);self.deliver(packets)
  self.assertFalse(getattr(self.target[1].c,team_images.ATTR).delivered)


if __name__=='__main__':unittest.main()
