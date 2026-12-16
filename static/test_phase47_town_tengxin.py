"""镇派离线概率、原选择协议与真实临时角色事务。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'static')]

from static import test_phase45_ordinary_tengxin as fixture
from static.mall.emulate_empty_actor import CPU,OUTPUT
from native_purchase_store import Offer
import xinfa_catalog as catalog
import xinfa_protocol as protocol
from xinfa_nodes import selected_topology,topology
from jingmai_catalog import node_tables
from xinfa_tengxin import quote,TOWN_POLICY,TOWN_NOTICE,_pool
from xinfa_tengxin_protocol import ningxin_response,chengwu_response
from xinfa_skills import equipped_skills
import xinfa_milestones as milestones


def full_book(sid):
    row=dict(id=sid,cycle=max(catalog.integer(r,'m_nCycle')for r in catalog.rows('XinFaTuPoTable')
                            if catalog.integer(r,'m_nID')==sid),level=0,exp=0)
    tid=selected_topology(row);levels=node_tables()[0]
    row['node_levels']={f'{tid}:{n}':max(level for group,level in levels
        if group==catalog.integer(p,'m_nAcupointGroup'))for (t,n),p in topology().items()if t==tid}
    from xinfa_skills import metadata
    skills=[metadata()[catalog.integer(r,'m_nSkillID')]for r in catalog.rows('XinFaSkillTable')if catalog.integer(r,'m_nXinFaID')==sid]
    row['skills']=[s.skill_id for s in skills if s.level==max(k.level for k in skills if k.group_id==s.group_id)]
    return row


def attr_group(row,aid):
    found,=[catalog.integer(r,'m_nID')for r in catalog.rows('XinFa2NingxinAttrPoolTable')
            if catalog.integer(r,'m_nNingxinQualityGroup')==row['nx_quality_group']
            and catalog.integer(r,'m_nNingxinQuality')==row['nx_qualities'][0]
            and catalog.integer(r,'m_nAddAttrID')==aid]
    return found


class TownCodecs(unittest.TestCase):
    def test_actual_choice_requests_and_responses_match_native_decoders(self):
        for mid,body,address,expected in [
            (0x457a,struct.pack('>HBH',7,1,11),0x3986f60,dict(position=7,slot=1,source_position=11)),
            (0x4576,struct.pack('>iB2i',7,2,1,19),0x3986ac0,dict(position=7,attr_ids=[1,19]))]:
            cpu=CPU(body);self.assertEqual(cpu.run(address),(0,len(body)))
            raw=struct.pack('>IIQQI',28+len(body),mid,1,123,mid)+body
            self.assertEqual(protocol.decode_request(mid,raw,123),dict(mid=mid,**expected))
            with self.assertRaises(ValueError):protocol.decode_request(mid,raw,124)
            with self.assertRaises(ValueError):protocol.decode_request(mid,raw+bytes(1),123)
        for packet,address in [(chengwu_response(7,1,516),0x3987140),(ningxin_response(7),0x3986d50),
                               (chengwu_response(7,1,error=-120008),0x3987140),(ningxin_response(7,error=-120008),0x3986d50)]:
            self.assertEqual(CPU(packet[12:]).run(address),(0,len(packet)-12))

    def test_ningxin_request_limits_are_exact(self):
        for count,tail in [(5,bytes(20)),(2,bytes(4)),(1,bytes(8))]:
            body=struct.pack('>iB',0,count)+tail
            raw=struct.pack('>IIQQI',28+len(body),0x4576,1,123,0x4576)+body
            with self.assertRaises(ValueError):protocol.decode_request(0x4576,raw,123)

    def test_all_nine_upgrade_targets_and_five_town_scrolls(self):
        role=dict(level=150,quest_states={'61951':4},xinfa_seed=b'phase47-original-candidates'*2)
        targets=[r for r in catalog.rows('XinFa2UpgradeTable')if catalog.integer(r,'m_nAllowedHuajuanType')==2]
        self.assertEqual(len(targets),9)
        for target in targets:
            sid=catalog.integer(target,'m_nXinfaID');state=dict(bag={'2':full_book(sid)})
            for item in (151201,151202,151204,151205,151206):
                with self.subTest(sid=sid,item=item):
                    plan=quote(role,state,dict(position=2,count=1,item_id=item),0)
                    row=plan['progress']['new_bag']['0']
                    self.assertEqual(row['id'],catalog.integer(target,'m_nXinfa2ID'))
                    self.assertEqual(row['cw_ids'],[0]);self.assertEqual(row['nx_attrs'],[0])
                    self.assertEqual(len(set(row['nx_candidates'][0])),5)
                    self.assertEqual(row['local_roll_policy'],TOWN_POLICY);self.assertEqual(row['locked'],1)
                    self.assertEqual(plan['progress']['bag'],state['bag'])
                    cpu=CPU(protocol.new_row(row));self.assertEqual(cpu.run(0x3984620),(0,len(protocol.new_row(row))))
                    self.assertEqual(cpu.read(OUTPUT+0x5d,1),5)
                    self.assertEqual([cpu.read(OUTPUT+0x5e+4*n,4)for n in range(5)],
                                     [attr_group(row,aid)for aid in row['nx_candidates'][0]])

    def test_town_source_candidates_follow_quality_ceiling_and_real_skill_filter(self):
        scroll=next(r for r in catalog.rows('XinFa2HuajuanTable')if catalog.integer(r,'m_nHuajuanItemID')==151202)
        sources,eff,*_=_pool(scroll)
        self.assertEqual(len(sources),41);self.assertEqual(eff,[1,2,3,4])
        self.assertIn(501,sources);self.assertIn(516,sources);self.assertNotIn(522,sources)


class TownSession(unittest.TestCase):
    def setUp(self):
        from static import test_phase45_tengxin_session as sessions
        self.base=sessions.OrdinaryTengxinSessionTests();self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.base.session.gifts.clock=lambda:float(self.base.tick)
        draft=deepcopy(self.base.store.state)
        draft.cultivation['xinfa'].update(bag={'2':full_book(516),'3':full_book(501)},
            tengxin_intro=dict(since=1800000000,bits=1,committed=True))
        draft.wallets['silver']=2000000
        self.base.store._commit(draft);self.base.mall._restore()

    def send(self,mid,body):
        raw=self.base.request(mid,body);packets=self.base.session.handle_request(mid,raw)
        reply,=[p for p in packets if int.from_bytes(p[4:8],'big')==mid+1]
        self.assertEqual(struct.unpack_from('>i',reply,12)[0],0,self.base.base.events[-5:])
        return raw,packets

    def test_real_mall_cart_open_roll_select_equip_research_and_cold_login(self):
        from static.test_native_mall import request as buy
        from static.test_native_gifts import request as use
        raw=buy([(11608,1,36800,0),(11609,1,36800,1)],tick=47000,actor=self.base.role['actor_id'])
        wallets=deepcopy(self.base.store.state.wallets)
        packets=self.base.session.handle_request(0x3a6b,raw)
        ack,=[p for p in packets if int.from_bytes(p[4:8],'big')==0x3a6c]
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0,self.base.base.events[-5:])
        self.assertEqual((self.base.stock(2491891),self.base.stock(2491892)),(1,1))
        self.assertEqual((wallets['points']-self.base.store.state.wallets['points'],
                          wallets['bound_points']-self.base.store.state.wallets['bound_points']),(36800,36800))
        before=self.base.saved();self.base.session.handle_request(0x3a6b,raw);self.assertEqual(self.base.saved(),before)
        for tid in (2491891,2491892):
            self.base.tick+=1;item=next(i for i in self.base.store.state.items if i.template_id==tid)
            raw=use(self.base.tick,item.position,self.base.role['actor_id'])
            packets=self.base.session.handle_request(0x3e80,raw)
            ack,=[p for p in packets if int.from_bytes(p[4:8],'big')==0x3e81]
            self.assertEqual(struct.unpack_from('>i',ack,13)[0],0,self.base.base.events[-5:])
            before=self.base.saved();self.base.session.handle_request(0x3e80,raw);self.assertEqual(self.base.saved(),before)
        self.assertEqual((self.base.stock(151202),self.base.stock(151102)),(1,1))
        self.assertEqual((self.base.stock(151301),self.base.stock(151302)),(60,10))
        old=deepcopy(self.base.store.state.cultivation['xinfa']['bag'])
        self.send(0x456c,struct.pack('>Hii',2,151202,1))
        self.send(0x456c,struct.pack('>Hii',3,151102,1))
        self.send(0x457a,struct.pack('>HBH',0,0,2))
        row=self.base.store.state.cultivation['xinfa']['new_bag']['0']
        self.send(0x4576,struct.pack('>iBi',0,1,attr_group(row,row['nx_candidates'][0][2])))
        self.send(0x45af,struct.pack('>HBB',0,0,1))
        state=self.base.store.state.cultivation['xinfa'];skills=equipped_skills(state)
        self.assertTrue(skills);self.assertTrue(set(skills)<=set(self.base.session.profile['skills']))
        row=state['new_bag']['0'];_,costs,materials,_=catalog.yanxi_quote(row,0)
        before_money=self.base.store.state.wallets['silver'];before_material={r['template_id']:self.base.stock(r['template_id'])for r in materials}
        self.send(0x4572,struct.pack('>iB',0,0))
        self.assertEqual(self.base.store.state.wallets['silver'],before_money-costs['silver'])
        for item in materials:self.assertEqual(self.base.stock(item['template_id']),before_material[item['template_id']]-item['count'])
        self.send(0x4578,struct.pack('>i',2));self.assertEqual(self.base.stock(151203),50)
        state=deepcopy(self.base.store.state.cultivation['xinfa']);self.assertEqual(state['bag'],old)
        self.assertEqual(state['new_bag']['0']['bitmap'][0],1);self.assertEqual(len(state['new_bag']),2)
        self.assertEqual((state['milestones']['1']['total_count'],state['milestones']['2']['total_count']),(1,1))
        packets=self.base.enter();self.assertEqual(self.base.store.state.cultivation['xinfa'],state)
        self.assertTrue(set(skills)<=set(self.base.session.profile['skills']))
        fulls=[p for p in packets if int.from_bytes(p[4:8],'big')==0x45ac];self.assertTrue(fulls)
        for packet in fulls:self.assertEqual(CPU(packet[12:]).run(0x39897c0),(0,len(packet)-12))

    def test_original_full_chengwu_skill_is_restored_in_cold_session(self):
        draft=deepcopy(self.base.store.state)
        self.base.store._deliver(draft,Offer('fixture.phase47.full',151201,1,'points',0,1),1)
        self.base.store._commit(draft);self.base.mall._restore()
        self.send(0x456c,struct.pack('>Hii',2,151201,1))
        self.send(0x457a,struct.pack('>HBH',0,0,2));self.send(0x45af,struct.pack('>HBB',0,0,1))
        self.assertIn(190004304,self.base.session.profile['skills'])
        before=deepcopy(self.base.store.state.cultivation['xinfa']);self.base.enter()
        self.assertEqual(self.base.store.state.cultivation['xinfa'],before)
        self.assertIn(190004304,self.base.session.profile['skills'])


class TownTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.OrdinaryTengxinTests.setUpClass()

    def setUp(self):
        self.base=fixture.OrdinaryTengxinTests();self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.tick=4700
        draft=deepcopy(self.base.mall.store.state)
        draft.cultivation['xinfa']['bag']={'2':full_book(516),'3':dict(id=501,cycle=0,level=1,skills=[19000040]),'4':full_book(522)}
        for tid in (151201,151202,151204,151205,151206):
            self.base.mall.store._deliver(draft,Offer('fixture.phase47.scroll',tid,10,'points',0,1),1)
        self.base.mall.store._commit(draft);self.base.mall._restore()

    def request(self,mid,body):
        self.tick+=1
        return self.base.request(self.tick,mid=mid,body=body)

    def invoke(self,mid,body,error=0):
        raw=self.request(mid,body);packets,reply=self.base.invoke(raw,error)
        address={0x456c:0x3985f80,0x4576:0x3986d50,0x457a:0x3987140,0x4578:0x3985820}.get(mid)
        if address:self.assertEqual(CPU(reply[12:]).run(address),(0,len(reply)-12))
        return raw,packets,reply

    def roll(self,item=151201,count=1):return self.invoke(0x456c,struct.pack('>Hii',2,item,count))
    def state(self):return self.base.mall.store.state.cultivation['xinfa']
    def stock(self,tid):return sum(i.count for i in self.base.mall.store.state.items if i.template_id==tid)

    def select(self,index=0,source=2,candidate=0):
        self.invoke(0x457a,struct.pack('>HBH',index,0,source))
        row=self.state()['new_bag'][str(index)];aid=row['nx_candidates'][0][candidate]
        return self.invoke(0x4576,struct.pack('>iBi',index,1,attr_group(row,aid)))

    def test_real_route_batch_spends_scrolls_and_notifies_offline_policy(self):
        before=deepcopy(self.base.mall.store.state)
        _,packets,_=self.roll(151202,5)
        self.assertEqual(self.stock(151202),5);self.assertEqual(len(self.state()['new_bag']),5)
        self.assertEqual(self.state()['bag'],before.cultivation['xinfa']['bag'])
        self.assertEqual(self.base.mall.store.state.wallets,before.wallets)
        self.assertEqual(self.state()['milestones']['2']['total_count'],5)
        self.assertTrue(any(TOWN_NOTICE.encode()in p for p in packets))

    def test_full_chengwu_selects_original_efficiency4_skill_and_ningxin_adds_exact_effect(self):
        self.roll();self.select()
        row=self.state()['new_bag']['0'];self.assertEqual(row['cw_efficiency'],[4])
        self.assertEqual(row['cw_ids'],[516]);self.assertNotEqual(row['nx_attrs'],[0])
        self.invoke(0x45af,struct.pack('>HBB',0,0,1))
        self.assertEqual(equipped_skills(self.state()),[190004304])
        self.assertIn(row['nx_attrs'][0],catalog.effect_ids(self.state())['equipped']['0'])
        cpu=CPU(protocol.new_row(row));cpu.run(0x3984620)
        self.assertEqual(cpu.read(OUTPUT+0x22,4),attr_group(row,row['nx_attrs'][0]))

    def test_owned_lower_quality_source_and_reselection_preserve_old_books(self):
        self.roll();before=deepcopy(self.state()['bag']);wallets=deepcopy(self.base.mall.store.state.wallets)
        self.select(source=3)
        self.assertEqual(self.state()['new_bag']['0']['cw_ids'],[501])
        self.select(source=2,candidate=4)
        self.assertEqual(self.state()['new_bag']['0']['cw_ids'],[516])
        self.assertEqual(self.state()['bag'],before);self.assertEqual(self.base.mall.store.state.wallets,wallets)
        self.assertEqual(self.stock(151201),9)

    def test_original_source_skill_must_be_fully_learned_before_chengwu(self):
        self.roll();store=self.base.mall.store
        for skills in ([],[19000429]):
            draft=deepcopy(store.state);draft.cultivation['xinfa']['bag']['2']['skills']=skills
            store._commit(draft);self.base.mall._restore();before=self.base.snapshot()
            self.invoke(0x457a,struct.pack('>HBH',0,0,2),-120008);self.assertEqual(self.base.snapshot(),before)
        draft=deepcopy(store.state);draft.cultivation['xinfa']['bag']['2']['skills']=[19000430]
        store._commit(draft);self.base.mall._restore();self.invoke(0x457a,struct.pack('>HBH',0,0,2))
        self.assertEqual(self.state()['new_bag']['0']['cw_ids'],[516])

    def test_choice_boundaries_and_unowned_sources_do_not_write(self):
        self.roll();row=self.state()['new_bag']['0']
        outside=next(catalog.integer(r,'m_nID')for r in catalog.rows('XinFa2NingxinAttrPoolTable')
            if catalog.integer(r,'m_nNingxinQualityGroup')==row['nx_quality_group']
            and catalog.integer(r,'m_nAddAttrID')not in row['nx_candidates'][0])
        for mid,body in [(0x457a,struct.pack('>HBH',0,1,2)),(0x457a,struct.pack('>HBH',0,0,99)),
                         (0x457a,struct.pack('>HBH',0,0,4)),(0x457a,struct.pack('>HBH',99,0,2)),
                         (0x4576,struct.pack('>iBi',0,1,outside)),(0x4576,struct.pack('>iBi',0,1,999)),
                         (0x4576,struct.pack('>iB',0,0)),(0x4576,struct.pack('>iBi',-1,1,1))]:
            with self.subTest(mid=mid,body=body):
                before=self.base.snapshot();self.invoke(mid,body,-120008);self.assertEqual(self.base.snapshot(),before)

    def test_roll_and_both_choices_rollback_failed_save_then_retry_once(self):
        for mid,body in [(0x456c,struct.pack('>Hii',2,151201,1)),(0x457a,struct.pack('>HBH',0,0,2))]:
            raw=self.request(mid,body);before=self.base.snapshot()
            with patch('native_inventory_store.atomic_replace',side_effect=OSError('phase47 temporary save failure'))as write:
                self.base.invoke(raw,-120008)
            write.assert_called_once();self.assertEqual(self.base.snapshot(),before);self.base.invoke(raw)
        row=self.state()['new_bag']['0'];raw=self.request(0x4576,struct.pack('>iBi',0,1,attr_group(row,row['nx_candidates'][0][0])))
        before=self.base.snapshot()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('phase47 temporary save failure'))as write:
            self.base.invoke(raw,-120008)
        write.assert_called_once();self.assertEqual(self.base.snapshot(),before);self.base.invoke(raw)
        self.assertEqual(self.stock(151201),9);self.assertEqual(len(self.base.mall.store.state.cultivation_history),3)

    def test_hot_cold_and_delayed_choice_replays_end_with_current_info(self):
        oldroll,*_=self.roll();oldcw,*_=self.invoke(0x457a,struct.pack('>HBH',0,0,3))
        oldnx,*_=self.select(candidate=0);self.select(source=2,candidate=4)
        for cold in (False,True):
            if cold:
                self.base.mall=self.base.case.attach([]);self.base.engine=self.base.engine_for(self.base.mall)
            before=self.base.snapshot()
            for raw in (oldroll,oldcw,oldnx):
                packets,_=self.base.invoke(raw)
                xinfa_packets=[p for p in packets if int.from_bytes(p[4:8],'big')in (0x456d,0x4577,0x457b,0x45ac)]
                self.assertEqual(xinfa_packets[-1],__import__('native_xinfa').initial(self.base.role['actor_id'],self.state())[0])
                self.assertEqual(self.base.snapshot(),before)
        self.assertEqual(self.state()['new_bag']['0']['cw_ids'],[516])

    def test_original_town_pity_thresholds_and_group_isolation(self):
        for efficiency,threshold in ((2,25),(3,200),(4,1000)):
            draft=deepcopy(self.base.mall.store.state)
            draft.cultivation['xinfa']['milestones']={'2':dict(group_id=2,total_count=threshold-1,claimed=0,
                cw_pity=[dict(efficiency=e,progress=threshold-1 if e==efficiency else 0)for e in (2,3,4)],nx_pity=[])}
            self.base.mall.store._commit(draft);self.base.mall._restore()
            self.roll(151202);row=list(self.state()['new_bag'].values())[-1]
            self.assertGreaterEqual(row['cw_efficiency'][0],efficiency)
            state=self.state()['milestones']['2'];self.assertEqual(state['total_count'],threshold)
            self.assertEqual(next(r['progress']for r in state['cw_pity']if r['efficiency']==efficiency),0)
            self.assertNotIn('1',self.state()['milestones'])

    def test_town_milestones_and_fragment_exchange_follow_original_rewards(self):
        self.roll(151202,5);self.invoke(0x4578,struct.pack('>i',2));self.invoke(0x4578,struct.pack('>i',2))
        self.assertEqual(self.stock(151203),100)
        before=self.stock(151202);self.invoke(0x457e,struct.pack('>ii',151202,1))
        self.assertEqual(self.stock(151203),0);self.assertEqual(self.stock(151202),before+1)
        saved=self.base.snapshot();self.invoke(0x4578,struct.pack('>i',2),-120008);self.assertEqual(self.base.snapshot(),saved)

    def test_town_claim_full_bag_write_failure_and_cold_replay_are_atomic(self):
        from native_items import NormalItem
        self.roll(151202);store=self.base.mall.store
        raw=self.request(0x4578,struct.pack('>i',2));before=self.base.snapshot()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('phase47 temporary claim failure'))as write:
            self.base.invoke(raw,-120008)
        write.assert_called_once();self.assertEqual(self.base.snapshot(),before)
        draft=deepcopy(store.state);draft.items=[NormalItem(2002018,100+i,9999,i)for i in range(draft.bag_slots)];draft.next_guid=1000
        store._commit(draft);self.base.mall._restore();before=self.base.snapshot()
        self.base.invoke(raw,-120008);self.assertEqual(self.base.snapshot(),before)
        draft=deepcopy(store.state);draft.items[0]=NormalItem(151203,500,1,0,flags=1)
        store._commit(draft);self.base.mall._restore();self.base.invoke(raw);self.assertEqual(self.stock(151203),51)
        self.base.mall=self.base.case.attach([]);self.base.engine=self.base.engine_for(self.base.mall)
        before=self.base.snapshot();self.base.invoke(raw);self.assertEqual(self.base.snapshot(),before)
        self.assertEqual(self.state()['milestones']['2']['claimed'],1)

    def test_all_town_fixed_and_loop_rewards_are_claimable_and_usable(self):
        draft=deepcopy(self.base.mall.store.state)
        draft.cultivation['xinfa']['milestones']={'2':dict(group_id=2,total_count=1000,claimed=0,
            cw_pity=[dict(efficiency=e,progress=0)for e in (2,3,4)],nx_pity=[])}
        self.base.mall.store._commit(draft);self.base.mall._restore()
        stocks={i:self.stock(i)for i in (151203,151204,151205,151206,151201)}
        for _ in range(8):self.invoke(0x4578,struct.pack('>i',2))
        self.assertEqual({i:self.stock(i)-n for i,n in stocks.items()},{151203:175,151204:1,151205:1,151206:1,151201:2})
        self.assertEqual(self.state()['milestones']['2']['claimed'],8)
        for tid,eff,quality in ((151204,1,1),(151205,2,1),(151206,3,2),(151201,4,4)):
            self.roll(tid);row=list(self.state()['new_bag'].values())[-1]
            self.assertEqual(row['cw_efficiency'],[eff]);self.assertEqual(row['nx_qualities'],[quality])
            self.select(index=len(self.state()['new_bag'])-1)

    def test_trusted_quest_and_level_gate_both_selection_routes(self):
        self.roll();row=self.state()['new_bag']['0'];aid=attr_group(row,row['nx_candidates'][0][0])
        for missing in ('level','quest'):
            if missing=='level':self.base.engine.role=dict(self.base.role,level=149)
            else:
                self.base.engine.role=self.base.role
                draft=deepcopy(self.base.mall.store.state);draft.cultivation['xinfa']['tengxin_intro']['committed']=False
                self.base.mall.store._commit(draft);self.base.mall._restore()
            for mid,body in ((0x457a,struct.pack('>HBH',0,0,2)),(0x4576,struct.pack('>iBi',0,1,aid))):
                before=self.base.snapshot();self.invoke(mid,body,-120008);self.assertEqual(self.base.snapshot(),before)


if __name__=='__main__':unittest.main()
