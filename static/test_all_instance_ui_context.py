"""Expanded original exit controls retain exact scene/actor ownership."""
from pathlib import Path
import sys,unittest,uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from npc_terrain import TerrainBridge
from native_all_instance_events import bindings

class ExpandedExitContextTests(unittest.TestCase):
    def test_all_exact_contexts_and_null_exit_only(self):
        b=TerrainBridge();sent=[];b.bind(sent.append);actor=281475032260659
        self.assertEqual(len(bindings()),65)
        for mid,event in bindings().items():
            with self.subTest(map_id=mid):
                scene=uuid.uuid4().hex;b.activate(scene,actor,mid)
                self.assertTrue(b.set_instance_ui(scene,actor,123,mid,expanded=True))
                ctx=sent[-1]['payload']
                self.assertEqual(ctx,dict(active=True,scene=scene,actor=str(actor),map_id=mid,logic_id=event,instance='123'))
                self.assertEqual(event is None,mid==11611)
                with self.assertRaises(ValueError):b.set_instance_ui(scene,actor+1,123,mid,expanded=True)
                b.deactivate();self.assertIsNone(b.instance_ui_context)

    def test_expanded_is_explicit_and_public_map_cannot_arm(self):
        b=TerrainBridge();scene=uuid.uuid4().hex;b.activate(scene,1,11611)
        with self.assertRaises(ValueError):b.set_instance_ui(scene,1,123,11611)
        b.activate(scene,1,10001)
        with self.assertRaises(ValueError):b.set_instance_ui(scene,1,123,10001,expanded=True)
        self.assertIsNone(b.instance_ui_context)

if __name__=='__main__':unittest.main()
