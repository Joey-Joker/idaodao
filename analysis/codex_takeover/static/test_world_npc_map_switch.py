"""Original entry NPC uses the same guarded terrain/interaction service."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_world_npcs import WorldNpcs,npc_actor_id

class MapSwitchTests(unittest.TestCase):
    def test_default_catalog_switches_original_mengchangfeng_and_back(self):
        world=WorldNpcs({'actor_id':0x10000034fa033},None,lambda *a,**kw:None)
        original=set(world.points)
        world.scene_ready(10011)
        self.assertTrue(world.ready)
        self.assertTrue({'959','960'} <= {key for key,p in world.points.items() if not p.get('force_task')})
        self.assertEqual(sum(bool(p.get('force_task')) for p in world.points.values()),36)
        self.assertEqual({p['template_id'] for p in world.points.values() if p.get('force_task')},
                         {31120139,31120140,31120143,31120138,31120168,2430023,2430019,2430021,31120166,31120193,31120194,31120221,
                          31120200,31120201,31120202,31120203,31120204,31120205})
        npc=world.points['959']
        self.assertEqual((npc['template_id'],npc['x'],npc['y']),(10105543,206257,130542))
        self.assertEqual(npc['actor'],npc_actor_id(10011,959))
        self.assertEqual(world.functions['npcs']['10105543']['unconditional_roots'],[1010554303])
        world.scene_ready(10003);self.assertFalse(world.ready)
        world.scene_ready(10001);self.assertTrue(world.ready);self.assertEqual(set(world.points),original)
    def test_map_without_npc_catalog_keeps_scene_until_explicit_reset(self):
        events=[]
        world=WorldNpcs({'actor_id':0x10000034fa033},None,lambda *a,**kw:events.append((a,kw)))
        self.assertNotIn(10003,world.catalog)
        world.scene_ready(10003);scene=world.scene
        self.assertFalse(world.ready);self.assertEqual(world.map_id,10003)
        self.assertEqual(world.scene_ready(10003),[])
        self.assertEqual(world.scene,scene);self.assertEqual(len(events),1)
        world.reset();world.scene_ready(10003)
        self.assertNotEqual(world.scene,scene);self.assertEqual(len(events),2)

if __name__=='__main__':unittest.main()
