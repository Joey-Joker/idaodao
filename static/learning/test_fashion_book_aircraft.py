"""四本载具动作书经过正式施放、登乘和离乘入口。"""
import copy
import struct
import unittest
from unittest.mock import patch

import fashion_lotus_aircraft as aircraft
import fashion_shangwan as shangwan
from cooldown_protocol import CooldownRow,decode_cooldown
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_remove
from static.mall.emulate_empty_actor import CPU,OUTPUT
from test_fashion_lotus_aircraft import opcode,vehicle_request
import test_fashion_panda_summons as fixture


class BookAircraftTests(unittest.TestCase):
    case=fixture.PandaSummonTests.case
    error=fixture.PandaSummonTests.error
    sample=fixture.PandaSummonTests.sample
    online=fixture.PandaSummonTests.online
    guest=fixture.PandaSummonTests.guest

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog=fixture.PandaSummonTests.catalog
        cls.profiles=fixture.PandaSummonTests.profiles

    def cast(self,spell,flow=1):
        return self.c.handle_request(0x172,fixture.selected_cast(spell,flow))

    def request(self,mid,body):
        return self.c.handle_request(mid,vehicle_request(mid,body))

    def test_learned_swords_and_clouds_create_their_native_aircraft_and_release(self):
        cases=((2020035,20200913,11,15,1600,1000000,True),
               (2020075,20201261,15,15,1600,1000000,True),
               (2020063,20201242,14,18,1750,2000,False),
               (2020114,20201378,17,20,1750,2000,False))
        for book,spell,config,vehicle,z,energy,auto_board in cases:
            with self.subTest(spell=spell):
                fixture.PandaSummonTests.start(self,book=book)
                self.assertEqual(self.c.profile['_literal_book_skills'],[spell])
                self.assertFalse(self.c.profile['_literal_fashion_equipped'])
                output=self.cast(spell)
                group=self.m.groups[shangwan.ROOT];rid=group['aircraft']
                enter,=[p for p in output if opcode(p)==aircraft.AIR_ENTER]
                cpu=CPU(enter[8:]);self.assertEqual(cpu.run(0x3BD91A0),(0,len(enter)-8))
                self.assertEqual(struct.unpack('<IQIQQIiiiiiB',cpu.bytes(OUTPUT,57)),
                    (aircraft.AIR_ENTER,rid,config,fixture.ACTOR,0,energy,0,0,10000,20000,z,0))
                cast,=[p for p in output if opcode(p)==0x15f]
                cpu=CPU(cast[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(cast)-12))
                self.assertEqual(struct.unpack('<BQi',cpu.bytes(OUTPUT+0x32b,13)),(65,fixture.ACTOR,0))
                self.assertEqual([r for p in output if opcode(p)==0x4269 for r in decode_cooldown(p)[1]],
                    [CooldownRow(0,0,1000,1000),CooldownRow(0,67,1000,1000)])
                self.assertEqual(self.cast(spell),[])
                self.assertEqual(group['boarded'],auto_board)
                self.assertEqual(self.m.poll(),[])
                if auto_board:
                    self.assertIn(aircraft.board(rid,fixture.ACTOR,vehicle=vehicle,seat=1),output)
                    buff=self.e.state['buffs'][str(fixture.ACTOR)]['401002']
                    self.assertEqual((buff['literal_book_source'],buff['literal_book_anchor']),(spell,spell))
                    self.assertIn(build_skill_change(shangwan.SWORD_BOOST,forget=False,source_type=1),output)
                    self.assertIn(0x15f,map(opcode,self.cast(shangwan.SWORD_GETOFF,2)))
                    self.assertEqual(self.m.poll(),[
                        aircraft.getoff(rid,fixture.ACTOR,vehicle=vehicle),aircraft.leave(rid),
                        build_buff_remove(fixture.ACTOR,401002,buff['serial']),
                        build_skill_change(shangwan.SWORD_BOOST,forget=True,source_type=1)])
                else:
                    self.assertNotIn(aircraft.SYNC_GETON,map(opcode,output))
                    self.assertEqual(self.request(aircraft.GETON_REQUEST,struct.pack('>Q',rid)),[
                        aircraft.board(rid,fixture.ACTOR,vehicle=vehicle),aircraft.geton_result(rid,0)])
                    self.assertEqual(self.request(aircraft.GETOFF_REQUEST,b'\0'),[
                        aircraft.getoff(rid,fixture.ACTOR,vehicle=vehicle)])
                    self.assertIn(aircraft.leave(rid),self.m.clear())
                self.assertFalse(self.m.groups)
                self.assertEqual(self.m.poll(),[])

    def test_book_gliders_group67_alone_blocks_until_exact_expiry(self):
        for book,spell in ((2020035,20200913),(2020075,20201261),
                           (2020063,20201242),(2020114,20201378)):
            with self.subTest(spell=spell):
                fixture.PandaSummonTests.start(self,book=book)
                actor=fixture.ACTOR
                self.m.cooldowns[(actor,67)]=101.
                self.now=100.9375;self.sample()
                disk=self.store.path.read_bytes();before=copy.deepcopy(self.e.state)
                with patch.object(self.store,'_commit',wraps=self.store._commit) as commit:
                    output=self.cast(spell)
                commit.assert_not_called()
                self.assertIn(0x17d,map(opcode,output))
                self.assertIn('共享冷却',self.events[-1][1]['reason'])
                self.assertFalse({aircraft.AIR_ENTER,0x15f,0x4269}.intersection(map(opcode,output)))
                self.assertFalse(self.m.groups)
                self.assertIsNone(self.m.pending)
                self.assertFalse(self.m.seen)
                self.assertEqual(self.m.cooldowns,{(actor,67):101.})
                self.assertEqual(self.m.shared_group_records,{})
                self.assertIsNone(self.m.performance_gcd)
                self.assertEqual(self.e.state,before)
                self.assertEqual(self.store.path.read_bytes(),disk)

                self.now=101.;self.sample()
                original_commit=self.store._commit

                def commit_before_install(state):
                    self.assertFalse(self.m.groups)
                    self.assertEqual(self.m.cooldowns,{(actor,67):101.})
                    self.assertEqual(self.m.shared_group_records,{})
                    self.assertIsNone(self.m.performance_gcd)
                    return original_commit(state)

                with patch.object(self.store,'_commit',side_effect=commit_before_install) as commit:
                    output=self.cast(spell)
                    self.assertEqual(self.cast(spell),[])
                commit.assert_called_once()
                self.assertIn(aircraft.AIR_ENTER,map(opcode,output))
                self.assertIn(0x15f,map(opcode,output))
                self.assertNotIn(0x17d,map(opcode,output))
                self.assertEqual(self.m.groups[shangwan.ROOT]['glider'].summon,spell)
                self.assertEqual([r for p in output if opcode(p)==0x4269 for r in decode_cooldown(p)[1]],
                    [CooldownRow(0,0,1000,1000),CooldownRow(0,67,1000,1000)])
                self.assertEqual(self.m.cooldowns,{(actor,0):102.,(actor,67):102.})
                self.assertEqual(self.m.shared_group_records,{(actor,67):(102.,1000)})
                self.assertEqual(self.m.performance_gcd,(actor,102.,1000))
                self.now=101.9375
                self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                    [CooldownRow(0,0,63,1000),CooldownRow(0,67,63,1000)])
                self.now=102.
                self.assertEqual(self.m.sync_cooldown(),[])

    def test_gaofei_failed_store_preserves_vehicle_and_groups_until_retry(self):
        fixture.PandaSummonTests.start(self,book=2020114)
        actor=fixture.ACTOR;spell=20201378
        self.assertIn(aircraft.AIR_ENTER,map(opcode,self.cast(spell)))
        group=self.m.groups[shangwan.ROOT];serial=self.m.serial
        cooldowns=dict(self.m.cooldowns);records=dict(self.m.shared_group_records)
        gcd=self.m.performance_gcd;seen=dict(self.m.seen)
        self.now=101.;self.sample()
        disk=self.store.path.read_bytes();before=copy.deepcopy(self.e.state)
        entry_serial=self.e.serial
        with patch.object(self.store,'_commit',side_effect=OSError('gaofei commit refused')) as commit:
            output=self.cast(spell,2)
        commit.assert_called_once()
        self.assertIn(0x17d,map(opcode,output))
        self.assertFalse({aircraft.AIR_ENTER,aircraft.AIR_LEAVE,0x15f,0x4269}.intersection(map(opcode,output)))
        self.assertIs(self.m.groups[shangwan.ROOT],group)
        self.assertEqual(self.m.serial,serial)
        self.assertEqual(self.m.cooldowns,cooldowns)
        self.assertEqual(self.m.shared_group_records,records)
        self.assertEqual(self.m.performance_gcd,gcd)
        self.assertEqual(self.m.seen,seen)
        self.assertEqual(self.e.state,before)
        self.assertEqual(self.e.serial,entry_serial)
        self.assertEqual(self.store.path.read_bytes(),disk)
        with patch.object(self.store,'_commit',wraps=self.store._commit) as commit:
            output=self.cast(spell,2)
            self.assertEqual(self.cast(spell,2),[])
        commit.assert_called_once()
        self.assertNotIn(0x17d,map(opcode,output))
        self.assertIn(aircraft.leave(group['aircraft']),output)
        self.assertIn(aircraft.AIR_ENTER,map(opcode,output))
        self.assertNotEqual(self.m.groups[shangwan.ROOT]['aircraft'],group['aircraft'])
        self.assertEqual(self.m.serial,serial+1)
        self.assertEqual([r for p in output if opcode(p)==0x4269 for r in decode_cooldown(p)[1]],
            [CooldownRow(0,0,1000,1000),CooldownRow(0,67,1000,1000)])
        self.assertEqual(self.m.cooldowns,{(actor,0):102.,(actor,67):102.})
        self.assertEqual(self.m.shared_group_records,{(actor,67):(102.,1000)})
        self.assertEqual(self.m.performance_gcd,(actor,102.,1000))

    def test_unlearned_battle_bound_actor_and_failed_write_do_not_create_a_vehicle(self):
        fixture.PandaSummonTests.start(self,book=2020035)
        spell=20200913
        self.assertIn(0x17d,map(opcode,self.cast(20201261)))
        self.sample(battle=2)
        self.assertIn(0x17d,map(opcode,self.cast(spell)))
        self.c.npcs.map_id=99999;self.terrain.activate(fixture.SCENE,fixture.ACTOR,99999)
        self.sample(map_id=99999)
        self.assertIn(0x17d,map(opcode,self.cast(spell)))
        self.c.npcs.map_id=10001;self.terrain.activate(fixture.SCENE,fixture.ACTOR,10001)
        self.sample()
        self.e.scope=self.m._scope();self.e.state=self.e.fresh_state(self.e.scope)
        self.e.add_buff(self.e.state,self.e.actor,1012,5000,[])
        self.assertIn(0x17d,map(opcode,self.cast(spell)))
        del self.e.state['buffs'][str(self.e.actor)]['1012']
        with patch.object(self.store,'_commit',side_effect=OSError('disk'))as commit:
            self.assertIn(0x17d,map(opcode,self.cast(spell)))
        commit.assert_called_once()
        self.assertFalse(self.m.groups)
        self.assertFalse(self.m.cooldowns)
        self.assertFalse(self.m.seen)
        self.assertIn(aircraft.AIR_ENTER,map(opcode,self.cast(spell)))

    def test_sword_acceleration_is_bound_to_its_vehicle_and_resets_at_expiry(self):
        fixture.PandaSummonTests.start(self,book=2020035)
        actor=fixture.ACTOR;spell=shangwan.SWORD_BOOST
        self.assertIn(0x17d,map(opcode,self.cast(spell,2)))
        self.cast(20200913)
        group=self.m.groups[shangwan.ROOT]
        rid=group['aircraft']
        with patch.object(self.store,'_commit',side_effect=OSError('disk')):
            self.assertIn(0x17d,map(opcode,self.cast(spell,2)))
        self.assertNotIn('blast_serial',group)
        self.assertNotIn((actor,spell),self.m.cooldowns)
        output=self.cast(spell,2)
        sync,=[p for p in output if opcode(p)==aircraft.BLAST_SYNC]
        cpu=CPU(sync[8:]);self.assertEqual(cpu.run(0x3BD91A0),(0,len(sync)-8))
        self.assertEqual(struct.unpack('<IQi',cpu.bytes(OUTPUT,16)),(aircraft.BLAST_SYNC,rid,1))
        buff=self.e.state['buffs'][str(actor)][str(shangwan.SWORD_EFFECT)]
        self.assertEqual(buff['until'],110.)
        self.assertEqual(decode_cooldown(output[-1])[1],[CooldownRow(1,spell,30000,30000)])
        self.assertEqual(self.cast(spell,2),[])
        self.assertIn(0x17d,map(opcode,self.cast(spell,3)))
        self.now=109.99
        self.assertEqual(self.m.poll(),[])
        self.now=110.
        self.assertEqual(self.m.poll(),[aircraft.blast_sync(rid,False)])
        self.assertNotIn('blast_serial',group)
        self.assertEqual(self.m.poll(),[])
        cd,=self.m.sync_cooldown()
        self.assertEqual(decode_cooldown(cd)[1],[CooldownRow(1,spell,20000,30000)])
        self.now=130.
        self.sample()
        self.assertIn(aircraft.BLAST_SYNC,map(opcode,self.cast(spell,4)))
        self.cast(shangwan.SWORD_GETOFF,5)
        cleanup=self.m.poll()
        self.assertIn(aircraft.leave(rid),cleanup)
        self.assertNotIn(str(shangwan.SWORD_EFFECT),self.e.state['buffs'].get(str(actor),{}))
        self.assertFalse(self.e.handles(spell))

    def test_nearby_observer_receives_the_current_gear_and_its_end_once(self):
        from native_raid_team import Registry

        fixture.PandaSummonTests.start(self,book=2020075)
        registry=Registry(clock=lambda:self.now)
        self.online(registry,self.c,fixture.ACTOR,fixture.SCENE)
        self.sample()
        observer,_,_=self.guest(registry,fixture.ACTOR+1,'e'*32)
        position=20000
        snapshot=observer.team_member
        observer.team_member=lambda:dict(snapshot(),x=position,y=20000)
        observer.team._publish()
        out=self.cast(20201261)
        enter,=[p for p in out if opcode(p)==aircraft.AIR_ENTER]
        rid=self.m.groups[shangwan.ROOT]['aircraft']
        self.assertIn(aircraft.blast_sync(rid,True),self.cast(shangwan.SWORD_BOOST,2))
        self.assertEqual(observer.fashion_summons.poll(),[])
        position=10000
        observer.team._publish()
        self.assertEqual(observer.fashion_summons.poll(),[
            enter,aircraft.board(rid,fixture.ACTOR,vehicle=15,seat=1),aircraft.blast_sync(rid,True)])
        self.assertEqual(observer.fashion_summons.poll(),[])
        self.now+=10
        self.assertEqual(self.m.poll(),[aircraft.blast_sync(rid,False)])
        self.assertEqual(observer.fashion_summons.poll(),[aircraft.blast_sync(rid,False)])
        self.assertEqual(observer.fashion_summons.poll(),[])
