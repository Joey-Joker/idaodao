"""28830原两子、8种旧bits、临时Store和轻量请求模型；不导入战斗Session。"""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_gaibang_28830_child_restore'
CHILDREN = (28840,28841)
CARRY = 'gaibang_28830_carry'
REPORT = 'gaibang_28830_reported'
ACTOR = 0x10000034fa031
NOW = 1700000000

def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[3]
    if str(qid) in main.SHARED_STAGES:fields.setdefault('route',3)
    return dict(quest=qid,bits=bits,since=NOW,receipt=[
        f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)

def expected(old):
    first,second,area = ((old['bits']>>i)&1 for i in range(3))
    if first and second and area:return dict(old,bits=0,**{REPORT:True})
    if first and second:return dict(old,quest=28841,bits=area)
    row = dict(old,quest=28840,bits=first+2*second)
    if area:row[CARRY] = area
    return row

class Gaibang28830SourceTests(unittest.TestCase):
    def test_six_exact_ranges_child_order_scripts_maps_and_parent_reward(self):
        evidence = json.loads((OUT/'source_evidence.json').read_bytes());nodes = {}
        self.assertEqual(len(evidence['verified_exact_byte_ranges']),6)
        with Path(evidence['table']).open('rb') as stream:
            for span in evidence['verified_exact_byte_ranges']:
                stream.seek(span['offset']);raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_28830.bin').read_bytes())
        parent = nodes['parent',28830]
        self.assertEqual(main.STAGES.get(28830),CHILDREN)
        self.assertEqual([int(n.attrib['nID']) for n in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[28829])
        for child,indices,map_id in ((28840,[0,1],10003),(28841,[2],10010)):
            self.assertEqual([int(n.attrib['v']) for n in nodes['child',child].findall('vecRequestIndex/vecRequestIndex')],indices)
            self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[child]],indices)
            self.assertEqual((main.SCHOOL_MAPS[child],main.GROUPS[child]),(map_id,901003))
            self.assertEqual(main.SCHOOLS[3]['stages'][str(child)],evidence['candidate_stages'][str(child)])
            for target in main.SCHOOL_TARGETS[child]:
                original = nodes['request',target['index']].attrib
                self.assertEqual((target['kind'],target['target'],target['second']),
                    (original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
            for registry in (main.REWARDS,main.PAID,main.EVENT_END,main.BY_QUEST):self.assertNotIn(child,registry)
        self.assertEqual(main.SCHOOL_TARGETS[28840][1]['after'],[0])
        self.assertNotIn('after',main.SCHOOL_TARGETS[28841][0])
        self.assertEqual(main.SCHOOL_TARGETS[28830],[])
        self.assertEqual(main.SCHOOL_RADICES[28840],(2,2));self.assertEqual(main.SCHOOL_RADICES[28841],(2,))
        self.assertEqual(nodes['child',28841].attrib['acceptEvent'],'ShowNoviceGuideTip(5007)')
        self.assertEqual(nodes['request',0].attrib['finishEvent'],'SetPlotStatus(240,1)')
        self.assertEqual(main.acceptance_presentations(28840),[])
        self.assertEqual(main.acceptance_presentations(28841),[q.build_result(q.ACCEPT_RSP,28841,0)])
        self.assertEqual(main.acceptance_presentations(28830),[])
        self.assertEqual(main.REWARDS[28830],dict(silver=30,experience=160,exp_max_level=30,goods=[]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[30,160,30])
        self.assertFalse(any(int(n.attrib['dwItemReward']) for n in parent.findall('regularItemReward/regularItemReward')))

    def test_all_eight_legal_legacy_states_lossless_pure_idempotent_and_snapshot_masks(self):
        for bits in range(8):
            old = progress(28830,bits);saved = copy.deepcopy(old)
            with self.subTest(bits=bits):
                row = main.restore_saved_story(old);self.assertEqual(row,expected(old));self.assertEqual(old,saved)
                main.validate(row);self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
                recovered = row['bits']+4*row.get(CARRY,0) if row['quest']==28840 else 3+4*row['bits'] if row['quest']==28841 else 7
                self.assertEqual(recovered,bits)
                self.assertEqual((row['receipt'],row['since']),(old['receipt'],old['since']))
                held,done = main.rows(row,10,NOW);prior = (*CHILDREN,28830).index(row['quest'])
                self.assertEqual(next(r for r in held if r.quest_id==28830).counters,(1,)*prior+(0,)*(8-prior))
                self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
                self.assertNotIn(28830,done)
                packet = q.build_snapshot(ACTOR,NOW,accepted=held,committed=done)
                mask_start = 28+75*len(held)
                for child in CHILDREN:
                    self.assertEqual(bool(packet[mask_start+child//8]&(1<<(child%8))),child in done)
        for qid in (28829,5414):
            row = progress(qid);self.assertEqual(main.restore_saved_story(row),row)
        self.assertTrue({28830,*CHILDREN}<=main.rows(progress(5414),10,NOW)[1])

    def test_invalid_legacy_bits_carry_report_and_child_counts(self):
        for bits in (-1,8,True,False,1.0,'1',None):
            row = progress(28830,bits);self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for qid in (28829,28840,28841,28830,5414):
            for carry in (-1,0,1,2,True,False,1.0,'1',None):
                row = progress(qid,**{CARRY:carry})
                if qid==28840 and type(carry) is int and carry==1:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        for row in (progress(28830,**{REPORT:False}),progress(28830,1,**{REPORT:True}),
                    progress(28840,**{REPORT:True}),progress(28841,**{REPORT:True}),progress(28830,4,**{CARRY:1})):
            with self.assertRaises(ValueError):main.validate(row)
        for qid,limit in ((28840,4),(28841,2)):
            for bits in (-1,limit,True,False,1.0):
                with self.assertRaises(ValueError):main.validate(progress(qid,bits))

    def test_only_local_delta_original_eol_frozen_material_and_area_geometry(self):
        recipe = json.loads((OUT/'precise_patch.json').read_bytes())
        for operation in recipe['files']:
            name = operation['path'];baseline = (OUT/'baseline'/name).read_bytes();candidate = (OUT/'candidate'/name).read_bytes()
            text = baseline.decode('utf8').replace('\r\n','\n')
            for edit in operation['edits']:
                self.assertEqual(text.count(edit['old_text']),1);text = text.replace(edit['old_text'],edit['new_text'],1)
            self.assertEqual(candidate,text.replace('\n','\r\n' if b'\r\n' in baseline else '\n').encode('utf8'))
        a = json.loads((OUT/'baseline/static/story_school_openings.json').read_bytes())
        b = json.loads((OUT/'candidate/static/story_school_openings.json').read_bytes())
        b['3']['stages']['28830'] = a['3']['stages']['28830']
        for child in CHILDREN:b['3']['stages'].pop(str(child))
        self.assertEqual(a,b)
        evidence = json.loads((OUT/'source_evidence.json').read_bytes())
        for path,digest in evidence['frozen_prior_sha256'].items():self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest)
        area = evidence['area_source'];raw = Path(area['path']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),area['sha256'])
        attrs = next(n.attrib for n in ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')).findall('m_vecArea/m_vecArea') if n.attrib['AreaID']=='80122')
        self.assertEqual(attrs,area['attributes'])
        rows = main.area_catalog().regions(10010,80122);self.assertEqual(len(rows),1)
        self.assertEqual((rows[0]['x'],rows[0]['y'],rows[0]['radius']),(137680,85739,3000))
        for dx,inside in ((0,True),(2999.75,True),(3000,False),(3000.25,False),(-3000,False)):
            self.assertIs(main.area_catalog().contains(10010,80122,(137680+dx,85739,10082)),inside)

class Gaibang28830StoreFixture(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=OUT);self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'purchase.json';self.store_type = PurchaseStore
        self.policies = {100:ItemPolicy('normal',10)}
        store = self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state = copy.deepcopy(store.state);state.story_opening = main.restore_saved_story(progress(28830))
        state.travel['location'] = dict(main.SCHOOLS[3]['destination']);state.travel['history']['b'*64] = 'complete'
        store._commit(state);store = self.open_store();store._commit(copy.deepcopy(store.state))
        self.template = json.loads(self.path.read_bytes());self.assets = copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,ACTOR,self.policies,initial_wallets=dict(coin=123,bound_silver=25),
            wall_clock=lambda:float(NOW),mono_clock=lambda:100.,**kwargs)

    def legacy(self,bits,**fields):
        doc = copy.deepcopy(self.template);doc['story_opening'] = progress(28830,bits,**fields)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes(),doc['story_opening']

class Gaibang28830StoreTests(Gaibang28830StoreFixture):
    def test_eight_cold_reads_no_write_persistence_idempotency_and_all_other_assets_unchanged(self):
        for bits in range(8):
            with self.subTest(bits=bits):
                raw,old = self.legacy(bits);wanted = replace(self.assets,story_opening=expected(old))
                with patch('native_purchase_store._replace_purchase_bytes') as write:loaded = self.open_store()
                write.assert_not_called();self.assertEqual(loaded.state,wanted);self.assertEqual(self.path.read_bytes(),raw)
                loaded._commit(copy.deepcopy(loaded.state));doc = json.loads(self.path.read_bytes())
                self.assertEqual(doc['story_opening'],wanted.story_opening)
                self.assertEqual({k:v for k,v in doc.items() if k!='story_opening'},
                                 {k:v for k,v in self.template.items() if k!='story_opening'})
                with patch('native_purchase_store._replace_purchase_bytes') as write:
                    cold = self.open_store();cold._commit(copy.deepcopy(cold.state))
                write.assert_not_called();self.assertEqual(cold.state,wanted)

    def test_eight_actual_replace_failures_leave_disk_memory_assets_then_retry(self):
        for bits in range(8):
            with self.subTest(bits=bits):
                raw,_ = self.legacy(bits);store = self.open_store();live = store.state;saved = copy.deepcopy(live)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28830 migration failure')) as write:
                    with self.assertRaises(OSError):store._commit(copy.deepcopy(live))
                write.assert_called_once();self.assertIs(store.state,live);self.assertEqual(store.state,saved)
                self.assertEqual(self.path.read_bytes(),raw)
                store._commit(copy.deepcopy(live));self.assertEqual(self.open_store().state,saved)

class Gaibang28830RequestModelTests(Gaibang28830StoreFixture):
    """真实StoryOpening/协议/Store，NPC、传送和界面发送为小模型；无Session和战斗。"""
    def setUp(self):
        super().setUp()
        self.store = self.open_store();self.role = dict(career=3,level=10)
        self.clock = NOW+10
        self.world = SimpleNamespace(map_id=10003,position=(182018,87814,6130,0),talking=None)
        self.points = {35:dict(template_id=10117044,instance_id=35),36:dict(template_id=10117045,instance_id=36)}
        self.world.interaction_point = lambda actor:self.points.get(actor)
        self.world._refresh_native_position = lambda:dict(position=self.world.position,physical_position=self.physical)
        self.physical = (182018,87814,12260)
        self.travel = SimpleNamespace(location=dict(self.store.state.travel['location']),story_transfer=Mock(return_value=[]))
        mall = SimpleNamespace(store=self.store,actor=ACTOR,_restore=lambda:None,snapshot_packets=lambda:[],money=lambda:b'')
        coordinator = SimpleNamespace(npcs=self.world,travel=self.travel,scene_ready=True,experience=None)
        self.quick = SimpleNamespace(mall=mall,role=self.role,c=coordinator,clock=lambda:self.clock,
                                    nonce='c'*32,snapshot=self.snapshot)
        self.story = main.StoryOpening.__new__(main.StoryOpening)
        self.story.quick = self.quick;self.story.cloud_glass = SimpleNamespace(handle=lambda *args:None)
        self.story.school_kill_notice = None
        # 本路只隔离不相关的成就目录读取；剧情、协议、奖励和Store不替换。
        p = patch('achievement_events.record');p.start();self.addCleanup(p.stop)

    def snapshot(self,state):
        held,done = main.rows(state.story_opening,self.role['level'],self.clock)
        return q.build_snapshot(ACTOR,self.clock,accepted=held,committed=done)

    def resume(self,bits):
        self.legacy(bits);self.store = self.open_store();self.quick.mall.store = self.store

    def request(self,qid,index=None,npc=None,mid=q.COMMIT_REQ):
        if index is None:body = struct.pack('>IBI',qid,0,0)
        else:
            mid = q.NPC_TALK_REQ;self.world.talking = npc;body = struct.pack('>IQi',qid,npc,index)
        packet = struct.pack('>IIQQI',28+len(body),mid,1,ACTOR,mid)+body
        return self.story.handle(mid,packet)

    def unchanged(self,call):
        raw = self.path.read_bytes();live = self.store.state;saved = copy.deepcopy(live)
        packets = call();self.assertIs(self.store.state,live);self.assertEqual(self.store.state,saved)
        self.assertEqual(self.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for qid in (*CHILDREN,28830):self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        return packets

    def failure(self,call,*,raises=False):
        raw = self.path.read_bytes();live = self.store.state;saved = copy.deepcopy(live)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28830 transaction failure')) as write:
            if raises:
                with self.assertRaises(OSError):call()
                packets = []
            else:packets = call()
        write.assert_called_once();self.assertIs(self.store.state,live);self.assertEqual(self.store.state,saved)
        self.assertEqual(self.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for qid in (*CHILDREN,28830):self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        return packets

    def commit(self,qid):
        packets = self.request(qid);self.assertIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        return packets

    def reward_once(self):
        before = copy.deepcopy(self.store.state);wanted = copy.deepcopy(before)
        main.actor_experience_state.credit(wanted,self.role,160)
        self.assertEqual(wanted.actor_experience['level'],self.role['level'])
        self.failure(lambda:self.request(28830));self.commit(28830)
        after = self.store.state
        self.assertEqual(after.wallets['bound_silver'],before.wallets['bound_silver']+30)
        self.assertEqual(after.actor_experience,wanted.actor_experience)
        self.assertEqual(after.items,before.items);self.assertEqual(after.equipped,before.equipped)
        self.assertEqual(after.travel,before.travel);self.assertEqual(after.story_opening['quest'],5414)
        self.assertNotIn(REPORT,after.story_opening);self.assertNotIn(CARRY,after.story_opening)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:self.request(28830))
        cold = self.open_store();self.assertEqual(cold.state,after)
        self.store = self.quick.mall.store = cold;self.unchanged(lambda:self.request(28830))

    def test_ordered_talk_child_commit_tip_transfer_area_parent_reward_once(self):
        self.resume(0)
        self.unchanged(lambda:self.request(28830));self.unchanged(lambda:self.request(28840))
        self.unchanged(lambda:self.request(28840,1,36))
        self.unchanged(lambda:self.request(28830,0,35))
        self.unchanged(lambda:self.request(28841,2,35))
        self.failure(lambda:self.request(28840,0,35))
        self.assertIn(q.build_events([(1,(28840,0,1,None))]),self.request(28840,0,35))
        self.unchanged(lambda:self.request(28840,0,35))
        self.unchanged(lambda:self.request(28840))
        self.assertEqual(self.story.school_poll(self.store.state.story_opening),[])
        self.travel.story_transfer.assert_not_called()
        self.assertIn(q.build_events([(1,(28840,1,1,None))]),self.request(28840,1,36))
        self.assertEqual(self.story.school_poll(self.store.state.story_opening),[])
        self.travel.story_transfer.assert_not_called()
        self.failure(lambda:self.request(28840));before = copy.deepcopy(self.store.state)
        packets = self.commit(28840)
        self.assertEqual(packets.count(q.build_result(q.ACCEPT_RSP,28841,0)),1)
        self.assertEqual(self.store.state,replace(before,story_opening=self.store.state.story_opening))
        self.assertEqual(self.store.state.story_opening['quest'],28841)
        self.unchanged(lambda:self.request(28840));self.unchanged(lambda:self.request(28830))
        self.story.school_poll(self.store.state.story_opening)
        from native_travel_catalog import tables,transfer_location
        self.travel.story_transfer.assert_called_once_with(1031,transfer_location(tables()[1][1031]),
            token=self.story.transfer_token(self.store.state.story_opening))
        self.world.map_id = self.travel.location['map_id'] = 10010
        self.unchanged(lambda:self.request(28841));self.unchanged(lambda:self.request(28830))
        for x,layer in ((140680,0),(140680.25,0),(137680,1)):
            self.physical=(x,85739,10082);self.world.position=(x,85739,5041,layer)
            self.unchanged(lambda:self.story.school_poll(self.store.state.story_opening))
        self.physical=(137680,85739,10082);self.world.position=(137680,85739,5041,0)
        self.failure(lambda:self.story.school_poll(self.store.state.story_opening),raises=True)
        self.assertEqual(self.story.school_poll(self.store.state.story_opening),[q.build_events([(1,(28841,0,1,None))])])
        self.unchanged(lambda:self.story.school_poll(self.store.state.story_opening))
        self.failure(lambda:self.request(28841));packets = self.commit(28841)
        self.assertNotIn(q.build_result(q.ACCEPT_RSP,28841,0),packets)
        self.assertIs(self.store.state.story_opening[REPORT],True)
        self.reward_once()

    def test_future_area_carry_and_reverse_talk_facts_consumed_only_after_successful_child_commit(self):
        for bits in (4,5,6):
            with self.subTest(bits=bits):
                self.resume(bits);self.assertEqual(self.store.state.story_opening[CARRY],1)
                self.world.map_id=self.travel.location['map_id']=10003
                for index,npc in ((0,35),(1,36)):
                    if not self.store.state.story_opening['bits']&(1<<index):self.request(28840,index,npc)
                self.failure(lambda:self.request(28840));self.assertEqual(self.open_store().state,self.store.state)
                packets = self.commit(28840);row = self.store.state.story_opening
                self.assertEqual((row['quest'],row['bits']),(28841,1));self.assertNotIn(CARRY,row)
                self.assertEqual(packets.count(q.build_result(q.ACCEPT_RSP,28841,0)),1)
                self.world.map_id=self.travel.location['map_id']=10010
                self.unchanged(lambda:self.story.school_poll(self.store.state.story_opening))
                self.failure(lambda:self.request(28841));self.commit(28841);self.reward_once()

    def test_fully_done_legacy_parent_does_not_replay_accept_or_reissue_child_rewards(self):
        self.resume(7);self.world.map_id=self.travel.location['map_id']=10010
        self.assertIs(self.store.state.story_opening[REPORT],True)
        self.assertEqual(self.store.state.story_opening['bits'],0)
        self.unchanged(lambda:self.request(28840));self.unchanged(lambda:self.request(28841))
        self.reward_once()

if __name__=='__main__':unittest.main()
