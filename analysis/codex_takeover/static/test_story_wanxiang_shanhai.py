"""山海难逾原资源校验与未替换共享路由的离线生产路径回放。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import unittest
import xml.etree.ElementTree as ET

from build_scene_probe import decode_scene
from camp_protocol import decode_camp_info_body
from native_purchase_store import PurchaseStore
from npc_protocol import build_npc_function_response, build_npc_talk_response
from static import test_story_opening as opening
from static.test_career_session_integration import op
import story_wanxiang_shanhai as shanhai

ROOT = Path(__file__).resolve().parents[1]


class ShanhaiSourceTests(unittest.TestCase):
    def test_original_table_records_match_saved_offsets_and_hashes(self):
        data = shanhai.DATA
        records = [row for row in data['resources'].values() if 'offset' in row]
        records += list(data['npcs'].values()) + data['menus']
        with Path(data['source']['table']).open('rb') as source:
            for row in records:
                with self.subTest(offset=row['offset']):
                    source.seek(row['offset'])
                    raw = source.read(row['length'])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                    self.assertEqual(raw.decode('utf8'), row['xml'])
        parent = data['resources']['parent_quest']
        self.assertEqual(parent['attributes']['dwQuestID'], '9201')
        self.assertIn(dict(tag='dwForwardQuestsIdArray', attributes=dict(v='9200')), parent['children'])
        targets = [c['attributes'] for c in parent['children'] if c['tag']=='request' and 'enumGoal' in c['attributes']]
        self.assertEqual([(r['enumGoal'],r['dwGoalParam1']) for r in targets], [('QRT_COMPLETE_EVENT','18756')])
        self.assertEqual(data['resources']['quest_stage']['attributes']['nID'], '17206')

    def test_original_sfc_frames_paths_and_common_lua(self):
        from compression import zstd
        from static.dungeons.build_all_map_asset_bindings import original_path_hash
        data = shanhai.DATA
        with Path(data['source']['cache']).open('rb') as source:
            magic,version,count = struct.unpack('<III', source.read(12))
            self.assertEqual((magic,version), (0x1a434653,4))
            raw_index = source.read(count*12)
            self.assertEqual(hashlib.sha256(raw_index).hexdigest(), data['source']['cache_index_sha256'])
            index = dict(struct.iter_unpack('<QI', raw_index))
            for key in ('DesignerStats','MonsterPointConfig','public_AreaCfg'):
                row = data['resources'][key]
                with self.subTest(resource=key):
                    if 'original_path' in row:
                        digest = original_path_hash(row['original_path'])
                        self.assertEqual(index[digest], row['archive_offset'])
                    source.seek(row['archive_offset'])
                    size, = struct.unpack('<I', source.read(4))
                    self.assertEqual(size, row['compressed_length'])
                    self.assertEqual(source.tell(), row['frame'])
                    raw = zstd.ZstdDecompressor().decompress(source.read(size))
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                    self.assertEqual(raw.decode('utf8'), row['xml'])
        row = data['resources']['common']
        with Path(row['archive']).open('rb') as source:
            source.seek(row['archive_offset'])
            size, = struct.unpack('<I', source.read(4))
            self.assertEqual(source.tell(), row['frame'])
            raw = zstd.ZstdDecompressor().decompress(source.read(size))
        self.assertEqual(raw, (ROOT/data['source']['common']).read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        self.assertEqual(raw.decode('utf8'), row['lua'])

    def test_original_placement_plane_transfer_area_and_panel_contract(self):
        data = shanhai.DATA
        self.assertEqual((data['parent'],data['quest'],data['event'],data['map']), (9201,17206,18756,521728))
        plane = data['resources']['plane']['attributes']
        self.assertEqual((plane['dwPlaneId'],plane['dwMapId'],plane['dwNormalMapId'],plane['dwRegionId']),
                         ('521728','521728','10097','80036'))
        transfer = data['resources']['transfer']['attributes']
        self.assertEqual(tuple(int(transfer[k]) for k in ('PosX','PosY','PosZ','Direction')),
                         (197777,184122,20900,270))
        points = ET.fromstring(data['resources']['MonsterPointConfig']['xml'].replace('[XlsProp]','XlsProp'))
        source = {int(p.get('InstanceID')):p.attrib for p in points.iter() if p.get('InstanceID')}
        actual = [dict(slot=p['instance_id'],template=p['template_id'],**p['position'],
                       layer=p['layer'],direction=p['direction']) for p in shanhai.STAGE['scene_npcs']['npcs']]
        actual += data['combat']
        self.assertEqual(set(source), set(p['slot'] for p in actual))
        self.assertEqual(len(source), 16)
        for p in actual:
            original = source[p['slot']]
            self.assertEqual(tuple(p[k] for k in ('template','x','y','z','layer','direction')),
                             tuple(int(original[k]) for k in ('TypeId','PosX','PosY','PosZ','AlignedLayer','Direction')))
        areas = ET.fromstring(data['resources']['public_AreaCfg']['xml'].replace('[XlsProp]','XlsProp'))
        area = next(a.attrib for a in areas.iter() if a.get('InstanceID')=='300041')
        self.assertEqual(area['AreaID'], '80036')
        self.assertEqual(shanhai.STAGE['entry_region'], dict(shape=area['AreaType'],
                         **{k:int(area[v]) for k,v in dict(x='PosX',y='PosY',z='PosZ',radius='LRange',layer='AlignedLayer').items()}))
        common = data['resources']['common']['lua']
        self.assertIn('"击退来犯的辽军", 1, 1, "", 11', common)
        self.assertIn('[PathNpc,云中君,521728,19]', common)
        self.assertEqual((shanhai.QUESTION,shanhai.DONE), (2047,2048))
        self.assertEqual(data['scheduling']['kind'], 'offline_reconstruction')
        for p in data['combat']:
            a = data['npcs'][str(p['template'])]['attributes']
            self.assertEqual((a['nLevel'],a['nMAX_HP'],a['dwGang'],a['dwAttitude']), ('93','25000','9','2'))

    def test_original_yunzhong_menu_chain_and_static_entry(self):
        nodes = {int(n['attributes']['iId']):n for n in shanhai.DATA['menus'] if 'iEntryID' in n['attributes']}
        path = (1014045500,1014045501,1014045502,shanhai.CONTINUE)
        for parent,child in zip(path,path[1:]):
            self.assertEqual(nodes[parent]['attributes']['iFunc_type'], '0')
            self.assertIn(str(child), [c['attributes'].get('v') for c in nodes[parent]['children'] if c['tag']=='child_idx'])
        self.assertEqual(nodes[shanhai.CONTINUE]['attributes']['iFunc_type'], '50')
        self.assertEqual(nodes[shanhai.CONTINUE]['attributes']['iEvent_group'], '11')
        entries = json.loads((ROOT/'static/npc/npc_function_entries.json').read_text('utf8'))['rows']
        entry = next(e for e in entries if e['id']==10140455)
        self.assertEqual([f for f in entry['functions'] if f], [path[0]])


class WanxiangShanhaiTests(unittest.TestCase):
    def setUp(self):
        self.game = opening.OpeningTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.world,self.dungeon,self.terrain,self.clock = self.game.late_story_fixture(17959,6,1152)
        skills = self.game.session.active[0]
        skills.clock = skills.entry_skills.clock = self.clock
        self.game.session.profile['fight'] = list(self.game.session.profile['fight'])
        self.game.session.profile['fight'][2:4] = [1000000]*2
        self.game.session.profile['fight'][7:9] = [1000000]*2
        self.game.late_story_load(10097)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=shanhai.QUEST,bits=0)
        self.game.store._commit(state)
        self.primary = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}
        self.wallets = state.wallets.copy()
        self.flow = 40000

    @property
    def event(self):
        return self.dungeon.school_event

    def saved(self):
        state = PurchaseStore(self.game.store.path,self.game.store.actor,self.game.store.policies).state
        self.assertEqual(state.story_opening, self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in state.story_opening.items() if k!='wanxiang'}, self.primary)
        self.assertEqual(state.wallets, self.wallets)
        return state

    def poll(self):
        return self.game.late_story_poll(self.world,self.dungeon)

    def enter(self, expected=0):
        area = shanhai.STAGE['entry_region']
        self.terrain.pos = tuple(area[k] for k in ('x','y','z','layer'))
        self.world._refresh_native_position()
        packets = self.game.session.calendar.force_quick.story.wanxiang.poll()
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual((scene['map_id'],scene['x'],scene['y'],scene['layer']), (shanhai.MAP,197777,184122,0))
        loaded = self.game.late_story_load(shanhai.MAP)
        self.assertIsInstance(self.event, shanhai.WanxiangShanhai)
        self.assertEqual(self.event.step, expected)
        self.assertEqual(self.dungeon.context['plane_id'], shanhai.MAP)
        self.saved()
        return [*packets,*loaded]

    def enemies(self):
        for _ in range(4):
            self.poll()
            if self.dungeon.dungeon_units:
                return tuple(self.dungeon.dungeon_units.values())
            self.terrain.complete()
        self.fail('原辽军战斗布点未生成')

    def attack(self, node):
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        spell = (ROOTS|DIRECT_ONLY)[self.game.role['career']]
        self.clock.now += 5
        self.flow += 1
        self.game.session.handle_request(0x172,request(spell,self.flow,node['actor'],actor=self.game.role['actor_id']))
        for _ in range(18):
            self.clock.now += .1
            self.dungeon.accepted(self.game.session.active[0].poll_replies())

    def defeat(self, node):
        from native_dungeon_runtime import actor_id
        self.terrain.pos = node['physical'][0]-35,*node['physical'][1:]
        before = self.event.step
        index = next(i for i,p in enumerate(shanhai.DATA['combat']) if p['slot']==node['row']['boss_id'])
        for _ in range(4):
            self.attack(node)
            if not node['hp'][0]:
                break
        self.assertEqual(node['hp'][0], 0)
        expected = before | sum(1 << i for i,p in enumerate(shanhai.DATA['combat'])
                                if actor_id(self.dungeon.instance,p['slot']) in self.dungeon.context['dead'])
        self.assertEqual(self.event.step, expected)
        self.assertEqual(self.event.step & (before | (1 << index)), before | (1 << index))
        self.assertIn(node['actor'], self.dungeon.context['dead'])
        self.assertTrue(self.dungeon.context['casts'])
        self.saved()

    def clear(self):
        nodes = self.enemies()
        for node in nodes:
            self.defeat(node)
        self.assertEqual(self.event.step, shanhai.QUESTION)
        self.assertEqual(self.dungeon.context['phase'], 'active')
        packets = self.poll()
        self.assertFalse(self.dungeon.dungeon_units)
        return packets

    def talk(self, slot):
        point = self.world.points[str(slot)]
        self.terrain.pos = (*[point['position'][k] for k in ('x','y','z')],point['layer'])
        self.poll()
        actor = point['actor']
        packets = self.game.send(0xcdc,struct.pack('>Q',actor))
        self.assertIn(build_npc_talk_response(actor,npc_type=point['definition']['type']), packets)
        return actor

    def choose(self, actor, function=shanhai.CONTINUE, expected=-1, params=0):
        packets = self.game.send(0x151a,struct.pack('>QiI',actor,function,params)+bytes(4*params))
        self.assertIn(build_npc_function_response(actor,function,error=expected), packets)
        return packets

    def test_eleven_real_skill_deaths_menu_exit_and_parent_delivery(self):
        self.enter()
        self.assertEqual(len(self.enemies()), 11)
        packets = self.clear()
        camp = decode_camp_info_body(next(p[12:] for p in packets if op(p)==0x100f))
        self.assertFalse(camp.hostile(9))
        self.game.submit(shanhai.QUEST,-1)
        self.game.submit(9201,-1)
        actor = self.talk(19)
        self.assertNotIn(self.world.points['7']['actor'], self.world.visible)
        self.choose(actor, expected=0)
        self.assertEqual(self.event.step, shanhai.DONE)
        self.assertEqual(self.dungeon.context['phase'], 'complete')
        self.choose(actor)
        self.game.submit(shanhai.QUEST,-1)
        old = self.event
        packets = self.poll()
        self.assertIn(0x3fd, map(op,packets))
        self.assertIn(old.cue(789308), packets)
        self.game.late_story_load(10097)
        self.saved()
        self.game.submit(shanhai.QUEST)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'], 9201)
        self.saved()
        self.game.submit(9201)
        parent = shanhai.DATA['resources']['parent_quest']['attributes']
        self.wallets.update(bound_silver=self.wallets.get('bound_silver',0)+int(parent['nMoneyReward']),
                            xiuwei=self.wallets.get('xiuwei',0)+int(parent['nXiuweiReward']))
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'], 17207)
        self.game.submit(9201,-1)
        self.game.submit(shanhai.QUEST,-1)
        self.saved()

    def test_repeated_scene_ready_and_reentry_keep_kill_mask(self):
        loaded = self.enter()
        camp = decode_camp_info_body(next(p[12:] for p in reversed(loaded) if op(p)==0x100f))
        self.assertTrue(camp.hostile(9))
        nodes = self.enemies()
        killed = nodes[0]
        self.defeat(killed)
        expected = self.event.step
        old = self.event
        packets = self.game.late_story_load(shanhai.MAP)
        self.assertIs(self.event, old)
        for p in packets:
            if op(p)==0x100f:
                self.assertTrue(decode_camp_info_body(p[12:]).hostile(9))
        self.assertEqual(self.event.step, expected)
        self.dungeon.reset()
        self.game.late_story_load(shanhai.MAP)
        self.assertIsNot(self.event, old)
        self.assertEqual(len(self.enemies()), 10)
        self.assertNotIn(killed['actor'], self.dungeon.dungeon_units)
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(0x3fd, map(op,packets))
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], expected)
        self.enter(expected)
        self.assertEqual({n['row']['boss_id'] for n in self.enemies()}, set(range(9,19)))
        self.defeat(self.enemies()[0])
        self.assertEqual(self.event.step & expected, expected)

    def test_player_revival_keeps_real_defeats_and_remaining_enemies(self):
        self.enter()
        self.defeat(self.enemies()[0])
        self.poll()
        expected = self.event.step
        remaining = set(self.dungeon.dungeon_units)
        state = copy.deepcopy(self.game.store.state)
        state.powers[0] = 0,state.powers[0][1]
        self.game.store._commit(state)
        self.poll()
        self.assertEqual(self.game.store.state.powers[0][0], 0)
        self.clock.now += 5
        self.poll()
        self.assertGreater(self.game.store.state.powers[0][0], 0)
        self.assertEqual(self.event.step, expected)
        self.assertEqual(set(self.dungeon.dungeon_units), remaining)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], expected)

    def test_region_entry_rejects_wrong_layer_distance_and_dead_player(self):
        area = shanhai.STAGE['entry_region']
        runtime = self.game.session.calendar.force_quick.story.wanxiang
        for pos in ((area['x'],area['y'],area['z'],area['layer']+1),
                    (area['x']+area['radius']+1,area['y'],area['z'],area['layer'])):
            self.terrain.pos = pos
            self.assertFalse(any(op(p)==0x3fd for p in runtime.poll()))
            self.assertIsNone(self.game.store.state.travel['instance'])
        self.terrain.pos = tuple(area[k] for k in ('x','y','z','layer'))
        state = copy.deepcopy(self.game.store.state)
        alive = state.powers[0]
        state.powers[0] = 0,alive[1]
        self.game.store._commit(state)
        self.assertFalse(any(op(p)==0x3fd for p in runtime.poll()))
        state.powers[0] = alive
        self.game.store._commit(state)
        self.enter()

    def test_death_proposals_reject_wrong_target_live_hp_and_duplicate_mark(self):
        self.enter()
        node,other,*_ = self.enemies()
        before = copy.deepcopy(self.game.store.state)
        with self.assertRaisesRegex(ValueError,'实际致命'):
            self.event.defeated(copy.deepcopy(before.story_opening['wanxiang']),node['row']['boss_id'])
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            self.event.prepare_death(copy.deepcopy(before),node)
        proposal = copy.deepcopy(before)
        proposal.travel['instance']['hp'][str(node['actor'])][0] = 0
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            self.event.prepare_death(proposal,dict(node))
        # 同一个内部范围伤害事务先登记全部目标HP，再登记多个独立击败位。
        proposal.travel['instance']['hp'][str(other['actor'])][0] = 0
        self.event.prepare_death(proposal,node)
        self.event.prepare_death(proposal,other)
        self.assertEqual(proposal.story_opening['wanxiang']['bits'], 3)
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            self.event.prepare_death(proposal,node)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], 0)
        self.assertEqual(self.dungeon.context['casts'], [])
        self.defeat(node)

    def test_menu_requires_clear_original_actor_talk_range_layer_and_no_params(self):
        self.enter()
        self.choose(self.world.points['19']['actor'])
        self.clear()
        actor = self.talk(19)
        self.choose(actor,params=1)
        self.assertIsNone(self.game.send(0x151a,struct.pack('>QiI',actor,1014045502,0)))
        self.assertEqual(self.event.step, shanhai.QUESTION)
        self.terrain.pos = (*self.terrain.pos[:3],self.terrain.pos[3]+1)
        self.world._refresh_native_position()
        self.choose(actor)
        actor = self.talk(19)
        x,y,z,layer = self.terrain.pos
        self.terrain.pos = x+10000,y,z,layer
        self.world._refresh_native_position()
        self.choose(actor)
        actor = self.talk(19)
        self.choose(self.world.points['7']['actor'])
        state = copy.deepcopy(self.game.store.state)
        alive = state.powers[0]
        state.powers[0] = 0,alive[1]
        self.game.store._commit(state)
        self.choose(actor)
        state.powers[0] = alive
        self.game.store._commit(state)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], shanhai.QUESTION)
        self.choose(actor,expected=0)


if __name__=='__main__':
    unittest.main()
