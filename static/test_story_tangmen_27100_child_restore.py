"""27100三子原字节、八种旧态及隔离Store/Session；不回放前章。"""
import ast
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
OUT = ROOT/'tmp/story_tangmen_27100_child_restore'
CARRY = 'tangmen_27100_carry'
REPORT = 'tangmen_27100_reported'
CHILDREN = (27101,27102,27103)
EXPECTED = ((27101,{}),(27102,{}),(27101,{CARRY:1}),(27103,{}),
            (27101,{CARRY:2}),(27102,{CARRY:1}),(27101,{CARRY:3}),(27100,{REPORT:True}))


def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[4]
    return dict(quest=qid,bits=bits,since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Tangmen27100SourceTests(unittest.TestCase):
    def test_seven_original_ranges_order_indices_events_and_reward(self):
        source = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        spans = [r for r in source['source_evidence']['verified_exact_byte_ranges'] if r['parent']==27100]
        self.assertEqual(len(spans),7)
        nodes = {}
        with Path(source['source_evidence']['table']).open('rb') as stream:
            for span in spans:
                stream.seek(span['offset'])
                raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_27100.bin').read_bytes())
        parent = nodes['parent',27100]
        self.assertEqual([int(n.attrib['nID']) for n in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[27080])
        self.assertEqual([parent.attrib[k] for k in ('acceptEvent','finishEvent','commitEvent','q_acceptEvent','q_finishEvent','q_commitEvent')],['']*6)
        finish = ('AddNpcTalkTime(10116027,"快去相助唐倪！！",3,5)',
                  'AddNpcTalkTime(10116083,"你快过来，我这里有发现！！",3,5)',
                  'AddSelfTalkTime("赶紧从此处跳下，去忘忧谷找唐倪师兄吧！！",3,6)')
        for index,child in enumerate(CHILDREN):
            node = nodes['child',child]
            self.assertEqual(node.attrib,source['children'][str(child)]['source_child']['attributes'])
            self.assertEqual([int(n.attrib['v']) for n in node.findall('vecRequestIndex/vecRequestIndex')],[index])
            self.assertEqual([node.attrib[k] for k in ('acceptEvent','q_acceptEvent','q_finishEvent')],['']*3)
            self.assertEqual(node.attrib['finishEvent'],finish[index])
            self.assertEqual(main.SCHOOLS[4]['stages'][str(child)],source['candidate_school_stages_patch'][str(child)])
            target, = main.SCHOOL_TARGETS[child]
            original = nodes['request',index].attrib
            self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                (index,original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
            self.assertNotIn('after',target)
            self.assertEqual(main.SCHOOL_RADICES[child],(2,))
            self.assertEqual(main.GROUPS[child],900902)
            self.assertEqual(main.SCHOOL_MAPS[child],10005)
            for registry in (main.PAID,main.REWARDS,main.EVENT_END,main.BY_QUEST):self.assertNotIn(child,registry)
            self.assertEqual(main.acceptance_presentations(child),[])
            self.assertNotIn(child,main.PRESENTATION_ON_ACCEPT)
        self.assertEqual(main.acceptance_presentations(27100),[])
        self.assertEqual(main.TALKS[27101],{0:(10116027,24)})
        self.assertEqual(main.TALKS[27103],{2:(10116083,345)})
        self.assertEqual(main.STAGES[27100],CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[27100],[])
        path = main.SCHOOL_PATHS[4]
        self.assertEqual(path[path.index(27080):path.index(27065)+1],(27080,*CHILDREN,27100,27065))
        self.assertEqual(main.REWARDS[27100],dict(silver=50,experience=60,exp_max_level=30,goods=[]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[50,60,30])
        self.assertEqual([n.attrib for n in parent.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])],[])

    def test_all_eight_legacy_states_are_lossless_idempotent_and_snapshot_local(self):
        for bits,(qid,fields) in enumerate(EXPECTED):
            with self.subTest(bits=bits):
                old = progress(27100,bits)
                before = copy.deepcopy(old)
                row = main.restore_saved_story(old)
                self.assertEqual(row,dict(old,quest=qid,bits=0,**fields))
                self.assertEqual(old,before)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)
                self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
                tail = row.get(CARRY,0)
                facts = ((0,tail&1,tail>>1) if qid==27101 else (1,0,tail) if qid==27102
                         else (1,1,0) if qid==27103 else (1,1,1))
                self.assertEqual(facts,tuple((bits>>i)&1 for i in range(3)))
                held,done = main.rows(row,1,row['since'])
                accepted = {r.quest_id:r for r in held}
                self.assertEqual(set(accepted),{27100} if qid==27100 else {27100,qid})
                prior = len(CHILDREN) if qid==27100 else CHILDREN.index(qid)
                self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
                self.assertEqual(accepted[27100].group_id,902)
                self.assertEqual(accepted[27100].counters,(1,)*prior+(0,)*(8-prior))
                if qid!=27100:self.assertEqual(accepted[qid].counters,(0,)*8)
        for child in CHILDREN:
            row = progress(child,1)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            held,_ = main.rows(row,1,row['since'])
            self.assertEqual(next(r for r in held if r.quest_id==child).counters,(1,0,0,0,0,0,0,0))

    def test_invalid_legacy_report_carry_and_child_states_are_not_laundered(self):
        for bits in (-1,8,9,True,False,None,'1',1.0):
            row = progress(27100,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for qid in (27080,*CHILDREN,27100,27065):
            for carry in (-1,0,1,2,3,4,True,False,None,'1',1.0):
                row = progress(qid,**{CARRY:carry})
                legal = type(carry) is int and ((qid==27101 and 0<carry<4) or (qid==27102 and carry==1))
                if legal:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
            for value in (True,False,1,0,'true',None):
                row = progress(qid,**{REPORT:value})
                if qid==27100 and value is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for child in CHILDREN:
            for bits in (-1,2,True,False,'1',1.0):
                with self.assertRaises(ValueError):main.validate(progress(child,bits))
        for row in (progress(27100,1,**{REPORT:True}),progress(27100,2,**{CARRY:1}),
                    dict(progress(27100),quest=27100.0)):
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)

    def test_compact_delta_changes_only_this_parent_and_preserves_parallel_work(self):
        baseline = ast.parse((OUT/'baseline/story_opening.py').read_text('utf8'))
        candidate = ast.parse((OUT/'candidate/story_opening.py').read_text('utf8'))
        normalized = copy.deepcopy(candidate)
        for node in normalized.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHAPTER_REPORT_FIELDS' for t in node.targets):
                i = next(i for i,k in enumerate(node.value.keys) if k.value==27100)
                node.value.keys.pop(i);node.value.values.pop(i)
            if isinstance(node,ast.FunctionDef) and node.name=='restore_saved_story':
                self.assertIn('27100',ast.unparse(node.body[0].test))
                node.body.pop(0)
            if isinstance(node,ast.FunctionDef) and node.name=='validate':
                node.body = [n for n in node.body if not (isinstance(n,ast.If) and CARRY in ast.unparse(n.test))]
            if isinstance(node,ast.ClassDef) and node.name=='StoryOpening':
                handle = next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='handle')
                for block in ast.walk(handle):
                    for key,value in ast.iter_fields(block):
                        if isinstance(value,list):
                            kept = [v for v in value if not (isinstance(v,ast.If) and ast.unparse(v.test) in ('qid == 27101','qid == 27102'))]
                            if len(kept)!=len(value):setattr(block,key,kept)
        self.assertEqual(ast.dump(normalized,include_attributes=False),ast.dump(baseline,include_attributes=False))
        old = json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        new = json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        for key in ('27100','27101','27102','27103'):
            if key in old['4']['stages']:new['4']['stages'][key]=old['4']['stages'][key]
            else:new['4']['stages'].pop(key)
        self.assertEqual(new,old)
        for parent,children in ((27060,(27061,27062,27066)),(27070,(27071,27072)),(39622,(39724,)),
                                (28820,(10198,)),(36013,(36510,36511)),(39615,(39714,39715))):
            self.assertEqual(main.STAGES[parent],children)

    def test_past_parent_does_not_rewind_or_backpay(self):
        for qid in (27065,27076,27120,27155):
            row = progress(qid)
            before = copy.deepcopy(row)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),before)
            held,done = main.rows(row,1,row['since'])
            self.assertTrue({*CHILDREN,27100}<=done)
            self.assertTrue({*CHILDREN,27100}.isdisjoint(r.quest_id for r in held))


class Tangmen27100StoreTests(unittest.TestCase):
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
        doc['story_opening'] = progress(27100,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_all_eight_cold_decodes_persist_reload_and_do_not_rewrite(self):
        for bits in range(8):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                expected = replace(self.assets,story_opening=main.restore_saved_story(progress(27100,bits)))
                with patch('native_purchase_store._replace_purchase_bytes') as write:loaded = self.open_store()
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

    def test_all_eight_save_failures_keep_memory_disk_assets_and_retry(self):
        for bits in range(8):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                loaded = self.open_store()
                live,before = loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27100 migration failed')):
                    with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_invalid_old_states_reject_without_writing(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,8,True,False,None,'1',1.0):
            raw = self.legacy_file(bits)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)


class Tangmen27100SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.start(4)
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

    def resume(self,bits,qid=27100):
        # 明确标记的隔离旧检查点；前置剧情并非本轮实际回放。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid,bits)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        packets = self.reload()
        self.assertEqual(self.flow.store.state.story_opening,main.restore_saved_story(doc['story_opening']))
        self.no_accept(packets)
        return packets

    def no_accept(self,packets):
        for qid in (*CHILDREN,27100):self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)

    def unchanged(self,action,error=None):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',wraps=__import__('native_purchase_store')._replace_purchase_bytes) as write:
            if error:
                with self.assertRaises(error):action()
                packets = []
            else:packets = action()
        write.assert_not_called()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        self.no_accept(packets)
        return packets

    def fail(self,action,error=None):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27100 atomic failure')) as write:
            if error:
                with self.assertRaises(error):action()
                packets = []
            else:packets = action()
        write.assert_called_once()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        self.no_accept(packets)
        return packets

    def area(self,dx=0,layer=0):
        with self.flow.area_sample(59354+dx,84592,47243,layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def raw_talk(self,qid,index,instance):
        point = self.flow.session.npcs.points[str(instance)]
        return self.flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',qid,point['actor'],index))

    def goal(self,child):
        if child==27101:return self.flow.talk(child,0,24)
        if child==27102:return self.area()
        return self.flow.talk(child,2,345)

    def snapshot(self,packets,child=None,count=0,done=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        total = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(total):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]] = header[1],header[6:]
            offset += 75
        self.assertEqual(rows[27100],(902,tuple(int(c in done) for c in CHILDREN)+(0,)*5))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(900902,(count,0,0,0,0,0,0,0)))
        for qid in done:self.assertTrue(packet[offset+qid//8] & (1 << (qid%8)))

    def parent_reward_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.session.role,60)
        self.fail(lambda:flow.submit(27100,-1))
        packets = flow.submit(27100)
        self.no_accept(packets)
        after = flow.store.state
        self.assertEqual(after.story_opening['quest'],27065)
        self.assertNotIn(REPORT,after.story_opening)
        self.assertNotIn(CARRY,after.story_opening)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+50)
        self.assertEqual(after.actor_experience,expected.actor_experience)
        self.assertEqual(after.items,before.items)
        self.assertEqual(after.equipped,before.equipped)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(27100,-1))
        saved = copy.deepcopy(after)
        self.reload()
        self.assertEqual(flow.store.state.story_opening,saved.story_opening)
        self.assertEqual(flow.store.state.wallets,saved.wallets)
        self.assertEqual(flow.store.state.actor_experience,saved.actor_experience)
        self.unchanged(lambda:flow.submit(27100,-1))

    def test_formal_dialogue_area_original_indices_layers_empty_accept_and_atomic_failures(self):
        flow = self.flow
        for qid in CHILDREN:
            self.unchanged(lambda qid=qid:flow.submit(qid,-1))
            self.unchanged(lambda qid=qid:flow.send(q.ACCEPT_REQ,struct.pack('>IB',qid,0)))
        self.unchanged(lambda:flow.submit(27100,-1))
        self.unchanged(self.area)
        self.unchanged(lambda:self.raw_talk(27103,2,345))
        self.unchanged(lambda:flow.talk(27101,2,24))
        self.unchanged(lambda:self.raw_talk(27101,0,345))
        before = copy.deepcopy(flow.store.state)
        self.fail(lambda:self.goal(27101))
        packets = self.goal(27101)
        self.assertIn(q.build_events([(1,(27101,0,1,None))]),packets)
        self.unchanged(lambda:self.goal(27101))
        self.fail(lambda:flow.submit(27101,-1))
        packets = flow.submit(27101)
        self.no_accept(packets)
        self.snapshot(packets,27102,done=(27101,))
        self.unchanged(lambda:self.area(dx=500))
        self.unchanged(lambda:self.area(layer=1))
        with patch.object(flow.session.npcs,'map_id',10004):self.unchanged(self.area)
        self.fail(self.area,error=OSError)
        packets = self.area(dx=499)
        self.assertIn(q.build_events([(1,(27102,0,1,None))]),packets)
        self.unchanged(self.area)
        self.fail(lambda:flow.submit(27102,-1))
        packets = flow.submit(27102)
        self.no_accept(packets)
        self.snapshot(packets,27103,done=(27101,27102))
        self.unchanged(lambda:flow.talk(27103,0,345))
        self.unchanged(lambda:self.raw_talk(27103,2,24))
        world = flow.session.npcs
        point = world.points['345']
        world.position = point['x'],point['y'],50,0
        world.height_details['345'] = dict(z_factor=2,physical_z=100)
        world.visible.add(point['actor']);world.talking=point['actor']
        self.unchanged(lambda:self.raw_talk(27103,2,345))
        self.fail(lambda:self.goal(27103))
        packets = self.goal(27103)
        self.assertIn(q.build_events([(1,(27103,0,1,None))]),packets)
        self.unchanged(lambda:self.goal(27103))
        self.fail(lambda:flow.submit(27103,-1))
        packets = flow.submit(27103)
        self.no_accept(packets)
        self.snapshot(packets,done=CHILDREN)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.parent_reward_once()

    def test_all_eight_old_states_keep_future_facts_and_consume_only_after_successful_delivery(self):
        flow = self.flow
        for bits in range(8):
            with self.subTest(bits=bits):
                self.resume(bits)
                assets = copy.deepcopy(flow.store.state)
                while flow.store.state.story_opening['quest'] in CHILDREN:
                    row = flow.store.state.story_opening
                    child = row['quest']
                    old_carry = row.get(CARRY,0)
                    self.unchanged(lambda:flow.submit(27100,-1))
                    if not row['bits']:
                        self.unchanged(lambda child=child:flow.submit(child,-1))
                        self.goal(child)
                    else:
                        self.unchanged(lambda child=child:self.goal(child))
                    self.fail(lambda child=child:flow.submit(child,-1))
                    self.assertEqual(flow.store.state.story_opening.get(CARRY,0),old_carry)
                    self.reload()
                    self.assertEqual(flow.store.state.story_opening.get(CARRY,0),old_carry)
                    self.assertEqual(flow.store.state.story_opening['bits'],1)
                    packets = flow.submit(child)
                    self.no_accept(packets)
                    after = flow.store.state.story_opening
                    if child==27101:
                        self.assertEqual((after['quest'],after['bits'],after.get(CARRY,0)),(27102,old_carry&1,old_carry>>1))
                    elif child==27102:
                        self.assertEqual((after['quest'],after['bits']),(27103,old_carry))
                        self.assertNotIn(CARRY,after)
                    else:self.assertIs(after[REPORT],True)
                    self.unchanged(lambda child=child:flow.submit(child,-1))
                    for attr in ('items','equipped','wallets','actor_experience','travel'):
                        self.assertEqual(getattr(flow.store.state,attr),getattr(assets,attr))
                    self.assertEqual(after['receipt'],assets.story_opening['receipt'])
                self.parent_reward_once()

    def test_predecessor_empty_parent_report_gate_and_invalid_entry_do_not_write(self):
        flow = self.flow
        self.resume(0,27080)
        for child in (*CHILDREN,27100):
            self.unchanged(lambda child=child:flow.submit(child,-1))
            packets = self.unchanged(lambda child=child:flow.send(q.ACCEPT_REQ,struct.pack('>IB',child,0)))
            self.assertIn(q.build_result(q.ACCEPT_RSP,child,-1),packets)
        self.unchanged(lambda:self.raw_talk(27101,0,24))
        self.unchanged(lambda:self.raw_talk(27103,2,345))
        self.unchanged(self.area)
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(27100)
        flow.store._commit(state)
        self.unchanged(lambda:flow.submit(27100,-1))
        self.resume(7)
        self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBI',27100,0,1)))
        self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBII',27100,1,0,0)))
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.parent_reward_once()


if __name__=='__main__':
    unittest.main()
