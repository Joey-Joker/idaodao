"""雪衣真实新建首战与教程属性；重建检查点验证第二场、辞别、换装、轻功与云桥至16502。"""
import copy
from contextlib import ExitStack
from dataclasses import asdict
import json
import random
import socket
import struct
import unittest
from unittest.mock import patch

from career_session import create_career_handlers
from native_dungeon_damage import POLICY
from native_purchase_store import PurchaseStore
from npc_terrain import TerrainBridge
from static.dungeons.designer_event_protocol import actor_membership
from static import test_story_opening as opening
from static import test_career_session_integration as fixture
from static.world_mobs.test_world_mob_runtime import Clock, request as cast_request


class XueyiFreshChainTests(unittest.TestCase):
    def setUp(self):
        self.flow=opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.clock=Clock()
        self.sent=[]
        self.terrain=TerrainBridge(self.clock)
        self.terrain.bind(self.sent.append)
        root=self.flow.fixture.root
        (root/'offline_world_mob_rules.json').write_text(json.dumps(dict(
            version=1,enabled=True,policy=POLICY,spawns='original-fixed-auto')),encoding='utf-8')
        self.flow.session=self.flow.fixture.session=create_career_handlers(
            fixture.CANDIDATE,lambda *a,**kw:None,terrain=self.terrain,
            partner_record_projection=fixture.partner_record_projection)[0]
        tx,rx=socket.socketpair()
        self.addCleanup(tx.close)
        self.addCleanup(rx.close)
        self.flow.session.bind_connection(tx)
        self.flow.fixture.login(self.flow.session)
        self.assertEqual(self.flow.start(11),13950)
        self.session=self.flow.session
        self.world=self.session.npcs
        self.quick=self.session.calendar.force_quick
        self.mobs=self.session.world_mobs
        self.clock.now=self.flow.store.state.story_opening['since']
        self.quick.clock=self.world.clock=self.mobs.clock=self.clock
        self.mobs.rng=random.Random(0)
        self.observations=[]
        self.mobs.emit=lambda tag,**details:self.observations.append((tag,details))

    def sample(self,x,y,z,layer=0):
        payload=dict(self.terrain.context,kind='npc_player_sample',
            position=[x,y,int(z/2),layer],physical_position=[x,y,z],z_factor=2)
        self.assertTrue(self.terrain.receive(payload))

    def place(self,x,y,z,layer=0):
        self.clock.now+=3
        self.sample(x,y,z,layer)
        for _ in range(3):
            self.world.poll_replies()
            self.mobs.poll_replies()
            pending=self.sent[:]
            self.sent.clear()
            for message in pending:
                if message['type']!='npc_height_query':continue
                result=copy.deepcopy(message['payload'])
                result['kind']='npc_height_result'
                for point in result['points']:
                    point.update(ok=True,physical_z=z,wire_z=int(z/2),z_factor=2)
                self.assertTrue(self.terrain.receive(result))

    def meet(self,slot):
        point=self.world.points[str(slot)]
        self.place(point['x'],point['y'],{29:69019,45:69019,30:85514,40:76526}[slot],point['layer'])
        self.assertIn(point['actor'],self.world.visible,(self.world.pending,self.world.retry_at,len(self.sent)))
        self.flow.send(0xcdc,struct.pack('>Q',point['actor']))
        self.assertEqual(self.world.talking,point['actor'])
        return point['actor']

    def reach_master_entry(self):
        f=self.flow
        self.assertEqual(self.session.role['level'],1)
        self.clock.now+=1
        f.submit(2700)
        for point in ((137237,273083,68854),(138010,273243,69019)):
            self.place(*point)
            self.quick.story.poll()
        self.meet(29)
        self.quick.story.poll()
        f.submit(16822)
        f.submit(2661)
        actor=self.meet(45)
        f.send(opening.q.NPC_TALK_REQ,struct.pack('>IQi',2662,actor,0))
        f.submit(2662)
        self.clock.now=f.store.state.story_opening['since']+10
        f.submit(16816)
        actor=self.meet(45)
        f.send(opening.q.NPC_TALK_REQ,struct.pack('>IQi',16817,actor,1))
        f.submit(16817)
        f.submit(2663)
        self.assertEqual(f.store.state.story_opening['quest'],16818)

    def reach_master(self):
        self.reach_master_entry()
        self.place(174770,283874,85498)
        self.quick.story.poll()
        self.flow.submit(16818)

    def reach_first_sparring(self):
        self.reach_master()
        f=self.flow
        self.quick.story.poll()
        self.meet(30)
        self.quick.story.poll()
        self.place(176014,284162,85514)
        self.quick.story.poll()
        self.meet(30)
        self.quick.story.poll()
        self.place(126241,278986,76526)
        self.quick.story.poll()
        self.assertEqual((f.store.state.story_opening['quest'],f.store.state.story_opening['bits']),(16819,4))

    def test_tutorial_attributes_follow_scene_commit_and_cold_login(self):
        from story_opening import SNOW_START
        f=self.flow
        original_base=copy.deepcopy(self.session.base_profile)
        profile=self.session.profile
        self.assertGreaterEqual(profile['fight'][7],1000)
        self.assertGreaterEqual(profile['fight'][2],500)
        self.assertGreaterEqual(profile['fight'][0],10000)
        self.assertEqual(profile['fight'][101],160)
        self.assertEqual(f.store.state.powers[0],(profile['powers'][0],profile['powers'][0]))
        self.assertEqual(profile['_story_tutorial_buffs'],(202101159,20210008))
        self.assertEqual(self.session.compose_live_profile(f.store.state),profile)
        saved=PurchaseStore(f.store.path,f.store.actor,f.store.policies).state
        self.assertEqual(self.session.compose_live_profile(saved),profile)
        other=copy.deepcopy(saved)
        other.travel['location']=dict(SNOW_START,map_id=10038)
        ordinary=self.session.compose_live_profile(other)
        self.assertNotIn('_story_tutorial_buffs',ordinary)
        self.assertEqual(ordinary['_ratings'],profile['_ratings'])
        assets={name:copy.deepcopy(getattr(saved,name)) for name in
                ('story_opening','actor_experience','wallets','items','equipped')}
        from native_travel_catalog import tables,transfer_location
        target=transfer_location(tables()[1][1304])
        self.session.travel.story_transfer(1304,target)
        self.assertIs(self.session.profile,profile)
        before=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('tutorial exit save failed')):
            with self.assertRaisesRegex(OSError,'tutorial exit save failed'):
                f.send(0xd47,struct.pack('>III',10038,0,0))
        self.assertEqual(f.store.path.read_bytes(),before)
        self.assertIs(self.session.profile,profile)
        f.send(0xd47,struct.pack('>III',10038,0,0))
        self.assertEqual(self.session.profile['fight'],ordinary['fight'])
        self.assertEqual(f.store.state.powers[0][1],ordinary['powers'][0])
        self.assertLessEqual(f.store.state.powers[0][0],ordinary['powers'][0])
        self.assertIsNone(f.store.state.travel['pending'])
        self.session.travel.story_transfer(1301,SNOW_START)
        f.send(0xd47,struct.pack('>III',13950,0,0))
        self.assertEqual(self.session.profile['fight'],profile['fight'])
        current=f.store.state.powers[0][0]
        self.assertLessEqual(current,ordinary['powers'][0])
        f.send(0xd47,struct.pack('>III',13950,0,0))
        self.assertEqual(f.store.state.powers[0][0],current)
        self.session.close()
        cold=f.fixture.fresh()
        self.addCleanup(cold.close)
        f.fixture.login(cold)
        f.fixture.select(cold,f.role)
        self.assertEqual(cold.profile['fight'],profile['fight'])
        self.assertEqual(cold.active[2].store.state.powers[0][0],current)
        for name,value in assets.items():
            self.assertEqual(getattr(cold.active[2].store.state,name),value)
        self.assertEqual(self.session.base_profile,original_base)

    def test_fresh_tutorial_sparring_wins_through_formal_basic_inputs(self):
        self.reach_first_sparring()
        f=self.flow
        from native_basic_attacks import DIRECT_ONLY,ROOTS
        spell=(ROOTS|DIRECT_ONLY)[11]
        skills=self.session.active[0]
        self.mobs.poll_replies()
        target=self.mobs.points['23']
        position=target['x']-40,target['y'],76526,target['layer']
        self.place(*position)
        entry=self.mobs.entries['23']
        initial_hp=entry['hp'][0]
        before=copy.deepcopy(f.store.state)
        with ExitStack() as stack:
            for owner in (skills,skills.entry_skills,self.session.fashion_summons):
                stack.enter_context(patch.object(owner,'clock',self.clock))
            for attack in range(2000):
                if not entry['alive']:break
                self.sample(*position)
                self.session.handle_request(0x172,cast_request(spell,40000+attack,entry['actor'],actor=f.role['actor_id']))
                self.clock.now+=1.2
                self.sample(*position)
                self.mobs.accepted(skills.poll_replies())
                entry=self.mobs.entries['23']
                if (attack+1)%200==0:print('tutorial basic inputs',attack+1,'hp',entry['hp'],flush=True)
        print('fresh tutorial victory:',dict(inputs=attack,initial_hp=initial_hp,hp=entry['hp'],
              quest=f.store.state.story_opening,stats=self.session.profile['fight'][0:12]),flush=True)
        self.assertFalse(entry['alive'])
        self.assertEqual(entry['hp'][0],0)
        self.assertEqual((f.store.state.story_opening['quest'],f.store.state.story_opening['bits']),(16819,5))
        self.assertEqual(f.store.state.wallets,before.wallets)
        self.assertEqual(f.store.state.actor_experience,before.actor_experience)
        f.submit(16819,-1)
        saved=PurchaseStore(f.store.path,f.store.actor,f.store.policies).state
        self.assertEqual(saved.story_opening,f.store.state.story_opening)
        self.assertEqual(saved.world_experience,f.store.state.world_experience)

    def test_reconstructed16819_step5_wins_second_sparring_and_completes_parent2664(self):
        # 上批fresh已自然击败23号并落盘bits5；此处重建该检查点，避免重放1644输入。
        self.reach_first_sparring()
        f=self.flow
        state=copy.deepcopy(f.store.state)
        state.story_opening['bits']=5
        f.store._commit(state)
        self.quick.story.poll()
        self.mobs.poll_replies()
        target=self.mobs.points['22']
        position=target['x']-40,target['y'],76526,target['layer']
        self.place(*position)
        entry=self.mobs.entries['22']
        self.assertEqual(target['template_id'],10160016)
        self.assertIn(entry['actor'],self.mobs.visible)
        initial_hp=entry['hp'][0]
        print('second sparring checkpoint',dict(hp=entry['hp'],level=self.mobs._definition(target)['level']),flush=True)
        before=copy.deepcopy(f.store.state)
        skills=self.session.active[0]
        from native_basic_attacks import DIRECT_ONLY,ROOTS
        spell=(ROOTS|DIRECT_ONLY)[11]
        with ExitStack() as stack:
            for owner in (skills,skills.entry_skills,self.session.fashion_summons):
                stack.enter_context(patch.object(owner,'clock',self.clock))
            for attack in range(2000):
                if not entry['alive']:break
                self.sample(*position)
                self.session.handle_request(0x172,cast_request(spell,50000+attack,entry['actor'],actor=f.role['actor_id']))
                self.clock.now+=1.2
                self.sample(*position)
                self.mobs.accepted(skills.poll_replies())
                entry=self.mobs.entries['22']
                if (attack+1)%200==0:print('second sparring inputs',attack+1,'hp',entry['hp'],flush=True)
        self.assertFalse(entry['alive'])
        self.assertEqual(entry['hp'][0],0)
        self.assertEqual((f.store.state.story_opening['quest'],f.store.state.story_opening['bits']),(16819,6))
        self.assertEqual(f.store.state.wallets,before.wallets)
        self.assertEqual(f.store.state.actor_experience,before.actor_experience)
        f.submit(16819,-1)
        self.place(126652,278971,76526,1)
        self.quick.story.poll()
        self.assertEqual(f.store.state.story_opening['bits'],6)
        self.place(126652,278971,76526)
        self.quick.story.poll()
        self.assertEqual(f.store.state.story_opening['bits'],7)
        self.place(128693,281499,76526)
        self.quick.story.poll()
        self.assertEqual(f.store.state.story_opening['bits'],8)
        self.meet(40)
        self.quick.story.poll()
        self.assertEqual(f.store.state.story_opening['bits'],9)
        self.meet(30)
        self.quick.story.poll()
        self.assertEqual(f.store.state.story_opening['bits'],10)
        f.submit(16819)
        self.assertEqual(f.store.state.story_opening['quest'],2664)
        before_parent=copy.deepcopy(f.store.state)
        count=lambda state:sum(1 for item in state.items if item.template_id==8104001)
        f.submit(2664)
        self.assertEqual((f.store.state.story_opening['quest'],f.store.state.story_opening['bits']),(3302,0))
        self.assertEqual(count(f.store.state),count(before_parent)+1)
        self.assertEqual(f.store.state.wallets,before_parent.wallets)
        self.assertEqual(f.store.state.actor_experience,before_parent.actor_experience)
        f.submit(2664,-1)
        saved=PurchaseStore(f.store.path,f.store.actor,f.store.policies).state
        self.assertEqual(saved,f.store.state)
        self.session.close()
        cold=f.fixture.fresh()
        self.addCleanup(cold.close)
        f.fixture.login(cold)
        f.fixture.select(cold,f.role)
        for name in ('story_opening','wallets','actor_experience','items','equipped','world_experience'):
            self.assertEqual(getattr(cold.active[2].store.state,name),getattr(saved,name))
        print('second sparring completed',dict(checkpoint=True,inputs=attack,initial_hp=initial_hp,
              quest=saved.story_opening,level=cold.role['level']),flush=True)

    def test_reconstructed3302_uses_original_outfit_and_leaves_tutorial_for_flight_entry(self):
        from native_purchase_store import Offer
        from story_opening import REWARDS
        self.reach_first_sparring()
        f=self.flow
        state=copy.deepcopy(f.store.state)
        state.story_opening.update(quest=3302,bits=0,since=int(self.clock.now))
        for good in REWARDS[2664]['goods']:
            self.assertEqual(good['career'],None)
            offer=Offer('story.2664',good['id'],good['count'],'points',0,int(good['bound']))
            f.store._offer(offer)
            f.store._deliver(state,offer,1)
        f.store._commit(state)
        self.session.active[2]._restore()
        before=copy.deepcopy(f.store.state)
        materials=[item for item in before.items if item.template_id==8104001]
        self.assertEqual(len(materials),1)
        self.assertEqual(materials[0].flags,1)
        f.submit(3302,-1)
        f.send(0x48a,struct.pack('>BBHi',1,2,materials[0].position,0))
        self.assertIn(5092,f.store.state.fashion_owned)
        self.assertEqual(f.store.state.story_opening['bits'],1)
        f.submit(3302)
        self.assertEqual(f.store.state.story_opening['quest'],2665)
        self.quick.story.poll()
        self.assertIsNotNone(f.store.state.travel['pending'])
        self.assertEqual(self.session.travel.location['map_id'],10038)
        f.send(0xd47,struct.pack('>III',10038,0,0))
        self.assertNotIn('_story_tutorial_buffs',self.session.profile)
        self.assertLess(self.session.profile['fight'][7],1000)
        self.assertEqual(f.store.state.powers[0][1],self.session.profile['powers'][0])
        f.submit(2665,-1)
        point=self.world.points['249']
        self.place(point['x'],point['y'],0,point['layer'])
        self.assertIn(point['actor'],self.world.visible)
        f.send(0xcdc,struct.pack('>Q',point['actor']))
        f.send(opening.q.NPC_TALK_REQ,struct.pack('>IQi',2665,point['actor'],0))
        f.submit(2665)
        self.assertEqual((f.store.state.story_opening['quest'],f.store.state.story_opening['bits']),(2666,0))
        f.submit(2665,-1)
        self.assertEqual(f.store.state.wallets,before.wallets)
        self.assertEqual(f.store.state.actor_experience,before.actor_experience)
        saved=PurchaseStore(f.store.path,f.store.actor,f.store.policies).state
        self.assertEqual(saved,f.store.state)
        self.session.close()
        cold=f.fixture.fresh()
        self.addCleanup(cold.close)
        f.fixture.login(cold)
        f.fixture.select(cold,f.role)
        self.assertNotIn('_story_tutorial_buffs',cold.profile)
        self.assertEqual(cold.profile['fight'],self.session.profile['fight'])
        for name in ('story_opening','wallets','actor_experience','items','equipped','fashion_owned'):
            self.assertEqual(getattr(cold.active[2].store.state,name),getattr(saved,name))
        print('outfit checkpoint completed',dict(checkpoint=True,quest=saved.story_opening,
              map_id=cold.travel.location['map_id'],level=cold.role['level']),flush=True)

    def test_reconstructed2666_formal_flight_and_cloud_bridge_stop_at16502(self):
        from native_all_dungeon_content import supported_maps
        from native_dungeon_runtime import POLICY as DUNGEON_POLICY
        from native_purchase_store import Offer
        from story_opening import CLOUD_CITY,PAID,REWARDS
        f=self.flow
        state=copy.deepcopy(f.store.state)
        state.story_opening.update(quest=3302,bits=0,since=int(self.clock.now),
            receipt=[f"{'a'*32}.{qid:064x}" for qid in CLOUD_CITY[:CLOUD_CITY.index(3302)] if qid in PAID])
        for good in REWARDS[2664]['goods']:
            offer=Offer('story.2664',good['id'],good['count'],'points',0,int(good['bound']))
            f.store._offer(offer)
            f.store._deliver(state,offer,1)
        f.store._commit(state)
        self.session.active[2]._restore()
        material=next(item for item in state.items if item.template_id==8104001)
        f.send(0x48a,struct.pack('>BBHi',1,2,material.position,0))
        f.submit(3302)
        self.quick.story.poll()
        f.send(0xd47,struct.pack('>III',10038,0,0))
        self.session.close()
        rules=dict(version=2,enabled=True,policy=DUNGEON_POLICY,content='all65',maps=sorted(supported_maps()))
        (f.fixture.root/'offline_dungeon_rules.json').write_text(json.dumps(rules),encoding='utf-8')
        f.session=f.fixture.session=f.fixture.fresh()
        self.addCleanup(f.session.close)
        f.fixture.login(f.session)
        f.fixture.select(f.session,f.role)
        f.store=f.session.active[2].store
        f.send(0xd47,struct.pack('>III',10038,0,0))
        f.talk(2665,0,249)
        f.submit(2665)
        self.assertEqual((f.store.state.story_opening['quest'],f.store.state.story_opening['bits']),(2666,0))
        self.assertNotIn('_story_tutorial_buffs',f.session.profile)
        quick=f.session.calendar.force_quick
        stamp=f.store.state.story_opening['since']
        quick.clock=lambda:stamp
        tx,rx=socket.socketpair()
        self.addCleanup(tx.close)
        self.addCleanup(rx.close)
        rx.settimeout(5)
        f.session.bind_connection(tx)
        f.play_snow_flight(tx,rx)
        self.assertEqual((f.store.state.story_opening['quest'],f.store.state.story_opening['bits']),(16502,0))
        self.assertEqual(f.session.travel.location['map_id'],10046)
        self.assertEqual(f.session.role['level'],1)
        saved=PurchaseStore(f.store.path,f.store.actor,f.store.policies).state
        self.assertEqual(saved,f.store.state)
        f.session.close()
        cold=f.fixture.fresh()
        self.addCleanup(cold.close)
        f.fixture.login(cold)
        f.fixture.select(cold,f.role)
        for name in ('story_opening','wallets','actor_experience','items','equipped','fashion_owned','powers'):
            self.assertEqual(getattr(cold.active[2].store.state,name),getattr(saved,name))
        self.assertNotIn('_story_tutorial_buffs',cold.profile)
        print('snow flight and bridge checkpoint completed',dict(checkpoint=True,
            quest=saved.story_opening,map_id=cold.travel.location['map_id'],level=cold.role['level']),flush=True)

    def test_dream_failed_save_retries_initial_event_membership(self):
        self.clock.now+=1
        self.flow.submit(2700)
        self.place(137237,273083,68854)
        story=self.quick.story
        before=self.flow.store.path.read_bytes()
        self.assertIsNone(story.dream_scene)
        with patch.object(self.flow.store,'_commit',side_effect=OSError('dream save failed')):
            with self.assertRaisesRegex(OSError,'dream save failed'):
                story.poll()
        self.assertEqual(self.flow.store.path.read_bytes(),before)
        self.assertEqual(self.flow.store.state.story_opening['bits'],0)
        self.assertIsNone(story.dream_scene)
        packets=story.poll()
        self.assertIn(actor_membership(self.flow.role['actor_id'],18912),packets)
        self.assertEqual(self.flow.store.state.story_opening['bits'],1)
        self.assertNotIn(actor_membership(self.flow.role['actor_id'],18912),story.poll())

    def test_master_entry_uses_original_area_instead_of_navigation_marker(self):
        self.reach_master_entry()
        before=copy.deepcopy(self.flow.store.state.story_opening)
        for position in ((175173,283803,85499,0),(174770,283874,85498,1),
                         (174920,283874,85498,0)):
            self.sample(*position)
            self.quick.story.poll()
            self.assertEqual(self.flow.store.state.story_opening,before)
        self.flow.submit(16818,-1)
        # 原区域EnableRH=false；按XY和AlignedLayer判定，不使用导航Z或三维球。
        self.sample(174919,283874,86498,0)
        self.quick.story.poll()
        self.assertEqual(self.flow.store.state.story_opening['bits'],1)
        saved=PurchaseStore(self.flow.store.path,self.flow.store.actor,self.flow.store.policies).state
        self.assertEqual(saved.story_opening,self.flow.store.state.story_opening)
        self.flow.submit(16818)
        self.assertEqual(self.flow.store.state.story_opening['quest'],16819)

    def test_master_failed_save_retries_initial_event_membership(self):
        self.reach_master()
        self.meet(30)
        story=self.quick.story
        before=self.flow.store.path.read_bytes()
        self.assertIsNone(story.master_scene)
        with patch.object(self.flow.store,'_commit',side_effect=OSError('master save failed')):
            with self.assertRaisesRegex(OSError,'master save failed'):
                story.poll()
        self.assertEqual(self.flow.store.path.read_bytes(),before)
        self.assertEqual(self.flow.store.state.story_opening['bits'],0)
        self.assertIsNone(story.master_scene)
        packets=story.poll()
        self.assertIn(actor_membership(self.flow.role['actor_id'],18913),packets)
        self.assertEqual(self.flow.store.state.story_opening['bits'],1)
        self.assertNotIn(actor_membership(self.flow.role['actor_id'],18913),story.poll())

    def test_fresh_role_continues_to_first_sparring_and_commits_real_damage(self):
        self.reach_first_sparring()
        f=self.flow
        from native_basic_attacks import DIRECT_ONLY,ROOTS
        spell=(ROOTS|DIRECT_ONLY)[11]
        self.mobs.poll_replies()
        target=self.mobs.points['23']
        self.place(target['x']-40,target['y'],76526,target['layer'])
        entry=self.mobs.entries['23']
        self.assertIn(entry['actor'],self.mobs.visible)
        skills=self.session.active[0]
        initial_hp=entry['hp'][0]
        before=copy.deepcopy(f.store.state)
        with patch.object(skills,'clock',self.clock),patch.object(skills.entry_skills,'clock',self.clock):
            for attack in range(16):
                self.sample(target['x']-40,target['y'],76526,target['layer'])
                self.session.handle_request(0x172,cast_request(spell,1000+attack,entry['actor'],actor=f.role['actor_id']))
                for _ in range(12):
                    self.clock.now+=.1
                    self.sample(target['x']-40,target['y'],76526,target['layer'])
                    self.mobs.accepted(skills.poll_replies())
        print('fresh xueyi first sparring:',dict(level=self.session.role['level'],initial_hp=initial_hp,
              remaining_hp=entry['hp'][0],attacks=attack+1,quest=f.store.state.story_opening,
              last_result=skills.entry_skills.last_result))
        self.assertTrue(any(tag=='world_mob_hit' and details['damage']>0
                            for tag,details in self.observations))
        self.assertLess(entry['hp'][0],initial_hp)
        self.assertGreater(entry['hp'][0],0)
        self.assertTrue(entry['alive'])
        self.assertEqual(f.store.state.story_opening,before.story_opening)
        self.assertEqual(f.store.state.wallets,before.wallets)
        self.assertEqual(f.store.state.actor_experience,before.actor_experience)
        self.assertEqual(self.session.role['level'],1)
        f.submit(16819,-1)
        loaded=PurchaseStore(f.store.path,f.store.actor,f.store.policies).state
        self.assertEqual(loaded.story_opening,before.story_opening)
        self.assertEqual(loaded.actor_experience,before.actor_experience)

    def test_normal_sister_basic_five_inputs_and_xp_gate_keep_unbeaten_story_locked(self):
        from static.story_xueyi_fresh_rotation_probe import RotationProbe, original_slices
        import native_career_action_owner as action_owner
        import native_dungeon_damage as damage
        import native_career_sister_combat as sister_combat
        from native_career_sister_passive import POLICY as sister_passive_policy
        sources=original_slices()
        self.assertTrue(all(row['bytes_verified'] for row in sources))
        self.reach_first_sparring()
        self.mobs.poll_replies()
        report=dict(events=[],quotes=[],requests=[],transport=[],terrain_replies=[])
        self.rotation_report=report
        probe=RotationProbe(self,report)
        self.place(*probe.position)
        before=copy.deepcopy(self.flow.store.state)
        skills=self.session.active[0]
        learned=tuple(skills.entries)
        initial_hp=self.mobs.entries['23']['hp'][0]
        sister_hits=[]
        original_install=action_owner.install_after_store
        def installed_sister(prepared,**kwargs):
            result=original_install(prepared,**kwargs)
            sister_hits.extend(copy.deepcopy(q['damage_plan']) for q in prepared.quotes
                               if q.get('actual_sister_source'))
            return result
        original_quote=damage.quote_attack
        def quote(skill,caster,target,**kwargs):
            plan=original_quote(skill,caster,target,**kwargs)
            report['quotes'].append(dict(caster=dict(actor=caster.actor_id,kind=caster.kind,level=caster.level,
                stats=asdict(caster.stats),adapter_notes=caster.adapter_notes),target=dict(level=target.level,stats=asdict(target.stats),
                hp_floor=target.hp_floor,hp_damage_multiplier=target.hp_damage_multiplier),
                plan=copy.deepcopy(plan)))
            return plan
        def observer(name,original):
            def emit(tag,**details):
                report['events'].append(dict(source=name,tag=tag,details=copy.deepcopy(details)))
                original(tag,**details)
            return emit
        with ExitStack() as stack:
            for obj in (skills,skills.entry_skills,self.session.fashion_summons):
                stack.enter_context(patch.object(obj,'clock',self.clock))
            for name,obj in (('Skills',skills),('Entry',skills.entry_skills),('World',self.mobs),('Sister',probe.runtime)):
                stack.enter_context(patch.object(obj,'emit',observer(name,obj.emit)))
            stack.enter_context(patch.object(action_owner,'install_after_store',side_effect=installed_sister))
            stack.enter_context(patch.object(damage,'quote_attack',side_effect=quote))
            stack.enter_context(patch.object(sister_combat,'quote_attack',side_effect=quote))
            refused=probe.cast(11141037)
            self.assertEqual(refused['immediate_result']['reason'],'Original sister is not present')
            self.assertEqual(refused['hp_damage'],0)
            probe.cast(11141068,ground=True)
            entity=probe.runtime.ensure().ledger()['entity']
            self.assertEqual(entity['template'],11113001)
            self.assertNotEqual(entity['actor'],self.flow.role['actor_id'])
            writes=[t for t in report['transport'] if t['packet']['opcode']=='0x58d']
            self.assertEqual(len(writes),1)
            self.assertIsNone(writes[0]['before_entity'])
            self.assertIsNone(writes[0]['after_entity'])
            self.assertEqual(writes[0]['receipts'],1)
            basic=[probe.cast(11141018) for _ in range(3)]
            self.assertTrue(all(r['immediate_result']['accepted'] for r in basic), basic)
            self.assertEqual([r['initial_phase']['stages'][0]['skill'] for r in basic],
                             skills.entry_skills.row(11141018)['subSkills']['values'])
            first=len(self.observations)
            attacks=[probe.cast(11141026) for _ in range(5)]
            expected=skills.entry_skills.row(11141026)['subSkills']['values']
            self.assertEqual([r['initial_phase']['stages'][0]['skill'] for r in attacks],expected)
            self.assertTrue(all(r['immediate_result']['accepted'] for r in attacks))
            damage=sum(r['hp_damage'] for r in attacks)
            committed=sum(d['damage'] for tag,d in self.observations[first:] if tag=='world_mob_hit')
            self.assertEqual(damage,committed)
            for root in (11141022,11141037,11141045,11141047,11141032,11141034):
                record=probe.cast(root)
                self.assertTrue(record['immediate_result']['accepted'],record)
                phases=[e['details'] for e in record['events']
                        if e['tag']=='career_world_entry_phase_committed']
                self.assertTrue(phases,root)
                self.assertTrue(all(p['reason'] is None for p in phases),phases)
            self.assertTrue(sister_hits)
            self.assertTrue(all(q['caster']==entity['actor'] for q in sister_hits))
            self.assertGreater(sum(q['damage'] for q in sister_hits),0)
            xp=probe.cast(11141070)
            self.assertEqual(xp['before']['powers'][4],(0,1000))
            self.assertEqual(xp['immediate_result']['reason'],'original_NeedsCostExtraFunc_blocked')
            self.assertEqual(xp['before']['powers'],xp['after']['powers'])
        unique=list({json.dumps(q,sort_keys=True):q for q in report['quotes']}.values())
        for q in unique:
            self.assertEqual(q['caster']['level'],1)
            factor=1.2 if sister_passive_policy in q['caster']['adapter_notes'] else 1
            for name,indices in (('external_attack',(7,8)),('internal_attack',(2,3))):
                for actual,index in zip(q['caster']['stats'][name],indices):
                    self.assertAlmostEqual(actual,self.session.profile['fight'][index]*factor)
            self.assertEqual(q['caster']['stats']['damage_enhance_level'],160)
            self.assertEqual(q['target']['level'],120)
            self.assertEqual(q['target']['stats']['external_defense'],1100)
            self.assertEqual(q['target']['stats']['internal_defense'],1100)
            self.assertEqual((q['target']['hp_floor'],q['target']['hp_damage_multiplier']),(0,1))
            for hit in q['plan']['hits']:
                self.assertAlmostEqual(hit['mitigation'],240/1340)
                level_delta=q['caster']['level']-q['target']['level']
                if q['caster']['kind']=='npc':level_delta=max(0,level_delta)
                expected_hit=.9+.1*(q['caster']['stats']['hit_rate']-1)-.1*q['target']['stats']['evasion_rate']+.005*level_delta
                self.assertAlmostEqual(hit['hit_chance'],max(.05,min(1,expected_hit)))
                self.assertEqual(hit['hit'],hit['rolls'][0]<hit['hit_chance'])
        total=initial_hp-self.mobs.entries['23']['hp'][0]
        self.assertEqual(total,sum(r['hp_damage'] for r in report['requests']))
        self.assertEqual(total,sum(q['plan']['damage'] for q in unique))
        print('fresh xueyi damage diagnosis:',dict(original_slices=len(sources),
              owner_damage=sum(q['plan']['damage'] for q in unique if q['caster']['kind']=='player'),
              sister_damage=sum(q['plan']['damage'] for q in unique if q['caster']['kind']=='npc'),
              committed_coattack_damage=sum(q['damage'] for q in sister_hits),
              sister_passive_observed=any(sister_passive_policy in q['caster']['adapter_notes'] for q in unique),
              mitigation=240/1340,tutorial_buff=20210008,
              requests=[(r['root'],r['hp_damage']) for r in report['requests']]))
        print('fresh xueyi normal sister:', dict(inputs=len(report['requests']),
              initial_hp=initial_hp, remaining_hp=self.mobs.entries['23']['hp'][0],
              five_input_damage=damage, committed_damage=committed,
              sister_damage=sum(q['damage'] for q in sister_hits),
              sister_actor=entity['actor'], quest=self.flow.store.state.story_opening,
              level=self.session.role['level']))
        self.assertEqual(tuple(skills.entries),learned)
        self.assertTrue(self.mobs.entries['23']['alive'])
        self.assertEqual(self.flow.store.state.story_opening,before.story_opening)
        self.flow.submit(16819,-1)
        loaded=PurchaseStore(self.flow.store.path,self.flow.store.actor,self.flow.store.policies).state
        self.assertEqual(loaded.story_opening,before.story_opening)
        self.assertEqual(loaded.actor_experience,before.actor_experience)
        self.assertEqual(loaded.wallets,before.wallets)
        self.assertEqual(self.session.role['level'],1)


class TutorialAttributeSourceTests(unittest.TestCase):
    def test_original_buff_operations_match_all_temporary_cache_values(self):
        from decimal import Decimal
        from pathlib import Path
        from types import SimpleNamespace
        from career_profiles import load_profiles
        from native_attribute_units import wire_precision
        from native_growth_profile import apply_sources
        from native_shenbing_profile import resources
        from story_opening import tutorial_base_profile,SNOW_START
        report=json.loads((Path(__file__).parent/'story_xueyi_tutorial_buff_resolution.json').read_bytes())
        source=report['tutorial_attributes']
        self.assertEqual(source['row_sha256'],'15093cc01ef8e228ad51032f4a806a8c1d889dba54352c2071b1f3ace4f1b5a4')
        maps=resources()[2]
        definitions=resources()[3]['attribute_definitions']
        aliases=dict(HPRestore='HP_RESTORE',MaxMP='MAX_MP',RisistCritMultiple='RISIST_CRIT_MULTIPLE',
            RisistCritRate='RISIST_CRIT_RATE',FengMangAtk='FENGMANG_ATK',FengMangDef='FENGMANG_DEF',
            CureEffect='CURE_EFFECT',AdjustZhanliGrind='ADJUST_ZHANLI_GRIND')
        base=copy.deepcopy(load_profiles(1)[11])
        base['primary'][5]=3
        for index in range(132,150):base['fight'][index]=123
        before=copy.deepcopy(base)
        state=SimpleNamespace(travel=dict(instance=None,location=SNOW_START))
        actual=tutorial_base_profile(base,state)
        expected=apply_sources(base,[dict(primary=[0,0,0,0,0,-3],fight=[0]*169)])
        checked=[]
        for action in source['actions']:
            if action['mName']!='ModifyProperty':continue
            name,operation,value=[p['mValue'] for p in action['mParams']]
            definition=definitions['E_RES_ATTR_'+aliases[name]] if name in aliases else definitions[maps[name]['enum_name']]
            index=int(definition['Id'])-1
            value=int(Decimal(value)/wire_precision(index,definition['m_fPrecision']))
            if operation=='ReplaceBasic':expected['fight'][index]=value
            else:
                self.assertEqual(operation,'Add')
                expected['fight'][index]+=value
            checked.append(index)
        for index in range(132,150):expected['fight'][index]=0
        self.assertEqual(actual['fight'],expected['fight'])
        self.assertEqual(actual['primary'],expected['primary'])
        self.assertEqual(actual['powers'][0:2],expected['fight'][0:2])
        self.assertEqual(base,before)
        self.assertEqual(len(checked),len(source['replacements'])+1)
        state.travel['location']=dict(SNOW_START,map_id=10038)
        self.assertIs(tutorial_base_profile(base,state),base)
        self.assertIs(tutorial_base_profile(base,SimpleNamespace()),base)
        state.travel['location']=None
        self.assertIs(tutorial_base_profile(base,state),base)
        base['_story_initial_map']=10038
        self.assertIs(tutorial_base_profile(base,state),base)
        base['_story_initial_map']=13950
        self.assertIn('_story_tutorial_buffs',tutorial_base_profile(base,state))


if __name__=='__main__':unittest.main()


class XueyiContinuousOfflineIntegrationTests(unittest.TestCase):
    """同一正式新角色/同Store连续离线链；16502的1753原Lua成功边仍未恢复。"""

    sample = XueyiFreshChainTests.sample
    place = XueyiFreshChainTests.place
    meet = XueyiFreshChainTests.meet
    reach_master_entry = XueyiFreshChainTests.reach_master_entry
    reach_master = XueyiFreshChainTests.reach_master
    reach_first_sparring = XueyiFreshChainTests.reach_first_sparring

    def setUp(self):
        from native_all_dungeon_content import supported_maps
        from native_dungeon_runtime import POLICY as DUNGEON_POLICY
        owner = self

        class ContinuousFlow(opening.OpeningTests):
            def submit(self, qid, expected=0):
                return owner.submit(qid, expected)

        self.flow = f = ContinuousFlow()
        f.setUp()
        self.addCleanup(lambda: self.assertFalse(f.fixture.root.exists(), 'TemporaryDirectory未清理'))
        self.addCleanup(f.doCleanups)
        f.session.close()
        root = f.fixture.root
        (root/'offline_world_mob_rules.json').write_text(json.dumps(dict(
            version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf-8')
        (root/'offline_dungeon_rules.json').write_text(json.dumps(dict(
            version=2, enabled=True, policy=DUNGEON_POLICY, content='all65',
            maps=sorted(supported_maps()))), encoding='utf-8')
        self.clock = Clock()
        self.sent = []
        self.terrain = TerrainBridge(self.clock)
        self.terrain.bind(self.sent.append)
        f.session = f.fixture.session = self.new_session()
        self.addCleanup(f.session.close)
        self.tx, self.rx = socket.socketpair()
        self.addCleanup(self.tx.close)
        self.addCleanup(self.rx.close)
        self.rx.settimeout(5)
        f.session.bind_connection(self.tx)
        f.fixture.login(f.session)
        self.actor_baseline = {r['actor_id'] for r in f.session.roles.roles}
        self.assertEqual(f.start(11), 13950)
        self.actor = f.role['actor_id']
        self.store_path = f.store.path
        self.assertTrue(self.store_path.is_relative_to(root))
        self.clock.now = f.store.state.story_opening['since']
        self.observations = []
        self.claimed = []
        self.cold_count = 0
        self.pending_cold = None
        self.bind_runtime(f.session)
        self.initial_assets = copy.deepcopy(f.store.state)
        self.start_state = (13950, f.store.state.story_opening['quest'], f.store.state.story_opening['bits'])
        original_select = f.fixture.select

        def fresh():
            f.session.calendar.initial()
            self.cold_store()
            self.pending_cold = (copy.deepcopy(f.store.state), copy.deepcopy(f.session.active[0].groups))
            f.session.close()
            session = self.new_session()
            session.bind_connection(self.tx)
            self.addCleanup(session.close)
            f.fixture.session = session
            return session

        def select(session, role):
            packets = original_select(session, role)
            f.store = session.active[2].store
            self.bind_runtime(session)
            if self.pending_cold is not None:
                saved, groups = self.pending_cold
                self.assertEqual(f.store.path, self.store_path)
                self.assertEqual(f.store.actor, self.actor)
                self.assertEqual(f.store.state, saved)
                self.assertEqual(session.active[0].groups, groups)
                self.assertEqual(f.store.state.powers, saved.powers)
                self.cold_count += 1
                self.pending_cold = None
            self.assertEqual({r['actor_id'] for r in session.roles.roles},
                             self.actor_baseline | {self.actor})
            return packets

        f.fixture.fresh = fresh
        f.fixture.select = select

    def new_session(self):
        return create_career_handlers(fixture.CANDIDATE,
            lambda *a, **kw: self.flow.fixture.events.append((a, kw)), terrain=self.terrain,
            partner_record_projection=fixture.partner_record_projection)[0]

    def bind_runtime(self, session):
        self.session = session
        self.world = session.npcs
        self.quick = session.calendar.force_quick
        self.mobs = session.world_mobs
        skills = session.active[0]
        for obj in (skills, skills.entry_skills, session.fashion_summons,
                    self.world, self.mobs, session.dungeon, session.travel, self.quick):
            obj.clock = self.clock
        self.mobs.rng = random.Random(0)
        self.mobs.emit = lambda tag, **details: self.observations.append((tag, details))

    def cold_store(self):
        f = self.flow
        self.assertEqual(f.store.path, self.store_path)
        self.assertEqual(PurchaseStore(f.store.path, f.store.actor, f.store.policies).state,
                         f.store.state)

    def submit(self, qid, expected=0):
        from story_opening import EVENT_REWARDS, REWARDS
        from story_skill_rewards import reward_skills
        f = self.flow
        self.clock.now = max(self.clock.now, f.session.calendar.force_quick.clock())
        f.session.world_experience.settle()
        before = copy.deepcopy(f.store.state)
        groups = copy.deepcopy(f.session.active[0].groups)
        packets = opening.OpeningTests.submit(f, qid, expected)
        if expected:
            self.assertEqual(f.store.state, before, ('拒交必须保留全资产', qid))
            self.assertEqual(f.session.active[0].groups, groups)
        else:
            self.assertNotIn(qid, self.claimed)
            self.claimed.append(qid)
            self.assertEqual(f.store.state.actor_experience, before.actor_experience)
            self.assertEqual(f.store.state.powers, before.powers)
            reward = REWARDS.get(qid)
            if reward:
                self.assertEqual(f.store.state.wallets['bound_silver'],
                                 before.wallets['bound_silver'] + reward['silver'])
                for good in reward['goods']:
                    if good['career'] not in (None, 11) or good['kind'] == 'skill':
                        continue
                    self.assertEqual(sum(item.template_id == good['id'] for item in f.store.state.items),
                                     sum(item.template_id == good['id'] for item in before.items) + good['count'])
                learned = reward_skills(qid, 11, f.session.role['level'])
                if learned:
                    self.assertEqual(f.store.state.story_opening['skill_grants'][str(qid)],
                                     dict(career=11, level=f.session.role['level'], skills=learned))
            elif qid in EVENT_REWARDS:
                event, silver, xiuwei, goods = EVENT_REWARDS[qid]
                for name, amount in (('bound_silver', silver), ('xiuwei', xiuwei)):
                    self.assertEqual(f.store.state.wallets.get(name, 0), before.wallets.get(name, 0) + amount)
                for tid in goods:
                    self.assertEqual(sum(item.template_id == tid for item in f.store.state.items),
                                     sum(item.template_id == tid for item in before.items) + 1)
            else:
                self.assertEqual(f.store.state.wallets, before.wallets)
            saved = copy.deepcopy(f.store.state)
            learned = copy.deepcopy(f.session.active[0].groups)
            opening.OpeningTests.submit(f, qid, -1)
            self.assertEqual(f.store.state, saved, ('防重复奖励', qid))
            self.assertEqual(f.session.active[0].groups, learned)
        self.cold_store()
        return packets

    def reload(self, mid):
        f = self.flow
        f.session = f.fixture.fresh()
        f.fixture.login(f.session)
        f.fixture.select(f.session, f.role)
        f.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.cold_store()

    def spar(self, slot, start_flow, expected_bits):
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        f = self.flow
        skills = self.session.active[0]
        spell = (ROOTS | DIRECT_ONLY)[11]
        self.mobs.poll_replies()
        target = self.mobs.points[str(slot)]
        position = target['x'] - 40, target['y'], 76526, target['layer']
        self.place(*position)
        entry = self.mobs.entries[str(slot)]
        self.assertIn(entry['actor'], self.mobs.visible)
        initial_hp = tuple(entry['hp'])
        before = copy.deepcopy(f.store.state)
        inputs = accepted = 0
        for attack in range(2000):
            if not entry['alive']:
                break
            self.sample(*position)
            self.session.handle_request(0x172, cast_request(spell, start_flow + attack,
                entry['actor'], actor=self.actor))
            inputs += 1
            if inputs == 1:
                self.assertTrue(skills.entry_skills.last_result.get('accepted'), skills.entry_skills.last_result)
            accepted += bool(skills.entry_skills.last_result.get('accepted'))
            self.clock.now += 1.2
            self.sample(*position)
            self.mobs.accepted(skills.poll_replies())
            entry = self.mobs.entries[str(slot)]
            if inputs % 200 == 0:
                print('continuous xueyi spar', slot, 'inputs', inputs, 'hp', entry['hp'], flush=True)
        self.assertFalse(entry['alive'], (slot, inputs, entry['hp']))
        self.assertEqual(entry['hp'][0], 0)
        self.assertEqual((f.store.state.story_opening['quest'], f.store.state.story_opening['bits']),
                         (16819, expected_bits))
        self.assertEqual(f.store.state.wallets, before.wallets)
        self.assertEqual(f.store.state.actor_experience, before.actor_experience)
        self.cold_store()
        f.submit(16819, -1)
        result = dict(slot=slot, inputs=inputs, accepted=accepted, initial_hp=initial_hp,
                      final_hp=tuple(entry['hp']), bits=expected_bits,
                      hp=f.store.state.powers[0], mp=f.store.state.powers[1])
        print('continuous xueyi natural victory', result, flush=True)
        return result

    def test_new_actor_same_store_continuous_offline_to16502_original1753_lock(self):
        from story_opening import CLOUD_CITY
        self.reach_first_sparring()
        battles = [self.spar(23, 40000, 5), self.spar(22, 50000, 6)]
        f = self.flow
        self.place(126652, 278971, 76526, 1)
        self.quick.story.poll()
        self.assertEqual(f.store.state.story_opening['bits'], 6)
        for point, bits in (((126652, 278971, 76526), 7), ((128693, 281499, 76526), 8)):
            self.place(*point)
            self.quick.story.poll()
            self.assertEqual(f.store.state.story_opening['bits'], bits)
        for slot, bits in ((40, 9), (30, 10)):
            self.meet(slot)
            self.quick.story.poll()
            self.assertEqual(f.store.state.story_opening['bits'], bits)
        f.submit(16819)
        f.submit(2664)
        self.assertEqual((f.store.state.story_opening['quest'], f.store.state.story_opening['bits']), (3302, 0))
        self.reload(13950)
        f.submit(3302, -1)
        material = next(item for item in f.store.state.items if item.template_id == 8104001)
        self.assertEqual(material.flags, 1)
        f.send(0x48a, struct.pack('>BBHi', 1, 2, material.position, 0))
        self.assertIn(5092, f.store.state.fashion_owned)
        self.assertEqual(f.store.state.story_opening['bits'], 1)
        f.submit(3302)
        self.quick.story.poll()
        f.send(0xd47, struct.pack('>III', 10038, 0, 0))
        self.assertNotIn('_story_tutorial_buffs', self.session.profile)
        f.submit(2665, -1)
        point = self.world.points['249']
        self.place(point['x'], point['y'], 0, point['layer'])
        self.assertIn(point['actor'], self.world.visible)
        f.send(0xcdc, struct.pack('>Q', point['actor']))
        f.send(opening.q.NPC_TALK_REQ, struct.pack('>IQi', 2665, point['actor'], 0))
        f.submit(2665)
        self.assertEqual((f.store.state.story_opening['quest'], f.store.state.story_opening['bits']), (2666, 0))
        self.reload(10038)
        # 旧helper按整秒任务since核对桥Buff完整时长；同一递增钟保留技能小数采样。
        self.quick.clock = lambda: int(self.clock.now)
        # 原helper只执行正式轻功/地面采样及生产tick事务；共用前两战的递增时钟。
        with patch('static.world_mobs.test_world_mob_runtime.Clock', return_value=self.clock):
            f.play_snow_flight(self.tx, self.rx)
        self.assertEqual((f.session.travel.location['map_id'], f.store.state.story_opening['quest'],
                          f.store.state.story_opening['bits']), (10046, 16502, 0))
        self.assertEqual(self.claimed, list(CLOUD_CITY[:CLOUD_CITY.index(16502)]))
        self.assertEqual(f.session.role['level'], 1)
        self.assertEqual(f.store.state.actor_experience, self.initial_assets.actor_experience)
        self.assertEqual(f.store.state.wallets['bound_silver'],
                         self.initial_assets.wallets['bound_silver'] + 7800)
        self.assertEqual(f.store.state.wallets.get('xiuwei', 0),
                         self.initial_assets.wallets.get('xiuwei', 0) + 1500)
        self.assertEqual([item.flags for item in f.store.state.items if item.template_id == 8103952], [1])
        self.assertNotIn('_story_tutorial_buffs', f.session.profile)
        self.reload(10046)
        saved = copy.deepcopy(f.store.state)
        groups = copy.deepcopy(f.session.active[0].groups)
        f.session.calendar.force_quick.story.poll()
        f.submit(16502, -1)
        f.submit(2801, -1)
        self.assertEqual(f.store.state, saved)
        self.assertEqual(f.session.active[0].groups, groups)
        self.assertEqual(f.store.state.powers[0][1], f.session.profile['powers'][0])
        self.assertEqual(f.store.state.powers[1][1], f.session.profile['powers'][1])
        self.cold_store()
        death_events = [(tag, details) for tag, details in self.observations if 'defeat' in tag or 'reviv' in tag]
        self.assertFalse(death_events, death_events)
        print('continuous xueyi FINAL', dict(actor=self.actor, start=self.start_state,
            end=(10046, 16502, 0), level=f.session.role['level'],
            experience=f.store.state.actor_experience, wallets=f.store.state.wallets,
            hp=f.store.state.powers[0], mp=f.store.state.powers[1],
            battles=battles, natural_enemies=2, cold=self.cold_count,
            claimed=len(self.claimed), offline_integration=True,
            original1753_success_source='missing_lua_body_and_success_edge'), flush=True)
