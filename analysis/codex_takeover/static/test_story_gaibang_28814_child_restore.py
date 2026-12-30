"""28814原三子、全部旧状态及专属临时Store/Session；检查点不冒充fresh chain。"""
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
OUT = ROOT/'tmp/story_gaibang_28814_child_restore'
CHILDREN = (28845,28846,28847)
CARRY = 'gaibang_28814_carry'
PICKED = 'gaibang_28814_picked'
REPORT = 'gaibang_28814_reported'
SLOTS = tuple(range(40004,40024))+tuple(range(40049,40058))+tuple(range(40168,40182))

def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[3]
    return dict(quest=qid,bits=bits,since=1700000000,
        receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)

def variants(bits):
    yield {}
    yield dict(picked={})
    if bits//2%6:yield dict(picked={str(slot):1700000000123+i for i,slot in enumerate(SLOTS[:bits//2%6])})

def expected_legacy(old):
    bits = old['bits']
    if 'picked' not in old and bits in (4,5):bits &= 1
    first,gather,last = bits%2,bits//2%6,bits//12
    if not first:
        row = dict(old,quest=28845,bits=0)
        tail = gather+6*last
        if tail:row[CARRY]=tail
        if 'picked' in row:row[PICKED]=row.pop('picked')
    elif gather<5:
        row = dict(old,quest=28846,bits=gather)
        if last:row[CARRY]=last
    else:
        row = dict(old,quest=28847,bits=last) if not last else dict(old,bits=0,**{REPORT:True})
        row.pop('picked',None)
    return row

class Gaibang28814SourceTests(unittest.TestCase):
    def test_seven_source_spans_three_children_original_indices_all_points_and_parent_reward(self):
        source = json.loads((OUT/'source_evidence.json').read_text('utf8'))
        self.assertEqual(len(source['verified_exact_byte_ranges']),7)
        nodes = {}
        with Path(source['table']).open('rb') as stream:
            for span in source['verified_exact_byte_ranges']:
                stream.seek(span['offset']);raw=stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']]=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_28814.bin').read_bytes())
        parent=nodes['parent',28814]
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[28813])
        self.assertEqual([parent.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent','commitEvent','q_commitEvent')],['']*6)
        self.assertEqual(main.STAGES.get(28814),CHILDREN)
        for index,child in enumerate(CHILDREN):
            node=nodes['child',child]
            self.assertEqual([int(n.attrib['v']) for n in node.findall('vecRequestIndex/vecRequestIndex')],[index])
            self.assertEqual([node.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')],['']*4)
            self.assertEqual(main.SCHOOLS[3]['stages'][str(child)],source['candidate_stages'][str(child)])
            self.assertEqual((main.GROUPS[child],main.SCHOOL_MAPS[child]),(901002,10003))
            target=main.SCHOOL_TARGETS[child][0];request=nodes['request',index].attrib
            self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                (index,request['enumGoal'],int(request['dwGoalParam1']),int(request['nGoalParam2'])))
            self.assertNotIn('after',target)
            self.assertEqual((request['finishEvent'],request['q_finishEvent']),('',''))
            for registry in (main.PAID,main.REWARDS,main.BY_QUEST,main.EVENT_END):self.assertNotIn(child,registry)
            self.assertEqual(main.acceptance_presentations(child),[])
        self.assertEqual(main.SCHOOL_TARGETS[28814],[])
        self.assertEqual([main.SCHOOL_RADICES[c] for c in CHILDREN],[(2,),(6,),(2,)])
        gather=main.SCHOOLS[3]['stages']['28846']
        self.assertEqual([p[0] for p in gather['targets'][0]['points']],list(SLOTS))
        self.assertEqual(gather['targets'][0]['points'],source['old_parent']['targets'][1]['points'])
        self.assertEqual((gather['collect_skill'],gather['duration_ms'],gather['refresh_seconds']),(900202,3000,5))
        self.assertIn(28846,main.PICKING_QUESTS);self.assertNotIn(28814,main.PICKING_QUESTS)
        self.assertEqual(main.REWARDS[28814],dict(silver=20,experience=20,exp_max_level=30,goods=[]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[20,20,30])
        self.assertFalse([n for n in parent.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])])

    def test_all_24_mixed_counts_68_metadata_variants_and_43_point_keys(self):
        seen=0
        for bits in range(24):
            for fields in variants(bits):
                with self.subTest(bits=bits,fields=fields):
                    old=progress(28814,bits,**fields);before=copy.deepcopy(old)
                    row=main.restore_saved_story(old)
                    self.assertEqual(row,expected_legacy(old));self.assertEqual(old,before)
                    main.validate(row)
                    self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
                    self.assertEqual((row['since'],row['receipt']),(old['since'],old['receipt']))
                    if row['quest']==28845:recovered=2*row.get(CARRY,0)
                    elif row['quest']==28846:recovered=1+2*row['bits']+12*row.get(CARRY,0)
                    elif row['quest']==28847:recovered=11+12*row['bits']
                    else:recovered=23
                    self.assertEqual(recovered,bits&1 if not fields and bits in (4,5) else bits)
                    held,done=main.rows(row,1,row['since'])
                    prior=(*CHILDREN,28814).index(row['quest'])
                    self.assertEqual(next(r for r in held if r.quest_id==28814).counters,(1,)*prior+(0,)*(8-prior))
                    self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
                    for entry in held:self.assertEqual((entry.accept_time,entry.accept_stamp),(old['since'],old['since']))
                    seen+=1
        self.assertEqual(seen,68)
        for slot in SLOTS:
            for bits in (2,3):
                row=main.restore_saved_story(progress(28814,bits,picked={str(slot):1}))
                main.validate(row)
                self.assertEqual(row[PICKED if bits==2 else 'picked'],{str(slot):1})

    def test_invalid_legacy_carry_picked_report_and_child_counts_reject(self):
        for bits in (-1,24,True,False,1.0,'1',None):
            row=progress(28814,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for bits,picked in ((0,{'40010':1}),(2,{'40010':0}),(2,{'40010':True}),(2,{'wrong':1}),
                            (2,{40010:1}),(2,None),(2,[]),(2,{'40010':1,'40011':2})):
            row=progress(28814,bits,picked=picked)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for owner in (28813,*CHILDREN,28814,28874):
            for carry in (-1,0,1,2,11,12,True,False,1.0,'1',None):
                row=progress(owner,**{CARRY:carry})
                if (owner in (28845,28846) and type(carry) is int and 0<carry<(12 if owner==28845 else 2)):
                    main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        for row in (progress(28845,**{PICKED:{'40010':1}}),progress(28846,**{PICKED:{}}),
                    progress(28845,**{CARRY:6,PICKED:{'40010':1}}),progress(28847,**{CARRY:1}),
                    progress(28846,**{REPORT:True}),progress(28814,**{REPORT:False}),
                    progress(28814,4,**{REPORT:True}),progress(28814,5,**{REPORT:True})):
            with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for child,limit in ((28845,2),(28846,6),(28847,2)):
            for bits in (-1,limit,True,False,1.0):
                with self.assertRaises(ValueError):main.validate(progress(child,bits))

    def test_minimal_delta_eol_selection_and_frozen_previous_materials(self):
        source=json.loads((OUT/'source_evidence.json').read_text('utf8'))
        self.assertEqual(source['selection']['first_remaining_parent'],28814)
        self.assertTrue(all(r['current_children']==r['source_children'] for r in source['selection']['preceding']))
        old=(OUT/'baseline/story_opening.py').read_text('utf8')
        for edit in json.loads((OUT/'code_edits.json').read_text('utf8')):
            self.assertEqual(old.count(edit['old_text']),1)
            old=old.replace(edit['old_text'],edit['new_text'],1)
        self.assertEqual(old,(OUT/'candidate/story_opening.py').read_text('utf8'))
        a=json.loads((OUT/'baseline/static/story_school_openings.json').read_bytes())
        b=json.loads((OUT/'candidate/static/story_school_openings.json').read_bytes())
        b['3']['stages']['28814']=a['3']['stages']['28814']
        for child in CHILDREN:b['3']['stages'].pop(str(child))
        self.assertEqual(a,b)
        edit=source['gathering_registry_edit']
        self.assertEqual((OUT/'baseline/story_gathering.py').read_text('utf8').replace(edit['old_text'],edit['new_text']),
                         (OUT/'candidate/story_gathering.py').read_text('utf8'))
        for name in source['baseline_sha256']:
            a=(OUT/'baseline'/name).read_bytes();b=(OUT/'candidate'/name).read_bytes()
            self.assertEqual(b.count(b'\r\n'),b.count(b'\n') if b'\r\n' in a else 0)
        for name,digest in source['frozen_prior_sha256'].items():
            self.assertEqual(hashlib.sha256(Path(name).read_bytes()).hexdigest(),digest,name)
        self.assertEqual(main.STAGES[28826],(28895,28896));self.assertEqual(main.STAGES[28828],(28897,28898))

class Gaibang28814StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp=tempfile.TemporaryDirectory(dir=OUT);self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'purchase.json';self.store_type=PurchaseStore
        self.policies={100:ItemPolicy('normal',10)}
        store=self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state=copy.deepcopy(store.state);state.story_opening=main.restore_saved_story(progress(28814))
        state.travel['location']=dict(main.SCHOOLS[3]['destination']);state.travel['history']['b'*64]='complete'
        store._commit(state);store=self.open_store();store._commit(copy.deepcopy(store.state))
        self.template=json.loads(self.path.read_bytes());self.assets=copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,initial_wallets=dict(coin=123,bound_silver=25),
            wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy(self,bits,**fields):
        doc=copy.deepcopy(self.template);doc['story_opening']=progress(28814,bits,**fields)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes(),doc['story_opening']

    def test_68_cold_variants_no_write_complete_asset_equality_and_idempotent_persist(self):
        for bits in range(24):
            for fields in variants(bits):
                with self.subTest(bits=bits,fields=fields):
                    raw,old=self.legacy(bits,**fields);expected=replace(self.assets,story_opening=expected_legacy(old))
                    with patch('native_purchase_store._replace_purchase_bytes') as write:loaded=self.open_store()
                    write.assert_not_called();self.assertEqual(loaded.state,expected);self.assertEqual(self.path.read_bytes(),raw)
                    loaded._commit(copy.deepcopy(loaded.state));disk=json.loads(self.path.read_bytes())
                    self.assertEqual(disk['story_opening'],expected.story_opening)
                    self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                                     {k:v for k,v in self.template.items() if k!='story_opening'})
                    with patch('native_purchase_store._replace_purchase_bytes') as write:
                        cold=self.open_store();cold._commit(copy.deepcopy(cold.state))
                    write.assert_not_called();self.assertEqual(cold.state,expected)

    def test_all_24_actual_save_failures_memory_disk_assets_unchanged_then_retry(self):
        for bits in range(24):
            fields=list(variants(bits))[-1];raw,old=self.legacy(bits,**fields);loaded=self.open_store()
            live,before=loaded.state,copy.deepcopy(loaded.state)
            with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28814 actual migration write failed')) as write:
                with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
            write.assert_called_once();self.assertIs(loaded.state,live);self.assertEqual(loaded.state,before)
            self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(self.open_store().state,before)
            loaded._commit(copy.deepcopy(live));self.assertEqual(self.open_store().state,before)

    def test_invalid_old_save_rejected_without_rewriting_file(self):
        from native_purchase_store import PurchaseError
        for bits,fields in [(-1,{}),(24,{}),(True,{}),(1.0,{}),(None,{}),
                            (0,dict(picked={'40010':1})),(2,dict(picked={'40010':0}))]:
            raw,_=self.legacy(bits,**fields)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)

class Gaibang28814SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow=opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups);flow=self.flow
        self.assertTrue(flow.fixture.root.is_relative_to(OUT));flow.start(3)
        school=main.SCHOOLS[3];flow.session.travel.story_transfer(school['transfer'],school['destination'])
        flow.send(0xd47,struct.pack('>III',10003,0,0))
        self.template=json.loads(flow.store.path.read_bytes());self.addCleanup(lambda:flow.session.close())

    def reload(self):
        from build_scene_probe import decode_scene
        from static.world_mobs.test_world_mob_runtime import Clock
        flow=self.flow;flow.session.close();flow.session=flow.fixture.session=flow.fixture.fresh()
        flow.fixture.login(flow.session);packets=flow.fixture.select(flow.session,flow.role)
        scene=decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store=flow.session.active[2].store;packets+=flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))
        self.quick=flow.session.calendar.force_quick;self.clock=Clock();self.clock.now=1700000100.
        self.enterContext(patch.object(self.quick,'clock',self.clock));self.story=self.quick.story
        self.no_accept(packets)
        return packets

    def resume(self,bits,qid=28814,**fields):
        self.flow.session.close();doc=copy.deepcopy(self.template);doc['story_opening']=progress(qid,bits,**fields)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.reload()

    def no_accept(self,packets):
        for qid in (*CHILDREN,28814):self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)

    def unchanged(self,action):
        store=self.flow.store;live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
        packets=action();self.assertIsNotNone(packets)
        self.assertIs(store.state,live);self.assertEqual(store.state,before);self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for qid in (*CHILDREN,28814):self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        return packets

    def fail_save(self,action,*,raises=False):
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28814 actual save failed')) as write:
            if raises:
                store=self.flow.store;live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
                with self.assertRaises(OSError):action()
                self.assertIs(store.state,live);self.assertEqual(store.state,before);self.assertEqual(store.path.read_bytes(),raw)
                packets=[]
            else:packets=self.unchanged(action)
            write.assert_called_once()
        return packets

    def snapshot(self,packets,child=None,counts=(),prior=0):
        packet=next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        count=struct.unpack_from('>i',packet,24)[0];offset,rows=28,{}
        for _ in range(count):
            header=struct.unpack_from('>IIiIBB8i',packet,offset);rows[header[0]]=(header[1],header[6:]);offset+=75
        self.assertEqual(rows[28814],(1002,(1,)*prior+(0,)*(8-prior)))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(901002,(*counts,*(0,)*(8-len(counts)))))
        for qid in CHILDREN[:prior]:self.assertTrue(packet[offset+qid//8]&(1<<(qid%8)))

    def child_commit(self,qid):
        flow=self.flow;before=copy.deepcopy(flow.store.state)
        self.fail_save(lambda:flow.submit(qid,-1));packets=flow.submit(qid);self.no_accept(packets)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.unchanged(lambda:flow.submit(qid,-1))
        return packets

    def herb(self,slot=40010):
        self.story.poll();self.assertEqual(self.story.gathering.quest,28846)
        self.assertEqual(len(self.story.gathering.points),43)
        return next(obj for obj in self.story.gathering.points.values() if obj.instance==slot)

    def activate(self,obj):
        import entity_protocol as wire
        return self.flow.send(wire.ACTIVATE_REQ,struct.pack('>iQQ',1,obj.actor,self.flow.role['actor_id']))

    def gather(self,obj,*,failed_write=False):
        import entity_protocol as wire
        flow=self.flow
        with flow.area_sample(obj.x,obj.y,obj.z):
            self.story.poll()
            self.assertIn(wire.build_collect_phase(900202,flow.store.actor,obj.actor,2,3000),self.activate(obj))
            self.clock.now+=2.99;self.unchanged(self.story.poll);self.clock.now+=.02
            if failed_write:self.fail_save(self.story.poll,raises=True)
            before=flow.store.state.story_opening['bits'];done=self.story.poll()
            self.assertIn(wire.build_activate_notify(obj.actor,flow.store.actor,0),done)
            self.assertIn(q.build_events([(1,(28846,0,before+1,None))]),done)
            self.assertEqual(flow.store.state.story_opening['bits'],before+1)
            self.assertIn(str(obj.instance),flow.store.state.story_opening['picked'])

    def parent_commit(self):
        flow=self.flow;before=copy.deepcopy(flow.store.state);expected=copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.role,20)
        self.fail_save(lambda:flow.submit(28814,-1));packets=flow.submit(28814)
        self.assertEqual(flow.store.state.story_opening['quest'],28874)
        self.assertEqual(packets.count(q.build_result(q.ACCEPT_RSP,28815,0)),1)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+20)
        self.assertEqual(flow.store.state.actor_experience,expected.actor_experience)
        for attr in ('items','equipped'):self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(len(main.reward_tokens(flow.store.state.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(28814,-1));saved=copy.deepcopy(flow.store.state)
        self.reload();self.assertEqual(flow.store.state,saved);self.unchanged(lambda:flow.submit(28814,-1))

    def test_predecessor_checkpoint_three_children_five_timed_herbs_and_parent_reward_once(self):
        import entity_protocol as wire
        flow=self.flow;self.resume(3071,28813)  # 合法临时前置完成检查点；非新角色fresh chain。
        self.assertEqual(main.SCHOOL_RADICES[28813],(2,6,16,16))
        entered=flow.submit(28813);self.no_accept(entered);self.snapshot(entered,28845,(0,))
        for qid in (28845,28846,28847,28814):self.unchanged(lambda qid=qid:flow.submit(qid,-1))
        self.unchanged(lambda:flow.talk(28845,2,14))
        self.unchanged(lambda:flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',28845,flow.session.npcs.points['15']['actor'],0)))
        self.fail_save(lambda:flow.talk(28845,0,14))
        self.assertIn(q.build_events([(1,(28845,0,1,None))]),flow.talk(28845,0,14))
        self.unchanged(lambda:flow.talk(28845,0,14));self.snapshot(self.child_commit(28845),28846,(0,),1)
        herb=self.herb()
        self.unchanged(lambda:flow.submit(28846,-1))
        self.unchanged(lambda:flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',28847,flow.session.npcs.points['14']['actor'],2)))
        self.gather(herb,failed_write=True)
        saved=copy.deepcopy(flow.store.state);self.snapshot(self.reload(),28846,(1,),1)
        self.assertEqual(flow.store.state,saved);herb=self.herb()
        for number in range(2,6):
            self.clock.now=(flow.store.state.story_opening['picked']['40010']-1)/1000
            with flow.area_sample(herb.x,herb.y,herb.z):
                self.story.poll();self.unchanged(lambda:self.activate(herb))
                self.clock.now+=.002;self.story.poll()
            self.gather(herb)
            self.assertEqual(flow.store.state.story_opening['bits'],number)
        with flow.area_sample(herb.x,herb.y,herb.z):self.unchanged(lambda:self.activate(herb))
        self.snapshot(self.child_commit(28846),28847,(0,),2);self.assertNotIn('picked',flow.store.state.story_opening)
        self.unchanged(lambda:flow.talk(28847,0,14));self.unchanged(lambda:flow.submit(28814,-1))
        self.fail_save(lambda:flow.talk(28847,2,14))
        self.assertIn(q.build_events([(1,(28847,0,1,None))]),flow.talk(28847,2,14))
        self.snapshot(self.child_commit(28847),prior=3);self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.parent_commit()

    def test_native_200_distance_3d_layer_and_timed_cancel_do_not_credit(self):
        import entity_protocol as wire
        flow=self.flow;self.resume(1,picked={});herb=self.herb();actor=flow.store.actor
        self.assertEqual(self.story.gathering.collect_distance,200)
        for dx,dz,layer in ((200.01,0,0),(0,200.01,0),(0,0,1)):
            with flow.area_sample(herb.x+dx,herb.y,herb.z+dz,layer):
                self.story.poll()
                self.assertIn(wire.build_activate_notify(herb.actor,actor,-1),self.unchanged(lambda:self.activate(herb)))
        for dx,dz in ((200,0),(0,200)):
            with flow.area_sample(herb.x+dx,herb.y,herb.z+dz):
                self.story.poll()
                self.assertIn(wire.build_collect_phase(900202,actor,herb.actor,2,3000),self.unchanged(lambda:self.activate(herb)))
            with flow.area_sample(herb.x+200.01,herb.y,herb.z):
                self.clock.now+=3.01
                self.assertIn(wire.build_collect_phase(900202,actor,herb.actor,0x200),self.unchanged(self.story.poll))
        self.assertEqual(flow.store.state.story_opening['bits'],0)
        self.gather(herb);self.assertEqual(flow.store.state.story_opening['bits'],1)

    def test_legacy_future_gather_send_and_cooldown_consumed_only_after_successful_child_commits(self):
        flow=self.flow;stamp={str(slot):1700000200000+i for i,slot in enumerate(SLOTS[:5])}
        self.snapshot(self.resume(22,picked=stamp),28845,(0,))
        self.assertEqual((flow.store.state.story_opening[CARRY],flow.store.state.story_opening[PICKED]),(11,stamp))
        self.assertIn(q.build_events([(1,(28845,0,1,None))]),flow.talk(28845,0,14))
        self.fail_save(lambda:flow.submit(28845,-1));saved=copy.deepcopy(flow.store.state)
        self.snapshot(self.reload(),28845,(1,));self.assertEqual(flow.store.state,saved)
        self.snapshot(self.child_commit(28845),28846,(5,),1)
        row=flow.store.state.story_opening;self.assertEqual((row[CARRY],row['picked']),(1,stamp));self.assertNotIn(PICKED,row)
        self.reload();self.assertEqual(flow.store.state.story_opening['picked'],stamp)
        self.snapshot(self.child_commit(28846),28847,(1,),2)
        row=flow.store.state.story_opening;self.assertNotIn(CARRY,row);self.assertNotIn('picked',row)
        self.snapshot(self.child_commit(28847),prior=3);self.parent_commit()

    def test_legacy_partial_gather_future_send_and_fully_complete_parent_cold_no_accept(self):
        flow=self.flow;stamp={'40004':1700000200000,'40005':1700000200001}
        self.snapshot(self.resume(17,picked=stamp),28846,(2,),1)
        self.assertEqual(flow.store.state.story_opening[CARRY],1);self.assertEqual(flow.store.state.story_opening['picked'],stamp)
        self.unchanged(lambda:flow.submit(28846,-1));herb=self.herb()
        for number in range(3,6):
            self.gather(herb)
            if number<5:self.clock.now=flow.store.state.story_opening['picked']['40010']/1000+.001
        self.snapshot(self.child_commit(28846),28847,(1,),2);self.snapshot(self.child_commit(28847),prior=3)
        before=copy.deepcopy(flow.store.state)
        self.snapshot(self.resume(23,picked=stamp),prior=3);self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.assertNotIn('picked',flow.store.state.story_opening)
        for attr in ('items','equipped','wallets','actor_experience'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.snapshot(self.reload(),prior=3)
        for child in CHILDREN:self.unchanged(lambda child=child:flow.submit(child,-1))
        self.parent_commit()

if __name__=='__main__':unittest.main()
