"""28815原两子、1008种混合计数和正式Session/隔离Store；检查点不冒充前章长链。"""
import ast
import copy
from dataclasses import replace
import hashlib
import json
from math import prod
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_gaibang_28815_child_restore'
CHILDREN = (28874,28875)
CARRY = 'gaibang_28815_carry'
PICKED = 'gaibang_28815_picked'
REPORT = 'gaibang_28815_reported'
SAMPLES = tuple(range(1008))

def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[3]
    return dict(quest=qid,bits=bits,since=1700000000,
        receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)

def expected_legacy(old):
    counts,remaining = [],old['bits']
    for radix in (6,21,2,2,2):
        remaining,count = divmod(remaining,radix)
        counts.append(count)
    assert not remaining
    if counts[:2]!=[5,20]:
        row = dict(old,quest=28874,bits=counts[0]+6*counts[1])
        tail = counts[2]+2*counts[3]+4*counts[4]
        if tail:row[CARRY]=tail
        if 'picked' in row:row[PICKED]=row.pop('picked')
    elif counts[2:]!=[1,1,1]:
        row = dict(old,quest=28875,bits=counts[2]+2*counts[3]+4*counts[4])
    else:
        row = dict(old,bits=0,**{REPORT:True})
        row.pop('picked',None)
    return row

class Gaibang28815SourceTests(unittest.TestCase):
    def test_eight_original_ranges_two_children_events_counts_and_parent_reward(self):
        source = json.loads((OUT/'source_evidence.json').read_text('utf8'))
        self.assertEqual(len(source['verified_exact_byte_ranges']),8)
        nodes = {}
        with Path(source['table']).open('rb') as stream:
            for span in source['verified_exact_byte_ranges']:
                stream.seek(span['offset'])
                raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']]=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_28815.bin').read_bytes())
        parent = nodes['parent',28815]
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[28814])
        self.assertEqual((parent.attrib['acceptEvent'],parent.attrib['q_acceptEvent']),('ActorAddBuff(12010,5)','local a = 1'))
        self.assertEqual([parent.attrib[k] for k in ('finishEvent','q_finishEvent','commitEvent','q_commitEvent')],['']*4)
        self.assertEqual(main.STAGES.get(28815),CHILDREN)
        for child,indices in ((28874,[0,1]),(28875,[2,3,4])):
            node = nodes['child',child]
            self.assertEqual([int(n.attrib['v']) for n in node.findall('vecRequestIndex/vecRequestIndex')],indices)
            self.assertEqual([node.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')],['']*4)
            self.assertEqual(main.SCHOOLS[3]['stages'][str(child)],source['candidate_stages'][str(child)])
            self.assertEqual((main.GROUPS[child],main.SCHOOL_MAPS[child]),(901002,10003))
            for target in main.SCHOOL_TARGETS[child]:
                original = nodes['request',target['index']].attrib
                self.assertEqual((target['kind'],target['target'],target['second']),
                    (original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
            for registry in (main.PAID,main.REWARDS,main.BY_QUEST,main.EVENT_END):self.assertNotIn(child,registry)
        self.assertEqual(main.SCHOOL_RADICES[28874],(6,21))
        self.assertEqual(main.SCHOOL_RADICES[28875],(2,2,2))
        self.assertEqual(main.SCHOOL_TARGETS[28815],[])
        self.assertEqual(main.acceptance_presentations(28874),[q.build_result(q.ACCEPT_RSP,28815,0)])
        self.assertEqual(main.acceptance_presentations(28875),[])
        self.assertEqual(main.acceptance_presentations(28815),[])
        event = nodes['request',2].attrib['finishEvent']
        self.assertEqual(event.count('AddSelfTalkTime'),3)
        self.assertEqual(event.count('AddNpcTalkTime'),2)
        self.assertIn('voice_WJgaibangrenwu_a-11',event)
        self.assertEqual([nodes['request',i].attrib['finishEvent'] for i in (0,1,3,4)],['']*4)
        self.assertEqual(main.REWARDS[28815],dict(silver=55,experience=85,exp_max_level=30,
            goods=[dict(career=None,kind='item',id=2002009,count=5,bound=True)]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[55,85,30])
        goods = [n.attrib for n in parent.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])]
        self.assertEqual([(r['dwItemReward'],r['nItemRewardCount'],r['bBinding']) for r in goods],[('2002009','5','true')])

    def test_legacy_mixed_boundary_examples(self):
        for bits in (0,118,124,125,126,754,881,1006,1007):
            old = progress(28815,bits)
            self.assertEqual(main.restore_saved_story(old),expected_legacy(old))

    def test_all_1008_states_preserve_counts_stamps_receipts_and_picked_idempotently(self):
        for bits in range(1008):
            fields = dict(picked={'40026':1700000000123}) if bits//504 else dict(picked={})
            old = progress(28815,bits,**fields)
            before = copy.deepcopy(old)
            row = main.restore_saved_story(old)
            self.assertEqual(row,expected_legacy(old),bits)
            self.assertEqual(old,before)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
            self.assertEqual((row['since'],row['receipt']),(old['since'],old['receipt']))
            if row['quest']==28874:recovered=row['bits']+126*row.get(CARRY,0)
            elif row['quest']==28875:recovered=125+126*row['bits']
            else:recovered=1007
            self.assertEqual(recovered,bits)
            held,done = main.rows(row,1,row['since'])
            prior = (28874,28875,28815).index(row['quest'])
            self.assertEqual(next(r for r in held if r.quest_id==28815).counters,(1,)*prior+(0,)*(8-prior))
            self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
            for entry in held:self.assertEqual((entry.accept_time,entry.accept_stamp),(old['since'],old['since']))

    def test_invalid_old_counts_carry_picked_and_report_are_not_normalized(self):
        for bits in (-1,1008,True,False,1.0,'1',None):
            row=progress(28815,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for owner in (28814,28874,28875,28815,28816):
            for carry in (-1,0,1,7,8,True,False,1.0,'1',None):
                row=progress(owner,**{CARRY:carry})
                if owner==28874 and type(carry) is int and 0<carry<8:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        for bits,picked in ((0,{'40026':1}),(504,{'40026':0}),(504,{'40026':True}),
                            (504,{'wrong':1}),(504,None),(504,[])):
            row=progress(28815,bits,picked=picked)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for row in (progress(28874,**{PICKED:{'40026':1}}),progress(28875,**{CARRY:1}),
                    progress(28874,**{CARRY:3,PICKED:{'40026':1}}),progress(28875,**{REPORT:True}),
                    progress(28815,**{REPORT:False}),progress(28815,1,**{REPORT:True})):
            with self.assertRaises(ValueError):main.validate(row)
        for qid,limit in ((28874,126),(28875,8)):
            for bits in (-1,limit,True,False,1.0):
                with self.assertRaises(ValueError):main.validate(progress(qid,bits))

    def test_same_child_reverse_kills_and_second_local_dependency_slots(self):
        targets = main.SCHOOL_TARGETS[28874]
        self.assertEqual([t.get('after') for t in targets],[None,None])
        for order in ((0,1),(1,0)):
            row=progress(28874)
            counts=[0,0]
            for i in order:
                target=targets[i]
                point=next(k for k,v in main.STORY_MOBS[10003].items() if v[0]==target['target'])
                main.credit_school_kill(row,10003,point,target['target'])
                counts[i]+=1
                self.assertEqual(main.school_counts(28874,row['bits']),counts)
        area,boss,wine=main.SCHOOL_TARGETS[28875]
        self.assertEqual((area.get('after'),boss['after'],wine['after']),(None,[0],[1]))
        self.assertEqual(area['region'],dict(shape='AREA_SHAPE_CIRCLE',x=132893,y=153107,radius=3499))
        for bits in range(8):
            self.assertEqual(main.objective_ready(28875,bits,boss),bool(bits&1))
            self.assertEqual(main.objective_ready(28875,bits,wine),bool(bits&2))
            self.assertEqual(31 in main.active_story_groups(progress(28875,bits),10003),bool(bits&1 and not bits&2))
        self.assertNotIn(31,main.active_story_groups(progress(28874),10003))
        self.assertIn(28875,main.PICKING_QUESTS)
        self.assertNotIn(28815,main.PICKING_QUESTS)
        stage=main.SCHOOLS[3]['stages']['28875']
        self.assertEqual((stage['collect_skill'],stage['duration_ms'],stage['refresh_seconds']),(900202,3000,0))

    def test_frozen_ast_catalog_gather_registry_delta_and_existing_source_probe(self):
        old=ast.parse((OUT/'baseline/story_opening.py').read_text('utf8'))
        new=ast.parse((OUT/'candidate/story_opening.py').read_text('utf8'))
        for node in new.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHAPTER_REPORT_FIELDS' for t in node.targets):
                i=next(i for i,k in enumerate(node.value.keys) if k.value==28815)
                node.value.keys.pop(i);node.value.values.pop(i)
            if isinstance(node,ast.FunctionDef) and node.name=='restore_saved_story':
                node.body.pop(next(i for i,n in enumerate(node.body) if isinstance(n,ast.If) and REPORT in ast.unparse(n.test)))
            if isinstance(node,ast.FunctionDef) and node.name=='validate':
                node.body=[n for n in node.body if not (isinstance(n,ast.If) and any(field in ast.unparse(n.test) for field in (CARRY,PICKED)))]
            if isinstance(node,ast.ClassDef) and node.name=='StoryOpening':
                method=next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='handle')
                for parent in ast.walk(method):
                    for key,value in ast.iter_fields(parent):
                        if isinstance(value,list):setattr(parent,key,[n for n in value if not (isinstance(n,ast.If) and ast.unparse(n.test)=='qid == 28874')])
        self.assertEqual(ast.dump(new,include_attributes=False),ast.dump(old,include_attributes=False))
        a=json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        b=json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        b['3']['stages']['28815']=a['3']['stages']['28815']
        for child in CHILDREN:b['3']['stages'].pop(str(child))
        self.assertEqual(a,b)
        self.assertEqual((OUT/'candidate/story_gathering.py').read_text('utf8').replace(',28814,28875,28821,',',28814,28815,28821,'),
                         (OUT/'baseline/story_gathering.py').read_text('utf8'))
        from static import probe_story_classic_four_objectives as probe
        read_bytes=Path.read_bytes
        def current(path):
            return json.dumps(main.SCHOOLS,ensure_ascii=False).encode('utf8') if path.resolve()==probe.SCHOOLS.resolve() else read_bytes(path)
        with patch.object(Path,'read_bytes',current):audit=probe.build_audit()
        row=next(r for r in audit['parents'] if r['quest']==28815)
        self.assertEqual(row['differences'],[])
        for qid,children in ((28811,(28871,28872,28873)),(36015,(36514,36515,36516)),(27055,(27056,27057,27058,27059,27063))):
            self.assertEqual(main.STAGES[qid],children)
        for qid in (28816,28821,28830):
            row=progress(qid)
            self.assertEqual(main.restore_saved_story(row),row)
            self.assertTrue({28815,*CHILDREN}<=main.rows(row,1,row['since'])[1])

class Gaibang28815StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp=tempfile.TemporaryDirectory(dir=OUT)
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'purchase.json'
        self.store_type=PurchaseStore
        self.policies={100:ItemPolicy('normal',10)}
        store=self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state=copy.deepcopy(store.state)
        state.story_opening=main.restore_saved_story(progress(28815))
        state.travel['location']=dict(main.SCHOOLS[3]['destination'])
        state.travel['history']['b'*64]='complete'
        store._commit(state)
        store=self.open_store()
        store._commit(copy.deepcopy(store.state))
        self.template=json.loads(self.path.read_bytes())
        self.assets=copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,initial_wallets=dict(coin=123,bound_silver=25),
            wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy(self,bits,**fields):
        doc=copy.deepcopy(self.template)
        doc['story_opening']=progress(28815,bits,**fields)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes(),doc['story_opening']

    def test_all_1008_cold_states_no_write_persist_idempotence_and_full_asset_equality(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                fields=dict(picked={'40026':1700000000123}) if bits//504 else dict(picked={})
                raw,old=self.legacy(bits,**fields)
                expected=replace(self.assets,story_opening=expected_legacy(old))
                with patch('native_purchase_store._replace_purchase_bytes') as write:loaded=self.open_store()
                write.assert_not_called()
                self.assertEqual(loaded.state,expected)
                self.assertEqual(self.path.read_bytes(),raw)
                loaded._commit(copy.deepcopy(loaded.state))
                disk=json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'],expected.story_opening)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                                 {k:v for k,v in self.template.items() if k!='story_opening'})
                with patch('native_purchase_store._replace_purchase_bytes') as write:
                    cold=self.open_store()
                    cold._commit(copy.deepcopy(cold.state))
                write.assert_not_called()
                self.assertEqual(cold.state,expected)

    def test_16_actual_save_failures_keep_memory_disk_picked_assets_then_retry(self):
        for bits in (first+126*tail for first in (124,125) for tail in range(8)):
            with self.subTest(bits=bits):
                fields=dict(picked={'40026':1700000000123}) if bits//504 else {}
                raw,old=self.legacy(bits,**fields)
                loaded=self.open_store()
                live,before=loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28815 migration failed')) as write:
                    with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                write.assert_called_once()
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_invalid_old_counts_and_picked_reject_without_disk_change(self):
        from native_purchase_store import PurchaseError
        for bits,fields in [(-1,{}),(1008,{}),(True,{}),(1.0,{}),(None,{}),
                            (0,dict(picked={'40026':1})),(504,dict(picked={'40026':0}))]:
            raw,_=self.legacy(bits,**fields)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)

class Gaibang28815SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        from native_dungeon_runtime import POLICY
        from gm_online_level import OnlineLevel
        self.flow=opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        flow=self.flow
        self.assertTrue(flow.fixture.root.is_relative_to(OUT))
        (flow.fixture.root/'offline_world_mob_rules.json').write_text(
            json.dumps(dict(version=1,enabled=True,policy=POLICY,spawns='original-fixed-auto')),encoding='utf8')
        flow.start(3)
        OnlineLevel(flow.session)(flow.session.active[2],flow.session.role,dict(action='set_level',level=18),'e'*32)
        school=main.SCHOOLS[3]
        flow.session.travel.story_transfer(school['transfer'],school['destination'])
        flow.send(0xd47,struct.pack('>III',10003,0,0))
        self.template=json.loads(flow.store.path.read_bytes())
        self.addCleanup(lambda:flow.session.close())

    def reload(self):
        from build_scene_probe import decode_scene
        from static.world_mobs.test_world_mob_runtime import Clock
        flow=self.flow
        flow.session.close()
        flow.session=flow.fixture.session=flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets=flow.fixture.select(flow.session,flow.role)
        scene=decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store=flow.session.active[2].store
        packets+=flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))
        self.quick=flow.session.calendar.force_quick
        self.clock=Clock();self.clock.now=1700000100.
        self.enterContext(patch.object(self.quick,'clock',self.clock))
        self.story=self.quick.story
        self.no_accept(packets)
        return packets

    def resume(self,bits,qid=28815,**fields):
        self.flow.session.close()
        doc=copy.deepcopy(self.template)
        doc['story_opening']=progress(qid,bits,**fields)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.reload()

    def no_accept(self,packets):
        for qid in (*CHILDREN,28815):self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)

    def unchanged(self,action):
        store=self.flow.store
        live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
        packets=action()
        self.assertIsNotNone(packets,'当前源码未路由原子协议')
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        # school_poll可重同步当前击杀绝对计数；只能重发已落盘事实。
        row=before.story_opening
        kills=[(1,(row['quest'],i,count,None)) for i,(target,count) in enumerate(zip(
            main.SCHOOL_TARGETS[row['quest']],main.school_counts(row['quest'],row['bits'])))
            if target['kind'] in main.KILL_TARGETS]
        for packet in packets:
            if int.from_bytes(packet[4:8],'big')==q.EVENT_NOTIFY:
                self.assertTrue(kills)
                self.assertEqual(packet,q.build_events(kills))

        for qid in (*CHILDREN,28815):self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        return packets

    def fail_save(self,action,*,raises=False):
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28815 actual save failed')) as write:
            if raises:
                store=self.flow.store
                live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
                with self.assertRaises(OSError):action()
                self.assertIs(store.state,live)
                self.assertEqual(store.state,before)
                self.assertEqual(store.path.read_bytes(),raw)
                packets=[]
            else:packets=self.unchanged(action)
            write.assert_called_once()
        return packets

    def area(self,dx=0,layer=0):
        with self.flow.area_sample(132893+dx,153107,6803,layer):return self.story.poll()

    def snapshot(self,packets,child=None,counts=(),prior=0):
        packet=next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        count=struct.unpack_from('>i',packet,24)[0]
        offset,rows=28,{}
        for _ in range(count):
            header=struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]]=(header[1],header[6:]);offset+=75
        self.assertEqual(rows[28815],(1002,(1,)*prior+(0,)*(8-prior)))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(901002,(*counts,*(0,)*(8-len(counts)))))
        for qid in CHILDREN[:prior]:self.assertTrue(packet[offset+qid//8]&(1<<(qid%8)))

    def child_commit(self,qid):
        flow=self.flow
        before=copy.deepcopy(flow.store.state)
        self.fail_save(lambda:flow.submit(qid,-1))
        packets=flow.submit(qid)
        self.no_accept(packets)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.unchanged(lambda:flow.submit(qid,-1))
        return packets

    def wine(self):
        with self.flow.area_sample(132168,154977,6803):self.story.poll()
        self.assertEqual(self.story.gathering.quest,28875)
        return next(obj for obj in self.story.gathering.points.values() if obj.instance==40026)

    def activate(self,obj):
        import entity_protocol as wire
        return self.flow.send(wire.ACTIVATE_REQ,struct.pack('>iQQ',1,obj.actor,self.flow.role['actor_id']))

    def parent_commit(self):
        flow=self.flow
        ready=copy.deepcopy(flow.store.state)
        expected=copy.deepcopy(ready)
        main.actor_experience_state.credit(expected,flow.role,85)
        self.fail_save(lambda:flow.submit(28815,-1))
        packets=flow.submit(28815)
        self.no_accept(packets)
        after=flow.store.state
        self.assertEqual(after.story_opening['quest'],28816)
        self.assertEqual(after.wallets['bound_silver'],ready.wallets.get('bound_silver',0)+55)
        self.assertEqual(after.actor_experience,expected.actor_experience)
        amount=lambda s:sum(item.count for item in s.items if item.template_id==2002009 and item.flags&1)
        self.assertEqual(amount(after),amount(ready)+5)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(ready.story_opening))+1)
        self.unchanged(lambda:flow.submit(28815,-1))
        saved=copy.deepcopy(after)
        self.reload()
        self.assertEqual(flow.store.state,saved)
        self.unchanged(lambda:flow.submit(28815,-1))

    def test_formal_predecessor_mixed_kills_area_boss_collect_and_unique_parent_reward(self):
        import entity_protocol as wire
        flow=self.flow
        self.resume(23,28814)  # 合法临时前置完成检查点；本用例不回放采药长链。
        entered=flow.submit(28814)
        self.assertEqual(flow.store.state.story_opening['quest'],28874)
        self.assertEqual(entered.count(q.build_result(q.ACCEPT_RSP,28815,0)),1)
        self.snapshot(entered,28874,(0,0))
        self.unchanged(lambda:flow.submit(28874,-1))
        self.unchanged(lambda:flow.submit(28875,-1))
        self.unchanged(lambda:flow.submit(28815,-1))
        self.unchanged(self.area)
        # 从前置提交检查点连续完成本父原两子，全量5/20击杀；不是新角色长链。
        targets=main.SCHOOL_TARGETS[28874]
        flow.defeat_school_group(28874,targets[1])
        self.assertEqual(main.school_counts(28874,flow.store.state.story_opening['bits'])[1],20)
        flow.defeat_school_group(28874,targets[0])
        self.assertEqual(main.school_counts(28874,flow.store.state.story_opening['bits']),[5,20])
        self.unchanged(self.area)
        self.unchanged(lambda:flow.submit(28815,-1))
        self.snapshot(self.child_commit(28874),28875,(0,0,0),1)
        wine=self.wine()
        # wine()所在原采集点在区域内部，已由正式poll记原index2/局部槽0。
        self.assertEqual(main.school_counts(28875,flow.store.state.story_opening['bits']),[1,0,0])
        with flow.area_sample(wine.x,wine.y,wine.z):
            self.unchanged(lambda:self.activate(wine))
        self.assertIn(31,main.active_story_groups(flow.store.state.story_opening,10003))
        flow.defeat_school_group(28875,main.SCHOOL_TARGETS[28875][1])
        self.assertEqual(main.school_counts(28875,flow.store.state.story_opening['bits']),[1,1,0])
        self.assertNotIn(31,main.active_story_groups(flow.store.state.story_opening,10003))
        self.unchanged(lambda:flow.submit(28875,-1))
        self.snapshot(self.reload(),28875,(1,1,0),1)
        wine=self.wine()
        before=copy.deepcopy(flow.store.state)
        with flow.area_sample(wine.x,wine.y,wine.z,1):self.unchanged(lambda:self.activate(wine))
        with flow.area_sample(wine.x,wine.y,wine.z):
            self.story.poll()
            self.assertIn(wire.build_collect_phase(900202,flow.store.actor,wine.actor,2,3000),self.activate(wine))
            self.clock.now+=2.99
            self.unchanged(self.story.poll)
            self.clock.now+=.02
            self.fail_save(self.story.poll,raises=True)
            done=self.story.poll()
            self.assertIn(q.build_events([(1,(28875,2,1,None))]),done)
            self.unchanged(lambda:self.activate(wine))
        self.assertEqual(main.school_counts(28875,flow.store.state.story_opening['bits']),[1,1,1])
        self.assertIn('40026',flow.store.state.story_opening['picked'])
        self.snapshot(self.child_commit(28875),prior=2)
        self.assertNotIn('picked',flow.store.state.story_opening)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for field in ('wallets','items','actor_experience','equipped'):
            self.assertEqual(getattr(flow.store.state,field),getattr(before,field))
        self.parent_commit()

    def test_legacy_partial_first_future_wine_picked_survive_failed_submit_and_cold_rebuild(self):
        flow=self.flow
        stamp={'40026':1700000000123}
        packets=self.resume(124+126*5,picked=stamp)
        self.snapshot(packets,28874,(4,20))
        row=flow.store.state.story_opening
        self.assertEqual((row[CARRY],row[PICKED]),(5,stamp))
        self.assertNotIn('picked',row)
        flow.defeat_school_group(28874,main.SCHOOL_TARGETS[28874][0])
        self.fail_save(lambda:flow.submit(28874,-1))
        saved=copy.deepcopy(flow.store.state.story_opening)
        self.snapshot(self.reload(),28874,(5,20))
        self.assertEqual(flow.store.state.story_opening,saved)
        self.snapshot(self.child_commit(28874),28875,(1,0,1),1)
        row=flow.store.state.story_opening
        self.assertNotIn(CARRY,row);self.assertNotIn(PICKED,row)
        self.assertEqual(row['picked'],stamp)
        self.unchanged(lambda:flow.submit(28875,-1))
        self.unchanged(lambda:flow.submit(28815,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening['picked'],stamp)
        self.assertIn(31,main.active_story_groups(flow.store.state.story_opening,10003))
        flow.defeat_school_group(28875,main.SCHOOL_TARGETS[28875][1])
        self.assertEqual(main.school_counts(28875,flow.store.state.story_opening['bits']),[1,1,1])
        before=copy.deepcopy(flow.store.state)
        self.snapshot(self.child_commit(28875),prior=2)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for field in ('wallets','items','actor_experience','equipped'):
            self.assertEqual(getattr(flow.store.state,field),getattr(before,field))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])

    def test_original_area_layer_radius_and_old_fully_done_parent_never_replay_accept(self):
        flow=self.flow
        self.resume(125)
        self.assertEqual(flow.store.state.story_opening['quest'],28875)
        for dx,layer in ((3499,0),(3499.1,0),(0,1)):
            self.unchanged(lambda dx=dx,layer=layer:self.area(dx,layer))
        with patch.object(flow.session.npcs,'map_id',10010):self.unchanged(self.area)
        self.fail_save(self.area,raises=True)
        self.assertIn(q.build_events([(1,(28875,0,1,None))]),self.area(dx=3498.75))
        self.unchanged(self.area)
        before=copy.deepcopy(flow.store.state)
        packets=self.resume(1007,picked={'40026':1700000000123})
        self.snapshot(packets,prior=2)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.assertNotIn('picked',flow.store.state.story_opening)
        for child in CHILDREN:self.unchanged(lambda child=child:flow.submit(child,-1))
        self.reload()
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for field in ('wallets','items','actor_experience','equipped'):
            self.assertEqual(getattr(flow.store.state,field),getattr(before,field))
        self.parent_commit()

if __name__=='__main__':unittest.main()
