"""四暗器原输入/持续段逐段命中已交付队友镜像，排除形神合追加。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_tangmen_owned_image as fixture
import native_career_tangmen_owned_channel as owned
import native_career_image_transfer as transfer
import native_tangmen_owned_image as channel_image
import native_career_tick_owner as ticks


class DarkImageTests(unittest.TestCase):
 attacker_career=4
 @classmethod
 def setUpClass(cls):fixture.OwnedImageTests.setUpClass();cls.profiles=fixture.OwnedImageTests.profiles
 def peer(self,actor,career=0,group=None):
  peer=fixture.OwnedImageTests.peer(self,actor,career,group)
  if career==9 and getattr(self,'source_elite',False):
   node=peer[1].boss;node['original_definition']=copy.deepcopy(node.get('original_definition',{}))
   node['original_definition'].setdefault('attributes',{})['enumNpcType']='ET_ELITE'
  return peer
 ready=fixture.OwnedImageTests.ready
 activate=fixture.OwnedImageTests.activate
 packets=fixture.OwnedImageTests.packets
 deliver=fixture.OwnedImageTests.deliver
 raw=fixture.OwnedImageTests.raw
 start_cast=fixture.OwnedImageTests.start_cast
 receive_hit=fixture.OwnedImageTests.receive_hit
 advance=fixture.OwnedImageTests.advance
 route=fixture.OwnedImageTests.route
 def setup_source(self,placed=False,group=None):
  from native_career_puppet_runtime import PuppetRuntime
  self.selected_group=group
  self.ready();self.deliver();f,w,e=self.target;c=w.c;c.dungeon=w;c.world_mobs=None;c.npcs.map_id=w.context['map_id']
  runtime=PuppetRuntime(c,c.connection,f.emit);c.puppet_runtime=runtime;runtime.scene_loaded(c.npcs.map_id)
  for packet in runtime.poll():runtime.send_owned_response(c.connection,packet);self.sockets[e.actor][1].recv(16384)
  if placed:
   from static.skill_semantics.test_career_puppet_request import PlacementTests
   PlacementTests.route(self,f,e);PlacementTests.answer(self,f,e)
   out=w.accepted(e.poll());packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9)
   runtime.send_owned_response(c.connection,packet);self.sockets[e.actor][1].recv(16384)
   self.advance(.26);w.accepted(f.skills.poll_replies())
  pos=f.f.terrain.point;w.boss.update(physical=(pos[0]+10000,*pos[1:]),wire=(pos[0]+10000,pos[1],10,pos[3]))
  w.rng.seed(1);return f,w,e
 def primary(self,root,flow):
  f,w,e=self.target;w.accepted(self.start_cast(root,flow)or[])
  for _ in range(30):
   if transfer.blocked(e):break
   self.advance(.05);w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e),f.events[-8:]);p=e._remote_image_pending
  self.receive_hit();w.accepted(f.skills.poll_replies());self.assertFalse(transfer.blocked(e),f.events[-8:])
  return p
 def next_owned(self,root,ordinal):
  f,w,e=self.target;s=owned._service(e,root=root)
  self.advance(max(.00001,s.next_at-f.clock()+.00001));raw=f.skills.poll_replies();w.accepted(raw);w.c.team.refresh_effects()
  rows=[r for r in transfer.incoming(self.source[1],self.source[2])if r.get('transfer_kind')==channel_image.KIND]
  self.assertTrue(rows,f.events[-8:]);row=rows[-1];self.assertEqual((row['root'],row['ordinal']),(root,ordinal))
  hp=self.source[1].boss['hp'][0];self.receive_hit();w.accepted(f.skills.poll_replies())
  self.assertEqual(self.source[1].boss['hp'][0],hp-row['damage']);return row
 def stage(self,root):
  f,w,e=self.target;s=owned._service(e,root=root)
  self.advance(max(.00001,s.next_at-f.clock()+.00001));raw=f.skills.poll_replies();w.accepted(raw);w.c.team.refresh_effects()
  rows=[r for r in transfer.incoming(self.source[1],self.source[2])if r.get('transfer_kind')==channel_image.KIND]
  self.assertTrue(rows,f.events[-8:]);return raw,rows[-1]
 def test_fenghua_original_three_impacts_all_reach_remote_mirror(self):
  f,w,e=self.setup_source();p=self.primary(14114001,5601);s=owned._service(e,root=14114001)
  self.assertEqual(len(s.source.stages),3);self.assertEqual(s.done,{1});local=copy.deepcopy(w.boss)
  second=self.next_owned(14114001,2);third=self.next_owned(14114001,3)
  self.assertEqual(s.done,{1,2,3});self.assertGreater(second['damage'],0);self.assertGreater(third['damage'],0)
  self.assertEqual(w.boss,local);self.assertFalse(e.state.get('status',{}).get('remote_image_periodic_outbox',{}))
 def test_xingyu_is_three_manual_inputs_with_one_original_impact_each(self):
  f,w,e=self.setup_source();leaves=[]
  for index in range(3):
   if index:self.advance(1.01)
   p=self.primary(14101001,5610+index);leaves.append(p.row['id']);s=owned._service(e,root=14101001)
   self.assertEqual(len(s.source.stages),1);self.assertEqual(s.done,{1})
  self.assertEqual(leaves,[14101101,14101201,14101301])
  self.assertFalse(e.state.get('status',{}).get(channel_image.KEY,{}))
 def test_ruyan_normal_input_has_one_impact_and_no_invented_tail(self):
  f,w,e=self.setup_source();self.primary(14119001,5620);s=owned._service(e,root=14119001)
  self.assertEqual(len(s.source.stages),1);self.assertEqual(s.done,{1});hp=self.source[1].boss['hp'];rng=w.rng.getstate()
  self.advance(.60001);w.accepted(f.skills.poll_replies());self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertEqual(w.rng.getstate(),rng);self.assertFalse(e.state.get('status',{}).get(channel_image.KEY,{}))
 def test_xingyu_paid_first_input_survives_actual_konghe_parallel_puppet_cast(self):
  f,w,e=self.setup_source(placed=True);w.accepted(self.start_cast(14101001,5630)or[])
  old=w.boss['physical'];point=f.f.terrain.point;w.boss['physical']=(point[0]+500,*point[1:])
  self.route(14112001,5631);w.boss['physical']=old;s=owned._service(e,root=14101001)
  self.assertTrue(s.owned);self.assertEqual(len(s.source.stages),1);self.next_owned(14101001,1)
  self.assertEqual(s.done,{1});self.advance(1.01);p=self.primary(14101001,5632);self.assertEqual(p.row['id'],14101201)
 def test_xingyu_owned_next_input_waits_for_receiver_and_source_ack_store(self):
  f,w,e=self.setup_source(placed=True);w.accepted(self.start_cast(14101001,5635)or[])
  old=w.boss['physical'];point=f.f.terrain.point;w.boss['physical']=(point[0]+500,*point[1:]);self.route(14112001,5636);w.boss['physical']=old
  raw,row=self.stage(14101001);s=owned._service(e,root=14101001);self.assertIn(row['key'],s.remote_keys)
  self.advance(1.01);self.assertIsNotNone(w.preflight(0x172,self.raw(14101001,5637)))
  self.receive_hit();self.assertIsNotNone(w.preflight(0x172,self.raw(14101001,5638)))
  with patch.object(w.store,'_commit',side_effect=OSError('星雨ACK失败')):self.assertFalse(channel_image.poll(e))
  self.assertIsNotNone(w.preflight(0x172,self.raw(14101001,5639)))
  w.accepted(channel_image.poll(e));p=self.primary(14101001,5640);self.assertEqual(p.row['id'],14101201)
 def test_fenghua_wuqu_third_ack_readies_ruyan_once(self):
  f,w,e=self.setup_source(group=14114100);self.primary(14114001,5641);self.next_owned(14114001,2)
  raw,row=self.stage(14114001);self.assertEqual(row['ordinal'],3)
  old=e.state['career_semantics']['4']['counters']['ruyan_ready_at'];self.assertGreater(old,f.clock())
  self.receive_hit();self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],old)
  w.accepted(channel_image.poll(e));self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],f.clock())
  before=copy.deepcopy((e.state,f.effect.powers,w.rng.getstate()));channel_image.poll(e);w.accepted(raw)
  self.assertEqual((e.state,f.effect.powers,w.rng.getstate()),before)
 def test_fenghua_late_drinking_pojun_ack_restores_original_resources_and_cooldowns(self):
  f,w,e=self.setup_source(group=14114300);self.primary(14114001,5642);sw=self.source[1]
  draft=copy.deepcopy(sw.store.state);draft.travel['instance']['hp'][str(sw.boss['actor'])]=[1,sw.boss['hp'][1]]
  sw._commit(draft);sw.boss['hp']=(1,sw.boss['hp'][1]);sw.c.team.refresh_effects()
  f.effect.powers[9]=(10,200);w.cooldowns[14101001]=f.clock()+20;w.cooldowns[14109001]=f.clock()+20
  raw,row=self.stage(14114001);self.assertTrue(row['plan']['career_drinking']['current_force_critical']);self.assertTrue(row['plan']['killed'])
  self.assertEqual(f.effect.powers[9],(10,200));self.receive_hit();self.assertEqual(f.effect.powers[9],(10,200))
  before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers,w.cooldowns))
  with patch.object(w.store,'_commit',side_effect=OSError('风花饮血ACK失败')):self.assertFalse(channel_image.poll(e))
  self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers,w.cooldowns),before)
  w.accepted(channel_image.poll(e));self.assertEqual(f.effect.powers[9],(200,200))
  self.assertLessEqual(w.cooldowns[14101001],f.clock());self.assertLessEqual(w.cooldowns[14109001],f.clock())
  saved=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers,w.cooldowns));channel_image.poll(e)
  self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers,w.cooldowns),saved)

 def test_fenghua_late_elite_drinking_restores_hp_xp_and_root_cooldown_once(self):
  self.source_elite=True;f,w,e=self.setup_source();self.primary(14114001,5650);sw=self.source[1]
  draft=copy.deepcopy(sw.store.state);draft.travel['instance']['hp'][str(sw.boss['actor'])]=[1,sw.boss['hp'][1]]
  sw._commit(draft);sw.boss['hp']=(1,sw.boss['hp'][1]);sw.c.team.refresh_effects()
  draft=copy.deepcopy(w.store.state);maximum=draft.powers[0][1];draft.powers[0]=(maximum//2,maximum);draft.powers[4]=(0,100)
  w._commit(draft);f.effect.powers.update(draft.powers);old_hp=draft.powers[0][0]
  raw,row=self.stage(14114001);record=e._tangmen_owned_image_committed[row['key']]
  self.assertTrue(record.facts['target_is_elite']);self.assertTrue(row['plan']['killed']);self.assertGreater(w.cooldowns[14114001],f.clock())
  self.receive_hit();w.accepted(channel_image.poll(e))
  self.assertEqual(w.store.state.powers[0],(old_hp+maximum//10,maximum));self.assertEqual(w.store.state.powers[4],(50,100))
  self.assertLessEqual(w.cooldowns[14114001],f.clock());self.assertEqual(f.effect.powers[0],w.store.state.powers[0])
  saved=copy.deepcopy((e.state,w.store.state,f.effect.powers,w.cooldowns));channel_image.poll(e);w.accepted(raw)
  self.assertEqual((e.state,w.store.state,f.effect.powers,w.cooldowns),saved)

 def test_fenghua_qisha_movement_cancels_unspent_remote_stages(self):
  f,w,e=self.setup_source(group=14114200);self.primary(14114001,5651);s=owned._service(e,root=14114001)
  hp=self.source[1].boss['hp'];rng=w.rng.getstate();w.c.active[0].movement.moving=True
  self.advance(.60001);w.accepted(f.skills.poll_replies());self.assertIsNone(s.source)
  self.assertEqual(self.source[1].boss['hp'],hp);self.assertEqual(w.rng.getstate(),rng)
  self.assertFalse(e.state.get('status',{}).get(channel_image.KEY))

 def test_fenghua_expired_original_mirror_does_not_spend_damage_rng(self):
  f,w,e=self.setup_source();self.advance(3);self.primary(14114001,5652);s=owned._service(e,root=14114001)
  hp=self.source[1].boss['hp'];rng=w.rng.getstate();self.advance(2.01)
  self.assertLess(f.clock(),s.source.until);self.assertIsNone(self.owner.augment(self.context).get('image'))
  w.accepted(f.skills.poll_replies());self.assertEqual(s.done,{1,2});self.assertFalse(e.state.get('status',{}).get(channel_image.KEY))
  self.assertEqual(self.source[1].boss['hp'],hp);self.assertEqual(w.rng.getstate(),rng)

 def test_ruyan_paid_single_stage_survives_konghe_without_inventing_second(self):
  f,w,e=self.setup_source(placed=True);w.accepted(self.start_cast(14119001,5653)or[])
  old=w.boss['physical'];point=f.f.terrain.point;w.boss['physical']=(point[0]+500,*point[1:])
  self.route(14112001,5654);w.boss['physical']=old;s=owned._service(e,root=14119001)
  self.assertTrue(s.owned);self.assertEqual(len(s.source.stages),1);self.next_owned(14119001,1)
  self.assertEqual(s.done,{1});hp=self.source[1].boss['hp'];rng=w.rng.getstate()
  self.advance(.60001);w.accepted(f.skills.poll_replies());self.assertEqual(self.source[1].boss['hp'],hp);self.assertEqual(w.rng.getstate(),rng)


class PublicDarkImageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.PublicOwnedImageTests.setUpClass();cls.profiles=fixture.PublicOwnedImageTests.profiles
 peer=fixture.PublicOwnedImageTests.peer;ready=fixture.PublicOwnedImageTests.ready;raw=fixture.PublicOwnedImageTests.raw
 packets=fixture.PublicOwnedImageTests.packets;deliver=fixture.PublicOwnedImageTests.deliver
 start_cast=fixture.PublicOwnedImageTests.start_cast;advance=fixture.PublicOwnedImageTests.advance;receive=fixture.PublicOwnedImageTests.receive
 def test_public_fenghua_later_stage_kills_original_mob_and_respawns_once(self):
  from native_career_puppet_runtime import PuppetRuntime
  self.ready();f,w,e=self.target;sf,sw,se=self.source;c=w.c
  image=self.owner.augment(self.context)['image'];origin=tuple(image['position']);f.f.terrain.pos=(origin[0]-100,*origin[1:]);c.team.refresh_effects()
  c.puppet_runtime=PuppetRuntime(c,c.connection,w.emit);c.puppet_runtime.scene_loaded(w.map_id)
  for packet in c.puppet_runtime.poll():c.puppet_runtime.send_owned_response(c.connection,packet);self.sockets[e.actor][1].recv(16384)
  for node in w.state['mobs'].values():node.update(physical_position=(origin[0]+10000,*origin[1:]),wire_position=(origin[0]+10000,origin[1],10,origin[3]))
  local=copy.deepcopy(w.state['mobs']);w.rng.seed(1);w.accepted(self.start_cast(14114001,5660)or[])
  for _ in range(30):
   if transfer.blocked(e):break
   self.advance(.05);w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e));self.receive();w.accepted(f.skills.poll_replies());s=owned._service(e,root=14114001);self.assertEqual(s.done,{1})
  self.advance(max(.00001,s.next_at-f.clock()+.00001));w.accepted(f.skills.poll_replies());c.team.refresh_effects()
  row=next(iter(e.state['status'][channel_image.KEY].values()));self.assertEqual(row['ordinal'],2)
  subject=sw.state['mobs'][self.subject];subject['hp']=(1,subject['hp'][1]);sw.entries[subject['point_id']]['hp']=subject['hp'];sw.c.team.refresh_effects()
  deaths=len(sw.state['deaths']);self.receive();w.accepted(channel_image.poll(e))
  self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],0);self.assertEqual(len(sw.state['deaths']),deaths+1)
  self.assertIsNotNone(sw.entries[subject['point_id']]['respawn_at']);self.assertEqual(w.state['mobs'],local)
  channel_image.poll(e);self.assertEqual(len(sw.state['deaths']),deaths+1);self.assertFalse(e.state['status'][channel_image.KEY])


if __name__=='__main__':unittest.main()
