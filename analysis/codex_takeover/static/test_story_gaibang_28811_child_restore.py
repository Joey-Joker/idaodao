"""28811三子原字节、八种旧态与定点正式Session/隔离Store。"""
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
OUT = ROOT/'tmp/story_gaibang_28811_child_restore'
CHILDREN = (28871,28872,28873)
CARRY = 'gaibang_28811_carry'
REPORT = 'gaibang_28811_reported'
EXPECTED = ((28871,{}),(28872,{}),(28871,{CARRY:1}),(28873,{}),
            (28871,{CARRY:2}),(28872,{CARRY:1}),(28871,{CARRY:3}),(28811,{REPORT:True}))

def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[3]
    return dict(quest=qid,bits=bits,since=1700000000,
        receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)

class Gaibang28811SourceTests(unittest.TestCase):
    def test_seven_original_ranges_children_order_indices_finish_events_and_reward(self):
        source = json.loads((OUT/'source_evidence.json').read_text('utf8'))
        self.assertEqual(len(source['verified_exact_byte_ranges']),7)
        nodes = {}
        with Path(source['table']).open('rb') as stream:
            for span in source['verified_exact_byte_ranges']:
                stream.seek(span['offset'])
                raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_28811.bin').read_bytes())
        parent = nodes['parent',28811]
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[28810])
        self.assertEqual([parent.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent','commitEvent','q_commitEvent')],['']*6)
        finish = ('AddSelfTalkTime("咦，这里平日无需守卫，怎么今日会有人把守？",3,5.4,"voice_WJgaibangrenwu_a-07")',
                  'AddSelfTalkTime("嗯？那不是江师兄吗，他也来了！",3,4,"voice_WJgaibangrenwu_a-08")',
                  'TalkToNpc(10117017) ')
        for index,child in enumerate(CHILDREN):
            node = nodes['child',child]
            self.assertEqual([int(n.attrib['v']) for n in node.findall('vecRequestIndex/vecRequestIndex')],[index])
            self.assertEqual([node.attrib[k] for k in ('acceptEvent','q_acceptEvent','q_finishEvent')],['']*3)
            self.assertEqual(node.attrib['finishEvent'],finish[index])
            self.assertEqual(main.SCHOOLS[3]['stages'][str(child)],source['candidate_stages'][str(child)])
            target, = main.SCHOOL_TARGETS[child]
            original = nodes['request',index].attrib
            self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                (index,original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
            self.assertNotIn('after',target)
            self.assertEqual(main.SCHOOL_RADICES[child],(2,))
            self.assertEqual(main.GROUPS[child],901002)
            self.assertEqual(main.SCHOOL_MAPS[child],10003)
            for registry in (main.PAID,main.REWARDS,main.EVENT_END,main.BY_QUEST):self.assertNotIn(child,registry)
            self.assertEqual(main.acceptance_presentations(child),[])
        self.assertEqual(main.STAGES[28811],CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[28811],[])
        self.assertEqual(main.TALKS[28872],{1:(10117015,11)})
        self.assertEqual(main.TALKS[28873],{2:(10117017,13)})
        path = main.SCHOOL_PATHS[3]
        self.assertEqual(path[path.index(28810):path.index(28812)+1],(28810,*CHILDREN,28811,28812))
        self.assertEqual(main.REWARDS[28811],dict(silver=20,experience=20,exp_max_level=30,
            goods=[dict(career=None,kind='equip',id=6305002,count=1,bound=True)]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[20,20,30])
        goods = [n.attrib for n in parent.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])]
        self.assertEqual([(n['dwItemReward'],n['nItemRewardCount'],n['nCareer'],n['bBinding']) for n in goods],[('6305002','1','ANY_MARTIALART','true')])

    def test_eight_legacy_states_are_lossless_idempotent_with_local_snapshot_stamps(self):
        for bits,(qid,fields) in enumerate(EXPECTED):
            with self.subTest(bits=bits):
                old = progress(28811,bits)
                before = copy.deepcopy(old)
                row = main.restore_saved_story(old)
                self.assertEqual(row,dict(old,quest=qid,bits=0,**fields))
                self.assertEqual(old,before)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
                tail = row.get(CARRY,0)
                facts = ((0,tail&1,tail>>1) if qid==28871 else (1,0,tail) if qid==28872 else (1,1,0) if qid==28873 else (1,1,1))
                self.assertEqual(facts,tuple((bits>>i)&1 for i in range(3)))
                held,done = main.rows(row,1,row['since'])
                accepted = {r.quest_id:r for r in held}
                self.assertEqual(set(accepted),{28811} if qid==28811 else {28811,qid})
                prior = 3 if qid==28811 else CHILDREN.index(qid)
                self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
                self.assertEqual(accepted[28811].group_id,1002)
                self.assertEqual(accepted[28811].counters,(1,)*prior+(0,)*(8-prior))
                for accepted_row in accepted.values():
                    self.assertEqual((accepted_row.accept_time,accepted_row.accept_stamp),(old['since'],old['since']))
                if qid!=28811:self.assertEqual(accepted[qid].counters,(0,)*8)
        for child in CHILDREN:
            row = progress(child,1)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            held,_ = main.rows(row,1,row['since'])
            self.assertEqual(next(r for r in held if r.quest_id==child).counters,(1,0,0,0,0,0,0,0))

    def test_invalid_legacy_carry_report_and_child_bits_reject_without_normalizing(self):
        for bits in (-1,8,9,True,False,None,'1',1.0):
            row = progress(28811,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for qid in (28810,*CHILDREN,28811,28812):
            for carry in (-1,0,1,2,3,4,True,False,None,'1',1.0):
                row = progress(qid,**{CARRY:carry})
                legal = type(carry) is int and ((qid==28871 and 0<carry<4) or (qid==28872 and carry==1))
                if legal:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
            for value in (True,False,1,0,'true',None):
                row = progress(qid,**{REPORT:value})
                if qid==28811 and value is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for child in CHILDREN:
            for bits in (-1,2,True,False,'1',1.0):
                with self.assertRaises(ValueError):main.validate(progress(child,bits))
        for row in (progress(28811,1,**{REPORT:True}),progress(28811,2,**{CARRY:1}),dict(progress(28811),quest=28811.0)):
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)

    def test_exact_candidate_ast_and_catalog_delta_preserve_other_agents(self):
        baseline = ast.parse((OUT/'baseline/story_opening.py').read_text('utf8'))
        normalized = ast.parse((OUT/'candidate/story_opening.py').read_text('utf8'))
        for node in normalized.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHAPTER_REPORT_FIELDS' for t in node.targets):
                i = next(i for i,k in enumerate(node.value.keys) if k.value==28811)
                node.value.keys.pop(i);node.value.values.pop(i)
            if isinstance(node,ast.FunctionDef) and node.name=='restore_saved_story':
                self.assertIn('28811',ast.unparse(node.body[0].test))
                node.body.pop(0)
            if isinstance(node,ast.FunctionDef) and node.name=='validate':
                node.body = [n for n in node.body if not (isinstance(n,ast.If) and CARRY in ast.unparse(n.test))]
            if isinstance(node,ast.ClassDef) and node.name=='StoryOpening':
                handle = next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='handle')
                for block in ast.walk(handle):
                    for key,value in ast.iter_fields(block):
                        if isinstance(value,list):
                            setattr(block,key,[v for v in value if not (isinstance(v,ast.If) and ast.unparse(v.test) in ('qid == 28871','qid == 28872'))])
        self.assertEqual(ast.dump(normalized,include_attributes=False),ast.dump(baseline,include_attributes=False))
        old = json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        new = json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        new['3']['stages']['28811'] = old['3']['stages']['28811']
        for child in CHILDREN:new['3']['stages'].pop(str(child))
        self.assertEqual(new,old)
        for parent,children in ((27140,(27141,27142,27143,27144)),(39625,(39725,39726)),(36024,(36524,36525)),(28820,(10198,))):
            self.assertEqual(main.STAGES[parent],children)

    def test_passed_parent_never_rewinds_or_backpays(self):
        for qid in (28812,28815,28830):
            row = progress(qid)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            held,done = main.rows(row,1,row['since'])
            self.assertTrue({28811,*CHILDREN}<=done)
            self.assertTrue({28811,*CHILDREN}.isdisjoint(r.quest_id for r in held))

    def test_original_area_integer_radius_layer_and_npc_coordinates_are_unchanged(self):
        raw = (ROOT/'static/identity/fishing_regions/map10003_AreaCfg.xml_26756017.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'0870400ec30b59a727c6ca20a70382146624beaf9b7f0acbc1e023c83ee8efab')
        rows = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')).findall('m_vecArea/m_vecArea')
        original = next(n.attrib for n in rows if n.attrib['AreaID']=='80003')
        target, = main.SCHOOL_TARGETS[28871]
        self.assertEqual(target['region'],dict(shape='AREA_SHAPE_CIRCLE',x=int(original['PosX']),y=int(original['PosY']),radius=int(float(original['LRange']))))
        self.assertEqual((target['region']['radius'],target['layer']),(2226,0))
        old = json.loads((OUT/'source_evidence.json').read_text('utf8'))['old_parent']['targets']
        for i,child in enumerate(CHILDREN):
            expected = dict(old[i]);expected.pop('after',None)
            self.assertEqual(main.SCHOOL_TARGETS[child],[expected])

    def test_existing_classic_four_source_probe_reports_this_parent_fully_restored(self):
        from static import probe_story_classic_four_objectives as probe
        read_bytes = Path.read_bytes
        catalog = json.dumps(main.SCHOOLS,ensure_ascii=False).encode('utf8')
        def current_catalog_bytes(path):
            return catalog if path.resolve()==probe.SCHOOLS.resolve() else read_bytes(path)
        with patch.object(Path,'read_bytes',current_catalog_bytes):audit = probe.build_audit()
        row = next(r for r in audit['parents'] if r['quest']==28811)
        self.assertEqual(row['source_children'],list(CHILDREN))
        self.assertEqual(row['current_children'],list(CHILDREN))
        self.assertEqual(row['source_targets'],row['current_targets'])
        self.assertEqual(row['differences'],[])
        self.assertNotIn(28811,audit['summary']['differing_parents'])

class Gaibang28811StoreTests(unittest.TestCase):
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
        state.story_opening = progress(28871)
        state.travel['location'] = dict(main.SCHOOLS[3]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        store = self.open_store()
        store._commit(copy.deepcopy(store.state))
        self.template = json.loads(self.path.read_bytes())
        self.assets = copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,initial_wallets=dict(coin=123,bound_silver=25),
            wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(28811,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_eight_cold_decodes_do_not_write_then_persist_reload_preserves_all_assets(self):
        for bits in range(8):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                qid,fields = EXPECTED[bits]
                expected = replace(self.assets,story_opening=dict(progress(28811),quest=qid,**fields))
                with patch('native_purchase_store._replace_purchase_bytes') as write:loaded = self.open_store()
                write.assert_not_called()
                self.assertEqual(loaded.state,expected)
                self.assertEqual(self.path.read_bytes(),raw)
                loaded._commit(copy.deepcopy(loaded.state))
                disk = json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'],expected.story_opening)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},{k:v for k,v in self.template.items() if k!='story_opening'})
                with patch('native_purchase_store._replace_purchase_bytes') as write:
                    reloaded = self.open_store()
                    reloaded._commit(copy.deepcopy(reloaded.state))
                write.assert_not_called()
                self.assertEqual(reloaded.state,expected)

    def test_eight_actual_save_failures_keep_memory_disk_assets_and_retry(self):
        for bits in range(8):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                loaded = self.open_store()
                live,before = loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28811 migration failed')) as write:
                    with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                write.assert_called_once()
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

class Gaibang28811SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.start(3)
        school = main.SCHOOLS[3]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10003,0,0))
        self.template = json.loads(self.flow.store.path.read_bytes())

    def reload(self):
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session,flow.role)
        from build_scene_probe import decode_scene
        location = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store = flow.session.active[2].store
        packets += flow.send(0xd47,struct.pack('>III',location['map_id'],0,0))
        self.no_accept(packets)
        return packets

    def resume(self,bits,qid=28811):
        # 临时旧检查点；不宣称已运行前章。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid,bits)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.reload()

    def no_accept(self,packets):
        for qid in (28811,*CHILDREN):self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)

    def unchanged(self,action):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',wraps=__import__('native_purchase_store')._replace_purchase_bytes) as write:
            packets = action()
        self.assertIsNotNone(packets,'当前源码未路由本任务协议')
        write.assert_not_called()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        self.no_accept(packets)
        return packets

    def fail_save(self,action,*,raises=False):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28811 atomic failure')) as write:
            if raises:
                with self.assertRaises(OSError):action()
                packets = []
            else:packets = action()
        write.assert_called_once()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for child in (28811,*CHILDREN):self.assertNotIn(q.build_result(q.COMMIT_RSP,child,0),packets)
        self.no_accept(packets)
        return packets

    def area(self,dx=0,layer=0):
        with self.flow.area_sample(202761+dx,157946,6504,layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def raw_talk(self,qid,index,instance):
        point = self.flow.session.npcs.points[str(instance)]
        return self.flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',qid,point['actor'],index))

    def talk(self,qid,index,instance,*,layer=None):
        flow = self.flow
        world = flow.session.npcs
        point = world.points[str(instance)]
        world.position = point['x'],point['y'],3252,point['layer'] if layer is None else layer
        world.height_details[str(instance)] = dict(wire_z=3252,physical_z=6504,z_factor=2)
        world.visible.add(point['actor'])
        flow.send(0xcdc,struct.pack('>Q',point['actor']))
        return self.raw_talk(qid,index,instance)

    def snapshot(self,packets,child=None,count=0,done=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        total = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(total):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]] = header[1],header[6:]
            offset += 75
        self.assertEqual(rows[28811],(1002,tuple(int(c in done) for c in CHILDREN)+(0,)*5))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(901002,(count,0,0,0,0,0,0,0)))
        for qid in done:self.assertTrue(packet[offset+qid//8] & (1 << (qid%8)))

    def child_commit(self,child):
        packets = self.flow.submit(child)
        self.assertIn(q.build_result(q.COMMIT_RSP,child,0),packets)
        self.no_accept(packets)
        return packets

    def parent_reward_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.session.role,20)
        self.fail_save(lambda:flow.submit(28811,-1))
        flow.submit(28811)
        after = flow.store.state
        self.assertEqual(after.story_opening['quest'],28812)
        self.assertNotIn(REPORT,after.story_opening)
        self.assertNotIn(CARRY,after.story_opening)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+20)
        self.assertEqual(after.actor_experience,expected.actor_experience)
        self.assertEqual(after.equipped,before.equipped)
        old_items = {i.guid:i for i in before.items}
        new_items = [i for i in after.items if i.guid not in old_items]
        self.assertEqual([(i.template_id,i.flags) for i in new_items],[(6305002,1)])
        self.assertEqual([i for i in after.items if i.guid in old_items],before.items)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(28811,-1))
        saved = copy.deepcopy(after)
        self.reload()
        for attr in ('story_opening','wallets','items','equipped','actor_experience'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(saved,attr))
        self.unchanged(lambda:flow.submit(28811,-1))

    def test_formal_predecessor_area_two_talks_child_protocol_and_atomic_reward(self):
        flow = self.flow
        self.resume(0,28810)
        for child in (*CHILDREN,28811):
            packets = self.unchanged(lambda child=child:flow.send(q.COMMIT_REQ,struct.pack('>IBI',child,0,0)))
            self.assertIn(q.build_result(q.COMMIT_RSP,child,-1),packets)
        self.unchanged(self.area)
        # 前置仅准备原完成检查点，实际从其提交请求进入本次三子链。
        state = copy.deepcopy(flow.store.state)
        state.story_opening['bits'] = 1
        flow.store._commit(state)
        packets = flow.submit(28810)
        self.snapshot(packets,28871)
        before = copy.deepcopy(flow.store.state)
        for child in CHILDREN:
            self.unchanged(lambda child=child:flow.send(q.ACCEPT_REQ,struct.pack('>IB',child,0)))
            self.unchanged(lambda child=child:flow.submit(child,-1))
        self.unchanged(lambda:flow.submit(28811,-1))
        self.unchanged(lambda:self.talk(28872,1,11))
        self.unchanged(lambda:self.talk(28873,2,13))
        for dx,layer in ((2226,0),(2226.1,0),(0,1)):
            self.unchanged(lambda dx=dx,layer=layer:self.area(dx,layer))
        with patch.object(flow.session.npcs,'map_id',10010):self.unchanged(self.area)
        self.fail_save(self.area,raises=True)
        packets = self.area(dx=2225.75)
        self.assertIn(q.build_events([(1,(28871,0,1,None))]),packets)
        self.unchanged(self.area)
        self.fail_save(lambda:flow.submit(28871,-1))
        self.snapshot(self.reload(),28871,1)
        self.snapshot(self.child_commit(28871),28872,done=(28871,))
        self.unchanged(lambda:self.talk(28872,0,11))
        self.unchanged(lambda:self.talk(28872,1,11,layer=0))
        self.unchanged(lambda:self.talk(28872,1,13))
        self.fail_save(lambda:self.talk(28872,1,11))
        packets = self.talk(28872,1,11)
        self.assertIn(q.build_events([(1,(28872,0,1,None))]),packets)
        self.unchanged(lambda:self.talk(28872,1,11))
        self.fail_save(lambda:flow.submit(28872,-1))
        self.snapshot(self.child_commit(28872),28873,done=CHILDREN[:2])
        self.unchanged(lambda:flow.submit(28811,-1))
        self.unchanged(lambda:self.talk(28873,0,13))
        self.fail_save(lambda:self.talk(28873,2,13))
        packets = self.talk(28873,2,13)
        self.assertIn(q.build_events([(1,(28873,0,1,None))]),packets)
        self.fail_save(lambda:flow.submit(28873,-1))
        self.snapshot(self.child_commit(28873),done=CHILDREN)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.parent_reward_once()

    def test_legacy_future_done_carry_consumed_only_after_success_and_cold_rebuild(self):
        flow = self.flow
        self.resume(6)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening[CARRY]),(28871,3))
        before = copy.deepcopy(flow.store.state)
        self.area()
        for index,child in enumerate(CHILDREN):
            self.assertEqual(flow.store.state.story_opening['bits'],1)
            self.unchanged(lambda:flow.submit(28811,-1))
            self.fail_save(lambda child=child:flow.submit(child,-1))
            saved = copy.deepcopy(flow.store.state.story_opening)
            self.reload()
            self.assertEqual(flow.store.state.story_opening,saved)
            # 后两项不再发送目标交谈；直接交付，证明carry未丢失。
            packets = self.child_commit(child)
            row = flow.store.state.story_opening
            if index==0:
                self.assertEqual((row['quest'],row['bits'],row[CARRY]),(28872,1,1))
                self.snapshot(packets,28872,1,done=CHILDREN[:1])
            elif index==1:
                self.assertEqual((row['quest'],row['bits']),(28873,1))
                self.assertNotIn(CARRY,row)
                self.snapshot(packets,28873,1,done=CHILDREN[:2])
            else:self.snapshot(packets,done=CHILDREN)
            for attr in ('items','equipped','wallets','actor_experience','travel'):
                self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
            self.assertEqual(row['receipt'],before.story_opening['receipt'])
        self.parent_reward_once()

    def test_sparse_carry_and_old_done_reportless_parent_invalid_entry_and_passed_mask(self):
        flow = self.flow
        self.resume(2)
        self.assertEqual(flow.store.state.story_opening[CARRY],1)
        self.area()
        self.child_commit(28871)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(28872,1))
        self.child_commit(28872)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(28873,0))
        self.unchanged(lambda:flow.submit(28873,-1))
        self.unchanged(lambda:flow.submit(28811,-1))
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(28811)
        flow.store._commit(state)
        self.unchanged(lambda:flow.submit(28811,-1))
        self.snapshot(self.resume(7),done=CHILDREN)
        self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBI',28811,0,1)))
        self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBII',28811,1,0,0)))
        for child in CHILDREN:self.unchanged(lambda child=child:flow.submit(child,-1))
        self.parent_reward_once()
        row = copy.deepcopy(flow.store.state.story_opening)
        self.assertEqual(main.restore_saved_story(row),row)
        self.assertTrue({28811,*CHILDREN}<=main.rows(row,flow.role['level'],row['since'])[1])

if __name__=='__main__':
    unittest.main()
