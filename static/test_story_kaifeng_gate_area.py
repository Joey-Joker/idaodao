"""开封20413/20414原矩形整数边界；隔离检查点，不是新角色整链。"""
import copy
import hashlib
from math import trunc
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

import quest_protocol as quest
import story_opening as main
from identity_fishing_regions import RegionCatalog
from native_items import NormalItem, build_result
from native_purchase_store import ItemPolicy, PurchaseStore
from native_world_npcs import WorldNpcs
from npc_terrain import TerrainBridge
from static.audit_story_wudu_shendao_objective_source import area_poll_probe
from static.test_career_session_integration import partner_request

ROOT = Path(__file__).resolve().parents[1]


class KaifengGateAreaTests(unittest.TestCase):
    def test_original_region_integer_dimensions_and_both_targets(self):
        raw = (ROOT/'static/identity/fishing_regions/map10012_AreaCfg.xml_54691773.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         'bcf96121daefeea061e32d63e856c3f5b8c1ffa80aed0b4eab56eb918f615994')
        row, = (n.attrib for n in ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp')).findall('./m_vecArea/m_vecArea')
                if n.attrib['AreaID']=='80007')
        self.assertEqual((row['InstanceID'],row['LHeight'],row['LWidth'],row['AlignedLayer']),
                         ('300008','1000','3042.739746','0'))
        region, = RegionCatalog().regions(10012,80007)
        self.assertEqual(region['raw'],row)
        expected = dict(x=187176,y=126654,z=4006,layer=0,shape='AREA_SHAPE_RECTANGLE',half_x=1000,half_y=3042)
        for qid in (20413,20414):
            with self.subTest(qid=qid):
                target, = main.SCHOOL_TARGETS[qid]
                self.assertEqual(target['region'],expected)
                self.assertEqual(target['layer'],0)
                self.assertEqual(main.SCHOOL_MAPS[qid],10012)

    def test_area_edges_and_fractional_exterior_use_real_sample_and_store(self):
        for dx,dy,accepted in ((1000,0,True),(-1000,0,True),(1000.25,0,False),
                               (0,3042,True),(0,-3042,True),(0,3042.25,False),(0,-3042.25,False)):
            with self.subTest(dx=dx,dy=dy):
                result = area_poll_probe(20413,0,(187176+dx,126654+dy,4006),route=4)
                self.assertEqual(result['advanced'],int(accepted),result)
                self.assertEqual(result['save_unchanged'],not accepted)
                self.assertTrue(result['persisted'])
                self.assertTrue(result['rewards_unchanged'])
                self.assertEqual(quest.EVENT_NOTIFY in result['opcodes'],accepted)
                self.assertNotIn(quest.EVENT_NOTIFY,result['duplicate_opcodes'])

    def test_area_wrong_map_and_layer_do_not_advance(self):
        for fields in (dict(map_id=10013),dict(layer=1)):
            with self.subTest(fields=fields):
                result = area_poll_probe(20413,0,(187176,126654,4006),route=4,**fields)
                self.assertEqual(result['advanced'],0)
                self.assertTrue(result['save_unchanged'])
                self.assertTrue(result['persisted'])
                self.assertTrue(result['rewards_unchanged'])

    def test_letter_use_edges_reject_exterior_without_consuming_or_paying(self):
        for dy,layer,accepted in ((3042,0,True),(-3042,0,True),(3042.25,0,False),
                                  (-3042.25,0,False),(0,1,False)):
            with self.subTest(dy=dy,layer=layer), tempfile.TemporaryDirectory(prefix='kaifeng_letter_',dir=ROOT/'tmp') as directory:
                store = PurchaseStore(Path(directory)/'isolated_actor.json',900000000000204,
                                      {10512008:ItemPolicy('normal')})
                state = copy.deepcopy(store.state)
                path = main.SCHOOL_PATHS[4]
                state.story_opening = dict(quest=20414,bits=0,since=1000,route=4,receipt=[
                    'a'*32+'.'+format(qid,'064x') for qid in path[:path.index(20414)] if qid in main.PAID])
                state.items.append(NormalItem(10512008,900000001,1,0))
                store._commit(state)
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                scene = 'b'*32
                terrain = TerrainBridge(clock=lambda:1000)
                terrain.activate(scene,store.actor,10012)
                pos = (187176,126654+dy,4006)
                sample = dict(kind='npc_player_sample',scene=scene,actor=str(store.actor),map_id=10012,
                              position=[trunc(pos[0]),trunc(pos[1]),2003,layer],physical_position=list(pos),z_factor=2)
                self.assertTrue(terrain.receive(sample))
                world = SimpleNamespace(map_id=10012,terrain=terrain,scene=scene,owner=store.actor,ready=True,
                                        position=tuple(sample['position']),physical_position=None)
                world._refresh_native_position = lambda:WorldNpcs._refresh_native_position(world)
                quick = SimpleNamespace(mall=SimpleNamespace(store=store,actor=store.actor),
                    c=SimpleNamespace(npcs=world,scene_ready=True,travel=SimpleNamespace(location=dict(map_id=10012))))
                story = main.StoryOpening(quick)
                body = struct.pack('>BBHBIHHHi',3,2,0,0,0,1,0,0,783)
                inner = partner_request(0x3e80,store.actor,body)
                packets = story.use_quest_item(inner)
                self.assertIn(build_result(3,0 if accepted else -1,10512008,783),packets)
                self.assertEqual(store.state.story_opening['bits'],int(accepted))
                self.assertEqual(store.path.read_bytes()==saved,not accepted)
                restored = PurchaseStore(store.path,store.actor,store.policies).state
                self.assertEqual(restored.story_opening,store.state.story_opening)
                for attr in ('items','equipped','wallets','actor_experience','travel'):
                    self.assertEqual(getattr(restored,attr),getattr(before,attr))
                self.assertEqual(restored.story_opening['receipt'],before.story_opening['receipt'])
                self.assertEqual(quest.EVENT_NOTIFY in [int.from_bytes(p[4:8],'big') for p in packets],accepted)
                after = store.path.read_bytes()
                duplicate = story.use_quest_item(inner)
                self.assertIn(build_result(3,-1,10512008,783),duplicate)
                self.assertEqual(store.path.read_bytes(),after)


if __name__=='__main__':
    unittest.main()
