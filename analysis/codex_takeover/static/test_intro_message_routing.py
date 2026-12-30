"""Real message envelope -> real TerrainBridge -> real scoped intro feedback."""
from pathlib import Path
from types import SimpleNamespace as NS
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_dungeon_intro_bridge as fixtures
from npc_terrain import route_bridge_message

class RoutingTests(unittest.TestCase):
    def fixture(self):
        f=fixtures.IntroBridgeTests();f.setUp();self.assertTrue(f.start());return f

    def test_real_prepared_then_started_envelopes_reach_controller_queue(self):
        f=self.fixture()
        for status in ('prepared','started'):
            payload=f.reply(status=status)
            self.assertTrue(route_bridge_message(f.t,dict(type='send',payload=payload)))
            self.assertEqual(f.bridge.take_events(),[payload])

    def test_real_native_failure_is_forwarded_instead_of_silent_timeout(self):
        f=self.fixture();payload=f.reply(status='failed',reason='original signature lookup')
        self.assertTrue(route_bridge_message(f.t,dict(type='send',payload=payload)))
        self.assertEqual(f.bridge.take_events(),[payload])

    def test_bridge_rejects_foreign_or_replayed_envelope(self):
        f=self.fixture();bad=f.reply(actor=str(f.scope.actor+1))
        self.assertFalse(route_bridge_message(f.t,dict(type='send',payload=bad)))
        good=f.reply();self.assertTrue(route_bridge_message(f.t,dict(type='send',payload=good)))
        self.assertFalse(route_bridge_message(f.t,dict(type='send',payload=good)))
        self.assertEqual(f.bridge.take_events(),[good])

    def test_only_typed_owned_result_kinds_are_forwarded(self):
        seen=[];bridge=NS(receive=lambda payload:seen.append(payload) or True)
        for kind in ('npc_height_result','npc_player_sample','boss_intro_camera_result'):
            p=dict(kind=kind);self.assertTrue(route_bridge_message(bridge,dict(type='send',payload=p)))
        self.assertEqual(len(seen),3)
        for msg in (None,{},dict(type='error',payload=dict(kind='boss_intro_camera_result')),
                    dict(type='send',payload='text'),dict(type='send',payload=dict(kind='failed'))):
            self.assertFalse(route_bridge_message(bridge,msg))
        self.assertFalse(route_bridge_message(None,dict(type='send',payload=dict(kind='boss_intro_camera_result'))))
        self.assertEqual(len(seen),3)

if __name__=='__main__':unittest.main()
