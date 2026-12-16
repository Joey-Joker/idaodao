"""真实动作书/Coordinator上的根DEFAULT、延迟流星雨及中断/清场。"""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning'),str(CORE/'static/combat')]
import test_fashion_panda_summons as panda
import test_skill_books as books
from native_items import NormalItem
from fashion_starlight_resources import ROOT,NPC,BUFF,LEASE_MS
from native_buff_protocol import build_buff_add,build_buff_remove
from npc_protocol import build_npc_leave
from cooldown_protocol import decode_cooldown,CooldownRow


def request(flow=1,*,actor=books.ACTOR):
    body=struct.pack('>IIHBffQB',ROOT,ROOT,flow,3,0.,0.,0,0)
    return struct.pack('>IIQQI',28+len(body),0x172,0x172,actor,0x172)+body


class StarlightTests(unittest.TestCase):
    case=panda.PandaSummonTests.case
    error=panda.PandaSummonTests.error
    sample=panda.PandaSummonTests.sample

    @classmethod
    def setUpClass(cls):
        panda.PandaSummonTests.setUpClass()
        cls.catalog=panda.PandaSummonTests.catalog;cls.profiles=panda.PandaSummonTests.profiles

    def start(self,gender=1):
        learned=panda.PandaSummonTests.start(self,gender);state=copy.deepcopy(self.store.state)
        state.items.append(NormalItem(2020005,89,1,0,flags=1));self.store._commit(state);learned.mall._restore()
        self.assertEqual(self.error(learned.handler.handle_request(0x3e80,books.use(flow=2))),0)
        self.c.profile=learned.current[0];self.e.update_profile(self.c.profile)
        self.s=self.c.starlight_summons;self.s.clock=lambda:self.now
        return learned

    def begin(self,flow=1):
        out=self.c.handle_request(0x172,request(flow));self.assertIsNotNone(self.s.pending,self.events)
        return out

    def finish(self):
        self.now=self.s.pending['due']+.001;self.sample();out=self.s.poll()
        self.assertIsNotNone(self.s.group,self.events);return out

    def test_three_sexes_play_one_original_default_then_correct_delayed_carrier_and_born(self):
        for gender,child,delay in((0,20200790,6.5),(1,20200791,6.5),(2,20200792,2.89)):
            with self.subTest(gender=gender):
                self.start(gender);profile=copy.deepcopy(self.c.profile);before=copy.deepcopy(self.store.state)
                with patch.object(self.store,'_commit',wraps=self.store._commit)as writer:out=self.begin()
                self.assertEqual(writer.call_count,1);self.assertEqual(self.store.state,before)
                self.assertEqual(self.s.pending['child'],child);self.assertAlmostEqual(self.s.pending['due']-self.now,delay)
                visuals=[p for p in out if p[4:8]==b'\0\0\x01\x5f'];self.assertEqual(len(visuals),1)
                self.assertEqual(struct.unpack_from('>I',visuals[0],12)[0],ROOT)
                self.assertEqual(struct.unpack_from('>H',visuals[0],35)[0],0x101)
                self.assertEqual(decode_cooldown(next(p for p in out if p[4:8]==b'\0\0\x42\x69'))[1],[CooldownRow(1,ROOT,10000,10000)])
                self.assertFalse(any(p[4:8]in(b'\0\0\x05\x8d',b'\0\0\x01\x61')for p in out))
                self.assertEqual(self.c.handle_request(0x172,request()),[])
                self.now+=delay-.001;self.sample();self.assertEqual(self.s.poll(),[])
                self.now+=.002;self.sample()
                with patch.object(self.store,'_commit',wraps=self.store._commit)as writer:out=self.s.poll()
                self.assertEqual(writer.call_count,1);self.assertEqual(self.store.state,before)
                spawn=next(p for p in out if p[4:8]==b'\0\0\x05\x8d');body=spawn[12:];n=struct.unpack_from('>I',body,0x36)[0]
                self.assertEqual(struct.unpack_from('>i',body,0x41+n-7)[0],NPC)
                self.assertEqual(struct.unpack_from('>iiiB',body,0x19),(10000,20000,1500,0))
                actor=self.s.group['actors'][0]
                self.assertIn(build_buff_add(actor,BUFF,actor,1,0,run_forever=True),out)
                self.assertFalse(any(p[4:8]==b'\0\0\x01\x5f'for p in out));self.assertEqual(self.c.profile,profile)
                self.assertFalse(self.e.handles(child));self.assertEqual(self.s.poll(),[])

    def test_store_failure_before_root_and_during_spawn_never_leaks_effect_or_replays_root(self):
        self.start();disk=self.store.path.read_bytes();state=copy.deepcopy(self.e.state);serial=self.e.serial
        with patch.object(self.store,'_commit',side_effect=OSError('start failure')):out=self.c.handle_request(0x172,request())
        self.assertIsNone(self.s.pending);self.assertEqual(self.s.cooldowns,{});self.assertEqual(self.e.state,state);self.assertEqual(self.e.serial,serial)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertFalse(any(p[4:8]==b'\0\0\x01\x5f'for p in out))
        self.begin(2);self.now=self.s.pending['due']+.001;self.sample();disk=self.store.path.read_bytes()
        with patch.object(self.store,'_commit',side_effect=OSError('spawn failure')):out=self.s.poll()
        self.assertEqual(out,[]);self.assertIsNone(self.s.group);self.assertEqual(self.s.serial,0)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertIsNotNone(self.s.pending)
        self.now+=.251;self.sample();out=self.s.poll();self.assertIsNotNone(self.s.group);self.assertEqual(self.s.serial,1)
        self.assertFalse(any(p[4:8]in(b'\0\0\x01\x5f',b'\0\0\x42\x69')for p in out))

    def test_every_actual_entry_cancel_including_other_accepted_cast_revokes_delayed_spawn(self):
        for reason in('new_entry','other_accepted_cast','observed_cast_cancel'):
            with self.subTest(reason=reason):
                self.start();self.begin();self.e.cancel(reason);self.now+=6.501;self.sample()
                self.assertEqual(self.s.poll(),[]);self.assertIsNone(self.s.pending);self.assertIsNone(self.s.group)

    def test_expiry_death_and_scene_cleanup_remove_precise_buff_before_actor(self):
        for mode in('expiry','death','transfer'):
            with self.subTest(mode=mode):
                self.start();self.begin();self.finish();actor=self.s.group['actors'][0]
                if mode=='expiry':self.now+=LEASE_MS/1000;out=self.s.poll()
                elif mode=='death':self.store.state.powers[0]=(0,280);out=self.s.poll()
                else:out=self.s.clear();self.c.npcs.scene='e'*32
                self.assertEqual(out,[build_buff_remove(actor,BUFF,1),build_npc_leave(actor)])
                self.assertIsNone(self.s.group);self.assertEqual(self.s.poll(),[])

    def test_recast_has_original_cooldown_and_only_replaces_old_carrier_after_success(self):
        self.start();self.begin();self.finish();old=copy.deepcopy(self.s.group)
        out=self.c.handle_request(0x172,request(2));self.assertIsNone(self.s.pending)
        self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out));self.assertEqual(self.s.group,old)
        self.now=110.001;self.sample();self.begin(3);self.assertEqual(self.s.group,old)
        out=self.finish();a=old['actors'][0]
        self.assertEqual(out[:2],[build_buff_remove(a,BUFF,1),build_npc_leave(a)])
        self.assertNotEqual(self.s.group['actors'],old['actors'])

    def test_role_profile_sender_death_and_position_expiry_cannot_spawn_after_start(self):
        for mode in('role','profile','sender','death','sample'):
            with self.subTest(mode=mode):
                self.start();self.begin();self.now+=6.501
                if mode=='role':self.c.npcs.scene='e'*32
                elif mode=='profile':self.c.profile=dict(self.c.profile)
                elif mode=='sender':self.terrain.bind([].append)
                elif mode=='death':self.sample();self.store.state.powers[0]=(0,280)
                out=self.s.poll();self.assertIsNone(self.s.group);self.assertIsNone(self.s.pending)
                self.assertFalse(any(p[4:8]==b'\0\0\x05\x8d'for p in out))

    def test_new_accepted_starlight_cancels_older_pending_panda_without_publishing_it(self):
        self.start();panda.PandaSummonTests.queue(self);panda.PandaSummonTests.height(self);self.m.poll()
        panda.PandaSummonTests.space(self);self.begin();out=self.m.poll()
        self.assertIsNone(self.m.group);self.assertIsNone(self.m.pending)
        self.assertFalse(any(p[4:8]==b'\0\0\x05\x8d'for p in out))

    def test_previous_emitter_expiry_does_not_cancel_new_chant(self):
        self.start();self.begin();self.finish();old=copy.deepcopy(self.s.group)
        self.now=old['until']-1;self.sample();self.begin(2)
        self.now=old['until']+.001;self.sample();out=self.s.poll();a=old['actors'][0]
        self.assertEqual(out,[build_buff_remove(a,BUFF,1),build_npc_leave(a)])
        self.assertIsNotNone(self.s.pending);self.assertIsNone(self.s.group)
        out=self.finish();self.assertIsNotNone(self.s.group)

    def test_original_self_root_has_no_panda_map_or_battle_gate_and_uses_current_actor_point(self):
        self.start();self.c.npcs.map_id=10352;self.terrain.activate(panda.SCENE,books.ACTOR,10352)
        self.sample(map_id=10352,battle=2);out=self.begin();self.assertTrue(out)
        self.now=self.s.pending['due']+.001;self.sample(map_id=10352,battle=2,x=10500);out=self.s.poll()
        self.assertIsNotNone(self.s.group);spawn=next(p for p in out if p[4:8]==b'\0\0\x05\x8d')
        self.assertEqual(struct.unpack_from('>iiiB',spawn,12+0x19),(10500,20000,1500,0))

    def test_spawn_store_retries_are_bounded_and_never_publish_a_carrier_on_exhaustion(self):
        self.start();self.begin();self.now=self.s.pending['due']+.001;self.sample()
        for attempt in range(3):
            with patch.object(self.store,'_commit',side_effect=OSError('test unavailable')):out=self.s.poll()
            self.assertIsNone(self.s.group);self.assertEqual(self.s.serial,0)
            self.assertFalse(any(p[4:8]==b'\0\0\x05\x8d'for p in out))
            self.now+=.251;self.sample()
        self.assertIsNone(self.s.pending);self.assertEqual(self.s.poll(),[])


if __name__=='__main__':unittest.main()
