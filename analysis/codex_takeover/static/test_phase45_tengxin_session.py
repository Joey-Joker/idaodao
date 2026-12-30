"""原61951引导至普通衍心、装备及冷登录，全部使用系统临时角色。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'static')]

from native_purchase_store import Offer
from native_role_store import save_roles
from native_world_npcs import npc_actor_id
import quest_protocol as quest
from static import test_career_session_integration as flow
from static.mall.emulate_empty_actor import CPU
from static.xinfa import test_tengxin as planning
import xinfa_tengxin_intro as intro
from xinfa_skills import equipped_skills
from xinfa_tengxin import POLICY
import xinfa_catalog as catalog


class TengxinIntroSourceTests(unittest.TestCase):
    def test_exact_quest_rewards_target_and_designer_instance(self):
        d=intro.DATA;p=Path(d['sources']['quest']['path']);raw=p.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),d['sources']['quest']['sha256'])
        root=ET.fromstring(raw.replace(b' [XlsProp]="1"',b'').replace(b' [XlsProp]="0"',b''))
        row=next(r for r in root.iter('mQuests') if r.get('dwQuestID')=='61951')
        self.assertEqual(row.attrib,d['quest_attributes'])
        self.assertEqual(row.find('request')[0].get('dwGoalParam1'),str(d['npc']['template_id']))
        rewards=[dict(template_id=int(r.get('dwItemReward')),count=int(r.get('nItemRewardCount')),
            flags=int(r.get('bBinding')=='true')) for r in row.find('regularItemReward') if int(r.get('dwItemReward'))]
        self.assertEqual(rewards,d['rewards'])
        point=d['sources']['designer'];raw=(ROOT.parents[1]/point['source']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),point['sha256'])
        node=next(r for r in ET.fromstring(raw).iter('DesignerItem') if r.get('InstanceID')=='50' and r.get('MapID')=='10097')
        self.assertEqual(node.attrib,point['attributes'])
        self.assertEqual(d['npc']['position'],dict(x=int(node.get('PosX')),y=int(node.get('PosY'))))

    def test_acceptance_level_validation_and_completion_are_separate(self):
        state=SimpleNamespace(cultivation={'xinfa':{}})
        self.assertFalse(intro.prepare(state,dict(level=149),1800000000))
        self.assertEqual(state.cultivation['xinfa'],{})
        self.assertTrue(intro.prepare(state,dict(level=150),1800000000))
        self.assertFalse(intro.prepare(state,dict(level=150),1800000001))
        progress=state.cultivation['xinfa'];row=progress[intro.FIELD]
        intro.validate(row);held,done=intro.snapshot(progress,150)
        self.assertEqual(([q.quest_id for q in held],done,intro.quest_states(progress)),([61951],set(),{}))
        row['bits']=1
        self.assertEqual(intro.quest_states(progress),{})
        row['committed']=True;intro.validate(row)
        self.assertEqual(intro.snapshot(progress,150),([],{61951}))
        self.assertEqual(intro.quest_states(progress),{'61951':4})
        for change in (dict(bits=True),dict(bits=2),dict(since=0),dict(committed=1),dict(bits=0)):
            with self.subTest(change=change),self.assertRaises(ValueError):intro.validate(dict(row,**change))
        with self.assertRaises(ValueError):intro.validate(None)


class OrdinaryTengxinSessionTests(unittest.TestCase):
    def setUp(self):
        self.base=flow.CareerSessionTests();self.base.setUp();self.addCleanup(self.base.tearDown)
        self.role=dict(self.base.session.roles.roles[0],career=5,level=150)
        save_roles(self.base.root/'offline_roles.json',[self.role])
        self.enter()
        self.tick=4500

    def enter(self):
        self.session=self.base.fresh();self.addCleanup(self.session.close)
        self.base.login(self.session);packets=self.base.select(self.session,self.role)
        self.mall=self.session.active[2];self.store=self.mall.store
        ready=flow.partner_request(0xd47,self.role['actor_id'],struct.pack('>III',self.session.travel.location['map_id'],0,0))
        return [*packets,*self.session.handle_request(0xd47,ready)]

    def request(self,mid,body):
        self.tick+=1
        return struct.pack('>IIQQI',28+len(body),mid,self.tick,self.role['actor_id'],mid)+body

    def prepare_world(self):
        npc=intro.DATA['npc'];world=self.session.npcs
        world.scene_ready(npc['map_id']);self.session.scene_ready=True
        point=world.points[str(npc['instance_id'])]
        world.position=(npc['position']['x'],npc['position']['y'],100,point['layer'])
        world.physical_position=None;world.native_position_seen=False
        world.visible.add(point['actor']);world.talking=point['actor']
        world.heights[str(npc['instance_id'])]=100
        world.height_details[str(npc['instance_id'])]=dict(z_factor=2,physical_z=200)
        return world,point

    def stock(self,template):return sum(i.count for i in self.store.state.items if i.template_id==template)

    def saved(self):return deepcopy(self.store.state),self.store.path.read_bytes()

    def commit_request(self):return self.request(quest.COMMIT_REQ,struct.pack('>IBI',intro.QUEST,0,0))

    def assert_commit(self,packets,error=0):
        reply,=[p for p in packets if flow.op(p)==quest.COMMIT_RSP]
        self.assertEqual(struct.unpack_from('>Ii',reply,12),(intro.QUEST,error),self.base.events[-5:])

    def test_original_intro_awards_ordinary_rolls_equip_and_cold_login(self):
        self.assertIn(intro.FIELD,self.store.state.cultivation['xinfa'])
        self.assertNotIn('quest_states',self.session.role)
        world,point=self.prepare_world()
        self.assertEqual(point['actor'],npc_actor_id(10097,50))
        self.assertTrue(world._story_visible(point))
        before=self.saved();self.assert_commit(self.session.handle_request(quest.COMMIT_REQ,self.commit_request()),-1)
        self.assertEqual(self.saved(),before)
        world.talking=None
        self.session.handle_request(0xcdc,self.request(0xcdc,struct.pack('>Q',point['actor'])))
        self.assertEqual(world.talking,point['actor'])
        talk=self.request(quest.NPC_TALK_REQ,struct.pack('>IQi',intro.QUEST,point['actor'],0))
        self.session.handle_request(quest.NPC_TALK_REQ,talk)
        self.assertEqual(self.store.state.cultivation['xinfa'][intro.FIELD]['bits'],1)
        self.assertFalse(self.store.state.cultivation['xinfa'][intro.FIELD]['committed'])
        before=self.saved();raw=self.commit_request();counts=(self.stock(151104),self.stock(151301))
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('phase45 intro write failure')) as write:
            self.assert_commit(self.session.handle_request(quest.COMMIT_REQ,raw),-1)
        write.assert_called_once();self.assertEqual(self.saved(),before)
        self.assert_commit(self.session.handle_request(quest.COMMIT_REQ,raw))
        self.assertEqual((self.stock(151104),self.stock(151301)),(counts[0]+1,counts[1]+15))
        self.assertTrue(all(i.flags==1 for i in self.store.state.items if i.template_id in (151104,151301)))
        self.assertTrue(self.store.state.cultivation['xinfa'][intro.FIELD]['committed'])
        before=self.saved();self.assert_commit(self.session.handle_request(quest.COMMIT_REQ,raw))
        self.assertEqual(self.saved(),before);self.assertFalse(world._story_visible(point))
        cancel=self.request(quest.CANCEL_REQ,struct.pack('>I',intro.QUEST))
        replies=self.session.handle_request(quest.CANCEL_REQ,cancel)
        ack,=[p for p in replies if flow.op(p)==quest.CANCEL_RSP]
        self.assertEqual(struct.unpack_from('>Ii',ack,12),(intro.QUEST,-1))
        self.assertEqual(self.saved(),before)
        draft=deepcopy(self.store.state);draft.cultivation['xinfa'].update(planning.TengxinTests().state())
        draft.wallets['silver']=720000
        self.store._deliver(draft,Offer('fixture.phase45.scroll',151102,2,'points',0,1),1)
        self.store._commit(draft);self.mall._restore()
        old=deepcopy(self.store.state.cultivation['xinfa']['bag']);wallets=deepcopy(self.store.state.wallets)
        for item in (151104,151102):
            raw=self.request(0x456c,struct.pack('>Hii',2,item,1))
            packets=self.session.handle_request(0x456c,raw)
            reply,=[p for p in packets if flow.op(p)==0x456d]
            self.assertEqual(struct.unpack_from('>i',reply,12)[0],0,self.base.events[-5:])
            self.assertEqual(CPU(reply[12:]).run(0x3985f80),(0,len(reply)-12))
            before=self.saved();self.session.handle_request(0x456c,raw);self.assertEqual(self.saved(),before)
        state=self.store.state.cultivation['xinfa']
        self.assertEqual(state['bag'],old);self.assertEqual(self.store.state.wallets,wallets)
        self.assertEqual(len(state['new_bag']),2);self.assertEqual(state['milestones']['1']['total_count'],1)
        self.assertTrue(all(r['local_roll_policy']==POLICY for r in state['new_bag'].values()))
        raw=self.request(0x45af,struct.pack('>HBB',0,0,1));packets=self.session.handle_request(0x45af,raw)
        ack,=[p for p in packets if flow.op(p)==0x45b0];self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
        state=self.store.state.cultivation['xinfa'];skills=equipped_skills(state)
        self.assertEqual(state['pages_new']['0']['0'],0);self.assertTrue(skills)
        self.assertTrue(set(skills)<=set(self.session.profile['skills']))
        row=state['new_bag']['0'];_,costs,materials,_=catalog.yanxi_quote(row,0)
        self.assertEqual((costs,materials),({'silver':180000},[dict(template_id=151301,count=12)]))
        material=self.stock(151301);money=self.store.state.wallets['silver'];pity=deepcopy(state['milestones'])
        raw=self.request(0x4572,struct.pack('>iB',0,0));packets=self.session.handle_request(0x4572,raw)
        ack,=[p for p in packets if flow.op(p)==0x4573];self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
        state=self.store.state.cultivation['xinfa']
        self.assertEqual(state['new_bag']['0']['bitmap'][0],1)
        self.assertEqual((self.stock(151301),self.store.state.wallets['silver']),(material-12,money-180000))
        self.assertEqual(state['milestones'],pity)
        before_retry=self.saved();self.session.handle_request(0x4572,raw);self.assertEqual(self.saved(),before_retry)
        before=deepcopy(state);packets=self.enter()
        self.assertEqual(self.store.state.cultivation['xinfa'],before)
        fulls=[p for p in packets if flow.op(p)==0x45ac];self.assertTrue(fulls)
        for full in fulls:self.assertEqual(CPU(full[12:]).run(0x39897c0),(0,len(full)-12))
        self.assertEqual((self.stock(151104),self.stock(151102)),(counts[0],1))

    def test_intro_rejects_wrong_npc_range_layer_map_and_unopened_dialog(self):
        world,point=self.prepare_world();base_position=world.position
        for change in ('far','layer','map','dialog','actor','index'):
            with self.subTest(change=change):
                world.position=base_position;world.map_id=10097;world.talking=point['actor']
                actor=point['actor'];index=0
                if change=='far':world.position=(base_position[0]+301,*base_position[1:])
                if change=='layer':world.position=(*base_position[:3],base_position[3]+1)
                if change=='map':world.map_id=10010
                if change=='dialog':world.talking=None
                if change=='actor':actor+=1
                if change=='index':index=1
                before=self.saved()
                raw=self.request(quest.NPC_TALK_REQ,struct.pack('>IQi',intro.QUEST,actor,index))
                self.session.handle_request(quest.NPC_TALK_REQ,raw)
                self.assertEqual(self.saved(),before)
        self.assertFalse(self.store.state.cultivation['xinfa'][intro.FIELD]['committed'])


if __name__=='__main__':unittest.main()
