"""普通衍心里程碑原字节计算、真实事务及冷登录；只用临时角色。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'static'),str(ROOT/'static/mall')]

from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase45_ordinary_tengxin as business
from static import test_phase45_tengxin_session as session_fixture
from static.mall.emulate_empty_actor import CPU,OUTPUT
import xinfa_milestones as milestones
from xinfa_tengxin_protocol import milestone_row
import xinfa_protocol as protocol


def record(total,counts=()):
    return dict(group_id=1,total_count=total,claimed=sum(n for _,n in counts),
        cw_pity=[dict(efficiency=2,progress=0),dict(efficiency=3,progress=0)],
        nx_pity=[dict(id=sid,progress=n)for sid,n in counts])


def original_current_stage(row):
    cpu=CPU(b'');cfg=OUTPUT+0x1000;state=OUTPUT+0x2000;result=OUTPUT+0x3000
    data=json.loads((ROOT/'static/xinfa/ordinary_milestone_rewards_20261130.json').read_text('utf8'))['group']
    for n,(offset,key) in enumerate(((8,'m_nMilestoneStageIDArray'),(0x20,'m_nMilestoneThresholdArray'),(0x50,'m_nIsLoopArray'))):
        values=[int(r['v']) for r in data[key]];start=OUTPUT+0x4000+n*0x100
        cpu.write(cfg+offset,start,8);cpu.write(cfg+offset+8,start+len(values)*4,8)
        for i,value in enumerate(values):cpu.write(start+i*4,value,4)
    if row is not None:
        cpu.write(state+0x40,len(row['nx_pity']),4)
        for n,entry in enumerate(row['nx_pity']):
            cpu.write(state+0x44+n*12,entry['id'],4);cpu.write(state+0x48+n*12,entry['progress'],8)
    cpu.reg.update(rcx=cfg,rdx=state if row is not None else 0,
        r8=row['total_count'] if row is not None else 0,r9=result)
    for n in range(4):cpu.write(cpu.reg['rsp']+0x28+n*8,result+0x10+n*0x10,8)
    cpu.run(0x304f940)
    return dict(exists=bool(cpu.get('al')),index=cpu.read(result,4),loop=bool(cpu.read(result+0x10,1)),
        threshold=cpu.read(result+0x20,8),claimed=cpu.read(result+0x30,8),can_claim=bool(cpu.read(result+0x40,1)))


class MilestoneOriginalTests(unittest.TestCase):
    def test_current_stage_matches_original_instructions_at_fixed_and_loop_boundaries(self):
        for fixed in range(5):
            for loop in range(4 if fixed==4 else 1):
                counts=[(sid,1)for sid in range(1,fixed+1)]+([(5,loop)]if loop else [])
                for total in (0,4,5,19,20,49,50,99,100,1499,1500,2999,3000,4500):
                    with self.subTest(fixed=fixed,loop=loop,total=total):
                        row=record(total,counts);actual=original_current_stage(row);selected=milestones.current_stage(row)
                        self.assertTrue(actual.pop('exists'))
                        self.assertEqual(actual,dict(index=selected['id']-1,loop=selected['loop'],
                            threshold=selected['threshold'],claimed=selected['claimed'],can_claim=selected['can_claim']))
        self.assertFalse(original_current_stage(None)['can_claim'])

    def test_original_five_reward_rows_and_native_stage_progress_fields(self):
        from static.mall.decode_common_reward_ptt_20261112 import parse
        data=json.loads((ROOT/'static/xinfa/ordinary_milestone_rewards_20261130.json').read_text('utf8'))
        rows,_,_=parse((ROOT/'static/mall/medal_resources/common_reward_ptt_decoded_20261112.bin').read_bytes())
        self.assertEqual({str(r['m_nId']):r for r in rows if str(r['m_nId'])in data['rewards']},data['rewards'])
        self.assertEqual([(s['threshold'],s['grants'])for s in milestones.rules()],
            [(5,[dict(template_id=151103,count=50,flags=1)]),
             (20,[dict(template_id=151103,count=100,flags=1)]),
             (50,[dict(template_id=151103,count=100,flags=1)]),
             (100,[dict(template_id=151103,count=200,flags=1)]),
             (1500,[dict(template_id=151101,count=1,flags=1)])])
        row=record(3000,[(1,1),(2,1),(3,1),(4,1),(5,2)])
        raw=milestone_row(row);cpu=CPU(raw)
        self.assertEqual(cpu.run(0x39852c0),(0,len(raw)))
        self.assertEqual(cpu.read(OUTPUT+0x40,4),5)
        self.assertEqual((cpu.read(OUTPUT+0x44+4*12,4),cpu.read(OUTPUT+0x48+4*12,8)),(5,2))

    def test_request_actor_size_and_failure_response_match_original(self):
        actor=123;body=struct.pack('>i',1);raw=struct.pack('>IIQQI',32,0x4578,7,actor,0x4578)+body
        self.assertEqual(protocol.decode_request(0x4578,raw,actor),dict(mid=0x4578,group_id=1))
        for value,identity in ((raw,actor+1),(raw+b'0',actor),(raw[:-1],actor)):
            with self.assertRaises(ValueError):protocol.decode_request(0x4578,value,identity)
        from cultivation_adapters import xinfa_failure
        reply=xinfa_failure(dict(mid=0x4578,group_id=1),'rejected')
        self.assertEqual(CPU(reply[12:]).run(0x3985820),(0,len(reply)-12))
        self.assertEqual(struct.unpack_from('>iiQQ',reply,12),(-120008,1,0,0))


class MilestoneTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog()

    def setUp(self):
        self.base=business.OrdinaryTengxinTests();self.base.catalog=self.catalog
        self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.tick=4600

    def request(self,group=1):
        self.tick+=1
        return self.base.request(self.tick,mid=0x4578,body=struct.pack('>i',group))

    def invoke(self,raw,error=0):
        packets,reply=self.base.invoke(raw,error)
        self.assertEqual(CPU(reply[12:]).run(0x3985820),(0,len(reply)-12))
        return packets,reply

    def seed(self,total,counts=()):
        store=self.base.mall.store;draft=deepcopy(store.state)
        draft.cultivation['xinfa']['milestones']={'1':record(total,counts)}
        store._commit(draft);self.base.mall._restore()

    def stock(self,tid):return sum(i.count for i in self.base.mall.store.state.items if i.template_id==tid)

    def test_five_actual_rolls_claim_first_stage_then_next_threshold_rejects(self):
        self.base.invoke(self.base.request(count=5))
        before=deepcopy(self.base.mall.store.state);packets,reply=self.invoke(self.request())
        self.assertEqual(struct.unpack_from('>iiQQ',reply,12),(0,1,1,1))
        self.assertEqual(self.stock(151103),50);self.assertEqual(self.stock(151102),5)
        row=self.base.mall.store.state.cultivation['xinfa']['milestones']['1']
        self.assertEqual(row['nx_pity'],[dict(id=1,progress=1)])
        self.assertEqual(row['cw_pity'],before.cultivation['xinfa']['milestones']['1']['cw_pity'])
        self.assertTrue(any(milestones.NOTICE.encode()in p for p in packets))
        self.assertTrue(all(i.flags==1 for i in self.base.mall.store.state.items if i.template_id==151103))
        saved=self.base.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.base.snapshot(),saved)

    def test_all_fixed_stages_are_sequential_and_original_rewards_total_450(self):
        self.seed(100);before=deepcopy(self.base.mall.store.state)
        for n in range(1,5):
            _,reply=self.invoke(self.request());self.assertEqual(struct.unpack_from('>iiQQ',reply,12),(0,1,1,n))
        row=self.base.mall.store.state.cultivation['xinfa']['milestones']['1']
        self.assertEqual(self.stock(151103),450);self.assertEqual(row,record(100,[(s,1)for s in range(1,5)]))
        self.assertEqual(self.base.mall.store.state.wallets,before.wallets)
        saved=self.base.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.base.snapshot(),saved)

    def test_loop_uses_cumulative_1500_intervals_and_one_reward_per_request(self):
        fixed=[(sid,1)for sid in range(1,5)]
        self.seed(1499,fixed);saved=self.base.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.base.snapshot(),saved)
        self.seed(1500,fixed);self.invoke(self.request());self.assertEqual(self.stock(151101),1)
        saved=self.base.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.base.snapshot(),saved)
        self.seed(2999,[*fixed,(5,1)]);self.invoke(self.request(),-120008)
        self.seed(4500,[*fixed,(5,1)]);self.invoke(self.request());self.assertEqual(self.stock(151101),2)
        self.invoke(self.request());self.assertEqual(self.stock(151101),3)
        row=self.base.mall.store.state.cultivation['xinfa']['milestones']['1']
        self.assertEqual(row['nx_pity'],[dict(id=s,progress=n)for s,n in [*fixed,(5,3)]])
        self.assertEqual((row['total_count'],row['claimed']),(4500,7))
        saved=self.base.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.base.snapshot(),saved)

    def test_failed_commit_rolls_back_reward_counter_history_then_same_bytes_retry(self):
        self.seed(5);raw=self.request();before=self.base.snapshot()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('phase46 write failure'))as write:
            self.invoke(raw,-120008)
        write.assert_called_once();self.assertEqual(self.base.snapshot(),before)
        self.invoke(raw);self.assertEqual(self.stock(151103),50)
        saved=self.base.snapshot();self.invoke(raw);self.assertEqual(self.base.snapshot(),saved)

    def test_full_bag_rejects_without_claim_and_bound_stack_accepts(self):
        self.seed(5);store=self.base.mall.store;draft=deepcopy(store.state)
        draft.items=[NormalItem(2002018,100+i,9999,i)for i in range(draft.bag_slots)];draft.next_guid=1000
        store._commit(draft);self.base.mall._restore();raw=self.request();before=self.base.snapshot()
        self.invoke(raw,-120008);self.assertEqual(self.base.snapshot(),before)
        draft=deepcopy(store.state);draft.items[0]=NormalItem(151103,500,1,0,flags=1)
        store._commit(draft);self.base.mall._restore();self.invoke(raw)
        self.assertEqual(self.stock(151103),51);self.assertEqual(len(store.state.items),store.state.bag_slots)

    def test_hot_cold_and_late_replay_never_grants_again_and_ends_with_current_info(self):
        self.seed(20);first=self.request();self.invoke(first);second=self.request();self.invoke(second)
        before=self.base.snapshot()
        with patch('xinfa_milestones.quote',side_effect=AssertionError('replay must not quote')):
            packets,_=self.invoke(first)
        self.assertEqual(self.base.snapshot(),before);self.assertEqual(self.stock(151103),150)
        fulls=[p for p in packets if business.gifts.op(p)==0x45ac]
        current=self.base.mall.store.state.cultivation['xinfa']
        expected=business.adapters()['xinfa'].initial(self.base.role['actor_id'],current)[0]
        self.assertEqual(fulls[-1],expected)
        self.assertGreater(max(i for i,p in enumerate(packets)if business.gifts.op(p)==0x45ac),
                           max(i for i,p in enumerate(packets)if business.gifts.op(p)==0x4579))
        self.base.mall=self.base.case.attach([]);self.base.engine=self.base.engine_for(self.base.mall)
        saved=self.base.snapshot()
        with patch('xinfa_milestones.quote',side_effect=AssertionError('cold replay must not quote')):self.invoke(second)
        self.assertEqual(self.base.snapshot(),saved);self.assertEqual(self.stock(151103),150)

    def test_group_level_and_persisted_intro_gates_reject_without_mutation(self):
        self.seed(20)
        for group in (0,2,-1,2147483647):
            before=self.base.snapshot();self.invoke(self.request(group),-120008);self.assertEqual(self.base.snapshot(),before)
        self.base.engine.role=dict(self.base.role,level=149)
        before=self.base.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.base.snapshot(),before)
        self.base.engine.role=self.base.role;draft=deepcopy(self.base.mall.store.state)
        draft.cultivation['xinfa']['tengxin_intro']['committed']=False;self.base.mall.store._commit(draft);self.base.mall._restore()
        before=self.base.snapshot();self.invoke(self.request(),-120008);self.assertEqual(self.base.snapshot(),before)

    def test_invalid_saved_stage_counts_never_produce_a_reward_plan(self):
        self.seed(20);state=self.base.mall.store.state.cultivation['xinfa'];role=self.base.role
        for counts,claimed in [([(1,2)],2),([(1,1),(1,1)],2),([(6,1)],1),([(1,1)],0),([(5,1)],1)]:
            invalid=deepcopy(state);invalid['milestones']['1']=record(20,counts);invalid['milestones']['1']['claimed']=claimed
            saved=deepcopy(invalid)
            with self.subTest(counts=counts,claimed=claimed),self.assertRaises(ValueError):
                milestones.quote(role,invalid,dict(group_id=1),1800000000)
            self.assertEqual(invalid,saved)


class MilestoneSessionTests(unittest.TestCase):
    def test_intro_twenty_rolls_claim_combine_roll_again_and_cold_login(self):
        base=session_fixture.OrdinaryTengxinSessionTests();base.setUp();self.addCleanup(base.doCleanups)
        world,point=base.prepare_world();world.talking=None
        base.session.handle_request(0xcdc,base.request(0xcdc,struct.pack('>Q',point['actor'])))
        raw=base.request(session_fixture.quest.NPC_TALK_REQ,struct.pack('>IQi',61951,point['actor'],0))
        base.session.handle_request(session_fixture.quest.NPC_TALK_REQ,raw)
        base.assert_commit(base.session.handle_request(session_fixture.quest.COMMIT_REQ,base.commit_request()))
        draft=deepcopy(base.store.state);draft.cultivation['xinfa'].update(session_fixture.planning.TengxinTests().state())
        base.store._deliver(draft,Offer('phase46.fixture',151102,20,'points',0,1),1)
        base.store._commit(draft);base.mall._restore()
        def invoke(mid,body):
            raw=base.request(mid,body);packets=base.session.handle_request(mid,raw)
            ack,=[p for p in packets if session_fixture.flow.op(p)==mid+1]
            self.assertEqual(struct.unpack_from('>i',ack,12)[0],0,base.base.events[-5:])
            return raw,packets,ack
        for _ in range(4):invoke(0x456c,struct.pack('>Hii',2,151102,5))
        claim,packets,ack=invoke(0x4578,struct.pack('>i',1))
        self.assertEqual(CPU(ack[12:]).run(0x3985820),(0,len(ack)-12));self.assertEqual(base.stock(151103),50)
        invoke(0x4578,struct.pack('>i',1));self.assertEqual(base.stock(151103),150)
        before=base.saved();base.session.handle_request(0x4578,claim);self.assertEqual(base.saved(),before)
        invoke(0x457e,struct.pack('>ii',151102,1));self.assertEqual((base.stock(151103),base.stock(151102)),(50,1))
        invoke(0x456c,struct.pack('>Hii',2,151102,1));self.assertEqual(base.stock(151102),0)
        state=deepcopy(base.store.state.cultivation['xinfa']);self.assertEqual(state['milestones']['1'],
            dict(record(21,[(1,1),(2,1)]),cw_pity=state['milestones']['1']['cw_pity']))
        packets=base.enter();self.assertEqual(base.store.state.cultivation['xinfa'],state);self.assertEqual(base.stock(151103),50)
        self.assertEqual(len(state['new_bag']),21)
        for packet in packets:
            if session_fixture.flow.op(packet)==0x45ac:self.assertEqual(CPU(packet[12:]).run(0x39897c0),(0,len(packet)-12))


if __name__=='__main__':unittest.main()
