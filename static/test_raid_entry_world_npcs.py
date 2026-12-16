"""Original raid service NPC: source joins, measured ground and scoped talk."""
import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_world_npcs import WorldNpcs
from npc_terrain import TerrainBridge

class RaidEntryWorldTests(unittest.TestCase):
    def test_only_original_npc_and_entry_root_spawn_after_measured_height(self):
        actor=281475032260659;sent=[];bridge=TerrainBridge();bridge.bind(sent.append)
        world=WorldNpcs(dict(actor_id=actor),bridge,lambda *a,**k:None)
        world.scene_ready(10004)
        point=world.points['4469']
        self.assertEqual((point['template_id'],point['x'],point['y']),(20110039,123503,101988))
        self.assertEqual(point['definition']['name'],'离玉堂')
        self.assertEqual((point['definition']['type'],point['definition']['selectable']),(1,1))
        self.assertEqual(world.visible,set())
        bridge.receive(dict(kind='npc_player_sample',scene=world.scene,actor=str(actor),map_id=10004,
            position=[123503,101988,12340,0],physical_position=[123503,101988,24680],z_factor=2))
        self.assertEqual(world.poll_replies(),[])
        query=sent[-1];self.assertEqual(query['type'],'npc_height_query')
        reply=dict(query['payload'],kind='npc_height_result')
        reply['points']=[dict(key='4469',x=123503,y=101988,ok=True,wire_z=12340,physical_z=24680,z_factor=2)]
        self.assertTrue(bridge.receive(reply))
        packets=world.poll_replies()
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x58d])
        self.assertEqual(world.heights['4469'],12340)
        talk=world._talk_response(point['actor'])
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in talk],[0xb,0xce5])
        self.assertIn((2011003900).to_bytes(4,'big'),talk[1])
        self.assertNotIn((2011003904).to_bytes(4,'big'),talk[1])
        world.scene_ready(10011)
        self.assertNotIn('4469',world.points)

if __name__=='__main__':unittest.main()
