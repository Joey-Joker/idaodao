"""27140原字节、16态及返程入口；仅临时角色/隔离Store，不回放前章。"""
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
OUT = ROOT/'tmp/story_tangmen_27140_child_restore'
CARRY = 'tangmen_27140_carry'
REPORT = 'tangmen_27140_reported'
STAMP = 'suixing_return_at'
CHILDREN = (27141,27142,27143,27144)
INDICES = (3,1,0,2)


def progress(qid,bits=0,**fields):
    path = main.story_path(qid,4)
    row = dict(quest=qid,bits=bits,since=1700000000,
               receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
               **fields)
    if str(qid) in main.SHARED_STAGES:row['route']=4
    return row


def expected_legacy(old):
    facts = tuple((old['bits']>>i)&1 for i in INDICES)
    index = next((i for i,v in enumerate(facts) if not v),4)
    row = dict(old,quest=CHILDREN[index] if index<4 else 27140,bits=0)
    if index==4:row[REPORT]=True
    else:
        tail = sum(v*2**i for i,v in enumerate(facts[index+1:]))
        if tail:row[CARRY]=tail
    return row


class Tangmen27140SourceTests(unittest.TestCase):
    def test_nine_original_ranges_order_indices_empty_events_and_parent_reward(self):
        source = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        spans = [r for r in source['source_evidence']['verified_exact_byte_ranges'] if r['parent']==27140]
        self.assertEqual(len(spans),9)
        nodes = {}
        with Path(source['source_evidence']['table']).open('rb') as stream:
            for span in spans:
                stream.seek(span['offset'])
                raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_27140.bin').read_bytes())
        parent = nodes['parent',27140]
        self.assertEqual([int(n.attrib['nID']) for n in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[27135])
        self.assertEqual([parent.attrib[k] for k in ('acceptEvent','finishEvent','commitEvent','q_acceptEvent','q_finishEvent','q_commitEvent')],['']*6)
        for child,index in zip(CHILDREN,INDICES):
            node = nodes['child',child]
            self.assertEqual(node.attrib,source['children'][str(child)]['source_child']['attributes'])
            self.assertEqual([int(n.attrib['v']) for n in node.findall('vecRequestIndex/vecRequestIndex')],[index])
            self.assertEqual([node.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')],['']*4)
            self.assertEqual(main.SCHOOLS[4]['stages'][str(child)],source['candidate_school_stages_patch'][str(child)])
            target, = main.SCHOOL_TARGETS[child]
            original = nodes['request',index].attrib
            self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                (index,original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
            self.assertNotIn('after',target)
            self.assertEqual(main.SCHOOL_RADICES[child],(2,))
            self.assertEqual(main.GROUPS[child],900903)
            self.assertEqual(main.SCHOOL_MAPS[child],10005)
            for registry in (main.PAID,main.REWARDS,main.EVENT_END,main.BY_QUEST):self.assertNotIn(child,registry)
            self.assertEqual(main.acceptance_presentations(child),[])
            self.assertNotIn(child,main.PRESENTATION_ON_ACCEPT)
        self.assertEqual(main.TALKS[27141],{3:(10116007,78)})
        self.assertEqual(main.TALKS[27142],{1:(10116033,21)})
        self.assertEqual(main.TALKS[27144],{2:(10116034,25)})
        self.assertEqual(main.STAGES[27140],CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[27140],[])
        self.assertEqual(main.acceptance_presentations(27140),[])
        path = main.SCHOOL_PATHS[4]
        self.assertEqual(path[path.index(27135):path.index(27145)+1],(27135,*CHILDREN,27140,27145))
        self.assertEqual(main.REWARDS[27140],dict(silver=50,experience=75,exp_max_level=30,goods=[]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[50,75,30])
        self.assertEqual([n.attrib for n in parent.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])],[])

    def test_all_16_legacy_states_and_timestamps_are_lossless_idempotent_snapshot_local(self):
        for bits in range(16):
            for fields in ({},{STAMP:1700000000123}):
                with self.subTest(bits=bits,fields=fields):
                    old = progress(27140,bits,**fields)
                    before = copy.deepcopy(old)
                    row = main.restore_saved_story(old)
                    self.assertEqual(row,expected_legacy(old))
                    self.assertEqual(old,before)
                    main.validate(row)
                    self.assertEqual(main.restore_saved_story(row),row)
                    self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
                    prior = 4 if row['quest']==27140 else CHILDREN.index(row['quest'])
                    tail = row.get(CARRY,0)
                    facts = (1,)*prior+(() if prior==4 else (0,)+tuple((tail>>i)&1 for i in range(3-prior)))
                    self.assertEqual(facts,tuple((bits>>i)&1 for i in INDICES))
                    held,done = main.rows(row,1,row['since'])
                    accepted = {r.quest_id:r for r in held}
                    self.assertEqual(set(accepted),{27140} if prior==4 else {27140,row['quest']})
                    self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
                    self.assertEqual(accepted[27140].group_id,903)
                    self.assertEqual(accepted[27140].counters,(1,)*prior+(0,)*(8-prior))
                    if prior<4:self.assertEqual(accepted[row['quest']].counters,(0,)*8)
        for child in CHILDREN:
            row = progress(child,1)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            held,_ = main.rows(row,1,row['since'])
            self.assertEqual(next(r for r in held if r.quest_id==child).counters,(1,0,0,0,0,0,0,0))

    def test_invalid_bits_report_carry_and_timestamp_are_not_laundered(self):
        for bits in (-1,16,17,True,False,None,'1',1.0):
            row = progress(27140,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for qid in (27135,*CHILDREN,27140,27145):
            for carry in (-1,0,1,2,3,4,7,8,True,False,None,'1',1.0):
                row = progress(qid,**{CARRY:carry})
                legal = type(carry) is int and qid in CHILDREN[:3] and 0<carry<2**(3-CHILDREN.index(qid))
                if legal:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
            for value in (True,False,1,0,'true',None):
                row = progress(qid,**{REPORT:value})
                if qid==27140 and value is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
            for value in (0,-1,True,False,'1',1.0,2**42,None):
                with self.assertRaises(ValueError):main.validate(main.restore_saved_story(progress(qid,**{STAMP:value})))
        for child in CHILDREN:
            for bits in (-1,2,True,False,'1',1.0):
                with self.assertRaises(ValueError):main.validate(progress(child,bits))
        for qid in (27135,27145,27090,11052):
            with self.assertRaises(ValueError):main.validate(progress(qid,**{STAMP:1700000000000}))
        for field,stage in (('cliff_at',27090),('tianjue_at',11052)):
            for qid in (stage,*CHILDREN):
                row = progress(qid,**{field:1700000000000})
                if qid==stage:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        row = dict(progress(27140),quest=27140.0)
        self.assertEqual(main.restore_saved_story(row),row)
        with self.assertRaises(ValueError):main.validate(row)

    def test_compact_ast_and_catalog_delta_preserve_all_other_work(self):
        baseline = ast.parse((OUT/'baseline/story_opening.py').read_text('utf8'))
        normalized = ast.parse((OUT/'candidate/story_opening.py').read_text('utf8'))
        original_validate = next(n for n in baseline.body if isinstance(n,ast.FunctionDef) and n.name=='validate')
        old_loop = next(n for n in ast.walk(original_validate) if isinstance(n,ast.For) and ast.unparse(n.target)=='(field, stage)')
        for node in normalized.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHAPTER_REPORT_FIELDS' for t in node.targets):
                i = next(i for i,k in enumerate(node.value.keys) if k.value==27140)
                node.value.keys.pop(i);node.value.values.pop(i)
            if isinstance(node,ast.FunctionDef) and node.name=='restore_saved_story':
                self.assertIn('27140',ast.unparse(node.body[0].test));node.body.pop(0)
            if isinstance(node,ast.FunctionDef) and node.name=='validate':
                node.body = [n for n in node.body if not (isinstance(n,ast.If) and CARRY in ast.unparse(n.test))]
                for parent in ast.walk(node):
                    for key,value in ast.iter_fields(parent):
                        if isinstance(value,list):
                            for i,n in enumerate(value):
                                if isinstance(n,ast.For) and ast.unparse(n.target)=='(field, stages)' and STAMP in ast.unparse(n.iter):
                                    self.assertEqual(ast.literal_eval(n.iter),(('cliff_at',(27090,)),(STAMP,(*CHILDREN,27140)),('tianjue_at',(11052,))))
                                    value[i] = copy.deepcopy(old_loop)
            if isinstance(node,ast.ClassDef) and node.name=='StoryOpening':
                handle = next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='handle')
                for parent in ast.walk(handle):
                    for key,value in ast.iter_fields(parent):
                        if isinstance(value,list):
                            kept = [v for v in value if not (isinstance(v,ast.If) and ast.unparse(v.test)=='qid in (27141, 27142, 27143)')]
                            if len(kept)!=len(value):setattr(parent,key,kept)
        self.assertEqual(ast.dump(normalized,include_attributes=False),ast.dump(baseline,include_attributes=False))
        changes = {
            'story_places.py':('((27095,27120,27125,27127,27130,27135,27140),10005,(403,10116105)',
                               '((27095,27120,27125,27127,27130,27135,27140,27141,27142,27143,27144),10005,(403,10116105)'),
            'story_travel_aid.py':("('suixing_return_at',10005,21,10116033,(27140,),None,","('suixing_return_at',10005,21,10116033,(27143,),None,"),
            'native_world_npcs.py':('elif stage==27140:','elif stage==27143:'),
        }
        for filename,(old,new) in changes.items():
            self.assertEqual((OUT/'candidate'/filename).read_text('utf8').replace(new,old),
                             (OUT/'baseline'/filename).read_text('utf8'))
        old = json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        new = json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        for key in ('27140','27141','27142','27143','27144'):
            if key in old['4']['stages']:new['4']['stages'][key]=old['4']['stages'][key]
            else:new['4']['stages'].pop(key)
        self.assertEqual(new,old)
        for parent,children in ((27060,(27061,27062,27066)),(27070,(27071,27072)),(27100,(27101,27102,27103)),
                                (39622,(39724,)),(28820,(10198,)),(39615,(39714,39715)),(36022,(36522,36523))):
            self.assertEqual(main.STAGES[parent],children)

    def test_transport_guide_and_travel_aid_bindings_are_exact(self):
        import story_places
        import story_travel_aid
        passage = story_places.QUEST_TRANSPORTS[1011610500]
        self.assertEqual(passage,((27095,27120,27125,27127,27130,27135,27140,*CHILDREN),10005,(403,10116105),1011610500,1040))
        self.assertEqual(story_travel_aid.AIDS[1011603300],
            (STAMP,10005,21,10116033,(27143,),None,((15007,11023,10000),(11029,11017,20000))))
        stage = main.SCHOOLS[4]['stages']['27143']
        self.assertEqual((stage['guide']['target'],stage['guide']['instance']),(10116033,21))
        self.assertEqual(stage['targets'],[dict(index=0,kind='QRT_ENTER_AREA',target=10005,second=80006,layer=0)])

    def test_past_parent_does_not_rewind_or_backpay(self):
        for qid in (27145,27150,27155):
            row = progress(qid)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            held,done = main.rows(row,1,row['since'])
            self.assertTrue({*CHILDREN,27140}<=done)
            self.assertTrue({*CHILDREN,27140}.isdisjoint(r.quest_id for r in held))


class Tangmen27140StoreTests(unittest.TestCase):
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

    def legacy_file(self,bits,**fields):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(27140,bits,**fields)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_32_cold_decodes_preserve_all_fields_persist_reload_without_rewrite(self):
        for bits in range(16):
            for fields in ({},{STAMP:1700000000123}):
                with self.subTest(bits=bits,fields=fields):
                    raw = self.legacy_file(bits,**fields)
                    expected = replace(self.assets,story_opening=expected_legacy(progress(27140,bits,**fields)))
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

    def test_32_migration_save_failures_keep_live_state_disk_and_retry(self):
        for bits in range(16):
            for fields in ({},{STAMP:1700000000123}):
                with self.subTest(bits=bits,fields=fields):
                    raw = self.legacy_file(bits,**fields)
                    loaded = self.open_store()
                    live,before = loaded.state,copy.deepcopy(loaded.state)
                    with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27140 migration failed')):
                        with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                    self.assertIs(loaded.state,live)
                    self.assertEqual(loaded.state,before)
                    self.assertEqual(self.path.read_bytes(),raw)
                    self.assertEqual(self.open_store().state,before)
                    loaded._commit(copy.deepcopy(live))
                    self.assertEqual(self.open_store().state,before)

    def test_invalid_old_states_reject_without_writing(self):
        from native_purchase_store import PurchaseError
        for bits,fields in [(b,{}) for b in (-1,16,True,False,None,'1',1.0)]+[(0,{STAMP:t}) for t in (True,0,-1,'1',1.0,2**42)]:
            raw = self.legacy_file(bits,**fields)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)


class Tangmen27140SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.start(4)
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10005,0,0))
        self.template = json.loads(self.flow.store.path.read_bytes())
        self.now = float(int(self.flow.session.calendar.force_quick.clock())+1)
        self.resume(0)

    def reload(self):
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session,flow.role)
        from build_scene_probe import decode_scene
        location = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store = flow.session.active[2].store
        flow.session.calendar.force_quick.clock = lambda:self.now
        return packets+flow.send(0xd47,struct.pack('>III',location['map_id'],0,0))

    def resume(self,bits,qid=27140,**fields):
        # 明确导入隔离旧检查点；不冒称前章由本轮回放完成。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid,bits,**fields)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        packets = self.reload()
        self.assertEqual(self.flow.store.state.story_opening,main.restore_saved_story(doc['story_opening']))
        self.no_accept(packets)
        return packets

    def no_accept(self,packets):
        for qid in (*CHILDREN,27140):self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)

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

    def atomic_failure(self,action,error=None):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27140 atomic failure')) as write:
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

    def area(self,dx=0,layer=0,z=51171):
        with self.flow.area_sample(48260+dx,81046,z,layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def raw_talk(self,qid,index,instance):
        point = self.flow.session.npcs.points[str(instance)]
        return self.flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',qid,point['actor'],index))

    def goal(self,child):
        if child==27141:return self.flow.talk(child,3,78)
        if child==27142:return self.flow.talk(child,1,21)
        if child==27143:return self.area()
        return self.flow.talk(child,2,25)

    def choose(self,actor,function,params=()):
        return self.flow.send(0x151a,struct.pack('>QiI',actor,function,len(params))+
                              struct.pack('>'+str(len(params))+'i',*params))

    def snapshot(self,packets,child=None,count=0,done=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        total = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(total):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]] = header[1],header[6:]
            offset += 75
        self.assertEqual(rows[27140],(903,tuple(int(c in done) for c in CHILDREN)+(0,)*4))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(900903,(count,0,0,0,0,0,0,0)))
        for qid in done:self.assertTrue(packet[offset+qid//8] & (1 << (qid%8)))

    def parent_reward_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.session.role,75)
        self.atomic_failure(lambda:flow.submit(27140,-1))
        packets = flow.submit(27140)
        self.no_accept(packets)
        after = flow.store.state
        self.assertEqual(after.story_opening['quest'],27145)
        for field in (REPORT,CARRY,STAMP):self.assertNotIn(field,after.story_opening)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+50)
        self.assertEqual(after.actor_experience,expected.actor_experience)
        self.assertEqual(after.items,before.items)
        self.assertEqual(after.equipped,before.equipped)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(27140,-1))
        saved = copy.deepcopy(after)
        self.reload()
        self.assertEqual(flow.store.state.story_opening,saved.story_opening)
        self.assertEqual(flow.store.state.wallets,saved.wallets)
        self.assertEqual(flow.store.state.actor_experience,saved.actor_experience)
        self.unchanged(lambda:flow.submit(27140,-1))

    def test_formal_talk_area_indices_and_each_goal_delivery_atomic_failure(self):
        flow = self.flow
        for child in (*CHILDREN,27140):
            self.unchanged(lambda child=child:flow.submit(child,-1))
            self.unchanged(lambda child=child:flow.send(q.ACCEPT_REQ,struct.pack('>IB',child,0)))
        self.unchanged(self.area)
        self.unchanged(lambda:self.raw_talk(27144,2,25))
        assets = copy.deepcopy(flow.store.state)
        for i,(child,index,slot) in enumerate(((27141,3,78),(27142,1,21),(27143,0,None),(27144,2,25))):
            if slot:
                self.unchanged(lambda:self.flow.talk(child,(index+1)%4,slot))
                self.unchanged(lambda:self.raw_talk(child,index,403))
                self.atomic_failure(lambda:self.goal(child))
            else:
                self.unchanged(lambda:self.area(dx=1000))
                self.unchanged(lambda:self.area(layer=1))
                with patch.object(flow.session.npcs,'map_id',10004):self.unchanged(self.area)
                self.atomic_failure(self.area,error=OSError)
            packets = self.goal(child) if slot else self.area(dx=999,z=1)
            self.assertIn(q.build_events([(1,(child,0,1,None))]),packets)
            self.unchanged(lambda:self.goal(child))
            self.atomic_failure(lambda:flow.submit(child,-1))
            packets = flow.submit(child)
            self.no_accept(packets)
            self.snapshot(packets,CHILDREN[i+1] if i<3 else None,done=CHILDREN[:i+1])
            for attr in ('items','equipped','wallets','actor_experience','travel'):
                self.assertEqual(getattr(flow.store.state,attr),getattr(assets,attr))
            self.assertEqual(flow.store.state.story_opening['receipt'],assets.story_opening['receipt'])
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.parent_reward_once()

    def test_all_16_old_states_keep_future_facts_consume_only_after_success_and_reward_once(self):
        flow = self.flow
        for bits in range(16):
            with self.subTest(bits=bits):
                fields = {STAMP:1700000000000} if bits%2 else {}
                self.resume(bits,**fields)
                assets = copy.deepcopy(flow.store.state)
                while flow.store.state.story_opening['quest'] in CHILDREN:
                    row = flow.store.state.story_opening
                    child = row['quest']
                    old_carry = row.get(CARRY,0)
                    self.unchanged(lambda:flow.submit(27140,-1))
                    if not row['bits']:
                        self.unchanged(lambda:flow.submit(child,-1))
                        self.goal(child)
                    else:self.unchanged(lambda:self.goal(child))
                    self.atomic_failure(lambda:flow.submit(child,-1))
                    self.assertEqual(flow.store.state.story_opening.get(CARRY,0),old_carry)
                    self.reload()
                    self.assertEqual(flow.store.state.story_opening.get(CARRY,0),old_carry)
                    self.assertEqual(flow.store.state.story_opening['bits'],1)
                    packets = flow.submit(child)
                    self.no_accept(packets)
                    after = flow.store.state.story_opening
                    i = CHILDREN.index(child)
                    if i<3:
                        self.assertEqual((after['quest'],after['bits'],after.get(CARRY,0)),(CHILDREN[i+1],old_carry&1,old_carry>>1))
                    else:self.assertIs(after[REPORT],True)
                    for k,v in fields.items():self.assertEqual(after[k],v)
                    self.unchanged(lambda:flow.submit(child,-1))
                    for attr in ('items','equipped','wallets','actor_experience','travel'):
                        self.assertEqual(getattr(flow.store.state,attr),getattr(assets,attr))
                    self.assertEqual(after['receipt'],assets.story_opening['receipt'])
                self.parent_reward_once()

    def test_predecessor_gate_empty_parent_lock_and_invalid_accept_do_not_write(self):
        flow = self.flow
        # 27135是既有副本父：只在当前场景导入未完成检查点，不poll/重登触发副本。
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(27135)
        flow.store._commit(state)
        for child in (*CHILDREN,27140):
            self.unchanged(lambda child=child:flow.submit(child,-1))
            packets = self.unchanged(lambda child=child:flow.send(q.ACCEPT_REQ,struct.pack('>IB',child,0)))
            self.assertIn(q.build_result(q.ACCEPT_RSP,child,-1),packets)
        self.unchanged(lambda:self.raw_talk(27141,3,78))
        self.unchanged(lambda:self.raw_talk(27144,2,25))
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(27140)
        flow.store._commit(state)
        self.unchanged(lambda:flow.submit(27140,-1))

    def test_carried_three_future_goals_deliver_without_npc_recontact_or_area_reentry(self):
        flow = self.flow
        # 原bits7只缺索引3；其余三段必须可直接交付，不能靠重复目标请求开门。
        self.resume(7,**{STAMP:1700000000000})
        self.assertEqual(flow.store.state.story_opening[CARRY],7)
        assets = copy.deepcopy(flow.store.state)
        self.goal(27141)
        flow.submit(27141)
        flow.session.npcs.talking = None
        flow.session.npcs.visible.clear()
        for child in CHILDREN[1:]:
            self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(child,1))
            self.atomic_failure(lambda:flow.submit(child,-1))
            self.no_accept(flow.submit(child))
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.assertEqual(flow.store.state.story_opening[STAMP],1700000000000)
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(assets,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],assets.story_opening['receipt'])

    def test_return_menu_buff_atomic_failure_and_relogin_preserves_original_remaining_time(self):
        from native_buff_protocol import build_buff_add
        from native_world_npcs import npc_actor_id
        from npc_protocol import build_npc_function_response
        flow = self.flow
        self.resume(0,qid=27142)
        guide = flow.meet(21)
        self.unchanged(lambda:self.choose(guide,1011603300))
        self.goal(27142)
        flow.submit(27142)
        guide = flow.meet(21,[1011603300])
        self.unchanged(lambda:self.choose(guide,1011603300,(1,)))
        self.unchanged(lambda:self.choose(flow.session.npcs.points['403']['actor'],1011603300))
        story = flow.session.calendar.force_quick.story
        entry = flow.session.active[0].entry_skills
        state,scope,aid = copy.deepcopy(entry.state),entry.scope,story.travel_aid_scene
        self.atomic_failure(lambda:self.choose(guide,1011603300),error=OSError)
        self.assertEqual((entry.state,entry.scope,story.travel_aid_scene),(state,scope,aid))
        self.assertEqual(flow.session.npcs.talking,guide)
        self.now += 3
        started = int(self.now*1000)
        packets = self.choose(guide,1011603300)
        self.assertIn(build_npc_function_response(guide,1011603300,error=0),packets)
        self.assertEqual(flow.store.state.story_opening[STAMP],started)
        self.assertEqual(flow.store.state.story_opening['bits'],0)
        records = entry.state['buffs'][str(flow.store.actor)]
        for buff,group,duration in ((15007,11023,10000),(11029,11017,20000)):
            self.assertEqual(records[str(buff)]['group'],group)
            self.assertIn(build_buff_add(flow.store.actor,buff,guide,records[str(buff)]['serial'],duration),packets)
        self.now += 7
        packets = self.reload()+flow.session.calendar.force_quick.story.poll()
        entry = flow.session.active[0].entry_skills
        records = entry.state['buffs'][str(flow.store.actor)]
        for buff,remaining in ((15007,3000),(11029,13000)):
            self.assertIn(build_buff_add(flow.store.actor,buff,npc_actor_id(10005,21),records[str(buff)]['serial'],remaining),packets)
        self.assertEqual(flow.store.state.story_opening[STAMP],started)
        self.unchanged(lambda:flow.session.calendar.force_quick.story.poll())
        self.area()
        self.atomic_failure(lambda:flow.submit(27143,-1))
        self.assertEqual(flow.store.state.story_opening[STAMP],started)
        flow.submit(27143)
        self.assertEqual(flow.store.state.story_opening[STAMP],started)
        self.goal(27144);flow.submit(27144)
        self.assertEqual(flow.store.state.story_opening[STAMP],started)
        self.parent_reward_once()

    def test_fragment_hall_passage_all_children_menu_execution_and_atomic_failure(self):
        from npc_protocol import build_npc_function_response
        from native_travel_catalog import tables,transfer_location
        from native_dungeon_runtime import MAPS,POLICY
        flow = self.flow
        # 生产传送的gameplay门槛来自真实规则，隔离夹具必须显式启用。
        (flow.fixture.root/'offline_dungeon_rules.json').write_text(
            json.dumps(dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))),encoding='utf8')
        for child in CHILDREN:
            with self.subTest(child=child):
                self.resume(0,qid=child)
                self.assertTrue(flow.session.instances.gameplay)
                before = copy.deepcopy(flow.store.state.story_opening)
                actor = flow.meet(403,[1011610500])
                self.unchanged(lambda:self.choose(actor,1011610500,(1,)))
                self.atomic_failure(lambda:self.choose(actor,1011610500),error=OSError)
                packets = self.choose(actor,1011610500)
                self.assertIn(build_npc_function_response(actor,1011610500,error=0),packets)
                self.assertIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])
                self.assertEqual(flow.store.state.travel['pending']['target'],transfer_location(tables()[1][1040]))
                self.assertEqual(flow.store.state.story_opening,before)
                self.unchanged(lambda:self.choose(actor,1011610500))
                packets = flow.send(0xd47,struct.pack('>III',10005,0,0))
                self.no_accept(packets)
                self.assertEqual(flow.store.state.story_opening,before)


if __name__=='__main__':unittest.main(verbosity=2)
