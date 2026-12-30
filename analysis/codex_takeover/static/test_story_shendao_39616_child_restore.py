"""39616原序2→0→1、八态迁移、隔离Store/正式Session；阶段夹具非fresh链。"""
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

ROOT = Path(main.__file__).resolve().parent
OUT = ROOT/'tmp/story_shendao_39616_child_restore'
CARRY = 'shendao_39616_carry'
REPORT = 'shendao_39616_reported'
EXPECTED = ((39716,{}),(39716,{CARRY:1}),(39716,{CARRY:2}),(39716,{CARRY:3}),
            (39717,{}),(39718,{}),(39717,{CARRY:1}),(39616,{REPORT:True}))


def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[8]
    return dict(quest=qid,bits=bits,since=1700000000,receipt=[
        f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)


class Shendao39616SourceMigrationTests(unittest.TestCase):
    def test_original_ranges_order_area_npcs_empty_events_and_parent_item_reward(self):
        audit = json.loads((ROOT/'static/story_wudu_shendao_route_source_audit.json').read_text('utf8'))['source']
        parent = audit['quests']['39616']
        nodes = []
        with Path(audit['table']).open('rb') as stream:
            for row in (parent,*parent['children'],audit['quests']['39615']):
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                nodes.append(ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')))
        self.assertEqual([(int(n.attrib['nID']),[int(i.attrib['v']) for i in n.iter()
            if i.tag=='vecRequestIndex' and 'v' in i.attrib]) for n in nodes[1:4]],
            [(39716,[2]),(39717,[0]),(39718,[1])])
        for node,child,index in zip(nodes[1:4],(39716,39717,39718),(2,0,1)):
            self.assertEqual([node.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')],['']*4)
            request, = [n.attrib for n in nodes[0].iter() if n.attrib.get('requestIndex')==str(index)]
            target, = main.SCHOOL_TARGETS[child]
            self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                (index,request['enumGoal'],int(request['dwGoalParam1']),int(request['nGoalParam2'])))
            self.assertEqual((request['finishEvent'],request['q_finishEvent']),('',''))
            self.assertEqual((main.SCHOOL_MAPS[child],main.GROUPS[child],main.SCHOOL_RADICES[child]),(10013,901362,(2,)))
            self.assertNotIn('after',target)
            self.assertNotIn(child,main.REWARDS)
            self.assertNotIn(child,main.PRESENTATION_ON_ACCEPT)
            self.assertEqual(main.acceptance_presentations(child),[])
        self.assertEqual(main.TALKS[39717],{0:(10123001,2290)})
        self.assertEqual(main.TALKS[39718],{1:(10123071,2347)})
        target, = main.SCHOOL_TARGETS[39716]
        self.assertEqual(target['region'],dict(shape='AREA_SHAPE_CIRCLE',x=97144,y=149451,radius=1800))
        self.assertEqual((target['layer'],target['second']),(0,80207))
        from identity_fishing_waters import catalog
        original_area, = catalog().regions(10013,80207)
        self.assertEqual({key:original_area[key] for key in target['region']},target['region'])
        self.assertEqual((original_area['instance_id'],original_area['raw']['AlignedLayer']),(301212,'0'))
        self.assertEqual(main.STAGES[39616],(39716,39717,39718))
        self.assertEqual(main.SCHOOL_TARGETS[39616],[])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[39616],REPORT)
        path = main.SCHOOL_PATHS[8]
        self.assertEqual(path[path.index(39615):path.index(39617)+1],(39615,39716,39717,39718,39616,39617))
        self.assertEqual(nodes[4].attrib['commitEvent'],'ActorAddBuff(18007, 25)')
        self.assertEqual([nodes[0].attrib[k] for k in ('acceptEvent','finishEvent','commitEvent','q_acceptEvent','q_finishEvent','q_commitEvent')],['']*6)
        self.assertEqual([nodes[0].attrib[k] for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],['500','50','30'])
        goods = [n.attrib for n in nodes[0].iter() if n.tag=='regularItemReward' and n.attrib.get('dwItemReward') not in (None,'0')]
        self.assertEqual(goods,[dict(dwItemReward='2002013',dwItemRewardName='None',enumItemType='QUEST_REWARD_ITEM_ITEM',
            nItemRewardCount='5',nCareer='ANY_MARTIALART',bBinding='true')])
        self.assertEqual(main.REWARDS[39616],dict(silver=500,experience=50,exp_max_level=30,
            goods=[dict(career=None,kind='item',id=2002013,count=5,bound=True)]))

    def test_all_eight_old_states_preserve_later_carry_since_receipts_and_idempotence(self):
        for bits,(qid,fields) in enumerate(EXPECTED):
            with self.subTest(bits=bits):
                old = progress(39616,bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored,dict(old,quest=qid,bits=0,**fields))
                self.assertEqual(old,before)
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored),restored)

    def test_invalid_bits_carry_owners_report_and_no_rewind(self):
        for bits in (-1,8,True,False,1.0,'1',None):
            row = progress(39616,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for qid in (39615,39716,39717,39718,39616,39617):
            for carry in (0,1,2,3,4,True,False,1.0,'1',None):
                row = progress(qid,**{CARRY:carry})
                if type(carry) is int and carry in {39716:(1,2,3),39717:(1,)}.get(qid,()):main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
            for flag in (True,False,1,0,None):
                row = progress(qid,**{REPORT:flag})
                if qid==39616 and flag is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        for qid in (39617,39618,39719,39720):
            row = progress(qid)
            self.assertEqual(main.restore_saved_story(row),row)
            self.assertTrue({39716,39717,39718,39616}<=main.rows(row,1,row['since'])[1])

    def test_parent_and_child_snapshots_use_original_request_and_local_counter_zero(self):
        for qid,counts in ((39716,(0,0,0)),(39717,(1,0,0)),(39718,(1,1,0)),(39616,(1,1,1))):
            for bits in ((0,1) if qid!=39616 else (0,)):
                row = progress(qid,bits,**({REPORT:True} if qid==39616 else {}))
                held,_ = main.rows(row,1,row['since'])
                byid = {r.quest_id:r for r in held}
                self.assertEqual(byid[39616].counters,(*counts,0,0,0,0,0))
                self.assertEqual(byid[39616].group_id,1362)
                if qid!=39616:self.assertEqual(byid[qid].counters,(bits,0,0,0,0,0,0,0))


class Shendao39616StoreTests(unittest.TestCase):
    def test_eight_states_read_only_decode_atomic_failure_cold_retry_and_all_assets(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore,PurchaseError
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            path = Path(tmp)/'purchase.json'
            def open_store(**kwargs):
                return PurchaseStore(path,123,{100:ItemPolicy('normal',10)},
                    wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)
            store = open_store(initial_wallets={'bound_silver':73},initial_items=[NormalItem(100,1,3,0)])
            state = copy.deepcopy(store.state)
            state.travel['location'] = dict(main.SCHOOLS[8]['destination'])
            state.travel['history']['b'*64] = 'complete'
            store._commit(state)
            baseline = json.loads(path.read_bytes())
            for bits in range(8):
                with self.subTest(bits=bits):
                    doc = dict(baseline,story_opening=progress(39616,bits))
                    path.write_text(json.dumps(doc),encoding='utf8')
                    raw = path.read_bytes()
                    loaded = open_store()
                    expected = replace(state,story_opening=main.restore_saved_story(doc['story_opening']))
                    self.assertEqual(loaded.state,expected)
                    self.assertEqual(path.read_bytes(),raw)
                    live = loaded.state
                    with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39616 migration failed')) as write:
                        with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                        write.assert_called_once()
                    self.assertIs(loaded.state,live)
                    self.assertEqual(path.read_bytes(),raw)
                    self.assertEqual(open_store().state,expected)
                    loaded._commit(copy.deepcopy(live))
                    self.assertEqual(open_store().state,expected)
                    saved = json.loads(path.read_bytes())
                    self.assertEqual({k:v for k,v in saved.items() if k!='story_opening'},
                                     {k:v for k,v in baseline.items() if k!='story_opening'})
            for bits in (-1,8,True,False,1.0,'1',None):
                path.write_text(json.dumps(dict(baseline,story_opening=progress(39616,bits))),encoding='utf8')
                raw = path.read_bytes()
                with self.assertRaises(PurchaseError):open_store()
                self.assertEqual(path.read_bytes(),raw)


class Shendao39616SessionTests(unittest.TestCase):
    def checkpoint(self,qid,bits=0,**fields):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        flow = self.flow
        self.assertTrue(flow.fixture.root.is_relative_to(OUT))
        flow.start(8)
        flow.session.close()
        doc = json.loads(flow.store.path.read_bytes())
        doc['story_opening'] = progress(qid,bits,**fields)
        doc['travel']['location'] = dict(main.SCHOOLS[8]['destination'])
        flow.store.path.write_text(json.dumps(doc),encoding='utf8')
        self.reload()
        self.addCleanup(lambda:flow.session.close())

    def reload(self,clock=None):
        from build_scene_probe import decode_scene
        flow = self.flow
        flow.session.close()
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session,flow.role)
        flow.store = flow.session.active[2].store
        scene = decode_scene(next(p for p in selected if int.from_bytes(p[4:8],'big')==0x3fd))
        def ready():return flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))
        if clock is None:packets=ready()
        else:
            with patch.object(flow.session.calendar.force_quick,'clock',return_value=clock):packets=ready()
        return [*selected,*packets]

    def unchanged(self,action):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        packets = action()
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for child in (39716,39717,39718,39616):
            self.assertNotIn(q.build_result(q.COMMIT_RSP,child,0),packets)
        return packets

    def failed_write(self,action,raises=False):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39616 Store write failed')) as write:
            if raises:
                with self.assertRaises(OSError):action()
                packets=[]
            else:packets=self.unchanged(action)
            write.assert_called_once()
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        return packets

    def area(self,x=97144,y=149451,layer=0):
        with self.flow.area_sample(x,y,1651,layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def pay_parent(self):
        import actor_experience_state
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected,dict(flow.session.role),50)
        self.failed_write(lambda:flow.submit(39616,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        flow.submit(39616)
        paid = copy.deepcopy(flow.store.state)
        self.assertEqual(paid.story_opening['quest'],39617)
        self.assertNotIn(REPORT,paid.story_opening)
        self.assertNotIn(CARRY,paid.story_opening)
        self.assertEqual(paid.wallets['bound_silver'],before.wallets.get('bound_silver',0)+500)
        self.assertEqual(paid.actor_experience,expected.actor_experience)
        count=lambda state:sum(i.count for i in state.items if i.template_id==2002013 and i.flags&1)
        self.assertEqual(count(paid),count(before)+5)
        self.assertEqual(paid.equipped,before.equipped)
        self.assertEqual(paid.travel,before.travel)
        self.assertEqual(len(main.reward_tokens(paid.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(39616,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening,paid.story_opening)
        self.assertEqual(flow.store.state.items,paid.items)
        self.assertEqual(flow.store.state.wallets,paid.wallets)
        self.assertEqual(flow.store.state.actor_experience,paid.actor_experience)
        self.unchanged(lambda:flow.submit(39616,-1))

    def test_formal_area_then_talks_store_failures_cold_reload_and_parent_reward_once(self):
        self.checkpoint(39616)
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        self.assertEqual(before.story_opening['quest'],39716)
        self.unchanged(lambda:flow.submit(39616,-1))
        self.unchanged(lambda:flow.submit(39716,-1))
        self.unchanged(lambda:self.area(100000,149451))
        self.unchanged(lambda:self.area(98944,149451))
        self.unchanged(lambda:self.area(layer=1))
        self.failed_write(self.area,raises=True)
        self.reload()
        self.assertEqual(flow.store.state.story_opening['bits'],0)
        self.assertIn(q.build_events([(1,(39716,0,1,None))]),self.area())
        self.unchanged(self.area)
        self.failed_write(lambda:flow.submit(39716,-1))
        self.reload()
        flow.submit(39716)
        self.unchanged(lambda:flow.submit(39716,-1))
        for child,index,slot,following in ((39717,0,2290,39718),(39718,1,2347,39616)):
            self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(child,0))
            self.unchanged(lambda:flow.submit(39616,-1))
            self.unchanged(lambda:flow.submit(child,-1))
            self.unchanged(lambda:flow.talk(child,1-index,slot))
            self.failed_write(lambda:flow.talk(child,index,slot))
            self.reload()
            self.assertEqual(flow.store.state.story_opening['bits'],0)
            self.assertIn(q.build_events([(1,(child,0,1,None))]),flow.talk(child,index,slot))
            self.unchanged(lambda:flow.talk(child,index,slot))
            self.failed_write(lambda:flow.submit(child,-1))
            self.reload()
            flow.submit(child)
            self.assertEqual(flow.store.state.story_opening['quest'],following)
            self.unchanged(lambda:flow.submit(child,-1))
        for attr in ('wallets','actor_experience','items','equipped','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.assertEqual(flow.store.state.story_opening['since'],before.story_opening['since'])
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.pay_parent()

    def test_both_later_talks_carry_survive_failed_submits_without_repeating_talks(self):
        self.checkpoint(39616,3)
        flow = self.flow
        self.assertEqual(flow.store.state.story_opening[CARRY],3)
        self.area()
        self.failed_write(lambda:flow.submit(39716,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening[CARRY],3)
        flow.submit(39716)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits'],
                          flow.store.state.story_opening[CARRY]),(39717,1,1))
        self.failed_write(lambda:flow.submit(39717,-1))
        self.reload()
        flow.submit(39717)
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39718,1))
        self.failed_write(lambda:flow.submit(39718,-1))
        self.reload()
        flow.submit(39718)
        self.pay_parent()

    def test_old_area_and_talk_states_complete_from_correct_first_unfinished_child(self):
        for bits in (4,5,6,7):
            with self.subTest(bits=bits):
                self.checkpoint(39616,bits)
                flow=self.flow
                if bits in (4,6):
                    self.assertEqual(flow.store.state.story_opening['quest'],39717)
                    flow.talk(39717,0,2290)
                    flow.submit(39717)
                if bits in (4,5):
                    self.assertEqual(flow.store.state.story_opening['quest'],39718)
                    flow.talk(39718,1,2347)
                if bits!=7:flow.submit(39718)
                self.assertEqual(flow.store.state.story_opening['quest'],39616)
                self.assertIs(flow.store.state.story_opening[REPORT],True)
                self.pay_parent()

    def test_partial_later_carry_each_original_talk_bit_keeps_its_owner_after_cold_reload(self):
        for bits in (1,2):
            with self.subTest(bits=bits):
                self.checkpoint(39616,bits)
                flow=self.flow
                self.area()
                flow.submit(39716)
                self.reload()
                self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),
                    (39717,bits&1))
                self.assertEqual(flow.store.state.story_opening.get(CARRY,0),bits>>1)
                if bits==2:flow.talk(39717,0,2290)
                flow.submit(39717)
                self.reload()
                self.assertNotIn(CARRY,flow.store.state.story_opening)
                self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),
                    (39718,bits>>1))

    def test_empty_parent_without_report_cannot_commit(self):
        self.checkpoint(39616)
        state=copy.deepcopy(self.flow.store.state)
        state.story_opening=progress(39616)
        self.flow.store._commit(state)
        self.unchanged(lambda:self.flow.submit(39616,-1))

    def test_original_25_second_buff_keeps_deadline_across_children_and_cold_login(self):
        from native_buff_protocol import build_buff_add
        self.checkpoint(39615,**{'shendao_39615_reported':True})
        flow=self.flow
        story=flow.session.calendar.force_quick.story
        started=int(story.quick.clock())
        with patch.object(story.quick,'clock',return_value=started):
            packets=flow.submit(39615)
            scene,stage,buff,serial,until=story.bridge_effect
            self.assertEqual((stage,buff,until),(39616,18007,started+25))
            self.assertIn(build_buff_add(flow.role['actor_id'],18007,flow.role['actor_id'],serial,25000),packets)
        with patch.object(story.quick,'clock',return_value=started+5):
            self.area()
            flow.submit(39716)
            self.assertEqual(flow.store.state.story_opening['since'],started)
            self.assertEqual(story.bridge_effect[-1],started+25)
            self.assertEqual(story.bridge_effect_packets(flow.store.state.story_opening),[])
            flow.talk(39717,0,2290)
            flow.submit(39717)
            self.assertEqual(flow.store.state.story_opening['since'],started)
        packets=self.reload(clock=started+8)
        story=flow.session.calendar.force_quick.story
        # 冷登录先加载快照，再由正式周期poll恢复剩余buff时长。
        with patch.object(story.quick,'clock',return_value=started+8):packets.extend(story.poll())
        self.assertEqual(story.bridge_effect[-1],started+25)
        scene,stage,buff,serial,until=story.bridge_effect
        self.assertIn(build_buff_add(flow.role['actor_id'],18007,flow.role['actor_id'],serial,17000),packets)
        with patch.object(story.quick,'clock',return_value=started+10):
            flow.talk(39718,1,2347)
            flow.submit(39718)
            self.assertEqual(flow.store.state.story_opening['since'],started)
            self.assertEqual(story.bridge_effect_packets(flow.store.state.story_opening),[])
        with patch.object(story.quick,'clock',return_value=started+26):
            story.bridge_effect_packets(flow.store.state.story_opening)
            self.assertIsNone(story.bridge_effect)


if __name__=='__main__':unittest.main()
