"""仅万象初次回门原目标；AST方法在无Store的替身上定点验证拒绝边界。"""
import ast
import json
import math
import struct
from types import SimpleNamespace as NS
import unittest

from static import probe_story_wanxiang_objective_source as probe


def extracted_function(relative, cls, name, namespace):
    node = probe.method(relative, cls, name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), relative+':focused_method', 'exec'), namespace)
    return namespace[name]


def contains_function():
    functions = [n for n in probe.tree('identity_fishing_regions.py').body
                 if isinstance(n, ast.FunctionDef) and n.name in ('_f32','contains_row')]
    namespace = dict(math=math, struct=struct)
    exec(compile(ast.Module(body=functions, type_ignores=[]), 'identity_fishing_regions.py:geometry', 'exec'), namespace)
    return namespace['contains_row']


class WanxiangObjectiveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = probe.load('static/story_wanxiang_objective_source_audit.json')
        cls.actual = json.loads(json.dumps(probe.build_audit()))
        cls.runtime = probe.runtime_projection()
        cls.contains = staticmethod(contains_function())

    def test_exact_source_ranges_resource_hashes_and_current_projection(self):
        for field in ('scope','quests','resource_sources','cached_map_roots','original_areas',
                      'original_objective_npcs','area_roles','events','runtime','kill_and_wait',
                      'comparisons','differences','patch_draft','gaps'):
            with self.subTest(field=field):
                self.assertEqual(self.saved[field], self.actual[field])
        self.assertEqual(len(self.actual['resource_sources']), 7)
        self.assertEqual(len(self.actual['comparisons']), 50)
        self.assertEqual(self.actual['differences'], [])
        self.assertEqual(self.actual['patch_draft'], [])
        self.assertEqual(self.actual['validation']['production_service_imports'], 0)
        self.assertFalse(self.actual['validation']['store_access'])

    def test_original_npc_instances_and_layers_match_private_resource_roots(self):
        self.assertEqual({(n['map_id'],n['slot']):n['template_id'] for n in self.actual['original_objective_npcs']},
                         {(521720,5):10140358,(521720,6):10140360,(521721,5):10140359,(521721,6):10140361})
        self.assertEqual({n['layer'] for n in self.actual['original_objective_npcs']}, {0})
        self.assertEqual({r['map_id']:(r['root_dir'],r['config_subdir']) for r in self.actual['cached_map_roots']},
                         {10097:('level_026WX','026WX_001'),521720:('level_026WX','planes_521720'),
                          521721:('level_026WX','planes_521721')})

    def test_original_goals_have_no_kill_count_or_wait_seconds(self):
        row = self.actual['kill_and_wait']
        self.assertEqual(row['original_goal_kinds'], ['QRT_ENTER_AREA','QRT_COMPLETE_EVENT','QRT_COMPLETE_EVENT'])
        self.assertEqual(row['runtime_goal_kinds'], row['original_goal_kinds'])
        self.assertEqual(row['original_kill_objectives'], [])
        self.assertEqual(row['original_wait_objectives'], [])
        wait_panel = self.actual['events']['18749']['panels'][1]
        self.assertEqual((wait_panel['section'],wait_panel['trace']), (2,'等待'))
        self.assertEqual(self.actual['runtime']['path'], [10,27000,29,17170,3485,17171,3486])

    def test_parent_accept_prerequisites_and_actual_current_stage_refusal(self):
        for parent, previous in ((29,10),(3485,29),(3486,3485)):
            row = self.actual['quests'][str(parent)]
            self.assertEqual(row['prerequisites']['dwForwardQuestsIdArray'], [previous])
            self.assertTrue(all(not value for key,value in row['prerequisites'].items()
                                if key!='dwForwardQuestsIdArray'))
            self.assertEqual((row['auto_accept'],row['auto_commit'],row['other_condition']), ('true','true',''))
            attrs = row['accept_attributes']
            self.assertTrue(all(attrs[k]=='0' for k in ('nMinLevel','nLevel','nMaxLevel','dwAcceptNpcID',
                                                       'dwCommitNpcID','dwMapIdConditon','dwAreaIdCondition',
                                                       'nSealTriggerLevel','nBeginDay','nEndDay','nGongliCond','nZhanliCond')))
            self.assertEqual([attrs[k] for k in ('dwIdentityCondition','bCheckNoPVE','bIsMentorMaster','bValidOr','q_acceptEvent')],
                             ['', 'false','false','false',''])
            self.assertEqual(attrs['acceptEvent'], 'TranferActor(1150)' if parent==29 else '')
        self.assertEqual(self.actual['quests']['29']['career'], 'WANXIANG')
        node = ast.parse(self.actual['runtime']['gates']['current']['source']).body[0]
        code = compile(ast.Module(body=[node], type_ignores=[]), 'story_opening.py:current_gate', 'exec')
        for current in (*probe.CHILDREN,*probe.PARENTS):
            namespace = dict(row=dict(quest=current), quick=NS(c=NS(scene_ready=True)),
                             state=NS(travel=dict(pending=False)), context=None, plane_stage=False, qid=current)
            exec(code, namespace)
            for future in (*probe.CHILDREN,*probe.PARENTS):
                if current == future:
                    continue
                with self.subTest(current=current,requested=future), self.assertRaisesRegex(ValueError,'当前主线桥段'):
                    exec(code, dict(namespace,qid=future))
        namespace = dict(row=dict(quest=17170), qid=17170, quick=NS(c=NS(scene_ready=False)),
                         state=NS(travel=dict(pending=False)), context=None, plane_stage=False)
        with self.assertRaises(ValueError):
            exec(code, namespace)
        self.assertIn('自动接取', self.actual['runtime']['gates']['auto_accept']['source'])

    def test_navigation_is_not_event_completion_and_commit_requires_done(self):
        roles = self.actual['area_roles']
        entries = [r for r in roles if r['role']=='scene_entry_navigation']
        self.assertEqual([(r['map_id'],r['instance'],r['event']) for r in entries],
                         [(10097,300006,18748),(10097,300007,18749)])
        self.assertTrue(all(not r['completes_event'] for r in entries))
        self.assertEqual([(r['map_id'],r['instance']) for r in roles if r['role']=='event_internal_area'],
                         [(521720,300004),(521720,300005),(521721,300004)])
        node = ast.parse(self.actual['runtime']['gates']['completion']['source']).body[0]
        code = compile(ast.Module(body=[node], type_ignores=[]), 'story_opening.py:event_commit_gate', 'exec')
        for qid,done in ((17170,2),(17171,4)):
            for bits in range(done+1):
                namespace = dict(qid=qid,row=dict(bits=bits),EVENT_END={qid:done})
                if bits == done:
                    exec(code, namespace)
                else:
                    with self.subTest(qid=qid,bits=bits), self.assertRaisesRegex(ValueError,'完成事件'):
                        exec(code, namespace)

    def test_hall_actual_poll_rejects_navigation_npc_center_border_and_wrong_layer(self):
        poll = extracted_function('story_reports.py','HallReport','poll',dict(contains_row=self.contains))
        public = self.actual['original_areas']['10097'][0]
        for step in (0,1):
            stage = self.runtime['report_stages'][step]
            region = stage['region']
            npc = next(n for n in self.actual['original_objective_npcs']
                       if n['map_id']==521720 and n['slot']==stage['slot'])
            positions = [('inside',(region['x'],region['y'],0),0,True),
                         ('wrong_layer',(region['x'],region['y'],0),1,False),
                         ('border',(region['x']+region['radius'],region['y'],0),0,False),
                         ('public_navigation',(public['x'],public['y'],public['z']),0,False)]
            if step == 1:
                positions.append(('npc_center',tuple(npc['position']),0,False))
            for label,xyz,layer,allowed in positions:
                sample = dict(position=(*xyz,layer),physical_position=xyz)
                started = []
                def unexpected_advance():
                    self.fail('仅进入区域不得直接完成对白/事件')
                actor = stage['slot']
                world = NS(points={str(actor):dict(actor=actor,layer=0)},visible={actor},
                           _refresh_native_position=lambda:sample)
                event = NS(d=NS(c=NS(npcs=world),store=NS(state=NS(travel=dict(pending=False),powers=((1,1),)))),
                           step=step,spec=NS(done=2),speaking=False,objects={},play_due=lambda:None,
                           stages=[(s['text'],s['region'],str(s['slot']),self.runtime['dialogue'][18748][i])
                                   for i,s in enumerate(self.runtime['report_stages'])],
                           advance=unexpected_advance,cue=lambda cue,actor:(cue,actor),
                           dialogue=lambda lines:started.append(lines) or ['dialogue_started'])
                with self.subTest(step=step,case=label):
                    self.assertEqual(poll(event), ['dialogue_started'] if allowed else [])
                    self.assertEqual(bool(started),allowed)
                    self.assertEqual(event.speaking,allowed)
                    self.assertEqual(event.step,step)

    def test_lingyun_actual_intro_rejects_navigation_and_final_talk_checks_actor(self):
        qinglian = object()
        poll = extracted_function('story_lingyun.py','LingyunLesson','_poll_stage',
                                  dict(contains_row=self.contains,QINGLIAN=qinglian,
                                       LINGYUN_INTRO_AREA=self.runtime['intro']))
        area = self.runtime['intro']
        public = next(r for r in self.actual['original_areas']['10097'] if r['instance']==300007)
        for xyz,layer,visible,expected in (((area['x'],area['y'],0),0,True,1),
                                          ((area['x'],area['y'],0),1,True,0),
                                          ((area['x']+area['radius'],area['y'],0),0,True,0),
                                          ((area['x'],area['y'],0),0,False,0),
                                          ((public['x'],public['y'],public['z']),0,True,0)):
            world = NS(points={'5':dict(actor=5)},visible={5} if visible else set(),
                       _refresh_native_position=lambda:dict(position=(*xyz,layer),physical_position=xyz))
            event = NS(step=0,spec=object(),d=NS(c=NS(npcs=world)),hint=lambda:'intro_done')
            event.advance = lambda:setattr(event,'step',event.step+1)
            self.assertEqual(poll(event),['intro_done'] if expected else [])
            self.assertEqual(event.step,expected)
        for actor,interaction,expected in ((5,True,3),(6,False,3),(6,True,4)):
            world = NS(points={'6':dict(actor=6)},talking=actor,
                       interaction_point=lambda who:dict(instance_id=6) if interaction else None)
            event = NS(step=3,speaking=False,spec=object(),d=NS(c=NS(npcs=world)),cue=lambda cue:cue)
            event.advance = lambda:setattr(event,'step',event.step+1)
            self.assertEqual(poll(event),[769459] if expected==4 else [])
            self.assertEqual(event.step,expected)

    def test_only_direct_lua_seconds_are_verified_chat_and_graph_remain_unknown(self):
        direct = [r for e in self.actual['events'].values() for r in e['direct_seconds']]
        chats = [r for e in self.actual['events'].values() for r in e['chat_references']]
        self.assertEqual(len(direct),21)
        self.assertTrue(all(r['seconds']==r['current_seconds'] for r in direct))
        self.assertEqual(sorted(r['chat_id'] for r in chats), list(range(37062,37086)))
        self.assertTrue(all(r['original_seconds'] is None for r in chats))
        self.assertEqual([r['kind'] for r in self.actual['gaps']],
                         ['chat_seconds_unknown','server_graph_edges_unknown'])
        self.assertTrue(all(not r['graph_success_edge_recovered'] for r in self.actual['area_roles']
                            if r['role']=='event_internal_area'))


if __name__ == '__main__':
    unittest.main()
