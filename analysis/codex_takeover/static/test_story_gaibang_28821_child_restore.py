"""28821四子、32旧计数及淘淘/茶炉正式隔离验证；检查点非fresh chain。"""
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

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/story_gaibang_28821_child_restore'
CHILDREN=(28891,28892,28848,28849)
CARRY='gaibang_28821_carry'
PICKED='gaibang_28821_picked'
REPORT='gaibang_28821_reported'
BAIT=10501032

def progress(qid,bits=0,**fields):
    path=main.SCHOOL_PATHS[3]
    return dict(quest=qid,bits=bits,since=1700000000,
        receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)

def variants(bits):
    yield {}
    yield dict(picked={})
    if bits&8:yield dict(picked={'40025':1700000000123})

def expected_legacy(old):
    bits=old['bits']
    if not bits&1:child,done,tail=28891,0,bits>>1
    elif not bits&2:child,done,tail=28892,0,bits>>2
    elif bits&12!=12:child,done,tail=28848,(bits>>2)&3,bits>>4
    elif not bits&16:child,done,tail=28849,0,0
    else:
        row=dict(old,bits=0,**{REPORT:True});row.pop('picked',None)
        return row
    row=dict(old,quest=child,bits=done)
    if tail:row[CARRY]=tail
    if child in (28891,28892) and 'picked' in row:row[PICKED]=row.pop('picked')
    if child==28849:row.pop('picked',None)
    return row

class Gaibang28821SourceTests(unittest.TestCase):
    def test_ten_original_spans_four_children_original_targets_events_reward_and_native_area(self):
        e=json.loads((OUT/'source_evidence.json').read_text('utf8'));nodes={}
        self.assertEqual(len(e['verified_exact_byte_ranges']),10)
        with Path(e['table']).open('rb') as f:
            for span in e['verified_exact_byte_ranges']:
                f.seek(span['offset']);raw=f.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']]=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
        p=nodes['parent',28821]
        self.assertEqual(main.STAGES.get(28821),CHILDREN)
        self.assertEqual([int(n.attrib['v']) for n in p.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[28820])
        self.assertEqual(p.attrib['commitEvent'],'SetPlotStatus(241,1) ')
        self.assertEqual([p.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent','q_commitEvent')],['']*5)
        for child,indices in zip(CHILDREN,([0],[1],[2,3],[4])):
            n=nodes['child',child]
            self.assertEqual([int(v.attrib['v']) for v in n.findall('vecRequestIndex/vecRequestIndex')],indices)
            self.assertEqual([n.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')],['']*4)
            self.assertEqual(main.SCHOOLS[3]['stages'][str(child)],e['candidate_stages'][str(child)])
            self.assertEqual((main.GROUPS[child],main.SCHOOL_MAPS[child]),(901003,10003))
            for t in main.SCHOOL_TARGETS[child]:
                n=nodes['request',t['index']].attrib
                self.assertEqual((t['kind'],t['target'],t['second']),(n['enumGoal'],int(n['dwGoalParam1']),int(n['nGoalParam2'])))
                self.assertEqual((n['finishEvent'],n['q_finishEvent']),('',''))
            for registry in (main.PAID,main.REWARDS,main.BY_QUEST,main.EVENT_END):self.assertNotIn(child,registry)
            self.assertEqual(main.acceptance_presentations(child),[])
        self.assertEqual(main.SCHOOL_TARGETS[28821],[])
        self.assertEqual([main.SCHOOL_RADICES[c] for c in CHILDREN],[(2,),(2,),(2,2),(2,)])
        self.assertEqual(main.REWARDS[28821],dict(silver=30,experience=45,exp_max_level=30,goods=[]))
        self.assertEqual([int(p.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[30,45,30])
        self.assertFalse([n for n in p.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])])
        self.assertEqual([t.get('after') for t in main.SCHOOL_TARGETS[28848]],[None,[0]])
        self.assertEqual([t.get('after') for child in (28891,28892,28849) for t in main.SCHOOL_TARGETS[child]],[None,None,None])
        self.assertIn(28848,main.PICKING_QUESTS);self.assertNotIn(28821,main.PICKING_QUESTS)
        area=e['area_source'];raw=Path(area['path']).read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),area['sha256'])
        native=next(n.attrib for n in ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')).findall('m_vecArea/m_vecArea') if n.attrib['AreaID']=='80005')
        self.assertEqual(native,area['attributes'])
        self.assertEqual(main.SCHOOL_TARGETS[28891][0]['region'],dict(shape='AREA_SHAPE_CIRCLE',x=127907,y=91662,radius=int(float(native['LRange']))))
        self.assertEqual((native['InstanceID'],native['AlignedLayer']),('300005','0'))

    def test_all_32_states_80_metadata_variants_preserve_future_facts_and_cold_idempotence(self):
        seen=0
        for bits in range(32):
            for fields in variants(bits):
                old=progress(28821,bits,**fields);before=copy.deepcopy(old);row=main.restore_saved_story(old)
                self.assertEqual(row,expected_legacy(old),bits);self.assertEqual(old,before);main.validate(row)
                self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
                self.assertEqual((row['since'],row['receipt']),(old['since'],old['receipt']))
                qid=row['quest']
                recovered={28891:lambda:row['bits']+2*row.get(CARRY,0),28892:lambda:1+2*row['bits']+4*row.get(CARRY,0),
                    28848:lambda:3+4*row['bits']+16*row.get(CARRY,0),28849:lambda:15+16*row['bits'],28821:lambda:31}[qid]()
                self.assertEqual(recovered,bits)
                held,done=main.rows(row,1,row['since']);prior=(*CHILDREN,28821).index(qid)
                self.assertEqual(next(r for r in held if r.quest_id==28821).counters,(1,)*prior+(0,)*(8-prior))
                self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]));seen+=1
        self.assertEqual(seen,80)

    def test_invalid_counts_carry_picked_and_report_rejected(self):
        for bits in (-1,32,True,False,1.0,'1',None):
            row=progress(28821,bits);self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for bits,picked in ((0,{'40025':1}),(8,{'40025':0}),(8,{'40025':True}),(8,{'wrong':1}),(8,None),(8,[])):
            row=progress(28821,bits,picked=picked);self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for owner in (28820,*CHILDREN,28821,28822):
            for carry in (-1,0,1,2,7,8,15,16,True,False,1.0,'1',None):
                row=progress(owner,**{CARRY:carry})
                if owner in (28891,28892,28848) and type(carry) is int and 0<carry<{28891:16,28892:8,28848:2}[owner]:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        for row in (progress(28891,**{PICKED:{'40025':1}}),progress(28892,**{CARRY:1,PICKED:{'40025':1}}),
                    progress(28848,**{PICKED:{}}),progress(28849,**{CARRY:1}),progress(28848,**{REPORT:True}),
                    progress(28821,**{REPORT:False}),progress(28821,1,**{REPORT:True})):
            with self.assertRaises(ValueError):main.validate(row)

    def test_exact_scoped_delta_eol_and_prior_frozen_materials_unchanged(self):
        e=json.loads((OUT/'source_evidence.json').read_text('utf8'))
        for name,edits in json.loads((OUT/'code_edits.json').read_text('utf8')).items():
            text=(OUT/'baseline'/name).read_text('utf8')
            for edit in edits:
                self.assertEqual(text.count(edit['old_text']),1);text=text.replace(edit['old_text'],edit['new_text'],1)
            self.assertEqual(text,(OUT/'candidate'/name).read_text('utf8'))
        a=json.loads((OUT/'baseline/static/story_school_openings.json').read_bytes());b=json.loads((OUT/'candidate/static/story_school_openings.json').read_bytes())
        b['3']['stages']['28821']=a['3']['stages']['28821']
        for child in CHILDREN:b['3']['stages'].pop(str(child))
        self.assertEqual(a,b)
        for name in e['baseline_sha256']:
            a=(OUT/'baseline'/name).read_bytes();b=(OUT/'candidate'/name).read_bytes()
            self.assertEqual(b.count(b'\r\n'),b.count(b'\n') if b'\r\n' in a else 0)
        for path,digest in e['frozen_prior_sha256'].items():self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest,path)

class Gaibang28821StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp=tempfile.TemporaryDirectory(dir=OUT);self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'purchase.json';self.store_type=PurchaseStore
        self.policies={100:ItemPolicy('normal',10)}
        store=self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state=copy.deepcopy(store.state);state.story_opening=main.restore_saved_story(progress(28821))
        state.travel['location']=dict(main.SCHOOLS[3]['destination']);state.travel['history']['b'*64]='complete'
        store._commit(state);store=self.open_store();store._commit(copy.deepcopy(store.state))
        self.template=json.loads(self.path.read_bytes());self.assets=copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,initial_wallets=dict(coin=123,bound_silver=25),
            wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy(self,bits,**fields):
        doc=copy.deepcopy(self.template);doc['story_opening']=progress(28821,bits,**fields)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes(),doc['story_opening']

    def test_80_cold_variants_no_write_complete_asset_equality_and_idempotent_persist(self):
        for bits in range(32):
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

    def test_all_32_actual_save_failures_memory_disk_assets_unchanged_then_retry(self):
        for bits in range(32):
            fields=list(variants(bits))[-1];raw,old=self.legacy(bits,**fields);loaded=self.open_store()
            live,before=loaded.state,copy.deepcopy(loaded.state)
            with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28821 actual migration write failed')) as write:
                with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
            write.assert_called_once();self.assertIs(loaded.state,live);self.assertEqual(loaded.state,before)
            self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(self.open_store().state,before)
            loaded._commit(copy.deepcopy(live));self.assertEqual(self.open_store().state,before)

    def test_invalid_old_save_rejected_without_rewriting_file(self):
        from native_purchase_store import PurchaseError
        for bits,fields in [(-1,{}),(32,{}),(True,{}),(1.0,{}),(None,{}),
                            (0,dict(picked={'40025':1})),(8,dict(picked={'40025':0}))]:
            raw,_=self.legacy(bits,**fields)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)


class Gaibang28821SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow=opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups);flow=self.flow
        self.assertTrue(flow.fixture.root.is_relative_to(OUT))
        from native_dungeon_runtime import MAPS,POLICY
        (flow.fixture.root/'offline_dungeon_rules.json').write_text(
            json.dumps(dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))),encoding='utf8')
        flow.session.close();flow.session=flow.fixture.session=flow.fixture.fresh()
        flow.fixture.login(flow.session);flow.start(3)
        school=main.SCHOOLS[3];flow.session.travel.story_transfer(school['transfer'],school['destination'])
        flow.send(0xd47,struct.pack('>III',10003,0,0))
        self.template=json.loads(flow.store.path.read_bytes())
        from native_purchase_store import Offer
        seeded=copy.deepcopy(flow.store.state)
        flow.store._deliver(seeded,Offer('fixture.28821',BAIT,1,'points',0,1),1)
        flow.store._commit(seeded)
        self.with_bait=json.loads(flow.store.path.read_bytes())
        self.addCleanup(lambda:flow.session.close())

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

    def resume(self,bits,qid=28821,*,with_bait=False,**fields):
        self.flow.session.close();doc=copy.deepcopy(self.with_bait if with_bait else self.template);doc['story_opening']=progress(qid,bits,**fields)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.reload()

    def no_accept(self,packets):
        for qid in (*CHILDREN,28821):self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)

    def unchanged(self,action):
        store=self.flow.store;live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
        packets=action();self.assertIsNotNone(packets)
        self.assertIs(store.state,live);self.assertEqual(store.state,before);self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for qid in (*CHILDREN,28821):self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        return packets

    def fail_save(self,action,*,raises=False):
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28821 actual save failed')) as write:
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
        self.assertEqual(rows[28821],(1003,(1,)*prior+(0,)*(8-prior)))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(901003,(*counts,*(0,)*(8-len(counts)))))
        for qid in CHILDREN[:prior]:self.assertTrue(packet[offset+qid//8]&(1<<(qid%8)))

    def child_commit(self,qid):
        flow=self.flow;before=copy.deepcopy(flow.store.state)
        self.fail_save(lambda:flow.submit(qid,-1));packets=flow.submit(qid);self.no_accept(packets)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.unchanged(lambda:flow.submit(qid,-1))
        return packets

    def area(self,dx=0,layer=0):
        with self.flow.area_sample(127907+dx,91662,6467,layer):return self.story.poll()

    def bait_count(self):return sum(i.count for i in self.flow.store.state.items if i.template_id==BAIT)

    def choose(self,npc):return self.flow.send(0x151a,struct.pack('>QiI',npc,1011709807,0))

    def get_bait(self,*,failed_write=False):
        from npc_protocol import build_npc_function_response
        flow=self.flow;before=copy.deepcopy(flow.store.state);owner=before.story_opening['quest']
        self.assertTrue(flow.session.instances.gameplay)
        npc=flow.meet(220,(1011709807,))
        if failed_write:self.fail_save(lambda:self.choose(npc),raises=True)
        packets=self.choose(npc)
        self.assertIn(build_npc_function_response(npc,1011709807,error=0),packets)
        self.assertEqual(self.bait_count(),1)
        if owner==28848:self.assertIn(q.build_events([(1,(28848,0,1,None))]),packets)
        else:self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        self.assertEqual(flow.store.state.story_opening['quest'],owner)
        for attr in ('wallets','actor_experience','equipped'):self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        npc=flow.meet(220,() if owner==28848 else (1011709807,))
        self.assertIn(build_npc_function_response(npc,1011709807,error=-1),self.unchanged(lambda:self.choose(npc)))
        return packets

    def lose_bait(self):
        flow=self.flow;state=copy.deepcopy(flow.store.state)
        flow.store._consume_exchange_items(state,BAIT,1);flow.store._commit(state);flow.session.active[2]._restore()
        self.assertEqual(self.bait_count(),0)

    def stove(self):
        self.story.poll();self.assertEqual(self.story.gathering.quest,28848)
        stove,=self.story.gathering.points.values();self.assertEqual(stove.instance,40025)
        return stove

    def activate(self,obj):
        import entity_protocol as wire
        return self.flow.send(wire.ACTIVATE_REQ,struct.pack('>iQQ',1,obj.actor,self.flow.store.actor))

    def tea(self,obj,*,failed_write=False):
        import entity_protocol as wire
        flow=self.flow
        with flow.area_sample(obj.x,obj.y,obj.z):
            self.story.poll()
            self.assertIn(wire.build_collect_phase(900202,flow.store.actor,obj.actor,2,3000),self.activate(obj))
            self.clock.now+=2.99;self.unchanged(self.story.poll);self.clock.now+=.02
            if failed_write:self.fail_save(self.story.poll,raises=True)
            done=self.story.poll()
            self.assertIn(wire.build_activate_notify(obj.actor,flow.store.actor,0),done)
            self.assertIn(q.build_events([(1,(28848,1,1,None))]),done)
        self.assertEqual(flow.store.state.story_opening['bits'],3)
        self.assertIn('40025',flow.store.state.story_opening['picked'])

    def parent_commit(self):
        flow=self.flow;before=copy.deepcopy(flow.store.state);expected=copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.role,45)
        flow.store._consume_exchange_items(expected,BAIT,1)
        self.fail_save(lambda:flow.submit(28821,-1));packets=flow.submit(28821);self.no_accept(packets)
        self.assertEqual(flow.store.state.story_opening['quest'],28822);self.assertEqual(self.bait_count(),0)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+30)
        self.assertEqual(flow.store.state.actor_experience,expected.actor_experience)
        self.assertEqual(flow.store.state.items,expected.items);self.assertEqual(flow.store.state.equipped,before.equipped)
        self.assertEqual(len(main.reward_tokens(flow.store.state.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(28821,-1));saved=copy.deepcopy(flow.store.state)
        self.reload();self.assertEqual(flow.store.state,saved);self.unchanged(lambda:flow.submit(28821,-1))

    def test_predecessor_checkpoint_four_children_real_bait_timed_tea_loss_refill_and_parent_once(self):
        import entity_protocol as wire
        flow=self.flow
        self.resume(0,28820,gaibang_28820_reported=True)  # 合法临时前置完成检查点，不是fresh chain。
        entered=flow.submit(28820);self.no_accept(entered);self.snapshot(entered,28891,(0,))
        for child in (*CHILDREN,28821):self.unchanged(lambda child=child:flow.submit(child,-1))
        self.unchanged(lambda:self.choose(flow.session.npcs.points['220']['actor']))
        self.unchanged(lambda:flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',28892,flow.session.npcs.points['19']['actor'],1)))
        self.assertIn(q.build_events([(1,(28891,0,1,None))]),self.area())
        self.snapshot(self.child_commit(28891),28892,(0,),1)
        self.fail_save(lambda:flow.talk(28892,1,19))
        self.assertIn(q.build_events([(1,(28892,0,1,None))]),flow.talk(28892,1,19))
        self.snapshot(self.child_commit(28892),28848,(0,0),2);stove=self.stove()
        with flow.area_sample(stove.x,stove.y,stove.z):
            self.story.poll();self.assertIn(wire.build_activate_notify(stove.actor,flow.store.actor,-1),self.unchanged(lambda:self.activate(stove)))
        self.unchanged(lambda:flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',28849,flow.session.npcs.points['19']['actor'],4)))
        self.get_bait(failed_write=True);self.assertEqual(flow.store.state.story_opening['bits'],1)
        self.snapshot(self.reload(),28848,(1,0),2);self.tea(self.stove(),failed_write=True)
        self.lose_bait();flow.submit(28848,-1)  # 旧计数尚为3，也必须检查真实背包。
        self.assertEqual(flow.store.state.story_opening['quest'],28848)
        self.story.poll();self.assertEqual(flow.store.state.story_opening['bits'],2)
        self.assertIn('40025',flow.store.state.story_opening['picked'])
        self.get_bait();self.assertEqual(flow.store.state.story_opening['bits'],3)
        self.snapshot(self.child_commit(28848),28849,(0,),3);self.assertEqual(self.bait_count(),1)
        self.assertNotIn('picked',flow.store.state.story_opening)
        self.unchanged(lambda:flow.talk(28849,1,19));self.fail_save(lambda:flow.talk(28849,4,19))
        self.assertIn(q.build_events([(1,(28849,0,1,None))]),flow.talk(28849,4,19))
        self.snapshot(self.child_commit(28849),prior=4);self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.parent_commit()

    def test_original_native_area_map_layer_strict_float32_radius_and_stove_distance(self):
        import entity_protocol as wire
        flow=self.flow;self.resume(0)
        for dx,layer in ((5560,0),(5560.25,0),(0,1)):self.unchanged(lambda dx=dx,layer=layer:self.area(dx,layer))
        with patch.object(flow.session.npcs,'map_id',10010):self.unchanged(self.area)
        self.fail_save(lambda:self.area(5559.75),raises=True)
        self.assertIn(q.build_events([(1,(28891,0,1,None))]),self.area(5559.75));self.unchanged(self.area)
        self.resume(7,with_bait=True);stove=self.stove()
        for dx,layer in ((200.01,0),(0,1)):
            with flow.area_sample(stove.x+dx,stove.y,stove.z,layer):
                self.story.poll();self.assertIn(wire.build_activate_notify(stove.actor,flow.store.actor,-1),self.unchanged(lambda:self.activate(stove)))
        with flow.area_sample(stove.x+200,stove.y,stove.z):
            self.story.poll();self.assertIn(wire.build_collect_phase(900202,flow.store.actor,stove.actor,2,3000),self.unchanged(lambda:self.activate(stove)))
        with flow.area_sample(stove.x+200.01,stove.y,stove.z):
            self.clock.now+=3.01
            self.assertIn(wire.build_collect_phase(900202,flow.store.actor,stove.actor,0x200),self.unchanged(self.story.poll))
        self.assertEqual(flow.store.state.story_opening['bits'],1)

    def test_future_talk_bait_tea_reply_and_picked_survive_failed_commits_and_cold_rebuild(self):
        flow=self.flow;stamp={'40025':1700000000123}
        self.snapshot(self.resume(30,with_bait=True,picked=stamp),28891,(0,))
        self.assertEqual((flow.store.state.story_opening[CARRY],flow.store.state.story_opening[PICKED]),(15,stamp))
        self.area();self.fail_save(lambda:flow.submit(28891,-1));saved=copy.deepcopy(flow.store.state)
        self.snapshot(self.reload(),28891,(1,));self.assertEqual(flow.store.state,saved)
        self.snapshot(self.child_commit(28891),28892,(1,),1)
        row=flow.store.state.story_opening;self.assertEqual((row[CARRY],row[PICKED]),(7,stamp))
        self.snapshot(self.child_commit(28892),28848,(1,1),2)
        row=flow.store.state.story_opening;self.assertEqual((row[CARRY],row['picked']),(1,stamp));self.assertNotIn(PICKED,row)
        self.snapshot(self.reload(),28848,(1,1),2)
        self.snapshot(self.child_commit(28848),28849,(1,),3)
        self.assertNotIn(CARRY,flow.store.state.story_opening);self.assertNotIn('picked',flow.store.state.story_opening)
        self.snapshot(self.child_commit(28849),prior=4);self.parent_commit()

    def test_legacy_tea_and_future_reply_need_actual_bait_without_repeating_tea_or_reply(self):
        flow=self.flow;stamp={'40025':1700000000123}
        self.snapshot(self.resume(27,picked=stamp),28848,(0,1),2)
        self.unchanged(lambda:flow.submit(28848,-1));self.get_bait()
        self.assertEqual(flow.store.state.story_opening['bits'],3)
        self.snapshot(self.child_commit(28848),28849,(1,),3)
        self.snapshot(self.child_commit(28849),prior=4);self.parent_commit()

    def test_last_child_and_fully_done_parent_can_refill_without_accept_or_target_replay(self):
        flow=self.flow
        self.snapshot(self.resume(15,with_bait=True),28849,(0,),3)
        self.assertIn(q.build_events([(1,(28849,0,1,None))]),flow.talk(28849,4,19))
        self.lose_bait();self.get_bait();self.assertEqual(flow.store.state.story_opening['bits'],1)
        self.snapshot(self.child_commit(28849),prior=4)
        self.snapshot(self.resume(31,picked={'40025':1700000000123}),prior=4)
        self.assertNotIn('picked',flow.store.state.story_opening);self.assertEqual(self.bait_count(),0)
        self.snapshot(self.reload(),prior=4)
        for child in CHILDREN:self.unchanged(lambda child=child:flow.submit(child,-1))
        self.unchanged(lambda:flow.submit(28821,-1));self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.get_bait();self.assertIs(flow.store.state.story_opening[REPORT],True);self.parent_commit()

if __name__=='__main__':unittest.main()

