"""普通衍心离线规则的真实养成事务、协议和临时存档验证。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'static')]

from cultivation_adapters import adapters
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from static import test_native_gifts as gifts
from static.xinfa import test_tengxin as planning
from static.mall.emulate_empty_actor import CPU
from xinfa_tengxin import POLICY, POLICY_NOTICE
import xinfa_catalog as catalog
import xinfa_protocol as protocol
from xinfa_skills import equipped_skills, metadata


class OrdinaryTengxinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=MallCatalog()

    def setUp(self):
        temporary=TemporaryDirectory(prefix='phase45-ordinary-tengxin-')
        self.addCleanup(temporary.cleanup)
        self.case=gifts.GiftTests()
        self.case.root=Path(temporary.name)
        self.case.now,self.case.events=[100.],[]
        self.case.catalog=self.catalog
        self.role=dict(gifts.ROLE,level=150,quest_states={'61951':4})
        self.mall=self.case.attach([NormalItem(151102,5,10,7,flags=1)])
        draft=deepcopy(self.mall.store.state)
        draft.cultivation['xinfa']=planning.TengxinTests().state()
        draft.cultivation['xinfa']['tengxin_intro']=dict(since=1800000000,bits=1,committed=True)
        self.mall.store._commit(draft)
        self.mall._restore()
        self.engine=self.engine_for(self.mall)

    def engine_for(self,mall):
        return Cultivation(mall,self.role,'phase45-ordinary',
            lambda event,**values:self.case.events.append((event,values)),
            adapters={'xinfa':adapters()['xinfa']},clock=lambda:1800000000.)

    def request(self,tick=45,*,mid=0x456c,body=None,count=1,item=151102):
        if body is None:body=struct.pack('>Hii',2,item,count)
        return struct.pack('>IIQQI',28+len(body),mid,tick,self.role['actor_id'],mid)+body

    def invoke(self,raw,error=0):
        mid=int.from_bytes(raw[4:8],'big')
        packets=self.engine.handle_request(mid,raw)
        reply,=[p for p in packets if gifts.op(p)==mid+1]
        self.assertEqual(struct.unpack_from('>i',reply,12)[0],error,self.case.events)
        if mid==0x456c:self.assertEqual(CPU(reply[12:]).run(0x3985f80),(0,len(reply)-12))
        self.assertTrue(all(len(p)==int.from_bytes(p[:4],'big') for p in packets))
        return packets,reply

    def snapshot(self):
        store=self.mall.store
        return deepcopy(store.state),store.path.read_bytes(),deepcopy(self.mall.items.bag.items)

    def test_real_route_batch_cost_original_source_and_policy_notice(self):
        old=deepcopy(self.mall.store.state.cultivation['xinfa']['bag'])
        wallets=deepcopy(self.mall.store.state.wallets)
        packets,_=self.invoke(self.request(count=5))
        state=self.mall.store.state
        self.assertEqual(sum(i.count for i in state.items if i.template_id==151102),5)
        self.assertEqual(state.wallets,wallets)
        self.assertEqual(state.cultivation['xinfa']['bag'],old)
        rows=state.cultivation['xinfa']['new_bag']
        self.assertEqual(len(rows),5)
        self.assertEqual(len({r['instance_uid'] for r in rows.values()}),5)
        for row in rows.values():
            self.assertEqual(row['local_roll_policy'],POLICY)
            self.assertEqual((row['source_id'],row['source_position'],row['cycle']),(501,2,1))
            self.assertEqual(row['bitmap'],[0]*17)
        self.assertEqual(state.cultivation['xinfa']['milestones']['1']['total_count'],5)
        self.assertTrue(any(POLICY_NOTICE.encode() in p for p in packets))
        self.assertEqual(len(state.cultivation_history),1)

    def test_failed_save_rolls_back_and_same_bytes_retry_once(self):
        raw=self.request(count=3);before=self.snapshot()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('phase45 isolated write failure')) as write:
            self.invoke(raw,-120008)
        write.assert_called_once()
        self.assertEqual(self.snapshot(),before)
        self.invoke(raw)
        self.assertEqual(len(self.mall.store.state.cultivation['xinfa']['new_bag']),3)
        self.assertEqual(sum(i.count for i in self.mall.store.state.items if i.template_id==151102),7)

    def test_hot_and_cold_replay_never_roll_or_consume_twice(self):
        raw=self.request(count=2);_,ack=self.invoke(raw);before=self.snapshot()
        with patch('xinfa_tengxin.quote',side_effect=AssertionError('replay must not roll')):
            self.assertEqual(self.invoke(raw)[1],ack)
        self.assertEqual(self.snapshot(),before)
        self.mall=self.case.attach([]);self.engine=self.engine_for(self.mall)
        restored=self.snapshot()
        self.assertEqual(restored[0],before[0])
        self.assertEqual(restored[1],before[1])
        with patch('xinfa_tengxin.quote',side_effect=AssertionError('cold replay must not roll')):
            self.assertEqual(self.invoke(raw)[1],ack)
        self.assertEqual(self.snapshot(),restored)

    def test_distinct_requests_create_unique_instances_and_debit_each(self):
        self.invoke(self.request(45));self.invoke(self.request(46))
        rows=self.mall.store.state.cultivation['xinfa']['new_bag']
        self.assertEqual(len(rows),2)
        self.assertNotEqual(rows['0']['instance_uid'],rows['1']['instance_uid'])
        self.assertEqual(len(self.mall.store.state.cultivation_history),2)
        self.assertEqual(sum(i.count for i in self.mall.store.state.items if i.template_id==151102),8)

    def test_real_gates_bad_quantity_and_town_scroll_preserve_everything(self):
        for count,item in ((0,151102),(6,151102),(1,151202),(1,151999),(11,151102)):
            with self.subTest(count=count,item=item):
                before=self.snapshot();self.invoke(self.request(count=count,item=item),-120008)
                self.assertEqual(self.snapshot(),before)
        for role in (dict(self.role,level=149),):
            with self.subTest(role=role):
                self.engine.role=role;before=self.snapshot();self.invoke(self.request(),-120008)
                self.assertEqual(self.snapshot(),before)
        self.engine.role=self.role
        draft=deepcopy(self.mall.store.state);draft.cultivation['xinfa']['tengxin_intro']['committed']=False
        self.mall.store._commit(draft);self.mall._restore()
        before=self.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.snapshot(),before)

    def test_insufficient_scrolls_and_incomplete_book_do_not_consume(self):
        draft=deepcopy(self.mall.store.state);draft.items=[]
        self.mall.store._commit(draft);self.mall._restore()
        before=self.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.snapshot(),before)
        draft=deepcopy(self.mall.store.state);draft.cultivation['xinfa']['bag']['2']['node_levels']={}
        self.mall.store._commit(draft);self.mall._restore()
        before=self.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.snapshot(),before)

    def test_full_info_initial_and_equipped_new_book_keep_milestones(self):
        self.invoke(self.request())
        before=deepcopy(self.mall.store.state.cultivation['xinfa'])
        _,packet=self.invoke(self.request(mid=0x45ab,body=bytes(4)))
        self.assertEqual(CPU(packet[12:]).run(0x39897c0),(0,len(packet)-12))
        initial=adapters()['xinfa'].initial(self.role['actor_id'],before)
        full,=[p for p in initial if gifts.op(p)==0x45ac]
        self.assertEqual(CPU(full[12:]).run(0x39897c0),(0,len(full)-12))
        self.invoke(self.request(46,mid=0x45af,body=struct.pack('>HBB',0,0,1)))
        state=self.mall.store.state.cultivation['xinfa']
        self.assertEqual(state['pages_new']['0']['0'],0)
        self.assertEqual(state['milestones'],before['milestones'])
        self.assertTrue(catalog.effect_ids(state)['equipped']['0'])
        self.assertTrue(equipped_skills(state))
        self.assertTrue(all(s in metadata() for s in equipped_skills(state)))

    def test_original_pity_threshold_is_committed_with_scroll_cost(self):
        draft=deepcopy(self.mall.store.state)
        draft.cultivation['xinfa']['milestones']={'1':dict(group_id=1,total_count=499,claimed=0,
            cw_pity=[dict(efficiency=2,progress=79),dict(efficiency=3,progress=499)],nx_pity=[])}
        self.mall.store._commit(draft);self.mall._restore()
        self.invoke(self.request())
        state=self.mall.store.state.cultivation['xinfa']
        self.assertEqual(state['new_bag']['0']['cw_efficiency'],[3])
        self.assertEqual(state['milestones']['1']['total_count'],500)
        self.assertEqual([r['progress'] for r in state['milestones']['1']['cw_pity']],[0,0])
        self.assertEqual(sum(i.count for i in self.mall.store.state.items if i.template_id==151102),9)

    def test_other_two_ordinary_scrolls_keep_original_candidate_groups(self):
        from native_purchase_store import Offer
        draft=deepcopy(self.mall.store.state)
        for item in (151101,151104):self.mall.store._deliver(draft,Offer('fixture.ordinary',item,1,'points',0,1),1)
        self.mall.store._commit(draft);self.mall._restore()
        for tick,item in enumerate((151101,151104),70):
            self.invoke(self.request(tick,item=item))
        rows=self.mall.store.state.cultivation['xinfa']['new_bag']
        self.assertEqual([r['cw_quality_group'] for r in rows.values()],[3501,3503])
        self.assertEqual([r['nx_quality_group'] for r in rows.values()],[3301,3303])
        self.assertTrue(all(r['source_id']==501 and r['local_roll_policy']==POLICY for r in rows.values()))
        self.assertFalse(any(i.template_id in (151101,151104) for i in self.mall.store.state.items))


if __name__=='__main__':unittest.main()
