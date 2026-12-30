"""Regression for the original 17-rank ground cast that returned 17D."""

from pathlib import Path
import struct
import copy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from career_session import create_career_handlers
from cooldown_protocol import CooldownRow,decode_cooldown
from native_dungeon_packets import _cast_layout
from native_shenbing_ground import GROUP, ground_ranks
from npc_terrain import TerrainBridge


ACTOR = 281475032260659
SCENE = 'e'*32
MAP = 10034
REQUEST = bytes.fromhex(
    '000000480000017200000000000088c300010000034fa03300000172'
    '47caef80074d3b0d00040200000000000195df0001f57400006765'
    'bfc90fdb4ccccd00000000000000000000'
)


def opcodes(packets):
    return [int.from_bytes(p[4:8], 'big') for p in packets]


class GroundCastTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.sent = []
        self.events = []
        self.terrain = TerrainBridge(clock=lambda: self.now)
        self.terrain.bind(self.sent.append)
        root = Path(__file__).resolve().parents[2]
        self.c = create_career_handlers(root / 'player_speed_candidate.dat',
            lambda kind, **details: self.events.append((kind, details)), terrain=self.terrain)[0]
        self.c.shenbing_ground.clock = lambda: self.now
        self.c.role = dict(actor_id=ACTOR)
        self.c.npcs = SimpleNamespace(scene=SCENE, map_id=MAP, poll_replies=lambda: [])
        self.c.scene_ready = True
        self.c.profile = dict(_shenbing_skills=[20266011])
        self.state = SimpleNamespace(shenbing={'rows': {13: {'level': 17}}},
                                     powers={0: (10, 10)}, travel={})
        self.c.active = [SimpleNamespace(entry_skills=None), object(),
                         SimpleNamespace(store=SimpleNamespace(state=self.state))]
        self.terrain.activate(SCENE, ACTOR, MAP)
        self.assertTrue(self.terrain.receive(dict(kind='npc_player_sample', scene=SCENE,
            actor=str(ACTOR), map_id=MAP, position=[103800,128200,26469,0],
            physical_position=[103800,128200,52938], z_factor=2)))

    def reply(self, *, ok=True):
        query = self.sent[-1]['payload']
        points = [dict(query['points'][0], ok=ok, wire_z=26470, physical_z=52940, z_factor=2)]
        self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))

    def test_real_packet_queues_one_query_and_uses_current_rank(self):
        self.assertEqual(self.c.handle_request(0x172, REQUEST), [])
        self.assertEqual(self.c.handle_request(0x172, REQUEST), [])
        self.assertEqual(len([msg for msg in self.sent if msg['type'] == 'npc_height_query']), 1)
        self.reply()
        out = self.c.poll_replies()
        self.assertEqual(opcodes(out), [0x15f, 0x58d, 0x161, 0x15f, 0x4269])
        self.assertEqual(int.from_bytes(out[0][12:16], 'big'), GROUP)
        self.assertEqual(struct.unpack_from('>iii', out[1], 12+0x19), (103903,128372,26470))
        self.assertEqual(int.from_bytes(out[2][24:28], 'big'), 1199087)
        self.assertEqual(int.from_bytes(out[3][12:16], 'big'), 20266013)
        self.assertEqual(int.from_bytes(out[3][16:24], 'big'), ACTOR)
        self.assertEqual(_cast_layout(out[3])[0], [self.c.shenbing_ground.summon['actor']])
        self.assertEqual(decode_cooldown(out[4])[1],
                         [CooldownRow(1,GROUP,300000,300000),CooldownRow(1,20266011,300000,300000)])
        self.assertEqual(self.events[-1][1]['root'], 20266011)
        self.assertEqual(self.c.handle_request(0x172, REQUEST), [])
        changed_flow = REQUEST[:36] + b'\0\x05' + REQUEST[38:]
        self.assertEqual(opcodes(self.c.handle_request(0x172, changed_flow)), [0x17d,0x1343])
        self.now += 1.2
        follow = self.c.poll_replies()
        self.assertEqual(opcodes(follow), [0x161])
        self.assertEqual(int.from_bytes(follow[0][24:28], 'big'), 20266101)
        self.assertEqual(self.c.shenbing_ground.poll(), [])
        self.now += 4.8
        self.assertEqual(opcodes(self.c.shenbing_ground.poll()), [0x597])

    def test_no_charge_on_failed_terrain_or_after_map_transfer(self):
        self.c.handle_request(0x172, REQUEST)
        self.reply(ok=False)
        self.assertEqual(opcodes(self.c.shenbing_ground.poll()), [0x17d,0x1343])
        self.assertEqual(self.c.shenbing_ground.cooldowns, {})
        self.c.handle_request(0x172, REQUEST)
        self.reply()
        self.c.npcs.scene = 'different'
        self.assertEqual(self.c.shenbing_ground.poll(), [])
        self.assertEqual(self.c.shenbing_ground.cooldowns, {})

    def test_private_dungeon_id_scopes_dynamic_summon_but_is_not_npc_placement_id(self):
        self.c.instance_id = 17420135840131602531
        self.assertEqual(self.c.handle_request(0x172, REQUEST), [])
        self.reply()
        out = self.c.shenbing_ground.poll()
        self.assertEqual(opcodes(out), [0x15f, 0x58d, 0x161, 0x15f, 0x4269])
        name_length = struct.unpack_from('>I', out[1], 12+0x36)[0]
        self.assertEqual(struct.unpack_from('>i', out[1], 12+0x89+name_length-7)[0], 0)
        self.assertEqual(self.c.shenbing_ground.summon['scope'][3], self.c.instance_id)
        self.now += 1.2
        self.c.instance_id += 1
        self.assertEqual(self.c.shenbing_ground.poll(), [])
        self.assertIsNone(self.c.shenbing_ground.summon)

    def test_group_alias_does_not_grant_an_unowned_skill(self):
        self.state.shenbing['rows'][13]['level'] = 7
        self.assertEqual(opcodes(self.c.handle_request(0x172, REQUEST)), [0x17d,0x1343])
        self.assertFalse(self.c.shenbing_ground.pending)
        self.assertEqual(len(ground_ranks()), 25)

    def test_scene_reentry_syncs_only_remaining_time_for_the_current_role_and_rank(self):
        ground=self.c.shenbing_ground
        self.c.handle_request(0x172, REQUEST)
        self.reply()
        ground.poll()
        self.c.npcs.scene='another-scene'
        self.now+=6.25
        self.state.shenbing['rows'][13]['level']=28
        self.c.profile['_shenbing_skills']=[20266301,202663011]
        packet,=ground.sync_cooldown()
        self.assertEqual(decode_cooldown(packet)[1],
                         [CooldownRow(1,skill,293750,300000) for skill in (GROUP,20266301,202663011)])
        self.c.role['actor_id']=ACTOR+1
        self.assertEqual(ground.sync_cooldown(),[])
        self.c.role['actor_id']=ACTOR
        self.now+=293.75
        self.assertEqual(ground.sync_cooldown(),[])

    def test_damage_pulses_start_after_the_channel_and_stop_at_buff_expiry(self):
        self.c.handle_request(0x172, REQUEST)
        self.reply()
        self.c.shenbing_ground.poll()
        with patch('native_shenbing_ground_damage.pulse', return_value=[]) as damage:
            for elapsed, count in ((1.,0),(1.21,1),(1.56,2),(2.21,3),(3.21,6),(4.36,10),(5.21,10)):
                self.now = 100.+elapsed
                self.c.shenbing_ground.poll()
                self.c.shenbing_ground.poll()
                self.assertEqual(damage.call_count,count)

    def test_each_original_rank_window_contains_exactly_ten_separate_rounds(self):
        for level in(8,12,17,32):
            with self.subTest(level=level):
                self.c.shenbing_ground.summon=None;self.c.shenbing_ground.pending=None
                self.c.shenbing_ground.cooldowns.clear();self.c.shenbing_ground.seen.clear();self.now=100.
                self.state.shenbing['rows'][13]['level']=level
                self.c.profile['_shenbing_skills']=[ground_ranks()[level].root]
                self.c.handle_request(0x172,REQUEST);self.reply();self.c.shenbing_ground.poll()
                interval=ground_ranks()[level].damage_lifetime/10000
                with patch('native_shenbing_ground_damage.pulse',return_value=[])as damage:
                    for index in range(10):
                        self.now=101.2+interval*index+.001
                        self.c.shenbing_ground.poll();self.c.shenbing_ground.poll()
                        self.assertEqual(damage.call_count,index+1)
                    self.now=101.2+ground_ranks()[level].damage_lifetime/1000+.001
                    self.c.shenbing_ground.poll();self.assertEqual(damage.call_count,10)

    def test_briefly_delayed_poll_keeps_ten_rounds_but_never_runs_after_the_window(self):
        self.c.handle_request(0x172,REQUEST);self.reply();self.c.shenbing_ground.poll()
        with patch('native_shenbing_ground_damage.pulse',return_value=[])as damage:
            self.now=102.26;self.c.shenbing_ground.poll();self.assertEqual(damage.call_count,4)
            self.now=104.36;self.c.shenbing_ground.poll();self.assertEqual(damage.call_count,10)
            self.now=104.71;self.c.shenbing_ground.poll();self.assertEqual(damage.call_count,10)

    def test_authored_rank_damage_windows_and_air_unlock(self):
        ranks = ground_ranks()
        self.assertEqual([ranks[i].damage_lifetime for i in (8, 12, 16, 17, 32)], [1500,2500,3500,3500,3500])
        self.assertEqual([ranks[i].radius for i in (8,17,31,32)], [600,600,600,1000])
        self.assertTrue(self.terrain.receive(dict(kind='npc_player_sample', scene=SCENE,
            actor=str(ACTOR), map_id=MAP, position=[103800,128200,26490,0],
            physical_position=[103800,128200,52980], z_factor=2,
            native_air=dict(policy='original-owned-air-fields-read-only', known=True,
                            flags=0x40000, forced=0, extra=0, value=True))))
        self.assertEqual(opcodes(self.c.handle_request(0x172, REQUEST)), [0x17d,0x1343])
        self.assertFalse(self.c.shenbing_ground.pending)
        self.state.shenbing['rows'][13]['level'] = 20
        self.c.profile['_shenbing_skills'] = [20266101]
        self.assertEqual(self.c.handle_request(0x172, REQUEST), [])
        self.reply()
        self.assertEqual(opcodes(self.c.shenbing_ground.poll()), [0x15f,0x58d,0x161,0x15f,0x4269])

    def test_stalled_poll_cannot_extend_damage_into_original_silent_buff_tail(self):
        self.c.handle_request(0x172, REQUEST)
        self.reply()
        self.c.shenbing_ground.poll()
        with patch('native_shenbing_ground_damage.pulse', return_value=[]) as damage:
            self.now += 4.71  # 1.2s chant + 3.5s active damage, before 4s Buff expires.
            self.c.shenbing_ground.poll()
            damage.assert_not_called()


class GroundDamageTests(unittest.TestCase):
    def ten_round_fixture(self):
        from native_shenbing_ground import GroundCast
        from static.dungeons import test_dungeon_runtime as fixture
        fixture.RuntimeTests.setUpClass();f=fixture.RuntimeTests();f.setUp();self.addCleanup(f.doCleanups)
        f.spawn();f.c.dungeon=f.rt;f.rt.intros=None;target=f.rt.boss['actor']
        proposed=copy.deepcopy(f.store.state);proposed.travel['instance']['hp'][str(target)]=[10**7,10**7]
        f.store._commit(proposed);f.rt.boss['hp']=(10**7,10**7)
        scope=(fixture.ACTOR,10940,f.rt.scene,f.rt.instance)
        ground=GroundCast(f.c,f.terrain,lambda*a,**k:None,clock=f.clock)
        ground._scope=lambda:scope
        ground.summon=dict(scope=scope,plan=ground_ranks()[17],position=f.rt.boss['physical'],actor=(2<<48)|12345,
            flow=4,direction=0.,pulse=0,pulse_at=100.,follow_at=100.,follow=None,damage_until=103.5,expires=106.)
        return f,ground,target

    def test_ten_rounds_use_ten_atomic_hp_settlements_and_original_per_round_coefficient(self):
        f,ground,target=self.ten_round_fixture();original_words=ground.summon['plan'].damage_words
        before=f.store.state.travel['instance']['hp'][str(target)][0]
        with patch.object(f.store,'_commit',wraps=f.store._commit)as write:
            for index in range(10):
                f.clock.now=100.+index*.35+.001
                packets=ground.poll();self.assertEqual(opcodes(packets),[0x15f,0xda3])
                ground.poll();self.assertEqual(write.call_count,index+1)
        events=[values for event,values in f.events if event=='shenbing_ground_damage_committed']
        self.assertEqual([v['pulse']for v in events],list(range(10)))
        self.assertTrue(all(v['damage']>0 for v in events))
        after=f.store.state.travel['instance']['hp'][str(target)][0]
        self.assertEqual(before-after,sum(v['damage']for v in events))
        self.assertEqual(ground.summon['plan'].damage_words,original_words)
        self.assertEqual(len(f.store.state.travel['instance']['casts']),10)

    def test_ten_round_io_retry_keeps_the_same_receipt_and_does_not_duplicate_hp_damage(self):
        f,ground,target=self.ten_round_fixture();before=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('isolated write failure')):
            self.assertEqual(ground.poll(),[])
        self.assertEqual(f.store.path.read_bytes(),before);self.assertEqual(ground.summon['pulse'],0)
        for index in range(10):
            f.clock.now=100.251+index*.35;ground.poll()
        events=[values for event,values in f.events if event=='shenbing_ground_damage_committed']
        self.assertEqual([v['pulse']for v in events],list(range(10)))
        self.assertEqual(len(f.store.state.travel['instance']['casts']),10)

    def test_target_route_uses_same_timer_and_syncs_the_ground_shortcut(self):
        from native_shenbing_active import project
        from native_shenbing_ground import GroundCast
        from static.combat import audit_normal_skill_routes as audit

        root=202663011
        progress=dict(rows={13:dict(level=28,zhiliao={},zhuhun=0)},qls_enabled=0,last_toggle=0)
        profile=audit.load_profiles(130)[5]
        profile['_shenbing_skills']=[20266301,root]
        profile['skills']+=profile['_shenbing_skills']
        audit.fixture.RuntimeTests.setUpClass()
        case=audit.RouteCase(project(profile,progress));self.addCleanup(case.close)
        case.c.skill_facts=SimpleNamespace(height=lambda *_:0,grounded=lambda *_:True)
        case.store.state.shenbing=progress
        ground=GroundCast(case.c,case.f.terrain,case.emit,clock=case.clock)
        case.c.shenbing_ground=ground
        entry=case.skills.entry_skills
        ground.cooldowns[entry.actor]=101.
        disk=case.store.path.read_bytes()
        case.route(root,54)
        self.assertFalse(entry.last_result['accepted'])
        self.assertIn('cooldown',entry.last_result['reason'])
        self.assertEqual(case.store.path.read_bytes(),disk)
        case.clock.advance(2.)
        out=case.route(root,55)
        self.assertTrue(entry.last_result['accepted'],entry.last_result)
        packet,=[p for p in out if int.from_bytes(p[4:8],'big')==0x4269]
        self.assertEqual(decode_cooldown(packet)[1],
                         [CooldownRow(1,skill,300000,300000) for skill in (GROUP,20266301,root)])
        self.assertEqual(ground.cooldowns[entry.actor],402.)
        self.assertNotIn(root,case.r.active_cd_bindings)
        self.assertIsNone(ground.summon)  # 单体贯虹不进入范围十轮调度。

    def summon(self, scope, position):
        return dict(scope=scope,plan=ground_ranks()[17],position=position,actor=ACTOR+100,
                    flow=4,direction=0.,pulse=0)

    def test_public_pulse_hits_only_hostile_targets_in_range_and_respawns_them(self):
        from native_shenbing_ground_damage import pulse
        from static.world_mobs import test_world_mob_runtime as fixture

        fixture.RuntimeTests.setUpClass()
        f = fixture.RuntimeTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.catalog.data['points'].extend([
            dict(f.catalog.data['points'][0],point_id=3,x=1800),
            dict(f.catalog.data['points'][0],point_id=4,x=1801),
        ])
        f.spawn()
        f.c.world_mobs = f.rt
        summon = self.summon((fixture.ACTOR,10011,f.rt.scene,0),(1200,1000,1000,0))
        with patch('native_shenbing_ground_damage.show_committed_damage') as display:
            packets = pulse(f.c,summon)
            self.assertEqual(pulse(f.c,summon),[])
        display.assert_called_once()
        self.assertEqual(sorted(plan['damage'] for plan in display.call_args.args[2]),[112,112,112])
        self.assertEqual(opcodes(packets),[0x15f,0xda3,0x533,0xda3,0x533,0xda3,0x533])
        self.assertEqual(int.from_bytes(packets[0][12:16],'big'),20266015)
        targets,_,_,events = _cast_layout(packets[0])
        self.assertNotIn(37,events)
        self.assertEqual(set(targets), {f.rt.entries[i]['actor'] for i in ('1','2','3')})
        self.assertEqual(f.rt.entries['4']['hp'],(112,112))
        self.assertEqual([f.rt.entries[i]['respawn_at'] for i in ('1','2','3')],[115.,115.,115.])

    def test_dungeon_pulse_saves_hp_and_death_once_and_rejects_other_instances(self):
        from native_shenbing_ground_damage import pulse
        from static.dungeons import test_dungeon_runtime as fixture

        fixture.RuntimeTests.setUpClass()
        f = fixture.RuntimeTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.spawn()
        f.c.dungeon = f.rt
        f.rt.intros = None
        target = f.rt.boss['actor']
        summon = self.summon((fixture.ACTOR,10940,f.rt.scene,f.rt.instance),f.rt.boss['physical'])
        self.assertEqual(pulse(f.c,dict(summon,scope=(*summon['scope'][:3],f.rt.instance+1))),[])
        before = f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('isolated failed commit')):
            with self.assertRaises(OSError):
                pulse(f.c,summon)
        self.assertEqual(f.store.path.read_bytes(),before)
        self.assertEqual(opcodes(pulse(f.c,summon)),[0x15f,0xda3,0x533])
        self.assertEqual(f.store.state.travel['instance']['hp'][str(target)][0],0)
        self.assertEqual(f.store.state.travel['instance']['dead'].count(target),1)
        self.assertEqual(pulse(f.c,summon),[])
