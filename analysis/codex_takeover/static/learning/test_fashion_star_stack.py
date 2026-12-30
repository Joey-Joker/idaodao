import copy
import struct
import unittest
from unittest.mock import patch

from fashion_skill_protocol import build_skill_change
from fashion_star_stack import BASE, BASE_STATUSES, EXIT_ROLL, JOIN, LEAVE, MEMBER, ROOT, STACK, action_row
from native_buff_protocol import build_buff_add, build_buff_remove
from native_items import NormalItem
from npc_protocol import build_npc_leave
import test_fashion_youyu_auto_session as session
from test_skill_books import use
from common_motion_protocol import _one


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class StarStackTests(unittest.TestCase):
    def setUp(self):
        f=self.f=session.YouyuAutoSessionTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        role=f.f.create(0)
        self.host,self.guest=f.fresh(),f.fresh()
        f.ready(self.host)
        f.ready(self.guest,role)
        for player in (self.host,self.guest):
            c=player.c
            store=c.active[2].store
            draft=copy.deepcopy(store.state)
            draft.items=[NormalItem(2020304,88,1,0,flags=1)]
            store._commit(draft)
            c.active[2]._restore()
            self.entry(player).clock=c.fashion_summons.clock=c.world_mobs.clock=lambda:f.now
            f.sample(player)
            learned=c.handle_request(0x3e80,use(actor=self.entry(player).actor))
            self.assertTrue(any(opcode(p)==0x187 for p in learned))
            self.assertIn(JOIN,c.profile['_literal_book_skills'])
            f.pump(player,learned)
            f.pump(player)
        self.group=self.spawn()
        self.base,=self.group['actors']
        self.star=self.group['star_stack']

    @staticmethod
    def entry(player):
        return player.c.active[0].entry_skills

    def request(self, player, spell, flow, target=0):
        if target:
            body=struct.pack('>IIHBQffQB',spell,spell,flow,1,target,0.,0.,target,0)
        else:
            body=struct.pack('>IIHBffQB',spell,spell,flow,3,0.,0.,0,0)
        return player.c.handle_request(0x172,self.f.owned(player,0x172,body))

    def height(self, player):
        message=next(v['payload'] for v in reversed(player.sent) if v['type']=='npc_height_query')
        points=[dict(v,ok=True,wire_z=1500,physical_z=3000,z_factor=2) for v in message['points']]
        self.assertTrue(player.terrain.receive(dict(message,kind='npc_height_result',points=points)))
        return message['points']

    def spawn(self,flow=1):
        self.f.sample(self.host)
        self.assertEqual(self.request(self.host,ROOT,flow),[])
        self.height(self.host)
        self.f.pump(self.host)
        return self.host.c.fashion_summons.groups[ROOT]

    def own(self,player):
        e=self.entry(player)
        return e.state['buffs'].get(str(e.actor),{}) if e.state else {}

    def test_join_leave_and_base_retirement_through_two_live_connections(self):
        f,a,b=self.f,self.host,self.guest
        ae,be=self.entry(a),self.entry(b)
        self.assertEqual(opcode(f.pump(b,self.request(b,JOIN,2,self.base))[0]),0x17d)
        self.assertIn(self.star['birth_packet'],f.pump(b))
        f.sample(b,x=10140)
        self.assertEqual(opcode(f.pump(b,self.request(b,JOIN,2,self.base))[0]),0x17d)
        f.sample(b,battle=True)
        self.assertEqual(opcode(f.pump(b,self.request(b,JOIN,2,self.base))[0]),0x17d)
        f.sample(b)
        with patch.object(b.c.active[2].store,'_commit',side_effect=OSError('star join test write')):
            self.assertEqual(opcode(f.pump(b,self.request(b,JOIN,2,self.base))[0]),0x17d)
        self.assertEqual(self.star['members'],{})
        self.assertNotIn(str(MEMBER),self.own(b))

        packets=f.pump(b,self.request(b,JOIN,2,self.base))
        membership=self.own(b)[str(MEMBER)]
        player_effect=build_buff_add(be.actor,MEMBER,self.base,membership['serial'],0,
                                     statuses=BASE_STATUSES,run_forever=True)
        mark=self.star['marks'][str(STACK)]
        npc_effect=build_buff_add(self.base,STACK,be.actor,mark['serial'],0,run_forever=True)
        self.assertIn(player_effect,packets)
        self.assertLess(packets.index(npc_effect),packets.index(player_effect))
        self.assertIn(build_skill_change(LEAVE,forget=False,source_type=1),packets)
        self.assertTrue(be.handles(LEAVE))
        self.assertEqual(self.request(b,JOIN,2,self.base),[])
        self.assertEqual(opcode(f.pump(b,self.request(b,JOIN,3,self.base))[0]),0x17d)
        f.pump(b)
        self.assertIn(player_effect,f.pump(a))

        self.assertIn(0x15f,map(opcode,f.pump(a,self.request(a,JOIN,3,self.base))))
        self.assertEqual(set(self.star['members']),{ae.actor,be.actor})
        self.assertEqual(self.star['marks'][str(STACK)]['layers'],2)
        previous=self.star['marks'][str(STACK)]
        f.pump(b)

        exit_packets=f.pump(b,self.request(b,LEAVE,4))
        self.assertTrue(be.last_result['accepted'],be.last_result)
        self.assertIn(build_buff_remove(be.actor,MEMBER,membership['serial']),exit_packets)
        self.assertFalse(be.handles(LEAVE))
        self.assertIn(build_skill_change(LEAVE,forget=True,source_type=1),exit_packets)
        f.now=max(f.now,be.pending['next_at'])+.01
        f.sample(b)
        exit_packets+=f.pump(b)
        points=self.height(b)
        self.assertEqual(points[-1]['x']-points[0]['x'],600)
        exit_packets+=f.pump(b)
        roll,=[p for p in exit_packets if opcode(p)==0x15f and int.from_bytes(p[12:16],'big')==EXIT_ROLL]
        event_ids=[];offset=38
        for _ in range(roll[37]):
            event_ids.append(roll[offset])
            offset=_one(roll,offset)
        self.assertIn(31,event_ids)
        self.assertEqual(set(self.star['members']),{ae.actor})
        mark=self.star['marks'][str(STACK)]
        self.assertEqual((mark['layers'],mark['source']),(1,ae.actor))
        remaining=f.pump(a)
        self.assertIn(build_buff_remove(self.base,STACK,previous['serial']),remaining)
        self.assertIn(build_buff_add(self.base,STACK,ae.actor,mark['serial'],0,run_forever=True),remaining)
        self.assertIn(str(MEMBER),self.own(a))

        f.sample(b)
        self.assertIn(0x15f,map(opcode,f.pump(b,self.request(b,JOIN,5,self.base))))
        fresh=self.own(b)[str(MEMBER)]
        self.assertNotEqual(fresh['serial'],membership['serial'])
        removed=f.pump(a,a.c.fashion_summons.clear_group(ROOT))
        self.assertIn(build_npc_leave(self.base),removed)
        self.assertNotIn(str(MEMBER),self.own(a))
        remote=f.pump(b)
        self.assertIn(build_buff_remove(b.c.role['actor_id'],MEMBER,fresh['serial']),remote)
        self.assertIn(build_buff_remove(self.base,BASE,1),remote)
        self.assertIn(build_npc_leave(self.base),remote)
        self.assertFalse(be.handles(LEAVE))

    def test_leaving_releases_the_pose_even_when_the_roll_cannot_pay_its_cost(self):
        f,b=self.f,self.guest
        f.pump(b)
        f.pump(b,self.request(b,JOIN,2,self.base))
        entry=self.entry(b)
        marker=self.own(b)[str(MEMBER)]
        store=b.c.active[2].store
        draft=copy.deepcopy(store.state)
        draft.powers[1]=(0,draft.powers[1][1])
        store._commit(draft)
        f.sample(b)
        packets=f.pump(b,self.request(b,LEAVE,3))
        self.assertTrue(entry.last_result['accepted'],entry.last_result)
        self.assertIn(build_buff_remove(entry.actor,MEMBER,marker['serial']),packets)
        self.assertFalse(entry.handles(LEAVE))
        f.pump(b)
        self.assertFalse(self.star['members'])

    def test_original_bound_allows_the_first_and_fortieth_slots(self):
        row=action_row(JOIN)
        frame,=row['functions']['LogicFunc']['frames']
        entry=self.entry(self.host)
        scope=self.host.c.fashion_summons._scope()
        state=entry.fresh_state(scope)
        for count,expected in ((0,True),(39,True),(40,False)):
            with self.subTest(count=count):
                self.assertIs(entry.condition(frame['conditions'],state,dict(star_stack_layers=count)),expected)
