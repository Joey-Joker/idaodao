import struct
import unittest
from unittest.mock import patch

import fashion_jiujiule as cat
import test_fashion_panda_summons as fixture
from cooldown_protocol import CooldownRow,decode_cooldown
from native_buff_protocol import build_buff_add,build_buff_remove
from npc_protocol import build_npc_leave


def opcode(packet):
    return int.from_bytes(packet[4:8],'big')


class JiujiuleTests(unittest.TestCase):
    case=fixture.PandaSummonTests.case
    error=fixture.PandaSummonTests.error
    sample=fixture.PandaSummonTests.sample
    height=fixture.PandaSummonTests.height

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog=fixture.PandaSummonTests.catalog
        cls.profiles=fixture.PandaSummonTests.profiles

    def setUp(self):
        fixture.PandaSummonTests.start(self,book=2020345)

    def cast(self,flow):
        return self.c.handle_request(0x172,fixture.selected_cast(cat.ROOT,flow))

    def placement(self,flow,*,allowed=True):
        self.assertEqual(self.cast(flow),[])
        height=self.sent[-1]['payload']
        self.assertEqual(height['points'],[dict(key='cat-ghost',x=9900,y=20000,layer=0)])
        self.height(delta=12)
        self.assertEqual(self.m.poll(),[])
        job=self.sent[-1]
        self.assertEqual(job['type'],'fashion_placement_query')
        query=job['payload']
        self.assertEqual((query['skill_id'],query['position']),(cat.ROOT,[10000.,20000.,3000.]))
        self.assertTrue(self.terrain.receive(dict(self.sample(),placement_sequence=2)))
        self.assertTrue(self.terrain.receive(dict(query,kind='fashion_placement_result',known=True,
                             cylinder_ok=allowed,summon_ok=None,sample_sequence=2)))

    def test_book_spawns_one_npc_on_confirmed_ground_and_expires_once(self):
        self.placement(1)
        output=self.m.poll()
        spawn,=[packet[12:]for packet in output if opcode(packet)==0x58d]
        npc,=struct.unpack_from('>Q',spawn,0x2e)
        delta=struct.unpack_from('>I',spawn,0x36)[0]-7
        self.assertEqual(struct.unpack_from('>iiiB',spawn,0x19),(9900,20000,1512,0))
        self.assertEqual(struct.unpack_from('>ifB',spawn,0x41+delta),(cat.NPC,0.,90))
        self.assertEqual(struct.unpack_from('>Q',spawn,0xd5+delta+8)[0],fixture.ACTOR)
        self.assertEqual([packet for packet in output if opcode(packet)==0x161],
                         [build_buff_add(npc,cat.EFFECT,npc,1,0,run_forever=True)])
        cooldowns=[row for packet in output if opcode(packet)==0x4269
                   for row in decode_cooldown(packet)[1]]
        self.assertEqual(cooldowns,[CooldownRow(1,cat.ROOT,300000,300000),
                                    CooldownRow(0,0,1000,1000)])
        self.assertEqual(self.cast(1),[])
        self.assertIn(0x17d,map(opcode,self.cast(2)))
        self.now+=299.99
        self.assertEqual(self.m.poll(),[])
        self.now=400.
        self.assertEqual(self.m.poll(),[build_buff_remove(npc,cat.EFFECT,1),build_npc_leave(npc)])
        self.assertEqual(self.m.poll(),[])

    def test_battle_space_movement_and_store_rejection_leave_no_entity_or_cooldown(self):
        self.sample(battle=2)
        sent=len(self.sent)
        self.assertIn(0x17d,map(opcode,self.cast(1)))
        self.assertEqual(len(self.sent),sent)
        self.sample()
        self.placement(2,allowed=False)
        self.assertIn(0x17d,map(opcode,self.m.poll()))
        self.placement(3)
        self.sample(x=10025)
        self.assertIn(0x17d,map(opcode,self.m.poll()))
        self.sample()
        self.placement(4)
        with patch.object(self.store,'_commit',side_effect=OSError('write failure'))as commit:
            self.assertIn(0x17d,map(opcode,self.m.poll()))
        commit.assert_called_once()
        self.assertFalse(self.m.groups)
        self.assertFalse(self.m.cooldowns)
        self.assertFalse(self.m.seen)
        self.assertIsNone(self.m.pending)
        self.placement(4)
        self.assertIn(0x58d,map(opcode,self.m.poll()))

    def test_the_books_other_action_has_its_own_timed_player_effect(self):
        import audit_normal_skill_routes as audit

        audit.fixture.RuntimeTests.setUpClass()
        route=audit.RouteCase(self.c.profile)
        self.addCleanup(route.close)
        entry=route.skills.entry_skills
        route.route(20201851,1);route.drain()
        self.assertTrue(entry.last_result['accepted'],route.events[-8:])
        buff=entry.state['buffs'][str(entry.actor)]['402320']
        self.assertIn(build_buff_add(entry.actor,402320,entry.actor,buff['serial'],60000),route.outputs)
        self.assertNotIn(0x58d,map(opcode,route.outputs))
        route.route(20201851,2)
        self.assertFalse(entry.last_result['accepted'])
        route.clock.advance(60.01)
        self.assertIn(build_buff_remove(entry.actor,402320,buff['serial']),entry.poll())
