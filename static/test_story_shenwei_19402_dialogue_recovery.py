"""神威19402末段对白恢复；只使用隔离检查点，不代表完整fresh链。"""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'tmp/story_shenwei_19402_dialogue_recovery'
MODE = os.environ.get('SHENWEI_19402_TEST_MODE','production')


class Shenwei19402SourceTests(unittest.TestCase):
    def test_original_parent_child_request_bytes_and_current_mapping(self):
        import story_opening as main
        from static import audit_story_tangmen_shenwei_routes as audit
        source = json.loads((ROOT/'static/story_tangmen_shenwei_route_source_audit.json').read_text('utf8'))['source']
        row = source['quests']['1940']
        parts = [dict(kind='parent',**row),*[dict(kind='child',**p) for p in row['children']],
                 *[dict(kind='request',**p) for p in row['requests']]]
        verified=[]
        with Path(source['table']).open('rb') as stream:
            for part in parts:
                stream.seek(part['offset'])
                raw=stream.read(part['end_offset']-part['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),part['sha256'])
                verified.append({k:part[k] for k in ('kind','offset','end_offset','sha256')})
                if part['kind']=='parent':
                    (WORK/'original_1940.xml').write_bytes(raw)
                    element=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
        self.assertEqual([int(c.attrib['nID']) for c in element.findall('./vecQiaoduan/vecQiaoduan')],[19401,19402])
        self.assertEqual(main.STAGES[1940],(19401,19402))
        self.assertEqual([p['request_indices'] for p in row['children']],[[0],[1]])
        self.assertEqual(row['children'][1]['attributes']['acceptEvent'],'TalkToNpc(10102060)')
        self.assertEqual(row['requests'][1]['attributes']['enumGoal'],'QRT_COMPLETE_EVENT')
        self.assertEqual(row['requests'][1]['attributes']['dwGoalParam1'],'15007')
        comparison=audit.compare_route(source,2,main)
        self.assertEqual(comparison['source_expanded_order'],comparison['runtime_order'])
        self.assertTrue(all(r['exact'] for r in comparison['mappings'] if r['parent']==1940))
        stage=main.SCHOOLS[2]['stages']['19402']
        self.assertEqual((len(stage['ride_path']),len(stage['pursuit_paths'])),(14,20))
        from story_places import HORSE_CHASE
        self.assertEqual((HORSE_CHASE.quest,HORSE_CHASE.event,HORSE_CHASE.done),(19402,15007,17))
        report=dict(raw_table=source['table'],parent=row,verified_byte_ranges=verified,
            school_stage=stage,stage_sha256=hashlib.sha256(json.dumps(stage,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
            original_route_source_reused='static/story_tangmen_shenwei_route_source_audit.json',
            parent_original_order=[q for q in audit.source_parent_order(source,2)],
            current_parent_mapping=[r for r in comparison['mappings'] if r['parent']==1940])
        (WORK/('source_evidence_'+MODE+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

    def test_exact_patch_only_reorders_commit_and_cache_clear_preserving_eol(self):
        m=json.loads((WORK/'exact_edits.json').read_text('utf8'))
        old=(WORK/'baseline/story_horse_chase.py').read_bytes()
        new=(WORK/'candidate/story_horse_chase.py').read_bytes()
        self.assertEqual(old.count(m['old'].encode()),1)
        self.assertEqual(new,old.replace(m['old'].encode(),m['new'].encode(),1))
        self.assertEqual(len(new),len(old))
        self.assertEqual((new.count(b'\r\n'),new.count(b'\n')),(old.count(b'\r\n'),old.count(b'\n')))

    def test_loaded_module_is_selected_source_and_production_has_integrated_anchor(self):
        import story_horse_chase as module
        selected=ROOT/'story_horse_chase.py' if MODE=='production' else WORK/MODE/'story_horse_chase.py'
        self.assertEqual(Path(module.__file__).resolve(),selected.resolve())
        self.assertEqual(Path(module.HorseChase.poll.__code__.co_filename).resolve(),selected.resolve())
        m=json.loads((WORK/'exact_edits.json').read_text('utf8'))
        expected,absent=('old','new') if MODE=='baseline' else ('new','old')
        self.assertEqual(selected.read_bytes().count(m[expected].encode()),1)
        self.assertEqual(selected.read_bytes().count(m[absent].encode()),0)


class Shenwei19402SessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        self.flow=OpeningTests()
        with patch.object(tempfile,'tempdir',str(WORK)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(WORK))

    def join_scene(self,step):
        from story_horse_chase import HorseChase
        flow=self.flow
        npc=flow.meet(687,[1010206000])
        packets=flow.send(0x151a,struct.pack('>QiI',npc,1010206000,0))
        self.assertIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])
        flow.send(0xd47,struct.pack('>III',10305,0,0))
        event=flow.session.dungeon.school_event
        self.assertIs(type(event),HorseChase)
        self.assertEqual(event.step,step)
        return event

    def enter(self,step):
        self.flow.prepare_shenwei_camp(step,19402)
        return self.join_scene(step)

    def stand(self,event,point):
        x,y,z,layer=point[:4]
        event.d.terrain.pos=x,y,z,layer
        world=self.flow.session.npcs
        world.position=x,y,round(z/2),layer
        for slot,p in world._nearby():
            world.visible.add(p['actor'])
            world.height_details.setdefault(slot,dict(z_factor=2,physical_z=z))

    def test_real_last_waypoint_then_dialogue_failure_retry_and_cold_reentry(self):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        event=self.enter(14)
        flow=self.flow
        store=flow.store
        # 原第14点之前入场，实测错误层不推进，再到原终点形成15，未直接写15或调用advance。
        last=event.route[-1]
        self.stand(event,(*last[:3],last[3]+1))
        event.d.poll_replies()
        self.assertEqual(event.step,14)
        self.stand(event,last)
        event.d.poll_replies()
        self.assertEqual(event.step,15)
        self.assertTrue(event.riding)
        packets=event.d.poll_replies()
        self.assertIn(event.cue(45734),packets)
        self.assertFalse(event.riding)
        self.assertIsNone(event.loan_page)
        self.assertIsNone(event.buff)
        for cue in (45742,45748):
            event.d.clock.now=event.next_line
            self.assertIn(event.cue(cue),event.d.poll_replies())
        self.assertEqual(event.lines,[])
        event.d.clock.now=event.next_line
        deadline=event.next_line
        live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch.object(purchase,'_replace_purchase_bytes',side_effect=OSError('19402 dialogue atomic replace failure')) as failed:
            with self.assertRaisesRegex(OSError,'19402 dialogue atomic replace failure'):
                event.d.poll_replies()
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0],store.path)
            self.assertEqual(json.loads(failed.call_args.args[1])['story_opening']['bits'],16)
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
        after_failure_deadline=event.next_line
        with patch.object(purchase,'_replace_purchase_bytes',wraps=purchase._replace_purchase_bytes) as saved:
            retry=event.d.poll_replies()
        report=dict(mode=MODE,checkpoint_only=True,actual_route_last_point=list(last),
            progress_before_failure=15,progress_after_retry=event.step,lines_before_failure=[],
            deadline_before_failure=deadline,deadline_after_failure=after_failure_deadline,
            raw_and_full_state_unchanged_on_failure=True,live_identity_preserved=True,
            retry_packets=len(retry),retry_replace_calls=saved.call_count,
            repeated_first_line=event.cue(45734) in retry)
        (WORK/(MODE+'_retry_observation.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        self.assertEqual(after_failure_deadline,deadline,'failed Store commit cleared completed dialogue deadline')
        saved.assert_called_once()
        self.assertEqual(retry,[event.cue(45792),event.cue(72807)])
        self.assertEqual((event.step,event.next_line,event.lines),(16,0,[]))
        expected=copy.deepcopy(before)
        expected.story_opening['bits']=16
        self.assertEqual(store.state,expected)
        self.assertEqual(event.d.poll_replies(),[])
        self.assertEqual(store.state,expected)
        # 冷登正式返回10004，再走原驿卒入口；不假设副本对象跨Session存在。
        from build_scene_probe import decode_scene
        flow.session=flow.fixture.session=flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets=flow.fixture.select(flow.session,flow.role)
        location=decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        self.assertEqual(location['map_id'],10004)
        flow.store=flow.session.active[2].store
        flow.send(0xd47,struct.pack('>III',10004,0,0))
        self.assertEqual(flow.store.state.story_opening,expected.story_opening)
        resumed=self.join_scene(16)
        self.assertEqual(resumed.d.poll_replies(),[])
        self.assertEqual(flow.store.state.story_opening,expected.story_opening)
        self.assertEqual(flow.store.state.wallets,expected.wallets)
        self.assertEqual(flow.store.state.items,expected.items)
        self.assertEqual(flow.store.state.equipped,expected.equipped)
        report.update(cold_select_map=10004,cold_reentry_map=10305,cold_reentry_step=16,
            original_entry_npc=687,original_entry_function=1010206000,assets_and_receipts_unchanged=True)
        (WORK/(MODE+'_retry_success.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

    def test_all_18_legal_saved_steps_restore_persist_reload_without_migration(self):
        import story_opening as main
        from native_purchase_store import PurchaseStore
        self.enter(15)
        store=self.flow.store
        wall,mono=store.wall_clock(),store.mono_clock()
        clocks=dict(wall_clock=lambda:wall,mono_clock=lambda:mono)
        cold=PurchaseStore(store.path,store.actor,store.policies,**clocks)
        cold._commit(copy.deepcopy(cold.state))
        template=json.loads(store.path.read_bytes())
        records=[]
        for step in range(18):
            with self.subTest(step=step):
                doc=copy.deepcopy(template)
                doc['story_opening']['bits']=step
                doc['travel']['instance']['phase']='complete' if step==17 else 'active'
                raw=(json.dumps(doc,ensure_ascii=False,indent=2)+'\n').encode()
                store.path.write_bytes(raw)
                loaded=PurchaseStore(store.path,store.actor,store.policies,**clocks)
                self.assertEqual(loaded.state.story_opening,doc['story_opening'])
                self.assertEqual(main.restore_saved_story(doc['story_opening']),doc['story_opening'])
                self.assertEqual(store.path.read_bytes(),raw)
                before=copy.deepcopy(loaded.state)
                loaded._commit(copy.deepcopy(before))
                self.assertEqual(json.loads(store.path.read_bytes()),doc)
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies,**clocks).state,before)
                records.append(dict(step=step,restore_identity=True,open_did_not_write=True,
                    full_document_json_equal=True,full_state_reload_equal=True))
        (WORK/(MODE+'_legal_saved_states.json')).write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

    def test_original_report_function_cannot_skip_unfinished_dialogue(self):
        event=self.enter(15)
        flow=self.flow
        flow.meet(749)
        npc=flow.session.npcs.points['749']['actor']
        before,raw=copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        packets=flow.send(0x151a,struct.pack('>QiI',npc,1010201401,0))
        from npc_protocol import build_npc_function_response
        self.assertIn(build_npc_function_response(npc,1010201401,error=-1),packets)
        self.assertEqual(event.step,15)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        flow.submit(19402,-1)
        flow.submit(1940,-1)
        self.assertEqual(flow.store.state.story_opening,before.story_opening)


if __name__=='__main__':
    unittest.main()
