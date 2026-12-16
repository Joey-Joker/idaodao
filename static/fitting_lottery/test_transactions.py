"""验证真实存档中的扣券、奖励、保底、重送及失败回滚。"""
from pathlib import Path
import copy
import json
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_fitting_lottery import FittingLottery,SEASONS
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_items import NormalItem,EquipmentItem

ACTOR=0x10000034fa033
NONCE='a'*32


def request(mid,values,sequence=1,actor=ACTOR):
    return struct.pack('>IIIIQI',28+4*len(values),mid,0,sequence,actor,mid)+struct.pack('>'+len(values)*'i',*values)


class Mall:
    def __init__(self,store):self.store=store;self.actor=store.actor
    def snapshot_packets(self,state=None):return []
    def _restore(self):pass


class Transactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'role.json'
        self.store=PurchaseStore(self.path,ACTOR,self.policies,
            initial_items=[NormalItem(3000728,100,1000,0,flags=1),NormalItem(3000774,101,1000,1,flags=1)],
            initial_wallets=dict(points=1000000,bound_points=1000000,score=0))
        self.service=FittingLottery(Mall(self.store),NONCE,lambda *args,**kw:None,randbelow=lambda n:1)
    def tearDown(self):self.temp.cleanup()
    def amount(self,tid):return sum(i.count for i in self.store.state.items if i.template_id==tid)
    def pool(self):return self.store.state.fitting_lottery['pools']['36']
    def seed_pool(self,count,guarantee=0,extra=0):
        self.store.state.fitting_lottery['pools']['36']=dict(count=count,guarantee=[guarantee]*5,groups={},special=0,extra=extra)
    def test_single_ten_replay_reload_and_other_character(self):
        before=dict(self.store.state.wallets);req=request(0x68b2,(36,71,0))
        result=self.service.handle_request(0x68b2,req)
        self.assertEqual(self.amount(3000728),999);self.assertEqual(self.pool()['count'],1)
        item=next(i for i in self.store.state.items if i.template_id==8110311)
        self.assertIsInstance(item,EquipmentItem);self.assertEqual(item.flags,0)
        saved=self.path.read_bytes();self.assertEqual(result,self.service.handle_request(0x68b2,req))
        self.assertEqual(saved,self.path.read_bytes())
        self.service.handle_request(0x68b2,request(0x68b2,(36,72,0),2))
        self.assertEqual(self.amount(3000728),989);self.assertEqual(self.pool()['count'],11)
        self.assertEqual(self.store.state.wallets,before)
        reloaded=PurchaseStore(self.path,ACTOR,self.policies)
        self.assertEqual(reloaded.state.fitting_lottery,self.store.state.fitting_lottery)
        self.assertEqual(PurchaseStore(self.path.with_name('other.json'),ACTOR+1,self.policies).state.fitting_lottery['pools'],{})
    def test_bound_pool_reward_flags(self):
        self.service.randbelow=lambda n:0
        self.service.handle_request(0x68b2,request(0x68b2,(37,73,0)))
        self.assertEqual(self.amount(3000774),999)
        self.assertEqual(next(i.flags for i in self.store.state.items if i.template_id==8110311),1)
    def test_same_equipment_template_draw_replies_point_to_the_new_instance(self):
        guids=[]
        for tick in (1,2):
            packet=next(p for p in self.service.handle_request(0x68b2,request(0x68b2,(36,71,0),tick))
                        if int.from_bytes(p[4:8],'big')==0x68b3)
            self.assertEqual(struct.unpack_from('>5i',packet,12),(0,36,71,0,1))
            guid=struct.unpack_from('>Q',packet,60)[0]
            self.assertEqual(self.store.state.items[-1].guid,guid)
            self.assertEqual(self.store.state.items[-1].template_id,8110311)
            guids.append(guid)
        self.assertNotEqual(*guids)

    def test_old_session_cannot_overwrite_another_sessions_draw(self):
        self.store._commit(self.store.state)
        old_store=PurchaseStore(self.path,ACTOR,self.policies)
        old=FittingLottery(Mall(old_store),'b'*32,lambda *args,**kw:None,randbelow=lambda n:1)
        self.service.handle_request(0x68b2,request(0x68b2,(36,71,0)))
        saved=self.path.read_bytes()
        packet,=old.handle_request(0x68b2,request(0x68b2,(36,71,0),2))
        self.assertLess(struct.unpack_from('>i',packet,12)[0],0)
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.amount(3000728),999)
    def test_all_seven_seasons_single_ten_and_separate_progress(self):
        original=copy.deepcopy(self.store.state)
        self.service.randbelow=lambda n:n-1
        for season in SEASONS:
            for activity_id in season:
                with self.subTest(activity=activity_id):
                    self.store.state=copy.deepcopy(original)
                    row=self.service.catalog['lucky_draw'][str(activity_id)]
                    single=self.service.catalog['configs'][str(row['nOneSSRId'])]
                    self.service.handle_request(0x68b2,request(0x68b2,(activity_id,row['nOneSSRId'],0),activity_id*2))
                    self.service.handle_request(0x68b2,request(0x68b2,(activity_id,row['nTenSSRId'],0),activity_id*2+1))
                    self.assertEqual(self.amount(single['nItemId']),989)
                    self.assertEqual(set(self.store.state.fitting_lottery['pools']),{str(single['nPoolId'])})
                    self.assertEqual(self.store.state.fitting_lottery['pools'][str(single['nPoolId'])]['count'],11)
        self.store.state=copy.deepcopy(original)
        for seq,(activity,ssr)in enumerate(((16,31),(36,71),(19,37),(37,73)),1):
            self.service.handle_request(0x68b2,request(0x68b2,(activity,ssr,0),seq))
        self.assertEqual({k:r['count']for k,r in self.store.state.fitting_lottery['pools'].items()},
                         {'16':1,'36':1,'17':1,'37':1})
    def test_first_season_daily_limit_and_next_day(self):
        self.service.clock=lambda:1794390000
        self.service.handle_request(0x68b2,request(0x68b2,(16,31,0)))
        pool=self.store.state.fitting_lottery['pools']['16'];self.assertEqual(pool['daily'],1)
        pool['daily']=99999;before=copy.deepcopy(self.store.state)
        self.service.handle_request(0x68b2,request(0x68b2,(16,31,0),2))
        self.assertEqual(self.store.state,before)
        self.service.clock=lambda:1794390000+86400
        self.service.handle_request(0x68b2,request(0x68b2,(16,31,0),3))
        self.assertEqual(self.store.state.fitting_lottery['pools']['16']['daily'],1)
        reloaded=PurchaseStore(self.path,ACTOR,self.policies)
        self.assertEqual(reloaded.state.fitting_lottery,self.store.state.fitting_lottery)
    def test_committed_draw_progress_and_milestone_sync(self):
        import achievement_protocol as wire
        import native_achievements
        from native_achievements import Achievements

        state=copy.deepcopy(self.store.state)
        state.fitting_lottery['pools']['16']=dict(count=9798,guarantee=[0]*5,groups={},special=0,extra=0)
        self.store._commit(state)
        coordinator=SimpleNamespace(
            active=[None,None,SimpleNamespace(store=self.store)],
            scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            role=dict(career=5,level=150),
            profile={'_ratings':dict(gongli=0,zhanli=0),'fight':[0]*169},
            fitting_lottery=self.service,
            social=SimpleNamespace(achievement_family_context=lambda:(0,(False,False))))
        achievements=Achievements(coordinator,lambda *args,**kwargs:None)
        with patch.object(native_achievements.time,'monotonic',return_value=10):
            packets=achievements.sync()
        self.assertIn(wire.build_requirement_value(6920,9798),packets)

        self.service.handle_request(0x68b2,request(0x68b2,(16,31,0),1))
        self.assertEqual(self.store.state.fitting_lottery['pools']['16']['count'],9799)
        with patch.object(native_achievements.time,'monotonic',return_value=12):
            packets=achievements.sync()
        self.assertIn(wire.build_requirement_value(6920,9799),packets)

        replies=self.service.handle_request(0x68b2,request(0x68b2,(16,31,0),2))
        self.assertEqual(self.store.state.fitting_lottery['pools']['16']['count'],9800)
        self.assertIn('37573',self.store.state.achievements['completed'])
        self.assertEqual(sum(int.from_bytes(packet[4:8],'big')==0x1D6E for packet in replies),1)
        with patch.object(native_achievements.time,'monotonic',return_value=14):
            packets=achievements.sync()
        self.assertIn(wire.build_requirement_value(6920,9800),packets)

    def test_crossing_milestone_confirms_draw_and_achievement_during_inventory_sync_failure(self):
        state = copy.deepcopy(self.store.state)
        state.fitting_lottery['pools']['16'] = dict(count=9799, guarantee=[0] * 5,
                                                 groups={}, special=0, extra=0)
        self.store._commit(state)
        raw = request(0x68b2, (16, 31, 0))
        with patch.object(self.service.mall, '_restore', side_effect=OSError('bag refresh failed')), \
                patch.object(self.service.mall, 'snapshot_packets', side_effect=OSError('bag packet failed')):
            replies = self.service.handle_request(0x68b2, raw)
            saved = self.path.read_bytes()
            replay = self.service.handle_request(0x68b2, raw)
        with patch.object(self.service.mall, '_restore', wraps=self.service.mall._restore) as restored:
            recovered = self.service.handle_request(0x68b2, raw)
        restored.assert_called_once_with()
        self.assertEqual(self.path.read_bytes(), saved)

        cold = PurchaseStore(self.path, ACTOR, self.policies).state
        self.assertEqual(cold.fitting_lottery['pools']['16']['count'], 9800)
        stamp = cold.achievements['completed']['37573']
        receipt, = (bytes.fromhex(value) for value in cold.fitting_lottery['history'].values())
        for packets in (replies, replay, recovered):
            self.assertIn(receipt, packets)
            self.assertIn((37573, 0, stamp), [struct.unpack_from('>IiI', packet, 12)
                                              for packet in packets
                                              if int.from_bytes(packet[4:8], 'big') == 0x1d6e])

    def test_custom_spin_uses_actual_count_and_rejects_ten_config(self):
        replies=self.service.handle_request(0x68b2,request(0x68b2,(36,71,12)))
        self.assertEqual(self.amount(3000728),988);self.assertEqual(self.pool()['count'],12)
        draw=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x68b3)
        self.assertEqual(struct.unpack_from('>5i',draw,12),(0,36,71,12,12))
        before=copy.deepcopy(self.store.state)
        self.service.handle_request(0x68b2,request(0x68b2,(36,72,10),2))
        self.assertEqual(self.store.state,before)
    def test_extra_output_overflow_does_not_consume(self):
        before=copy.deepcopy(self.store.state)
        events=[];self.service.emit=lambda kind,**fields:events.append((kind,fields))
        # 单独验证原wire结果上限，避免先因200件装备塞满背包而退出。
        with patch.object(self.service,'grant',return_value=200):
            replies=self.service.handle_request(0x68b2,request(0x68b2,(36,71,200)))
        self.assertEqual(self.store.state,before);self.assertFalse(self.path.exists())
        self.assertLess(struct.unpack_from('>i',replies[0],12)[0],0)
        self.assertIn('原协议上限',events[-1][1]['reason'])
    def test_fixed_count_and_quality_guarantee(self):
        self.seed_pool(9)
        self.service.handle_request(0x68b2,request(0x68b2,(36,71,0)))
        self.assertEqual(self.pool()['groups']['1050'][1],1)
        self.seed_pool(199,199);self.service.randbelow=lambda n:n-1
        self.service.handle_request(0x68b2,request(0x68b2,(36,71,0),2))
        selected=list(self.pool()['groups'])
        self.assertTrue(any(self.service.catalog['groups'][k]['eQuality']>=2 for k in selected))
        self.assertEqual(self.pool()['guarantee'][2],0)
    def test_extra_reward_and_milestone_claim_once(self):
        self.seed_pool(159,extra=159)
        self.service.handle_request(0x68b2,request(0x68b2,(36,71,0)))
        self.assertEqual(self.pool()['groups']['1037'][1],1);self.assertEqual(self.pool()['extra'],0)
        self.pool()['count']=500
        claim=request(0x68b4,(36,),2);self.service.handle_request(0x68b4,claim)
        saved=self.path.read_bytes();self.assertEqual(self.store.state.fitting_lottery['claimed']['36'],500)
        self.service.handle_request(0x68b4,claim);self.assertEqual(self.path.read_bytes(),saved)
        self.service.handle_request(0x68b4,request(0x68b4,(36,),3));self.assertEqual(self.path.read_bytes(),saved)
    def test_full_bag_and_disk_failure_do_not_consume(self):
        policy=self.policies[8110311]
        self.store.state.items=[NormalItem(3000728,100,1000,0,flags=1)]+[
            EquipmentItem(8110311,200+p,p,policy.durability)for p in range(1,32)]
        before=copy.deepcopy(self.store.state)
        self.service.handle_request(0x68b2,request(0x68b2,(36,71,0)))
        self.assertEqual(self.store.state,before);self.assertFalse(self.path.exists())
        self.store.state.items=self.store.state.items[:1];before=copy.deepcopy(self.store.state)
        with patch.object(self.store,'_commit',side_effect=OSError('test disk failure')):
            self.service.handle_request(0x68b2,request(0x68b2,(36,71,0),2))
        self.assertEqual(self.store.state,before);self.assertFalse(self.path.exists())
    def test_foreign_owner_and_wrong_pool_rejected(self):
        with self.assertRaises(ValueError):self.service.handle_request(0x68b2,request(0x68b2,(36,71,0),actor=ACTOR+1))
        before=copy.deepcopy(self.store.state)
        self.service.handle_request(0x68b2,request(0x68b2,(37,71,0)))
        self.assertEqual(self.store.state,before)
    def test_schema25_migration_is_read_only(self):
        self.store._commit(self.store.state)
        fields=('schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns','wallets','receipts',
                'next_guid','equipped','fashion_owned','fashion_sets','fashion_active','gm_history','shenbing',
                'shenbing_history','cultivation','cultivation_history','travel','identity','installed_bags',
                'bag_expansion_history','skill_books','shenbing_runtime','xinfa_fragments')
        current=json.loads(self.path.read_text('utf8'))
        doc={key:current[key] for key in fields}
        doc['version']=25
        del doc['cultivation']['affix']
        self.path.write_text(json.dumps(doc),encoding='utf8');before=self.path.read_bytes()
        reloaded=PurchaseStore(self.path,ACTOR,self.policies)
        self.assertEqual(reloaded.state.fitting_lottery,dict(pools={},claimed={},history={}))
        self.assertEqual(self.path.read_bytes(),before)


if __name__=='__main__':unittest.main()
