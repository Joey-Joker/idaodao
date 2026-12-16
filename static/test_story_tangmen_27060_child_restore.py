"""27060三子：原字节、10400旧态、延后carry及隔离Session/Store。

只准备明确标记的临时旧检查点，不声称回放前章。战斗走正式技能和死亡事务，
不改伤害、敌方血量或目标门槛；Session角色以既有等级事务准备为10级。
"""
import copy
from dataclasses import replace
import hashlib
from itertools import product
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_27060_child_restore'
CARRY = 'tangmen_27060_carry'
REPORT = 'tangmen_27060_reported'
SAMPLES = (0,1,50,51,52,5147,5199,5200,5201,10346,10347,10348,10398,10399)


def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[4]
    return dict(quest=qid,since=1700000000,bits=bits,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Tangmen27060SourceTests(unittest.TestCase):
    def test_nine_original_spans_order_indices_events_reward_and_accept(self):
        data = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        evidence = json.loads((OUT/'source_evidence.json').read_text('utf8'))
        spans = [r for r in data['source_evidence']['verified_exact_byte_ranges'] if r['parent']==27060]
        self.assertEqual(len(spans),9)
        nodes = {}
        with Path(data['source_evidence']['table']).open('rb') as stream:
            for span in spans:
                stream.seek(span['offset'])
                raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':
                    self.assertEqual(raw,(OUT/'source_27060.bin').read_bytes())
        parent = nodes['parent',27060]
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('vecQiaoduan/vecQiaoduan')],[27061,27062,27066])
        self.assertEqual([int(c.attrib['v']) for c in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[27055])
        self.assertEqual((parent.attrib['acceptEvent'],parent.attrib['finishEvent'],parent.attrib['commitEvent']),('','',''))
        for child,indices in ((27061,[0,1]),(27062,[2,3]),(27066,[4])):
            node = nodes['child',child]
            self.assertEqual([int(c.attrib['v']) for c in node.findall('vecRequestIndex/vecRequestIndex')],indices)
            self.assertEqual(node.attrib,data['children'][str(child)]['source_child']['attributes'])
            self.assertEqual(main.SCHOOLS[4]['stages'][str(child)],data['candidate_school_stages_patch'][str(child)])
            self.assertNotIn(child,main.PAID)
            self.assertNotIn(child,main.REWARDS)
            self.assertNotIn(child,main.EVENT_END)
            self.assertNotIn(child,main.BY_QUEST)
            for target in main.SCHOOL_TARGETS[child]:
                original = nodes['request',target['index']].attrib
                self.assertEqual((target['kind'],target['target'],target['second']),
                                 (original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
                self.assertNotIn('after',target)
        self.assertEqual((parent.attrib['nMoneyReward'],parent.attrib['nExpReward'],parent.attrib['nExpMaxLevel']),('70','120','30'))
        self.assertEqual(main.REWARDS[27060],data['parents']['27060']['reward_contract']['parent_reward'])
        self.assertEqual(main.STAGES[27060],(27061,27062,27066))
        self.assertEqual(main.SCHOOL_TARGETS[27060],[])
        self.assertEqual(main.TALKS[27066],{4:(10116028,28)})
        self.assertEqual([main.SCHOOL_RADICES[c] for c in (27061,27062,27066)],[(13,4),(10,10),(2,)])
        path = main.SCHOOL_PATHS[4]
        self.assertEqual(path[path.index(27055):path.index(27080)+1],(27055,27061,27062,27066,27060,27080))
        self.assertEqual(main.acceptance_presentations(27061),[q.build_result(q.ACCEPT_RSP,27061,0)])
        self.assertEqual(main.acceptance_presentations(27062),[q.build_result(q.ACCEPT_RSP,27062,0)])
        self.assertEqual(main.acceptance_presentations(27066),[])
        self.assertEqual(main.acceptance_presentations(27060),[])
        self.assertEqual(evidence['old_parent']['targets'],
                         [v['source_target'] for v in data['parents']['27060']['old_bits']['targets_in_parent_array_order']])

    def test_all_10400_legacy_combinations_preserve_every_count_and_receipt(self):
        seen = set()
        for counts in product(range(13),range(4),range(10),range(10),range(2)):
            bits = sum(c*w for c,w in zip(counts,(1,13,52,520,5200)))
            old = progress(27060,bits)
            before = copy.deepcopy(old)
            restored = main.restore_saved_story(old)
            self.assertEqual(old,before)
            self.assertEqual((restored['since'],restored['receipt']),(old['since'],old['receipt']))
            main.validate(restored)
            self.assertEqual(main.restore_saved_story(restored),restored)
            self.assertEqual(main.restore_saved_story(json.loads(json.dumps(restored))),restored)
            qid = restored['quest']
            expected_qid = (27061 if counts[:2]!=(12,3) else 27062 if counts[2:4]!=(9,9)
                            else 27066 if counts[4]!=1 else 27060)
            self.assertEqual(qid,expected_qid,(bits,counts,restored))
            tail = restored.get(CARRY,0)
            if qid==27061:
                decoded = (*main.school_counts(qid,restored['bits']),tail%10,tail//10%10,tail//100)
            elif qid==27062:
                decoded = (12,3,*main.school_counts(qid,restored['bits']),tail)
            elif qid==27066:
                decoded = (12,3,9,9,restored['bits'])
            else:
                decoded = (12,3,9,9,1)
                self.assertEqual(restored,dict(old,bits=0,**{REPORT:True}))
            self.assertEqual(tuple(decoded),counts,(bits,restored))
            self.assertEqual(CARRY in restored,tail!=0)
            seen.add(bits)
        self.assertEqual(seen,set(range(10400)))

    def test_invalid_legacy_carry_report_and_new_child_boundaries(self):
        for bits in (-1,10400,10401,True,False,None,'1',1.0):
            row = progress(27060,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for qid in (27055,27061,27062,27066,27060,27100):
            for value in (-1,0,1,2,99,100,199,200,True,False,None,'1',1.0):
                row = progress(qid,**{CARRY:value})
                legal = type(value) is int and ((qid==27061 and 0<value<200) or (qid==27062 and value==1))
                if legal:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
            for value in (False,1,0,None,'true',True):
                row = progress(qid,**{REPORT:value})
                if qid==27060 and value is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for qid,limit in ((27061,52),(27062,100),(27066,2)):
            for bits in range(limit):
                row = progress(qid,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(progress(qid,limit))
        malformed = progress(27060,52,**{CARRY:1})
        self.assertEqual(main.restore_saved_story(malformed),malformed)
        with self.assertRaises(ValueError):main.validate(malformed)

    def test_combat_counts_are_unordered_local_and_only_current_child_is_active(self):
        for child,order,expected in ((27061,[(20116011,3),(20116009,12)],(12,3)),
                                     (27062,[(20116013,9),(20116012,9)],(9,9))):
            row = progress(child)
            for template,count in order:
                point = next(p for p,v in main.STORY_MOBS[10005].items() if v[0]==template)
                for _ in range(count):main.credit_school_kill(row,10005,point,template)
            self.assertEqual(tuple(main.school_counts(child,row['bits'])),expected)
            self.assertEqual(main.active_story_groups(row,10005),set())
            before = copy.deepcopy(row)
            main.credit_school_kill(row,10005,point,template)
            self.assertEqual(row,before)
            held,done = main.rows(row,10,row['since'])
            current = {r.quest_id:r for r in held}
            self.assertEqual(current[child].counters[:2],expected)
            self.assertEqual(current[child].group_id,900902)
            self.assertEqual(current[27060].group_id,902)
            self.assertNotIn(child,done)
        row = progress(27061,**{CARRY:199})
        future = next(p for p,v in main.STORY_MOBS[10005].items() if v[0]==20116012)
        before = copy.deepcopy(row)
        main.credit_school_kill(row,10005,future,20116012)
        main.credit_school_kill(row,10004,future,20116012)
        self.assertEqual(row,before)

    def test_every_carry_value_is_consumed_only_by_successful_preceding_delivery(self):
        actor = 0x10000034fa031
        for child,limit,full in ((27061,200,51),(27062,2,99)):
            for carry in range(limit):
                fields = {CARRY:carry} if carry else {}
                store = SimpleNamespace(state=SimpleNamespace(story_opening=progress(child,full-1,**fields),
                                                              travel=dict(instance=None,pending=None)))
                def commit(state):
                    main.validate(state.story_opening)
                    store.state = state
                store._commit = Mock(side_effect=commit)
                service = object.__new__(main.StoryOpening)
                service.cloud_glass = SimpleNamespace(handle=lambda *args:None)
                service.quick = SimpleNamespace(mall=SimpleNamespace(store=store,actor=actor),role=dict(career=4,level=10),
                    c=SimpleNamespace(scene_ready=True,travel=SimpleNamespace(location=dict(map_id=10005))),
                    clock=lambda:1700000000.,snapshot=lambda state:b'memory-snapshot')
                body = struct.pack('>IBI',child,0,0)
                wire = struct.pack('>IIQQI',28+len(body),q.COMMIT_REQ,1,actor,q.COMMIT_REQ)+body
                before = copy.deepcopy(store.state)
                service.handle(q.COMMIT_REQ,wire)
                self.assertEqual(store.state,before)
                store._commit.assert_not_called()
                store.state.story_opening['bits'] = full
                live,before = store.state,copy.deepcopy(store.state)
                store._commit.side_effect = OSError('carry commit failed')
                with patch('achievement_events.record'):
                    packets = service.handle(q.COMMIT_REQ,wire)
                self.assertIs(store.state,live)
                self.assertEqual(store.state,before)
                self.assertNotIn(q.build_result(q.ACCEPT_RSP,27062,0),packets)
                store._commit.side_effect = commit
                with patch('achievement_events.record'):
                    packets = service.handle(q.COMMIT_REQ,wire)
                row = store.state.story_opening
                if child==27061:
                    self.assertEqual((row['quest'],row['bits'],row.get(CARRY,0)),(27062,carry%100,carry//100))
                    self.assertIn(q.build_result(q.ACCEPT_RSP,27062,0),packets)
                else:
                    self.assertEqual((row['quest'],row['bits']),(27066,carry))
                    self.assertNotIn(CARRY,row)
                self.assertEqual(row['receipt'],before.story_opening['receipt'])

    def test_no_other_catalog_or_parallel_restoration_is_overwritten(self):
        old = json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        candidate = json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        for key in ('27060','27061','27062','27066'):
            if key in old['4']['stages']:candidate['4']['stages'][key]=old['4']['stages'][key]
            else:candidate['4']['stages'].pop(key)
        self.assertEqual(candidate,old)
        for qid,child in ((27070,27071),(39622,39724),(28820,10198)):
            self.assertIn(child,main.STAGES[qid])
        for qid in (27101,27065,27076,27155):
            row = progress(qid)
            self.assertEqual(main.restore_saved_story(row),row)
            self.assertTrue({27061,27062,27066,27060}<=main.rows(row,10,row['since'])[1])


class Tangmen27060StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=OUT)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'purchase.json'
        self.store_type = PurchaseStore
        self.policies = {100:ItemPolicy('normal',10)}
        store = self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state = copy.deepcopy(store.state)
        state.travel['location'] = dict(main.SCHOOLS[4]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        self.template = json.loads(self.path.read_bytes())
        self.assets = copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,
            initial_wallets=dict(coin=123,bound_silver=25),wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(27060,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_cold_decode_all_projection_boundaries_persist_reload_and_no_extra_write(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                expected = replace(self.assets,story_opening=main.restore_saved_story(progress(27060,bits)))
                with patch('native_purchase_store._replace_purchase_bytes') as write:
                    loaded = self.open_store()
                write.assert_not_called()
                self.assertEqual(loaded.state,expected)
                self.assertEqual(self.path.read_bytes(),raw)
                loaded._commit(copy.deepcopy(loaded.state))
                disk = json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'],expected.story_opening)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                                 {k:v for k,v in self.template.items() if k!='story_opening'})
                with patch('native_purchase_store._replace_purchase_bytes') as write:
                    reloaded = self.open_store()
                    reloaded._commit(copy.deepcopy(reloaded.state))
                write.assert_not_called()
                self.assertEqual(reloaded.state,expected)

    def test_projection_boundary_save_failures_keep_memory_disk_assets_and_retry(self):
        for bits in SAMPLES:
            raw = self.legacy_file(bits)
            loaded = self.open_store()
            live,before = loaded.state,copy.deepcopy(loaded.state)
            with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('migration failed')):
                with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
            self.assertIs(loaded.state,live)
            self.assertEqual(loaded.state,before)
            self.assertEqual(self.path.read_bytes(),raw)
            self.assertEqual(self.open_store().state,before)
            loaded._commit(copy.deepcopy(live))
            self.assertEqual(self.open_store().state,before)

    def test_invalid_legacy_states_reject_without_writing(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,10400,True,False,None,'1',1.0):
            raw = self.legacy_file(bits)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)


class Tangmen27060SessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        from native_dungeon_runtime import MAPS,POLICY
        from gm_online_level import OnlineLevel
        self.flow = OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        root = self.flow.fixture.root
        self.assertTrue(root.is_relative_to(OUT))
        (root/'offline_dungeon_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))))
        (root/'offline_world_mob_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy=POLICY,spawns='original-fixed-auto')))
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        self.flow.start(4)
        OnlineLevel(self.flow.session)(self.flow.session.active[2],self.flow.session.role,dict(action='set_level',level=10),'d'*32)
        self.flow.role = self.flow.session.role
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10005,0,0))
        self.template = json.loads(self.flow.store.path.read_bytes())
        self.resume(0)

    def reload(self):
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session,flow.role)
        from build_scene_probe import decode_scene
        location = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store = flow.session.active[2].store
        return flow.send(0xd47,struct.pack('>III',location['map_id'],0,0))

    def resume(self,bits,qid=27060):
        # 仅创建隔离磁盘导入检查点；不声称前段剧情或这些旧计数在本轮打过。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid,bits)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        packets = self.reload()
        self.assertEqual(self.flow.store.state.story_opening,main.restore_saved_story(doc['story_opening']))
        return packets

    def unchanged(self,action):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',wraps=__import__('native_purchase_store')._replace_purchase_bytes) as write:
            packets = action()
        write.assert_not_called()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        return packets

    def failed_submit(self,qid):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27060 submit failed')) as write:
            packets = self.flow.submit(qid,-1)
        write.assert_called_once()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        return packets

    def talk(self,index=4,qid=27066):
        flow = self.flow
        world = flow.session.npcs
        point = world.points['28']
        world.position = point['x'],point['y'],1000,point['layer']
        world.height_details['28'] = dict(wire_z=1000,physical_z=2000,z_factor=2)
        world.visible.add(point['actor'])
        flow.send(0xcdc,struct.pack('>Q',point['actor']))
        return flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',qid,point['actor'],index))

    def assert_snapshot(self,packets,child,counts,done=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        total = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(total):
            row = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[row[0]] = row[1],row[6:]
            offset += 75
        self.assertEqual(rows[27060][0],902)
        self.assertEqual(set(rows)&{27061,27062,27066},set() if child is None else {child})
        if child:self.assertEqual(rows[child],(900902,(*counts,*([0]*(8-len(counts))))))
        for qid in done:self.assertTrue(packet[offset+qid//8] & (1 << (qid%8)))

    def assert_parent_reward_once(self):
        flow = self.flow
        from native_items import EquipmentItem,NormalItem
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.session.role,120)
        self.failed_submit(27060)
        flow.submit(27060)
        after = flow.store.state
        self.assertEqual(after.story_opening['quest'],27080)
        self.assertNotIn(REPORT,after.story_opening)
        self.assertNotIn(CARRY,after.story_opening)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+70)
        self.assertEqual(after.actor_experience,expected.actor_experience)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        for template,kind,count in ((6405002,EquipmentItem,1),(2002009,NormalItem,5)):
            def amount(state):
                return sum(1 if isinstance(i,EquipmentItem) else i.count for i in state.items if i.template_id==template)
            self.assertEqual(amount(after)-amount(before),count)
            self.assertTrue(all(isinstance(i,kind) and i.flags&1 for i in after.items if i.template_id==template))
        self.unchanged(lambda:flow.submit(27060,-1))
        saved = copy.deepcopy(after)
        self.reload()
        self.assertEqual(flow.store.state.story_opening,saved.story_opening)
        self.assertEqual(flow.store.state.items,saved.items)
        self.assertEqual(flow.store.state.wallets,saved.wallets)
        self.unchanged(lambda:flow.submit(27060,-1))

    def test_real_original_kills_two_accepts_dialogue_children_and_parent_reward(self):
        flow = self.flow
        data = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        self.resume(data['parents']['27055']['old_bits']['maximum'],27055)
        packets = flow.submit(27055)
        self.assertIn(q.build_result(q.ACCEPT_RSP,27061,0),packets)
        self.assertNotIn(q.build_result(q.ACCEPT_RSP,27062,0),packets)
        for child in (27061,27062):
            self.unchanged(lambda:flow.submit(27060,-1))
            self.unchanged(lambda:flow.submit(27066,-1))
            self.unchanged(lambda:flow.submit(child,-1))
            for target in reversed(main.SCHOOL_TARGETS[child]):
                flow.defeat_school_group(child,target,attempts=160)
            self.assertEqual(flow.store.state.story_opening['bits'],51 if child==27061 else 99)
            # 击杀本身可按原规则给经验；只对比交子前后的资产。
            before = copy.deepcopy(flow.store.state)
            packets = self.failed_submit(child)
            if child==27061:self.assertNotIn(q.build_result(q.ACCEPT_RSP,27062,0),packets)
            packets = flow.submit(child)
            if child==27061:
                self.assertIn(q.build_result(q.ACCEPT_RSP,27062,0),packets)
                self.assert_snapshot(packets,27062,(0,0),(27061,))
            else:self.assert_snapshot(packets,27066,(0,),(27061,27062))
            for attr in ('items','equipped','wallets','actor_experience'):
                self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
            self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        before = copy.deepcopy(flow.store.state)
        self.unchanged(lambda:self.talk(index=0))
        packets = self.talk()
        self.assertIn(q.build_events([(1,(27066,0,1,None))]),packets)
        self.unchanged(self.talk)
        self.failed_submit(27066)
        self.assert_snapshot(flow.submit(27066),None,(),(27061,27062,27066))
        for attr in ('items','equipped','wallets','actor_experience'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.assert_parent_reward_once()

    def test_reportless_empty_parent_is_rejected_without_a_write(self):
        state = copy.deepcopy(self.flow.store.state)
        state.story_opening = progress(27060)
        self.flow.store._commit(state)
        self.unchanged(lambda:self.flow.submit(27060,-1))

    def test_partial_future_counts_survive_failed_preceding_commit_reload_and_consume_once(self):
        flow = self.flow
        self.resume(10346)  # 第一组11/3，第二组8/9，唐倪已交谈。
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits'],
                          flow.store.state.story_opening[CARRY]),(27061,50,198))
        self.unchanged(lambda:flow.submit(27062,-1))
        self.unchanged(lambda:flow.submit(27066,-1))
        flow.defeat_school_group(27061,main.SCHOOL_TARGETS[27061][0],attempts=160)
        self.failed_submit(27061)
        self.assertEqual(flow.store.state.story_opening[CARRY],198)
        self.reload()
        self.assertEqual(flow.store.state.story_opening[CARRY],198)
        self.assert_snapshot(flow.submit(27061),27062,(8,9),(27061,))
        self.assertEqual(flow.store.state.story_opening[CARRY],1)
        self.unchanged(lambda:flow.submit(27062,-1))
        flow.defeat_school_group(27062,main.SCHOOL_TARGETS[27062][0],attempts=160)
        self.failed_submit(27062)
        self.assertEqual(flow.store.state.story_opening[CARRY],1)
        self.reload()
        self.assert_snapshot(flow.submit(27062),27066,(1,),(27061,27062))
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.unchanged(self.talk)
        self.unchanged(lambda:flow.submit(27060,-1))
        flow.submit(27066)
        self.assert_parent_reward_once()

    def test_empty_parent_predecessor_and_all_old_done_lock_reward_and_replay(self):
        flow = self.flow
        self.resume(0,27055)
        for child in (27061,27062,27066,27060):
            self.unchanged(lambda child=child:flow.submit(child,-1))
            self.unchanged(lambda child=child:flow.send(q.ACCEPT_REQ,struct.pack('>IB',child,0)))
        self.resume(10399)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBI',27060,0,1)))
        self.assert_parent_reward_once()


if __name__=='__main__':
    unittest.main()
