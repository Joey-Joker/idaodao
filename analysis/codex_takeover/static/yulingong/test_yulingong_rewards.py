import copy
import json
import struct
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))

from dungeon_journal import claim,reward_key
from native_dungeon_runtime import actor_id
from native_items import EquipmentItem
from native_purchase_store import ItemPolicy,PurchaseError,PurchaseStore
from native_yulingong import (battle_rows,prepare_death,prepare_victory,random_reward_items,
                             wood_reward_claimed,wood_reward_open,wood_reward_row,wood_reward_until)
from native_yulingong_reward import handle_talk
from static.tianbofu.test_tianbofu import ACTOR,POLICIES,ROLE,TestMall
from yulingong_catalog import resources
from yulingong_state import REWARD_SAVE_VERSION,SAVE_VERSION


def talk_request(npc):
    return struct.pack('>IIIIQI',36,0xCDC,0,1,ACTOR,0xCDC)+struct.pack('>Q',npc)


def wood_context():
    node=resources()['node_catalog']['17']
    captured=[actor_id(123,slot) for slot in (10,11,12,30)]
    boss=actor_id(123,31)
    return dict(id=123,map_id=41001,plane_id=41001,phase='complete',
        dead=[*captured,boss],
        created=1700000000,session='wood-reward-test',hp={},casts=[],
        origin=dict(map_id=10012,x=294306,y=170479,z=123,layer=0,direction=.25),
        location=dict(map_id=41001,x=0,y=0,z=0,layer=0,direction=0.),
        yulingong=dict(level=1,camp_pos=5,node_pos=1,node_id=int(node['Id']),training=False,
            double_drop=0,wave=1,wood=dict(phase='complete',score=80,rings=1,
                captured=captured,baby_buffs=4,reward_tier='high',reward_until=1700000600,
                boss_actor=boss)))


class YulingongRewardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        reward_ids={reward_id for node in resources()['node_catalog'].values()
                    for column in ('RandomReward1Id','RandomReward2Id')
                    for reward_id in node[column].split(';')}
        templates={template for reward_id in reward_ids
                   for template in resources()['common_rewards'][reward_id]['m_nItemIdArray']}
        self.policies=dict(POLICIES)
        self.policies.update({template:ItemPolicy('normal',9999,allowed_flags=(0,1))
                              for template in templates})
        self.path=Path(self.temp.name)/'role.json'
        self.mall=TestMall(self.path,policies=self.policies)
        self.mall.store.wall_clock=lambda:1700000000
        self.context=wood_context()
        self.instances=NS(context=self.context,mall=self.mall,yulingong_reward_claimed=set(),
            emit=lambda *args,**kwargs:None)
        reward=wood_reward_row(self.context)
        self.reward_actor=actor_id(self.context['id'],reward['boss_id'])

    def test_random_reward_rolls_both_authored_columns_deterministically(self):
        first=random_reward_items(self.context)
        self.assertEqual(first,random_reward_items(self.context))
        node=resources()['node_catalog']['17']
        rewards=resources()['common_rewards']
        pools=[[rewards[reward_id] for reward_id in node[column].split(';')]
               for column in ('RandomReward1Id','RandomReward2Id')]
        possible_counts={len(a['m_nItemIdArray'])+len(b['m_nItemIdArray'])
                         for a in pools[0] for b in pools[1]}
        self.assertIn(len(first),possible_counts)
        candidates={template for pool in pools for reward in pool for template in reward['m_nItemIdArray']}
        self.assertTrue(all(item['template'] in candidates for item in first))
        self.assertTrue(all(item['bound'] for item in first))

    def test_wood_victory_sets_six_hundred_second_reward_deadline(self):
        context=wood_context()
        context['phase']='active'
        context['yulingong']['wood']['phase']='boss'
        context['yulingong']['wood'].pop('reward_until')
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.travel['instance']=context
        prepare_victory(proposed,battle_rows(context),now=1700000000)
        self.assertEqual(proposed.travel['instance']['yulingong']['wood']['reward_until'],1700000600)

    def test_regular_node_victory_persists_one_deterministic_reward_queue(self):
        node=resources()['node_catalog']['1']
        context=dict(id=321,map_id=int(node['MapId']),plane_id=int(node['PlaneId']),phase='active',
            dead=[],yulingong=dict(level=1,camp_pos=1,node_pos=1,node_id=1,training=False,
                double_drop=0,wave=0))
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.travel['instance']=context
        rows=battle_rows(context)
        for row in rows:prepare_death(proposed,rows,actor_id(context['id'],row['boss_id']))
        pending=proposed.travel['dungeons']['pending']
        key=reward_key('yulingong:321:1')
        self.assertEqual(list(pending),[key])
        self.assertEqual(pending[key]['items'],random_reward_items(context))

    def test_wood_reward_survives_full_bag_and_is_claimed_once_after_restart(self):
        original_deliver=self.mall.store._deliver
        self.mall.store._deliver=lambda *_args,**_kwargs:(_ for _ in ()).throw(PurchaseError('Bag is full'))
        packets=handle_talk(self.instances,talk_request(self.reward_actor))
        self.assertEqual(int.from_bytes(packets[-1][4:8],'big'),0x1343)
        key=reward_key('yulingong:123:17')
        pending=self.mall.store.state.travel['dungeons']['pending']
        self.assertIn(key,pending)
        expected=pending[key]['items']
        self.assertEqual(self.mall.store.state.items,[])

        self.mall.store._deliver=original_deliver
        restored=TestMall(self.path,policies=self.policies)
        restored.store.wall_clock=lambda:1700000000
        fresh_instances=NS(context=self.context,mall=restored,yulingong_reward_claimed=set(),emit=lambda *_a,**_k:None)
        handle_talk(fresh_instances,talk_request(self.reward_actor))
        delivered=restored.store.state.travel['dungeons']
        self.assertNotIn(key,delivered['pending'])
        self.assertIn(key,delivered['delivered'])
        self.assertEqual(sum(item.count for item in restored.store.state.items),len(expected))

        before=copy.deepcopy(restored.store.state.items)
        handle_talk(fresh_instances,talk_request(self.reward_actor))
        self.assertEqual(restored.store.state.items,before)

    def test_full_bag_queued_reward_survives_expiry_and_reload_then_delivers_once(self):
        self.mall=TestMall(self.path,policies=self.policies,
            items=[EquipmentItem(200,index+1,index,500) for index in range(32)])
        deadline=self.context['yulingong']['wood']['reward_until']
        self.mall.store.wall_clock=lambda:deadline-1
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.travel['instance']=copy.deepcopy(self.context)
        self.mall.store._commit(proposed)
        self.instances.mall=self.mall
        self.instances.context=self.mall.store.state.travel['instance']
        before_items=copy.deepcopy(self.mall.store.state.items)

        self.assertIsNotNone(handle_talk(self.instances,talk_request(self.reward_actor)))
        key=reward_key('yulingong:123:17')
        queued=copy.deepcopy(self.mall.store.state.travel['dungeons']['pending'][key])
        self.assertEqual(queued['items'],random_reward_items(self.context))
        self.assertEqual(self.mall.store.state.items,before_items)
        self.assertNotIn(key,self.mall.store.state.travel['dungeons']['delivered'])
        self.assertTrue(wood_reward_claimed(self.instances.context,self.mall.store.state.travel))

        restored=TestMall(self.path,policies=self.policies)
        restored.store.wall_clock=lambda:deadline+1
        context=restored.store.state.travel['instance']
        fresh_instances=NS(context=context,mall=restored,yulingong_reward_claimed=set(),
            emit=lambda *_a,**_k:self.fail('过期对话不应触发领奖事件'))
        before=copy.deepcopy(restored.store.state);raw=self.path.read_bytes()
        self.assertFalse(wood_reward_open(context,restored.store.wall_clock()))
        self.assertIsNone(handle_talk(fresh_instances,talk_request(self.reward_actor)))
        self.assertEqual(claim(restored.store),[])
        self.assertEqual(restored.store.state,before)
        self.assertEqual(self.path.read_bytes(),raw)

        restored.store.commit_inventory([],restored.store.state.powers,restored.store.state.ready_at)
        self.assertEqual(claim(restored.store),[queued])
        expected=Counter()
        for item in queued['items']:expected[(item['template'],int(item['bound']))]+=item['count']
        actual=Counter()
        for item in restored.store.state.items:actual[(item.template_id,item.flags)]+=item.count
        self.assertEqual(actual,expected)
        self.assertNotIn(key,restored.store.state.travel['dungeons']['pending'])
        self.assertEqual(restored.store.state.travel['dungeons']['delivered'].count(key),1)
        self.assertTrue(wood_reward_claimed(context,restored.store.state.travel))

        before=copy.deepcopy(restored.store.state);raw=self.path.read_bytes()
        self.assertEqual(claim(restored.store),[])
        reopened=TestMall(self.path,policies=self.policies)
        reopened.store.wall_clock=lambda:deadline+2
        self.assertEqual(claim(reopened.store),[])
        self.assertEqual(reopened.store.state.items,before.items)
        self.assertEqual(reopened.store.state.travel,before.travel)
        self.assertEqual(self.path.read_bytes(),raw)

    def test_old_completed_save_without_deadline_does_not_get_a_new_reward_window(self):
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.travel['instance']=copy.deepcopy(self.context)
        self.mall.store._commit(proposed)
        document=json.loads(self.path.read_text(encoding='utf-8'))
        document['version']=SAVE_VERSION
        self.path.write_text(json.dumps(document),encoding='utf-8')
        with self.assertRaisesRegex(PurchaseError,'震木事件状态错误'):
            TestMall(self.path,policies=self.policies)

        del document['travel']['instance']['yulingong']['wood']['reward_until']
        self.path.write_text(json.dumps(document),encoding='utf-8')
        restored=TestMall(self.path,policies=self.policies)
        restored.store.wall_clock=lambda:1700000001
        context=restored.store.state.travel['instance']
        self.assertNotIn('reward_until',context['yulingong']['wood'])
        self.assertEqual(wood_reward_until(context),0)
        self.assertFalse(wood_reward_open(context,restored.store.wall_clock()))
        instances=NS(context=context,mall=restored,yulingong_reward_claimed=set(),
            emit=lambda *_a,**_k:self.fail('旧存档不应重新获得领奖窗口'))
        before=copy.deepcopy(restored.store.state);raw=self.path.read_bytes()
        self.assertIsNone(handle_talk(instances,talk_request(self.reward_actor)))
        self.assertEqual(restored.store.state,before)
        self.assertEqual(self.path.read_bytes(),raw)

        restored.store._commit(copy.deepcopy(restored.store.state))
        self.assertGreaterEqual(json.loads(self.path.read_text(encoding='utf-8'))['version'],REWARD_SAVE_VERSION)
        reopened=TestMall(self.path,policies=self.policies)
        reopened.store.wall_clock=lambda:1700000002
        context=reopened.store.state.travel['instance']
        self.assertNotIn('reward_until',context['yulingong']['wood'])
        self.assertFalse(wood_reward_open(context,reopened.store.wall_clock()))
        instances.context=context;instances.mall=reopened
        self.assertIsNone(handle_talk(instances,talk_request(self.reward_actor)))
        self.assertNotIn('dungeons',reopened.store.state.travel)
        self.assertEqual(reopened.store.state.items,[])

    def test_reward_deadline_rejects_invalid_types_and_range_when_loading(self):
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.travel['instance']=copy.deepcopy(self.context)
        self.mall.store._commit(proposed)
        document=json.loads(self.path.read_text(encoding='utf-8'))
        self.assertGreaterEqual(document['version'],REWARD_SAVE_VERSION)
        for deadline in (None,True,False,1700000600.0,'1700000600',-1,2**63):
            with self.subTest(deadline=deadline):
                document['travel']['instance']['yulingong']['wood']['reward_until']=deadline
                self.path.write_text(json.dumps(document),encoding='utf-8')
                raw=self.path.read_bytes()
                with self.assertRaisesRegex(PurchaseError,'震木事件状态错误'):
                    TestMall(self.path,policies=self.policies)
                self.assertEqual(self.path.read_bytes(),raw)


if __name__=='__main__':unittest.main()
