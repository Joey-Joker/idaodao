"""巴蜀独立分支：原表定向核对、真实临时存档和原生请求回放。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import actor_experience_rewards as experience
import actor_experience_state as xp
from gm_online_level import xp_thresholds
from native_purchase_store import PurchaseStore
from native_world_npcs import WorldNpcs
import quest_protocol as q
import story_modern_entry as modern
import story_opening as opening


ROOT = Path(__file__).resolve().parents[1]
NOW = 1795550400


def request(mid, actor, body):
    return struct.pack('>IIQQI', 28+len(body), mid, 1, actor, mid)+body


def primary(career, qid, bits=0):
    path = opening.SCHOOL_PATHS[career]
    row = dict(quest=qid, since=NOW-10, bits=bits,
               receipt=[f"{'a'*32}.{paid:064x}" for paid in path[:path.index(qid)] if paid in opening.PAID])
    if str(qid) in opening.SHARED_STAGES:
        row['route'] = career
    return row


class ModernEntrySourceTests(unittest.TestCase):
    def test_all_runtime_tasks_are_exact_original_ranges(self):
        audit = json.loads((ROOT/'static/story_career_modern_bridge_evidence.json').read_text('utf8'))
        self.assertEqual(modern.PATH, (27211,27212,27213,27214,27215,27216,27201,27276,27277,27278,27279,27202,27203))
        self.assertNotIn(23931, modern.TASKS)
        with Path(modern.DATA['source']['table']).open('rb') as f:
            for qid in modern.PATH:
                with self.subTest(quest=qid):
                    definition = modern.TASKS[qid]
                    source = definition['source']
                    f.seek(source['offset'])
                    raw = f.read(source['end_offset']-source['offset'])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])
                    self.assertEqual(raw.decode('utf8'), source['xml'])
                    root = ET.fromstring(source['xml'].replace('[XlsProp]', 'XlsProp'))
                    if qid in modern.DATA['parents']:
                        original = audit['source_evidence']['quests'][str(qid)]
                        self.assertEqual(definition['prerequisites'], original['prerequisites'])
                        self.assertEqual(root.get('bAutoAccept'), 'true')
                        self.assertEqual(root.get('bAutoCommit'), 'true')
                        self.assertEqual(root.get('enCareer'), 'ANY_MARTIALART')
                        reward = definition['reward']
                        for field, attr in (('experience','nExpReward'), ('exp_max_level','nExpMaxLevel'),
                                            ('silver','nMoneyReward'), ('xiuwei','nXiuweiReward')):
                            self.assertEqual(reward[field], int(root.get(attr)))
                        goods = [dict(id=int(p.get('dwItemReward')),count=int(p.get('nItemRewardCount')),
                                      bound=p.get('bBinding') == 'true') for p in root.iter('regularItemReward')
                                 if p.get('dwItemReward','0') != '0']
                        self.assertEqual(reward['goods'], goods)
                        self.assertEqual(root.get('commitEvent'), '')
                    else:
                        parent = modern.PARENTS[qid]
                        original = audit['source_evidence']['quests'][str(parent)]
                        child = next(c for c in original['children'] if c['quest'] == qid)
                        self.assertEqual([t['index'] for t in definition['targets']], child['request_indices'])
                        for target in definition['targets']:
                            r = next(r['attributes'] for r in original['requests']
                                     if int(r['attributes']['requestIndex']) == target['index'])
                            self.assertEqual((target['kind'],target['target'],target['trace']),
                                             (r['enumGoal'],int(r['dwGoalParam1']),r['szTraceText']))
        self.assertEqual(modern.TASKS[27203]['targets'][0]['kind'], 'QRT_COMPLETE_EVENT')
        self.assertEqual(modern.TASKS[27203]['targets'][0]['target'], 12011)
        self.assertTrue(modern.TASKS[27203]['blocked'])
        self.assertEqual(modern.TASKS[27203]['reward']['goods'], [dict(id=2002012,count=5,bound=True)])

    def test_regions_and_people_match_original_exports(self):
        source = modern.DATA['source']
        for file_key, sha_key in (('point_file','point_sha256'), ('area_file','area_sha256'),
                                  ('npc_export','npc_export_sha256')):
            self.assertEqual(hashlib.sha256((ROOT/source[file_key]).read_bytes()).hexdigest(), source[sha_key])
        points = ET.fromstring((ROOT/source['point_file']).read_text('utf8').replace('[XlsProp]', 'XlsProp'))
        areas = ET.fromstring((ROOT/source['area_file']).read_text('utf8').replace('[XlsProp]', 'XlsProp'))
        exports = json.loads(Path(source['npc_export']).read_text('utf8'))
        npc_rows = {r['attr']['dwNpcID']: r['attr'] for obj in exports for r in obj['rows'] if r['tag'] == 'mNpcProperty'}
        for definition in modern.TASKS.values():
            for target in definition['targets']:
                if target['kind'] == 'QRT_NPC_TALK':
                    point = next(p for p in points.iter('PointCfg') if p.get('InstanceID') == str(target['instance']))
                    self.assertEqual(point.attrib, target['source']['point_attributes'])
                    self.assertEqual(npc_rows[str(target['target'])], target['source']['npc_attributes'])
                    self.assertEqual(target['position'], {k: int(point.get('Pos'+k.upper())) for k in ('x','y','z')})
                    self.assertEqual(target['layer'], int(point.get('AlignedLayer')))
                    npc = npc_rows[str(target['target'])]
                    self.assertEqual((target['name'],target['avatar'],target['level'],target['direction']),
                                     (npc['szName'],int(npc['iAvatarID']),int(npc['nLevel']),int(point.get('Direction'))))
                elif target['kind'] == 'QRT_ENTER_AREA':
                    area = next(a for a in areas.iter('m_vecArea') if a.get('InstanceID') == str(target['region']['instance_id']))
                    self.assertEqual(area.attrib, target['region']['raw'])
                    self.assertEqual(target['area'], int(area.get('AreaID')))
                    self.assertEqual(target['region']['radius'], int(area.get('LRange')))
                    self.assertEqual(tuple(target['region'][k] for k in ('x','y','z','half_x','half_y','shape')),
                                     (int(area.get('PosX')),int(area.get('PosY')),int(area.get('PosZ')),
                                      int(area.get('LWidth')),int(area.get('LHeight')),area.get('AreaType')))
                    self.assertEqual(target['layer'], int(area.get('AlignedLayer')))
        self.assertEqual(modern.TASKS[27277]['targets'][0]['layer'], 1)


class ModernEntryRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix='story_modern_entry_')
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)/'actor123.json'
        self.role = dict(actor_id=123, career=4, level=70)
        store = PurchaseStore(self.path, 123, {}, wall_clock=lambda: NOW)
        state = deepcopy(store.state)
        state.story_opening = primary(4, 2240)
        state.wallets.update(bound_silver=1234, xiuwei=5678)
        store._commit(state)
        mall = SimpleNamespace(actor=123, store=store, _restore=Mock(), money=Mock(return_value=b'money-sync'))
        self.terrain = SimpleNamespace(pos=(0,0,0,0))

        def sample(*args):
            x,y,z,layer = self.terrain.pos
            return dict(position=(x,y,z/2,layer), physical_position=(x,y,z), z_factor=2)

        self.terrain.player_sample = sample
        catalog = {}
        modern.add_npcs(catalog)
        manifest, functions = catalog[10005]
        world = WorldNpcs(self.role, self.terrain, lambda *a, **kw: None, manifest=manifest, functions=functions)
        self.quick = SimpleNamespace(mall=mall, role=self.role, nonce='b'*32, clock=lambda: NOW,
                                     c=SimpleNamespace(scene_ready=True, npcs=world, experience=None,
                                                       instances=SimpleNamespace(exited_tour_area=None)))
        self.quick.snapshot = lambda proposed: q.build_snapshot(123, NOW, accepted=opening.rows(
            proposed.story_opening, self.role['level'], NOW)[0], committed=opening.rows(
            proposed.story_opening, self.role['level'], NOW)[1])
        self.opening = opening.StoryOpening(self.quick)
        self.service = self.opening.modern
        world.catalog[10001] = (dict(map_id=10001,npcs=[],definitions={}),dict(npcs={}))
        world.bind_story(4, lambda: self.store.state.story_opening['quest'],
                         lambda: self.store.state.story_opening['bits'], lambda: None,
                         lambda: opening.quest_status(self.store.state.story_opening,self.role['level'],NOW),
                         self.service.current)
        world.scene_ready(10005)
        for key, point in world.points.items():
            if point.get('modern_stages'):
                z = point['position']['z']
                world.visible.add(point['actor'])
                world.heights[key] = z/2
                world.height_details[key] = dict(z_factor=2, physical_z=z)
        state = deepcopy(store.state)
        self.assertTrue(self.service.prepare(state))
        store._commit(state)
        self.baseline = self.primary_only()

    @property
    def store(self):
        return self.quick.mall.store

    def primary_only(self):
        return {k: deepcopy(v) for k,v in self.store.state.story_opening.items() if k != modern.FIELD}

    def reload(self):
        saved = deepcopy(self.store.state.story_opening)
        self.quick.mall.store = PurchaseStore(self.path, 123, {}, wall_clock=lambda: NOW)
        self.assertEqual(self.store.state.story_opening, saved)
        self.assertFalse(self.service.prepare(self.store.state))

    def submit(self, qid=None, *, entry=0, mask=0, actor=123, encoded_qid=None):
        qid = self.service.current()['quest'] if qid is None else qid
        body = struct.pack('>IBI', qid if encoded_qid is None else encoded_qid, entry, mask)
        wire = request(q.COMMIT_REQ, actor, body)
        return (self.opening.handle(q.COMMIT_REQ, wire) if encoded_qid is None
                else self.service.handle(q.COMMIT_REQ, wire, qid))

    def talk(self, target, *, index=None, actor=None, qid=None):
        qid = self.service.current()['quest'] if qid is None else qid
        world = self.quick.c.npcs
        person = world.points[str(target['instance'])]
        p = target['position']
        self.terrain.pos = p['x'],p['y'],p['z'],target['layer']
        world.talking = person['actor']
        body = struct.pack('>IQi',qid,person['actor'] if actor is None else actor,
                           target['index'] if index is None else index)
        return self.opening.handle(q.NPC_TALK_REQ, request(q.NPC_TALK_REQ,123,body))

    def finish_targets(self):
        qid = self.service.current()['quest']
        for i,target in enumerate(modern.TASKS[qid]['targets']):
            if self.service.current()['bits'] & (1 << i):
                continue
            if target['kind'] == 'QRT_ENTER_AREA':
                region = target['region']
                self.terrain.pos = region['x'],region['y'],region['z'],target['layer']
                packets = self.service.poll()
            else:
                self.assertEqual(target['kind'], 'QRT_NPC_TALK')
                packets = self.talk(target)
            self.assertIn(q.build_events([(1,(qid,i,1,None))]), packets)

    def advance_to(self, target):
        while self.service.current()['quest'] != target:
            qid = self.service.current()['quest']
            self.finish_targets()
            self.assertIn(q.build_result(q.COMMIT_RSP,qid,0), self.submit())

    def test_prepare_migrates_each_old_route_without_changing_primary_or_rewards(self):
        for career in (0,1,2,3,4,5,7,8,9,13):
            path = opening.SCHOOL_PATHS[career]
            for qid,bits,expected in ((2053,0,False),(2053,1,False),
                                      (path[path.index(2053)+1],0,True),(2240,0,True),(2240,1,True)):
                with self.subTest(career=career,quest=qid,bits=bits):
                    state = deepcopy(self.store.state)
                    state.story_opening = primary(career,qid,bits)
                    before = deepcopy(state)
                    self.assertEqual(self.service.prepare(state), expected)
                    self.assertEqual({k:v for k,v in state.story_opening.items() if k != modern.FIELD},before.story_opening)
                    self.assertEqual(state.wallets,before.wallets)
                    self.assertEqual(state.actor_experience,before.actor_experience)
                    if expected:
                        self.assertEqual(state.story_opening[modern.FIELD]['quest'],27211)
                        self.assertFalse(self.service.prepare(state))
        for career in (6,10,12):
            state = deepcopy(self.store.state)
            state.story_opening = primary(career,opening.SCHOOL_PATHS[career][-1])
            self.assertFalse(self.service.prepare(state))
        self.reload()
        self.assertEqual(self.primary_only(),self.baseline)

    def test_validation_locks_unknown_event_and_receipt_count(self):
        row = deepcopy(self.service.current())
        modern.validate(row)
        for change in (dict(quest=23931),dict(bits=True),dict(bits=2),dict(since=0),dict(receipt=['x']),
                       dict(quest=27203,bits=0,receipt=[]),dict(quest=27203,bits=9,receipt=['b'*32+'.'+'c'*64,'b'*32+'.'+'d'*64])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                modern.validate(dict(row,**change))
        self.advance_to(27203)
        modern.validate(self.service.current())
        held,done = modern.snapshot(self.service.current(),70)
        self.assertEqual([r.quest_id for r in held],[27203])
        self.assertEqual(held[0].counters,(0,)*8)
        self.assertNotIn(27203,done)
        self.assertNotIn(23931,done)

    def test_full_protocol_replay_persists_and_pays_two_parents_once(self):
        for stage in modern.PATH[:-1]:
            self.assertEqual(self.service.current()['quest'],stage)
            if modern.TASKS[stage]['targets']:
                self.assertIn(q.build_result(q.COMMIT_RSP,stage,-1), self.submit())
            self.finish_targets()
            held,done = modern.snapshot(self.service.current(),70)
            self.assertNotIn(stage,done)
            if stage in modern.PARENTS:
                self.assertEqual({r.quest_id for r in held},{stage,modern.PARENTS[stage]})
            self.reload()
            packets = self.submit()
            self.assertIn(q.build_result(q.COMMIT_RSP,stage,0),packets)
            saved = deepcopy(self.store.state)
            self.assertIn(q.build_result(q.COMMIT_RSP,stage,-1),self.submit(stage))
            self.assertEqual(self.store.state,saved)
            self.assertEqual(self.primary_only(),self.baseline)
            paid = len(modern.reward_tokens(self.store.state.story_opening))
            self.assertEqual(self.store.state.wallets['bound_silver'],1234+paid*150000)
            self.assertEqual(self.store.state.wallets['xiuwei'],5678+paid*23250)
            self.assertEqual(xp.view(self.store.state,self.role)['current'],paid*13250)
        self.reload()
        self.assertEqual(len(modern.reward_tokens(self.store.state.story_opening)),2)
        self.assertEqual(self.store.state.wallets['bound_silver'],301234)
        self.assertEqual(self.store.state.wallets['xiuwei'],52178)
        self.assertEqual(xp.view(self.store.state,self.role)['current'],26500)

    def test_area_membership_requires_current_map_layer_scene_and_physical_sample(self):
        target = modern.TASKS[27211]['targets'][0]
        r = target['region']
        before = deepcopy(self.store.state)
        for pos in ((r['x']+r['radius'],r['y'],r['z'],0),(r['x'],r['y'],r['z'],1)):
            self.terrain.pos = pos
            self.assertEqual(self.service.poll(),[])
            self.assertEqual(self.store.state,before)
        self.terrain.pos = r['x'],r['y'],r['z'],0
        for field,value in (('scene_ready',False),):
            setattr(self.quick.c,field,value)
            self.assertEqual(self.service.poll(),[])
            setattr(self.quick.c,field,True)
        for field in ('pending','instance'):
            self.store.state.travel[field] = {'test':True}
            self.assertEqual(self.service.poll(),[])
            self.store.state.travel[field] = None
        self.quick.c.npcs.map_id = 10010
        self.assertEqual(self.service.poll(),[])
        self.quick.c.npcs.map_id = 10005
        with patch.object(self.quick.c.npcs,'_refresh_native_position',return_value=None):
            self.assertEqual(self.service.poll(),[])
        self.assertEqual(self.store.state,before)
        self.assertIn(q.build_events([(1,(27211,0,1,None))]),self.service.poll())
        self.assertEqual(self.service.poll(),[])

    def test_npc_request_uses_original_index_identity_distance_and_layer(self):
        self.advance_to(27212)
        target = modern.TASKS[27212]['targets'][1]
        before = deepcopy(self.store.state)
        self.talk(target,index=1)
        self.talk(target,actor=999)
        self.assertEqual(self.store.state,before)
        person = self.quick.c.npcs.points[str(target['instance'])]
        p = target['position']
        body = struct.pack('>IQi',27212,person['actor'],2)
        for pos in ((p['x']+300,p['y'],p['z'],0),(p['x'],p['y'],p['z']+300,0),(p['x'],p['y'],p['z'],1)):
            self.terrain.pos = pos
            self.quick.c.npcs.talking = person['actor']
            self.service.handle(q.NPC_TALK_REQ,request(q.NPC_TALK_REQ,123,body),27212)
            self.assertEqual(self.store.state,before)
        self.terrain.pos = p['x'],p['y'],p['z'],0
        self.quick.c.npcs.talking = None
        self.service.handle(q.NPC_TALK_REQ,request(q.NPC_TALK_REQ,123,body),27212)
        self.assertEqual(self.store.state,before)
        self.assertIn(q.build_events([(1,(27212,1,1,None))]), self.talk(target))
        self.assertEqual(self.service.current()['bits'],2)
        saved = deepcopy(self.store.state)
        self.assertNotIn(q.build_events([(1,(27212,1,1,None))]),self.talk(target))
        self.assertEqual(self.store.state,saved)
        self.assertIn(q.build_result(q.COMMIT_RSP,27212,-1), self.submit())
        self.advance_to(27277)
        target = modern.TASKS[27277]['targets'][0]
        self.assertEqual(target['layer'],1)
        self.assertIn(q.build_events([(1,(27277,0,1,None))]), self.talk(target))

    def test_locked_event_cannot_be_completed_or_rewarded_by_requests_outside_entry(self):
        self.advance_to(27203)
        before = deepcopy(self.store.state)
        geometry = json.loads((ROOT/'static/identity/fishing_geometry_catalog.json').read_text('utf8'))
        area = next(r for r in geometry['maps']['10005']['rows'] if r['instance_id']==300694)
        self.terrain.pos = area['x']+area['half_x']+1,area['y'],area['z'],int(area['raw']['AlignedLayer'])
        self.assertEqual(self.service.poll(),[])
        for mask in (0,1,0xffffffff):
            self.assertIn(q.build_result(q.COMMIT_RSP,27203,-1),self.submit(mask=mask))
        body = struct.pack('>IQi',27203,0,0)
        self.service.handle(q.NPC_TALK_REQ,request(q.NPC_TALK_REQ,123,body),27203)
        self.assertEqual(self.store.state,before)
        self.assertFalse(any(i.template_id==2002012 for i in self.store.state.items))
        self.reload()
        self.assertEqual(self.service.current()['quest'],27203)

    def test_reward_save_failure_is_atomic_and_retry_pays_once(self):
        self.advance_to(27201)
        before = deepcopy(self.store.state)
        raw = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('modern-save-failure')):
            self.assertIn(q.build_result(q.COMMIT_RSP,27201,-1),self.submit())
        self.assertEqual(self.store.state,before)
        self.assertEqual(self.path.read_bytes(),raw)
        self.reload()
        self.assertIn(q.build_result(q.COMMIT_RSP,27201,0),self.submit())
        self.assertEqual(xp.view(self.store.state,self.role)['current'],13250)
        self.assertEqual(len(modern.reward_tokens(self.store.state.story_opening)),1)

    def test_experience_cap_and_upgrade_service_keep_independent_receipt(self):
        self.role['level'] = 72
        self.advance_to(27201)
        self.assertIn(q.build_result(q.COMMIT_RSP,27201,0),self.submit())
        self.assertEqual(xp.view(self.store.state,self.role)['current'],0)
        self.assertEqual(self.store.state.wallets['bound_silver'],151234)
        self.assertEqual(len(modern.reward_tokens(self.store.state.story_opening)),1)
        self.role['level'] = 70
        self.advance_to(27202)
        state = deepcopy(self.store.state)
        state.actor_experience = dict(level=70,current=xp_thresholds()[(4,70)]-1,extra=0,extra_ratio=0)
        self.store._commit(state)
        before = deepcopy(self.store.state)
        self.assertIn(q.build_result(q.COMMIT_RSP,27202,-1),self.submit())
        self.assertEqual(self.store.state,before)

        def commit_upgrade(proposed, source, token):
            self.assertEqual(source,'story')
            self.assertIn(token,modern.reward_tokens(proposed.story_opening))
            key = experience.journal_key(123,source,token)
            proposed.gm_history[key] = dict(command=dict(action='experience_reward',source=source,token=token),
                result=dict(_kind=experience.KIND,_pending_role_write=False,previous_level=70,level=71,career=4))
            self.store._commit(proposed)
            self.role['level'] = proposed.actor_experience['level']
            return []

        self.quick.c.experience = SimpleNamespace(commit=Mock(side_effect=commit_upgrade))
        self.assertIn(q.build_result(q.COMMIT_RSP,27202,0),self.submit())
        self.assertEqual(self.role['level'],71)
        self.assertEqual(xp.view(self.store.state,self.role)['current'],13249)
        self.quick.c.experience.commit.assert_called_once()
        self.reload()
        self.assertEqual(self.primary_only(),self.baseline)

    def test_request_envelope_and_parent_cannot_skip_children(self):
        before = deepcopy(self.store.state)
        for kwargs in (dict(actor=124),dict(encoded_qid=27212),dict(mask=1),dict(entry=4)):
            self.assertIn(q.build_result(q.COMMIT_RSP,27211,-1),self.submit(**kwargs))
        self.assertIn(q.build_result(q.COMMIT_RSP,27201,-1),self.submit(27201))
        for mid,rsp,body in ((q.ACCEPT_REQ,q.ACCEPT_RSP,struct.pack('>IB',27211,0)),
                             (q.CANCEL_REQ,q.CANCEL_RSP,struct.pack('>I',27211))):
            self.assertIn(q.build_result(rsp,27211,-1),self.service.handle(mid,request(mid,123,body),27211))
        self.assertIsNone(self.service.handle(q.COMMIT_REQ,b'',23931))
        self.assertEqual(self.store.state,before)

    def test_shared_snapshot_status_and_original_npc_provider(self):
        status = opening.quest_status(self.store.state.story_opening,70,NOW)
        self.assertTrue({2240,27201,27211} <= status['accepted'])
        self.assertTrue(set(modern.TASKS) <= status['known'])
        self.assertTrue(set(modern.TASKS).isdisjoint(opening.GROUPS))
        self.assertFalse(set(modern.TASKS) & status['committed'])
        world = self.quick.c.npcs
        point = world.points['2628']
        self.assertFalse(world._story_visible(point))
        self.finish_targets()
        self.submit()
        self.assertTrue(world._story_visible(point))
        held,_ = opening.rows(self.store.state.story_opening,70,NOW)
        parent = next(r for r in held if r.quest_id==27201)
        self.assertEqual(parent.counters,(1,0,0,0,0,0,0,0))
        self.advance_to(27203)
        status = opening.quest_status(self.store.state.story_opening,70,NOW)
        self.assertTrue({2240,27203} <= status['accepted'])
        self.assertTrue(set(modern.PATH[:-1]) <= status['committed'])
        self.assertNotIn(23931,status['accepted'])
        self.assertNotIn(23931,status['committed'])
        self.assertFalse(world._story_visible(point))
        self.assertEqual(self.primary_only(),self.baseline)


class ModernEntryCatalogTests(unittest.TestCase):
    def test_add_npcs_is_idempotent_and_preserves_existing_points(self):
        catalog = {}
        modern.add_npcs(catalog)
        saved = deepcopy(catalog)
        modern.add_npcs(catalog)
        self.assertEqual(catalog,saved)
        manifest,_ = catalog[10005]
        self.assertEqual(len(manifest['npcs']),6)
        self.assertEqual({p['instance_id'] for p in manifest['npcs']},{2628,2629,2630,2640,2641,2536})
        for point in manifest['npcs']:
            self.assertEqual(len(point['modern_stages']),1)
        point = manifest['npcs'][0]
        del point['modern_stages']
        saved = deepcopy(catalog)
        modern.add_npcs(catalog)
        self.assertEqual(catalog,saved)
        point['template_id'] += 1
        with self.assertRaisesRegex(ValueError,'地图实例冲突'):
            modern.add_npcs(catalog)


class ModernEntryIntegrationTests(unittest.TestCase):
    def test_formal_session_dispatch_reload_and_reward_without_registration_patches(self):
        from gm_online_level import OnlineLevel
        from native_dungeon_runtime import MAPS, POLICY
        from native_travel_catalog import tables, transfer_location
        from static import test_story_opening as replay
        from static.world_mobs.test_world_mob_runtime import Terrain

        h = replay.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        (h.fixture.root/'offline_dungeon_rules.json').write_text(json.dumps(
            dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))),encoding='utf8')
        h.session = h.fixture.session = h.fixture.fresh()
        h.fixture.login(h.session)
        h.start(4)
        OnlineLevel(h.session)(h.session.active[2],h.session.role,dict(action='set_level',level=70),'e'*32)
        state = deepcopy(h.store.state)
        state.story_opening = primary(4,2240,1)
        state.actor_experience = dict(level=70,current=xp_thresholds()[(4,70)]-1,extra=0,extra_ratio=0)
        quick = h.session.calendar.force_quick
        quick.story.prepare(state)
        h.store._commit(state)
        baseline = {k:deepcopy(v) for k,v in h.store.state.story_opening.items() if k != modern.FIELD}
        balances = dict(h.store.state.wallets)
        starting_xp = xp.view(h.store.state,h.session.role)['current']
        terrain = Terrain()
        h.session.npcs.terrain = h.session.dungeon.terrain = terrain
        school = opening.SCHOOLS[4]
        h.session.travel.story_transfer(school['transfer'],transfer_location(tables()[1][school['transfer']]))
        h.late_story_load(10005)
        self.assertEqual(quick.story.modern.current()['quest'],27211)

        def reload():
            saved = deepcopy(h.store.state.story_opening)
            h.session = h.fixture.fresh()
            h.fixture.login(h.session)
            h.fixture.select(h.session,h.role)
            h.store = h.session.active[2].store
            h.session.npcs.terrain = h.session.dungeon.terrain = terrain
            h.late_story_load(h.session.travel.location['map_id'])
            self.assertEqual(h.store.state.story_opening,saved)

        for stage in modern.PATH[:-1]:
            self.assertEqual(h.store.state.story_opening[modern.FIELD]['quest'],stage)
            for i,target in enumerate(modern.TASKS[stage]['targets']):
                if target['kind'] == 'QRT_ENTER_AREA':
                    r = target['region']
                    terrain.pos = r['x'],r['y'],r['z'],target['layer']
                    packets = h.session.calendar.force_quick.story.poll()
                else:
                    p = target['position']
                    terrain.pos = p['x'],p['y'],p['z'],target['layer']
                    world = h.session.npcs
                    h.late_story_poll(world,h.session.dungeon)
                    actor = world.points[str(target['instance'])]['actor']
                    h.send(0xcdc,struct.pack('>Q',actor))
                    self.assertEqual(world.talking,actor)
                    packets = h.send(q.NPC_TALK_REQ,struct.pack('>IQi',stage,actor,target['index']))
                self.assertIn(q.build_events([(1,(stage,i,1,None))]),packets)
            if stage in (27212,27277):
                reload()
            h.submit(stage)
            self.assertEqual({k:v for k,v in h.store.state.story_opening.items() if k != modern.FIELD},baseline)
            paid = len(modern.reward_tokens(h.store.state.story_opening))
            self.assertEqual(h.store.state.wallets.get('bound_silver',0),balances.get('bound_silver',0)+paid*150000)
            self.assertEqual(h.store.state.wallets.get('xiuwei',0),balances.get('xiuwei',0)+paid*23250)
            current = xp.view(h.store.state,h.session.role)
            self.assertEqual(current['level'],70 if not paid else 71)
            self.assertEqual(current['current'],starting_xp if not paid else paid*13250-1)
        reload()
        self.assertEqual(h.store.state.story_opening[modern.FIELD]['quest'],27203)
        self.assertEqual(len(modern.reward_tokens(h.store.state.story_opening)),2)
        before = deepcopy(h.store.state)
        h.submit(27203,-1)
        h.submit(27202,-1)
        self.assertEqual(h.store.state,before)
        status = opening.quest_status(h.store.state.story_opening,h.session.role['level'],int(quick.clock()))
        self.assertIn(27203,status['accepted'])
        self.assertTrue({27201,27202} <= status['committed'])
        self.assertNotIn(23931,status['accepted'])
        self.assertNotIn(23931,status['committed'])
        from native_role_store import load_roles
        saved_role = next(r for r in load_roles(h.fixture.root/'offline_roles.json') if r['actor_id']==h.role['actor_id'])
        self.assertEqual(saved_role['level'],71)
        journals = [r for r in h.store.state.gm_history.values() if r['result'].get('_kind')==experience.KIND]
        self.assertEqual(len(journals),1)
        self.assertIn(journals[0]['command']['token'],modern.reward_tokens(h.store.state.story_opening))
        self.assertFalse(journals[0]['result']['_pending_role_write'])

    def test_checkpoint_85_2053_commit_through_two_modern_parents_to_locked_27203(self):
        from gm_online_level import OnlineLevel
        from native_role_store import load_roles
        from native_travel_catalog import tables, transfer_location
        from static import test_story_opening as replay
        from static.world_mobs.test_world_mob_runtime import Terrain

        h = replay.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        self.addCleanup(lambda: h.session.close())
        h.start(4)
        # 合法85级章节检查点，非fresh成长全链；2053后不重建进度或回执。
        OnlineLevel(h.session)(h.session.active[2],h.session.role,dict(action='set_level',level=85),'d'*32)
        state = deepcopy(h.store.state)
        state.story_opening = primary(4,2053)
        story = h.session.calendar.force_quick.story
        self.assertEqual(h.session.role['level'],opening.SCHOOL_TARGETS[2160][0]['target'])
        self.assertGreaterEqual(story.quick.clock(),opening.LEVEL_SEAL_RELEASES[7])
        story.prepare(state)
        self.assertNotIn(modern.FIELD,state.story_opening)
        h.store._commit(state)
        actor = h.role['actor_id']
        starting_xp = xp.view(h.store.state,h.session.role)
        seals = sum(item.count for item in h.store.state.items if item.template_id==1200031 and item.flags&1)
        self.assertEqual(h.store.state.story_opening['bits'],0)
        self.assertIn(q.build_events([(1,(2053,0,1,None))]),story.poll())
        self.assertEqual(h.store.state.story_opening['bits'],1)
        h.submit(2053)
        self.assertEqual(h.store.state.story_opening['quest'],2201)
        self.assertEqual(h.store.state.story_opening['bits'],0)
        branch = h.store.state.story_opening[modern.FIELD]
        self.assertEqual((branch['quest'],branch['bits'],branch['receipt']),(27211,0,[]))
        self.assertEqual(sum(item.count for item in h.store.state.items
                             if item.template_id==1200031 and item.flags&1),seals+1)
        self.assertEqual(xp.view(h.store.state,h.session.role),starting_xp)
        primary_baseline = {k:deepcopy(v) for k,v in h.store.state.story_opening.items() if k != modern.FIELD}
        balances = dict(h.store.state.wallets)
        terrain = Terrain()
        h.session.npcs.terrain = h.session.dungeon.terrain = terrain
        school = opening.SCHOOLS[4]
        h.session.travel.story_transfer(school['transfer'],transfer_location(tables()[1][school['transfer']]))
        h.late_story_load(10005)

        def assets(saved):
            return deepcopy(dict(items=saved.items,equipped=saved.equipped,wallets=saved.wallets,
                                 powers=saved.powers,actor_experience=saved.actor_experience))

        fixed_assets = assets(h.store.state)
        del fixed_assets['wallets']

        def cold_reload():
            progress = deepcopy(h.store.state.story_opening)
            saved_assets = assets(h.store.state)
            cold = PurchaseStore(h.store.path,actor,h.store.policies,wall_clock=h.store.wall_clock)
            self.assertEqual(cold.state.story_opening,progress)
            self.assertEqual(assets(cold.state),saved_assets)
            h.session.close()
            h.session = h.fixture.session = h.fixture.fresh()
            h.fixture.login(h.session)
            h.fixture.select(h.session,h.role)
            h.store = h.session.active[2].store
            h.session.npcs.terrain = h.session.dungeon.terrain = terrain
            h.late_story_load(h.session.travel.location['map_id'])
            self.assertEqual(h.session.role['actor_id'],actor)
            self.assertEqual(h.session.role['level'],85)
            self.assertEqual(h.store.state.story_opening,progress)
            self.assertEqual(assets(h.store.state),saved_assets)
            self.assertEqual(xp.view(h.store.state,h.session.role),starting_xp)
            saved_role = next(r for r in load_roles(h.fixture.root/'offline_roles.json') if r['actor_id']==actor)
            self.assertEqual(saved_role['level'],85)

        def reject_unchanged(qid):
            saved = deepcopy(h.store.state)
            raw = h.store.path.read_bytes()
            h.submit(qid,-1)
            self.assertEqual(h.store.state,saved)
            self.assertEqual(h.store.path.read_bytes(),raw)

        paid = []
        for index,stage in enumerate(modern.PATH[:-1]):
            self.assertEqual(h.store.state.story_opening[modern.FIELD]['quest'],stage)
            for i,target in enumerate(modern.TASKS[stage]['targets']):
                if target['kind'] == 'QRT_ENTER_AREA':
                    r = target['region']
                    terrain.pos = r['x'],r['y'],r['z'],target['layer']
                    packets = h.session.calendar.force_quick.story.poll()
                else:
                    p = target['position']
                    terrain.pos = p['x'],p['y'],p['z'],target['layer']
                    world = h.session.npcs
                    h.late_story_poll(world,h.session.dungeon)
                    npc = world.points[str(target['instance'])]['actor']
                    h.send(0xcdc,struct.pack('>Q',npc))
                    self.assertEqual(world.talking,npc)
                    packets = h.send(q.NPC_TALK_REQ,struct.pack('>IQi',stage,npc,target['index']))
                self.assertIn(q.build_events([(1,(stage,i,1,None))]),packets)
            h.submit(stage)
            self.assertEqual(h.store.state.story_opening[modern.FIELD]['quest'],modern.PATH[index+1])
            self.assertEqual({k:v for k,v in h.store.state.story_opening.items() if k != modern.FIELD},primary_baseline)
            if stage in (27201,27202):
                self.assertEqual(modern.TASKS[stage]['reward']['exp_max_level'],71)
                paid.append(stage)
            self.assertEqual(len(modern.reward_tokens(h.store.state.story_opening)),len(paid))
            expected_wallets = dict(balances)
            if paid:
                expected_wallets['bound_silver'] = balances.get('bound_silver',0)+sum(modern.TASKS[qid]['reward']['silver'] for qid in paid)
                expected_wallets['xiuwei'] = balances.get('xiuwei',0)+sum(modern.TASKS[qid]['reward']['xiuwei'] for qid in paid)
            self.assertEqual(h.store.state.wallets,expected_wallets)
            current_assets = assets(h.store.state)
            del current_assets['wallets']
            self.assertEqual(current_assets,fixed_assets)
            self.assertEqual(xp.view(h.store.state,h.session.role),starting_xp)
            self.assertEqual(h.session.role['level'],85)
            if stage in (27201,27202):
                reject_unchanged(stage)
                cold_reload()

        self.assertEqual(paid,[27201,27202])
        self.assertEqual(h.store.state.wallets['bound_silver']-balances.get('bound_silver',0),300000)
        self.assertEqual(h.store.state.wallets['xiuwei']-balances.get('xiuwei',0),46500)
        branch = h.store.state.story_opening[modern.FIELD]
        self.assertEqual((branch['quest'],branch['bits']),(27203,0))
        self.assertIn('blocked',modern.TASKS[27203])
        reject_unchanged(27203)
        reject_unchanged(2053)
        cold_reload()
        reject_unchanged(27203)
        status = opening.quest_status(h.store.state.story_opening,85,int(h.session.calendar.force_quick.clock()))
        self.assertTrue({2200,2201,27203} <= status['accepted'])
        self.assertTrue({2053,27201,27202} <= status['committed'])
        self.assertNotIn(27203,status['committed'])
        self.assertNotIn(23931,status['accepted'])
        self.assertNotIn(23931,status['committed'])


if __name__ == '__main__':
    unittest.main()
