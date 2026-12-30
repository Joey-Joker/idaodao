"""27070两子恢复：原表字节、四态迁移及临时Store/Session事务。

Session从明确标记的旧父临时磁盘检查点冷加载；不声称回放了前序副本。
恢复后仅用原区域采样、正式交谈和交付推进，不写运行中的剧情或战斗状态。
"""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_next_child_restore'
CARRY = 'wangzhijun_legacy_done'
REPORT = 'tangmen_27070_reported'
EXPECTED = ((27071,{}),(27071,{CARRY:True}),(27072,{}),(27070,{REPORT:True}))


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[4]
    return dict(quest=qid,bits=bits,since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class TangmenNextSourceMigrationTests(unittest.TestCase):
    def test_five_original_spans_order_indices_prerequisite_and_reward(self):
        source = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        audit = json.loads((ROOT/'static/story_tangmen_shenwei_route_source_audit.json').read_text('utf8'))
        spans = [r for r in source['source_evidence']['verified_exact_byte_ranges'] if r['parent']==27070]
        self.assertEqual(len(spans),5)
        nodes = {}
        with Path(source['source_evidence']['table']).open('rb') as stream:
            for row in spans:
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                nodes[row['kind'],row['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
        parent = nodes['parent',27070]
        self.assertEqual([int(n.attrib['nID']) for n in parent.findall('vecQiaoduan/vecQiaoduan')],[27071,27072])
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[27065])
        self.assertEqual((parent.attrib['nMoneyReward'],parent.attrib['nExpReward'],parent.attrib['nExpMaxLevel']),('50','60','30'))
        self.assertEqual((parent.attrib['acceptEvent'],parent.attrib['finishEvent'],parent.attrib['commitEvent']),('','',''))
        self.assertEqual(nodes['child',27071].attrib['acceptEvent'],
                         'AddNpcTalkTime(10116027,"老太太已经前往后山，你快到傀儡室向她老人家说明情况！",3,5)')
        for child,index,kind,target,second in ((27071,1,'QRT_ENTER_AREA',10005,80004),(27072,0,'QRT_NPC_TALK',10116108,0)):
            self.assertEqual([int(n.attrib['v']) for n in nodes['child',child].findall('vecRequestIndex/vecRequestIndex')],[index])
            req = nodes['request',index].attrib
            self.assertEqual((req['enumGoal'],int(req['dwGoalParam1']),int(req['nGoalParam2'])),(kind,target,second))
            self.assertEqual(main.SCHOOLS[4]['stages'][str(child)],source['candidate_school_stages_patch'][str(child)])
            self.assertNotIn(child,main.REWARDS)
            self.assertNotIn(child,main.EVENT_END)
            self.assertNotIn(child,main.BY_QUEST)
        mappings = [r for r in audit['routes'][0]['mappings'] if r['parent']==27070]
        self.assertEqual([(r['stage'],r['source_request_indices']) for r in mappings],[(27071,[1]),(27072,[0]),(27070,[])])
        self.assertEqual(main.REWARDS[27070],dict(silver=50,experience=60,exp_max_level=30,goods=[]))
        self.assertEqual(main.STAGES[27070],(27071,27072))
        self.assertEqual(main.SCHOOL_TARGETS[27070],[])
        self.assertEqual(main.TALKS[27072],{0:(10116108,413)})
        path = main.SCHOOL_PATHS[4]
        self.assertEqual(path[path.index(27065):path.index(27075)+1],(27065,27071,27072,27070,27075))
        self.assertEqual(main.acceptance_presentations(27071),[q.build_result(q.ACCEPT_RSP,27071,0)])
        self.assertEqual(main.acceptance_presentations(27072),[])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[27070],REPORT)

    def test_all_four_legacy_states_are_lossless_readonly_and_idempotent(self):
        for bits,(qid,fields) in enumerate(EXPECTED):
            with self.subTest(bits=bits):
                old = progress(27070,bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored,dict(old,quest=qid,bits=0,**fields))
                self.assertEqual(old,before)
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored),restored)
        for child in (27071,27072):
            for bits in (0,1):
                row = progress(child,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)

    def test_invalid_legacy_values_never_normalize(self):
        for value in (-1,4,5,True,False,'1',None,1.0):
            with self.subTest(value=repr(value)):
                row = progress(27070,value)
                self.assertEqual(main.restore_saved_story(row),row)
                with self.assertRaises(ValueError):
                    main.validate(main.restore_saved_story(row))
        row = progress(27070)
        row['quest'] = 27070.0
        self.assertEqual(main.restore_saved_story(row),row)
        with self.assertRaises(ValueError):
            main.validate(row)

    def test_carry_and_report_fields_have_exact_owner_and_boolean_value(self):
        for qid in (27065,27071,27072,27070,27075):
            for field in (CARRY,REPORT):
                for value in (True,False,1,0,'true',None):
                    row = progress(qid,**{field:value})
                    with self.subTest(qid=qid,field=field,value=repr(value)):
                        if (qid,field) in ((27071,CARRY),(27070,REPORT)) and value is True:
                            main.validate(row)
                        else:
                            with self.assertRaises(ValueError):
                                main.validate(row)
        malformed = progress(27070,1,**{CARRY:True})
        self.assertEqual(main.restore_saved_story(malformed),malformed)
        with self.assertRaises(ValueError):
            main.validate(malformed)

    def test_passed_parent_never_rewinds_or_backpays(self):
        for qid in (27075,27086,27085,27127,27125,27155):
            fields = {main.CHAPTER_REPORT_FIELDS[qid]:True} if qid in main.CHAPTER_REPORT_FIELDS else {}
            row = progress(qid,**fields)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            held,done = main.rows(row,1,row['since'])
            self.assertTrue({27071,27072,27070}<=done)
            self.assertTrue({27071,27072,27070}.isdisjoint(r.quest_id for r in held))

    def test_snapshots_use_child_local_count_and_parent_bridge_counters(self):
        for row,children,counts in ((progress(27071),{27071},(0,0)),
                                    (progress(27071,1),{27071},(0,0)),
                                    (progress(27072),{27072},(1,0)),
                                    (progress(27070,**{REPORT:True}),set(),(1,1))):
            held,_ = main.rows(row,1,row['since'])
            by_id = {r.quest_id:r for r in held}
            self.assertEqual(set(by_id),{27070}|children)
            self.assertEqual(by_id[27070].group_id,902)
            self.assertEqual(by_id[27070].counters,(*counts,0,0,0,0,0,0))
            for child in children:
                self.assertEqual(by_id[child].group_id,900902)
                self.assertEqual(by_id[child].counters,(row['bits'],0,0,0,0,0,0,0))


class TangmenNextStoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy, PurchaseStore
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'purchase.json'
        self.actor = 0x10000034fa031
        self.policies = {100:ItemPolicy('normal',10)}
        self.store_type = PurchaseStore
        store = self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state = copy.deepcopy(store.state)
        state.travel['location'] = dict(main.SCHOOLS[4]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        self.template = json.loads(self.path.read_bytes())
        self.assets = copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,self.actor,self.policies,
                               initial_wallets={'coin':123,'bound_silver':25},
                               wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(27070,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_four_state_store_decode_persist_cold_reload_keeps_all_other_fields(self):
        for bits in range(4):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                expected = main.restore_saved_story(progress(27070,bits))
                loaded = self.open_store()
                self.assertEqual(loaded.state,replace(self.assets,story_opening=expected))
                self.assertEqual(self.path.read_bytes(),old)
                loaded._commit(copy.deepcopy(loaded.state))
                doc = json.loads(self.path.read_bytes())
                self.assertEqual(doc['story_opening'],expected)
                self.assertEqual({k:v for k,v in doc.items() if k!='story_opening'},
                                 {k:v for k,v in self.template.items() if k!='story_opening'})
                saved = self.path.read_bytes()
                self.assertEqual(self.open_store().state,loaded.state)
                self.assertEqual(self.path.read_bytes(),saved)

    def test_every_legacy_state_save_failure_keeps_live_state_disk_assets_and_retry(self):
        for bits in range(4):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                loaded = self.open_store()
                live,before = loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27070 migration failed')):
                    with self.assertRaises(OSError):
                        loaded._commit(copy.deepcopy(live))
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),old)
                self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_illegal_old_state_rejects_decode_without_touching_disk(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,4,True,False,'1',None,1.0):
            with self.subTest(bits=repr(bits)):
                old = self.legacy_file(bits)
                with self.assertRaises(PurchaseError):
                    self.open_store()
                self.assertEqual(self.path.read_bytes(),old)


class TangmenNextSessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.flow.start(4)
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10005,0,0))
        self.template = json.loads(self.flow.store.path.read_bytes())
        self.resume_legacy(0)

    def reload_session(self):
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session,flow.role)
        from build_scene_probe import decode_scene
        location = decode_scene(next(p for p in selected if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store = flow.session.active[2].store
        return flow.send(0xd47,struct.pack('>III',location['map_id'],0,0))

    def resume_legacy(self,bits,qid=27070):
        # 仅构造临时磁盘的导入检查点，不把前序关卡声称为实际回放。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid,bits)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        packets = self.reload_session()
        self.assertEqual(self.flow.store.state.story_opening,main.restore_saved_story(doc['story_opening']))
        return packets

    def unchanged(self,action,error=None):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        if error:
            with self.assertRaises(error):
                action()
            packets = []
        else:
            packets = action()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        return packets

    def area(self,dx=0,layer=0):
        with self.flow.area_sample(51864+dx,84565,51173,layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def raw_talk(self,qid,index,instance):
        actor = self.flow.session.npcs.points[str(instance)]['actor']
        return self.flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',qid,actor,index))

    def snapshot(self,packets,counts,child=None,child_count=0,done=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        count = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(count):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]] = (header[1],header[6:])
            offset += 75
        self.assertEqual(rows[27070],(902,(*counts,0,0,0,0,0,0)))
        self.assertEqual(set(rows)&{27071,27072},set() if child is None else {child})
        if child:
            self.assertEqual(rows[child],(900902,(child_count,0,0,0,0,0,0,0)))
        for qid in done:
            self.assertTrue(packet[offset+qid//8] & (1 << (qid%8)))

    def test_real_area_talk_children_parent_reward_and_duplicate_after_cold_reload(self):
        flow = self.flow
        self.unchanged(lambda:flow.submit(27070,-1))
        self.unchanged(lambda:flow.submit(27072,-1))
        self.unchanged(lambda:flow.submit(27071,-1))
        self.unchanged(lambda:flow.send(q.ACCEPT_REQ,struct.pack('>IBI',27072,0,0)))
        self.unchanged(lambda:self.raw_talk(27072,0,413))
        self.unchanged(lambda:self.area(dx=1200))
        self.unchanged(lambda:self.area(layer=1))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('area failed')):
            self.unchanged(self.area,error=OSError)
        self.assertIn(q.build_events([(1,(27071,0,1,None))]),self.area(dx=1199))
        self.unchanged(self.area)
        before = copy.deepcopy(flow.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('first child failed')):
            packets = self.unchanged(lambda:flow.submit(27071,-1))
        self.assertNotIn(q.build_result(q.ACCEPT_RSP,27072,0),packets)
        packets = flow.submit(27071)
        self.snapshot(packets,(1,0),27072,done=(27071,))
        self.unchanged(lambda:flow.submit(27070,-1))
        self.unchanged(lambda:flow.submit(27072,-1))
        self.unchanged(lambda:flow.talk(27072,1,413))
        self.unchanged(lambda:self.raw_talk(27072,0,24))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('talk failed')):
            self.unchanged(lambda:flow.talk(27072,0,413))
        packets = flow.talk(27072,0,413)
        self.assertIn(q.build_events([(1,(27072,0,1,None))]),packets)
        self.snapshot(packets,(1,0),27072,1,done=(27071,))
        self.unchanged(lambda:flow.talk(27072,0,413))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('second child failed')):
            self.unchanged(lambda:flow.submit(27072,-1))
        packets = flow.submit(27072)
        self.snapshot(packets,(1,1),done=(27071,27072))
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('parent failed')):
            self.unchanged(lambda:flow.submit(27070,-1))
        expected = copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.session.role,60)
        flow.submit(27070)
        self.assertEqual(flow.store.state.story_opening['quest'],27075)
        self.assertNotIn(REPORT,flow.store.state.story_opening)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+50)
        self.assertEqual(flow.store.state.actor_experience,expected.actor_experience)
        self.assertEqual(len(main.reward_tokens(flow.store.state.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(27070,-1))
        saved = copy.deepcopy(flow.store.state)
        self.reload_session()
        self.assertEqual(flow.store.state.story_opening,saved.story_opening)
        self.assertEqual(flow.store.state.wallets,saved.wallets)
        self.assertEqual(flow.store.state.actor_experience,saved.actor_experience)
        self.unchanged(lambda:flow.submit(27070,-1))

    def test_legacy_future_talk_survives_reload_failed_commit_and_consumes_once(self):
        flow = self.flow
        self.resume_legacy(1)
        self.assertIs(flow.store.state.story_opening[CARRY],True)
        self.unchanged(lambda:flow.submit(27071,-1))
        self.area()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('carry commit failed')):
            self.unchanged(lambda:flow.submit(27071,-1))
        self.assertIs(flow.store.state.story_opening[CARRY],True)
        self.reload_session()
        self.assertIs(flow.store.state.story_opening[CARRY],True)
        self.assertEqual(flow.store.state.story_opening['bits'],1)
        packets = flow.submit(27071)
        self.snapshot(packets,(1,0),27072,1,done=(27071,))
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.unchanged(lambda:flow.submit(27070,-1))
        self.unchanged(lambda:flow.talk(27072,0,413))
        flow.submit(27072)
        before = copy.deepcopy(flow.store.state)
        flow.submit(27070)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+50)
        self.unchanged(lambda:flow.submit(27070,-1))

    def test_legacy_area_done_and_all_done_resume_without_repeating_facts(self):
        flow = self.flow
        packets = self.resume_legacy(2)
        self.snapshot(packets,(1,0),27072,done=(27071,))
        self.unchanged(lambda:flow.submit(27070,-1))
        flow.talk(27072,0,413)
        flow.submit(27072)
        flow.submit(27070)
        packets = self.resume_legacy(3)
        self.snapshot(packets,(1,1),done=(27071,27072))
        self.unchanged(lambda:flow.submit(27071,-1))
        self.unchanged(lambda:flow.submit(27072,-1))
        before = copy.deepcopy(flow.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('old parent reward failed')):
            self.unchanged(lambda:flow.submit(27070,-1))
        expected = copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.session.role,60)
        flow.submit(27070)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+50)
        self.assertEqual(flow.store.state.actor_experience,expected.actor_experience)
        self.unchanged(lambda:flow.submit(27070,-1))

    def test_previous_event_incomplete_rejects_accept_talk_and_commit_of_children(self):
        flow = self.flow
        self.resume_legacy(0,qid=27065)
        for qid in (27071,27072,27070):
            self.unchanged(lambda qid=qid:flow.submit(qid,-1))
            packets = self.unchanged(lambda qid=qid:flow.send(q.ACCEPT_REQ,struct.pack('>IBI',qid,0,0)))
            self.assertIn(q.build_result(q.ACCEPT_RSP,qid,-1),packets)
        self.unchanged(lambda:self.raw_talk(27072,0,413))


if __name__=='__main__':
    unittest.main()
