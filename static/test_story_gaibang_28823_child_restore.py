"""28823原两子、四种旧状态、隔离Store和正式Session检查点续链。"""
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
OUT = ROOT/'tmp/story_gaibang_28823_child_restore'
CHILDREN = (29983,28894)
CARRY = 'gaibang_28894_legacy_done'
REPORT = 'gaibang_28823_reported'

def progress(qid,bits=0,**fields):
    path=main.SCHOOL_PATHS[3]
    return dict(quest=qid,bits=bits,since=1700000000,receipt=[
        f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)

def expected(old):
    bits=old['bits']
    if bits==3:return dict(old,bits=0,**{REPORT:True})
    row=dict(old,quest=28894 if bits==1 else 29983,bits=0)
    if bits==2:row[CARRY]=True
    return row

class Gaibang28823SourceTests(unittest.TestCase):
    def test_five_exact_original_ranges_child_order_events_and_reward(self):
        evidence=json.loads((OUT/'source_evidence.json').read_text('utf8'))
        self.assertEqual(len(evidence['verified_exact_byte_ranges']),5)
        nodes={}
        with Path(evidence['table']).open('rb') as stream:
            for span in evidence['verified_exact_byte_ranges']:
                stream.seek(span['offset']);raw=stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']]=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_28823.bin').read_bytes())
        parent=nodes['parent',28823]
        self.assertEqual(main.STAGES.get(28823),CHILDREN)
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[28822])
        self.assertIn('voice_gaibangrenwu_a-09',parent.attrib['acceptEvent'])
        self.assertEqual(parent.attrib['commitEvent'],'SetPlotStatus(244,1)')
        self.assertEqual(main.acceptance_presentations(29983),[q.build_result(q.ACCEPT_RSP,28823,0)])
        for qid in (28894,28823):self.assertEqual(main.acceptance_presentations(qid),[])
        for index,child in enumerate(CHILDREN):
            node=nodes['child',child]
            self.assertEqual([int(n.attrib['v']) for n in node.findall('vecRequestIndex/vecRequestIndex')],[index])
            self.assertEqual([node.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')],['']*4)
            target,=main.SCHOOL_TARGETS[child]
            original=nodes['request',index].attrib
            self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                (index,original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
            self.assertNotIn('after',target)
            self.assertEqual((main.GROUPS[child],main.SCHOOL_MAPS[child]),(901003,10003))
            for registry in (main.PAID,main.REWARDS,main.BY_QUEST,main.EVENT_END):self.assertNotIn(child,registry)
        self.assertEqual(main.REWARDS[28823],dict(silver=20,experience=20,exp_max_level=30,
            goods=[dict(career=None,kind='equip',id=6009023,count=1,bound=True)]))
        goods=[n.attrib for n in parent.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])]
        self.assertEqual([(r['dwItemReward'],r['nItemRewardCount'],r['bBinding']) for r in goods],[('6009023','1','true')])

    def test_all_four_legacy_states_are_pure_lossless_idempotent_and_keep_snapshot_masks(self):
        for bits in range(4):
            old=progress(28823,bits);before=copy.deepcopy(old)
            row=main.restore_saved_story(old)
            self.assertEqual(row,expected(old));self.assertEqual(old,before)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
            self.assertEqual((row['since'],row['receipt']),(old['since'],old['receipt']))
            held,done=main.rows(row,1,row['since'])
            prior=(29983,28894,28823).index(row['quest'])
            self.assertEqual(next(r for r in held if r.quest_id==28823).counters,(1,)*prior+(0,)*(8-prior))
            self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
            for entry in held:self.assertEqual((entry.accept_time,entry.accept_stamp),(old['since'],old['since']))
            recovered=2*int(row.get(CARRY,False)) if row['quest']==29983 else 1 if row['quest']==28894 else 3
            self.assertEqual(recovered,bits)

    def test_invalid_old_states_and_reserved_fields_are_not_normalized(self):
        for bits in (-1,4,True,False,1.0,'1',None):
            row=progress(28823,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for qid in (28822,29983,28894,28823,28824):
            for value in (True,False,1,0,None,'1'):
                row=progress(qid,**{CARRY:value})
                if qid==29983 and value is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        for row in (progress(28823,**{REPORT:False}),progress(28823,1,**{REPORT:True}),
                    progress(28894,**{REPORT:True}),progress(28823,2,**{CARRY:True})):
            with self.assertRaises(ValueError):main.validate(row)

    def test_original_area_geometry_retained_and_frozen_delta_changes_only_this_parent(self):
        evidence=json.loads((OUT/'source_evidence.json').read_text('utf8'))
        area=evidence['area_source']
        self.assertEqual(hashlib.sha256(Path(area['path']).read_bytes()).hexdigest(),area['sha256'])
        target,=main.SCHOOL_TARGETS[29983]
        raw=area['attributes']
        self.assertEqual(target['region'],dict(shape=raw['AreaType'],x=int(raw['PosX']),y=int(raw['PosY']),radius=int(float(raw['LRange']))))
        self.assertEqual(target['layer'],int(raw['AlignedLayer']))
        old=ast.parse((OUT/'baseline/story_opening.py').read_text('utf8'))
        new=ast.parse((OUT/'candidate/story_opening.py').read_text('utf8'))
        for node in new.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHAPTER_REPORT_FIELDS' for t in node.targets):
                i=next(i for i,k in enumerate(node.value.keys) if k.value==28823)
                node.value.keys.pop(i);node.value.values.pop(i)
            if isinstance(node,ast.FunctionDef) and node.name=='restore_saved_story':
                node.body.pop(next(i for i,n in enumerate(node.body) if isinstance(n,ast.If) and REPORT in ast.unparse(n.test)))
            if isinstance(node,ast.FunctionDef) and node.name=='validate':
                node.body=[n for n in node.body if not (isinstance(n,ast.If) and CARRY in ast.unparse(n.test))]
            if isinstance(node,ast.ClassDef) and node.name=='StoryOpening':
                method=next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='handle')
                for parent in ast.walk(method):
                    for key,value in ast.iter_fields(parent):
                        if isinstance(value,list):setattr(parent,key,[n for n in value if not
                            (isinstance(n,ast.If) and CARRY in ast.unparse(n.test))])
        self.assertEqual(ast.dump(new,include_attributes=False),ast.dump(old,include_attributes=False))
        a=json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        b=json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        b['3']['stages']['28823']=a['3']['stages']['28823']
        for child in CHILDREN:b['3']['stages'].pop(str(child))
        self.assertEqual(a,b)
        for name in ('story_opening.py','static/story_school_openings.json'):
            baseline=(OUT/'baseline'/name).read_bytes();candidate=(OUT/'candidate'/name).read_bytes()
            self.assertEqual(candidate.count(b'\r\n'),candidate.count(b'\n') if b'\r\n' in baseline else 0)
        for qid,children in ((28811,(28871,28872,28873)),(28815,(28874,28875)),(28820,(10198,))):
            self.assertEqual(main.STAGES[qid],children)
        for qid in (28824,28830):
            row=progress(qid)
            self.assertEqual(main.restore_saved_story(row),row)
            self.assertTrue({28823,*CHILDREN}<=main.rows(row,1,row['since'])[1])

class Gaibang28823StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp=tempfile.TemporaryDirectory(dir=OUT);self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'purchase.json';self.store_type=PurchaseStore
        self.policies={100:ItemPolicy('normal',10)}
        store=self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state=copy.deepcopy(store.state);state.story_opening=progress(29983)
        state.travel['location']=dict(main.SCHOOLS[3]['destination'])
        state.travel['history']['b'*64]='complete';store._commit(state)
        store=self.open_store();store._commit(copy.deepcopy(store.state))
        self.template=json.loads(self.path.read_bytes());self.assets=copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,initial_wallets=dict(coin=123,bound_silver=25),
            wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy(self,bits):
        doc=copy.deepcopy(self.template);doc['story_opening']=progress(28823,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes(),doc['story_opening']

    def test_all_four_cold_states_do_not_write_and_persist_idempotently_with_all_assets_equal(self):
        for bits in range(4):
            raw,old=self.legacy(bits);wanted=replace(self.assets,story_opening=expected(old))
            with patch('native_purchase_store._replace_purchase_bytes') as write:loaded=self.open_store()
            write.assert_not_called();self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(loaded.state,wanted)
            loaded._commit(copy.deepcopy(loaded.state))
            disk=json.loads(self.path.read_bytes())
            self.assertEqual(disk['story_opening'],wanted.story_opening)
            self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                             {k:v for k,v in self.template.items() if k!='story_opening'})
            with patch('native_purchase_store._replace_purchase_bytes') as write:
                cold=self.open_store();cold._commit(copy.deepcopy(cold.state))
            write.assert_not_called();self.assertEqual(cold.state,wanted)

    def test_four_actual_replace_failures_rollback_memory_disk_assets_then_retry(self):
        for bits in range(4):
            raw,_=self.legacy(bits);loaded=self.open_store();live,before=loaded.state,copy.deepcopy(loaded.state)
            with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28823 migration failed')) as write:
                with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
            write.assert_called_once();self.assertIs(loaded.state,live);self.assertEqual(loaded.state,before)
            self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(self.open_store().state,before)
            loaded._commit(copy.deepcopy(live));self.assertEqual(self.open_store().state,before)

    def test_invalid_old_counts_reject_without_disk_change(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,4,True,False,1.0,None,'1'):
            raw,_=self.legacy(bits)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)

class Gaibang28823SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        from gm_online_level import OnlineLevel
        OUT.mkdir(exist_ok=True)
        self.flow=opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        flow=self.flow;self.assertTrue(flow.fixture.root.is_relative_to(OUT));flow.start(3)
        OnlineLevel(flow.session)(flow.session.active[2],flow.session.role,dict(action='set_level',level=20),'e'*32)
        school=main.SCHOOLS[3];flow.session.travel.story_transfer(school['transfer'],school['destination'])
        flow.send(0xd47,struct.pack('>III',10003,0,0));self.template=json.loads(flow.store.path.read_bytes())
        self.addCleanup(lambda:flow.session.close())

    def reload(self):
        from build_scene_probe import decode_scene
        flow=self.flow;flow.session.close();flow.session=flow.fixture.session=flow.fixture.fresh()
        flow.fixture.login(flow.session);packets=flow.fixture.select(flow.session,flow.role)
        scene=decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store=flow.session.active[2].store
        packets+=flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))
        self.story=flow.session.calendar.force_quick.story;self.no_accept(packets)
        return packets

    def resume(self,bits,qid=28823):
        self.flow.session.close();doc=copy.deepcopy(self.template);doc['story_opening']=progress(qid,bits)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.reload()

    def no_accept(self,packets):
        for qid in (*CHILDREN,28823):self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)

    def unchanged(self,action):
        store=self.flow.store;live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',wraps=__import__('native_purchase_store')._replace_purchase_bytes) as write:packets=action()
        self.assertIsNotNone(packets);write.assert_not_called();self.assertIs(store.state,live)
        self.assertEqual(store.state,before);self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets]);self.no_accept(packets)
        return packets

    def fail_save(self,action,*,raises=False):
        store=self.flow.store;live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28823 atomic failure')) as write:
            if raises:
                with self.assertRaises(OSError):action()
                packets=[]
            else:packets=action()
        write.assert_called_once();self.assertIs(store.state,live);self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw);self.no_accept(packets)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for qid in (*CHILDREN,28823):self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)

    def area(self,dx=0,layer=0):
        with self.flow.area_sample(102615+dx,106396,6401,layer):return self.story.poll()

    def talk(self,qid=28894,index=1,instance=32,layer=0):
        flow=self.flow;world=flow.session.npcs;point=world.points[str(instance)]
        world.position=point['x'],point['y'],3200.5,layer
        world.height_details[str(instance)]=dict(wire_z=3200.5,physical_z=6401,z_factor=2)
        world.visible.add(point['actor']);flow.send(0xcdc,struct.pack('>Q',point['actor']))
        return flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',qid,point['actor'],index))

    def snapshot(self,packets,child=None,count=0,prior=0):
        packet=next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        total=struct.unpack_from('>i',packet,24)[0];offset,rows=28,{}
        for _ in range(total):
            header=struct.unpack_from('>IIiIBB8i',packet,offset);rows[header[0]]=header[1],header[6:];offset+=75
        self.assertEqual(rows[28823],(1003,(1,)*prior+(0,)*(8-prior)))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(901003,(count,0,0,0,0,0,0,0)))
        for qid in CHILDREN[:prior]:self.assertTrue(packet[offset+qid//8]&(1<<(qid%8)))

    def child_commit(self,qid):
        flow=self.flow;before=copy.deepcopy(flow.store.state);self.fail_save(lambda:flow.submit(qid,-1))
        packets=flow.submit(qid);self.no_accept(packets)
        self.assertEqual(flow.store.state,replace(before,story_opening=flow.store.state.story_opening))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.unchanged(lambda:flow.submit(qid,-1));return packets

    def parent_reward_once(self):
        flow=self.flow;before=copy.deepcopy(flow.store.state);wanted=copy.deepcopy(before)
        main.actor_experience_state.credit(wanted,flow.role,20)
        self.fail_save(lambda:flow.submit(28823,-1));packets=flow.submit(28823);self.no_accept(packets)
        after=flow.store.state;self.assertEqual(after.story_opening['quest'],28824)
        self.assertNotIn(REPORT,after.story_opening);self.assertNotIn(CARRY,after.story_opening)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+20)
        self.assertEqual(after.actor_experience,wanted.actor_experience);self.assertEqual(after.equipped,before.equipped)
        old_items={i.guid:i for i in before.items};new_items=[i for i in after.items if i.guid not in old_items]
        self.assertEqual([(i.template_id,i.flags) for i in new_items],[(6009023,1)])
        self.assertEqual([i for i in after.items if i.guid in old_items],before.items)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(28823,-1));saved=copy.deepcopy(after);self.reload()
        self.assertEqual(flow.store.state,saved);self.unchanged(lambda:flow.submit(28823,-1))

    def test_formal_predecessor_original_area_talk_child_order_and_parent_reward(self):
        flow=self.flow
        self.resume(511,28822)  # 临时前置完成检查点；不宣称执行前章战斗或fresh chain。
        entered=flow.submit(28822)
        self.assertEqual(entered.count(q.build_result(q.ACCEPT_RSP,28823,0)),1);self.snapshot(entered,29983)
        for qid in (*CHILDREN,28823):self.unchanged(lambda qid=qid:flow.submit(qid,-1))
        self.unchanged(self.talk)
        for dx,layer in ((4000,0),(4000.1,0),(0,1)):
            self.unchanged(lambda dx=dx,layer=layer:self.area(dx,layer))
        with patch.object(flow.session.npcs,'map_id',10010):self.unchanged(self.area)
        with patch.object(flow.session.npcs,'_refresh_native_position',return_value=None):self.unchanged(self.story.poll)
        self.fail_save(self.area,raises=True)
        self.assertIn(q.build_events([(1,(29983,0,1,None))]),self.area(3999.75));self.unchanged(self.area)
        self.snapshot(self.reload(),29983,1);self.snapshot(self.child_commit(29983),28894,prior=1)
        self.unchanged(lambda:self.talk(index=0));self.unchanged(lambda:self.talk(instance=34))
        self.unchanged(lambda:self.talk(layer=1));self.fail_save(self.talk)
        self.assertIn(q.build_events([(1,(28894,0,1,None))]),self.talk());self.unchanged(self.talk)
        self.snapshot(self.reload(),28894,1,1);self.snapshot(self.child_commit(28894),prior=2)
        self.assertIs(flow.store.state.story_opening[REPORT],True);self.parent_reward_once()

    def test_legacy_future_talk_carry_survives_failed_submit_and_cold_rebuild_without_retalk(self):
        flow=self.flow;self.snapshot(self.resume(2),29983)
        self.assertIs(flow.store.state.story_opening[CARRY],True);self.area()
        self.fail_save(lambda:flow.submit(29983,-1));saved=copy.deepcopy(flow.store.state)
        self.snapshot(self.reload(),29983,1);self.assertEqual(flow.store.state,saved)
        self.snapshot(self.child_commit(29983),28894,1,1)
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.snapshot(self.reload(),28894,1,1)
        self.snapshot(self.child_commit(28894),prior=2);self.parent_reward_once()

    def test_legacy_area_only_and_old_complete_parent_never_replay_accept_or_child_rewards(self):
        flow=self.flow;self.snapshot(self.resume(1),28894,prior=1)
        self.unchanged(self.area);self.unchanged(lambda:flow.submit(29983,-1));self.unchanged(lambda:flow.submit(28823,-1))
        before=copy.deepcopy(flow.store.state);self.snapshot(self.resume(3),prior=2)
        self.assertEqual(flow.store.state,replace(before,story_opening=flow.store.state.story_opening))
        for child in CHILDREN:self.unchanged(lambda child=child:flow.submit(child,-1))
        self.snapshot(self.reload(),prior=2);self.parent_reward_once()

if __name__=='__main__':unittest.main()
