"""Enabled appearances through real Coordinator+TerrainBridge,temporary saves.

No game process,HTTP,production flag or native playback is used. Native replies
are scoped fixture messages received by the actual TerrainBridge/IntroBridge.
"""
from pathlib import Path
import copy,json,struct,sys,unittest,uuid
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[1];sys.path[:0]=[str(CORE),str(CORE/'static')]
import test_all_dungeon_session_integration as base
from career_session import create_career_handlers
from native_fybattle_portal import Portal
from native_dungeon_intros import POLICY
from native_role_store import save_roles
from native_all_dungeon_content import content,supported_maps
from native_dungeon_presentations import plan
from npc_protocol import build_npc_spawn

def op(packet):return int.from_bytes(packet[4:8],'big')
class Clock:
    def __init__(self):self.now=100.
    def __call__(self):return self.now
    def advance(self,n):self.now+=n

class IntroCareerSessionTests(unittest.TestCase):
    def setUp(self):
        self.fixture=base.AllDungeonSessionIntegrationTests();self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.c.close()
        self.root=self.fixture.f.root;self.role=self.fixture.role;self.terrain=self.fixture.terrain
        self.messages=self.fixture.messages;self.clock=Clock()
        cfg=json.loads((self.root/'offline_dungeon_rules.json').read_text(encoding='utf8'))
        cfg['boss_appearances']=dict(enabled=True,policy=POLICY)
        (self.root/'offline_dungeon_rules.json').write_text(json.dumps(cfg),encoding='utf8')
        self.second=dict(self.role,actor_id=self.role['actor_id']+777,career=1,name='登场切换测试')
        save_roles(self.root/'offline_roles.json',[self.role,self.second])
        factory=lambda *a,**kw:Portal(*a,**dict(kw,start_http=False))
        self.portal_patch=patch('native_fybattle_portal.Portal',side_effect=factory);self.portal_patch.start();self.addCleanup(self.portal_patch.stop)
        self.c=create_career_handlers(base.f.CANDIDATE,lambda *a,**kw:None,terrain=self.terrain)[0]
        self.fixture.f.login(self.c);self.fixture.f.select(self.c,self.role);self.addCleanup(self.c.close)
        self.fixture.c=self.c;self.terrain.clock=self.clock;self.set_clocks()
        self.assertIsNotNone(self.c.dungeon.intros);self.assertIsNone(self.c.portal.http)
    def set_clocks(self):
        self.c.dungeon.clock=self.clock;self.c.travel.clock=self.clock;self.c.npcs.clock=self.clock
    def sample(self,mid):
        p=self.c.dungeon.rows[0]['position']
        self.fixture.sample(p['x']+2000,p['y'],mid)
    def commands(self):return [m['payload'] for m in self.messages if m['type']=='boss_intro_camera_command']
    def latest_start(self):return next(m for m in reversed(self.commands()) if m['op']=='start')
    def assert_scoped_stop(self,command):
        expected={k:command[k] for k in ('token','actor','instance','map_id','scene','logic_id')}
        expected['op']='stop'
        self.assertIn(expected,self.commands())
    def result(self,status,command=None,**changes):
        cmd=self.latest_start() if command is None else command
        data={k:cmd[k] for k in ('token','actor','instance','map_id','scene','logic_id','boss_id')}
        data.update(kind='boss_intro_camera_result',status=status,op='stop' if status=='stopped' else 'start',reason='isolated-native-fixture')
        data.update(changes);return self.terrain.receive(data)
    def enter(self,mid):
        origin=copy.deepcopy(self.c.travel.location)
        packets=self.c.instances.enter_offline(mid,uuid.uuid4().hex)
        self.assertIn(0x3fd,[op(p) for p in packets]);self.fixture.loaded(mid)
        self.assertIsNotNone(self.c.dungeon.intros)
        self.assertEqual(self.c.instances.context['map_id'],mid)
        self.c.poll_replies();self.assertIsNone(self.c.dungeon.boss)
        self.sample(mid)
        with patch('native_dungeon_runtime.build_npc_spawn',wraps=build_npc_spawn) as builder:
            self.c.poll_replies();packets=self.c.poll_replies()
            self.assertTrue(builder.called)
            spawned=builder.call_args.args[0]
        source=content(mid)['bosses'][0];expected=plan(mid,source['boss_id'])
        self.assertEqual(spawned.instance_id,expected['target_id'])
        self.assertEqual(spawned.template_id,source['template_id']);self.assertEqual(spawned.hp,(source['max_hp'],)*2)
        self.assertEqual(self.c.dungeon.boss['hp'],(source['max_hp'],)*2)
        self.assertIn(0x58d,[op(p) for p in packets]);return origin,expected
    def offer(self,mid):
        self.clock.advance(.31);self.sample(mid);self.c.poll_replies()
        intro=self.c.dungeon.intros;self.assertIsNotNone(intro.cue['token'])
        command=self.latest_start();self.assertEqual(command['target_id'],intro.cue['plan']['target_id'])
        self.assertTrue(intro.blocked(1));return intro,command
    def leave(self,origin):
        old=self.c.dungeon.intros;packets=self.c.instances.leave_offline(uuid.uuid4().hex)
        self.assertIn(0x3fd,[op(p) for p in packets]);self.fixture.loaded(origin['map_id'])
        self.assertIsNone(self.c.instances.context);self.assertIsNone(self.c.dungeon.boss)
        self.assertIsNone(old.life.active);self.assertIsNone(old.cue)
        self.assertEqual(self.terrain.intros.pending,{});self.assertEqual(self.terrain.intros.events,[])
        self.assertIsNone(self.terrain.intros.context);return packets
    def test_night_palace_first_guard_intro_and_stealth(self):
        origin,expected = self.enter(10899)
        self.assertEqual((expected['template_id'],expected['name']),(20907006,'赵宗保'))
        intro,_ = self.offer(10899)
        x,y,_,layer = self.c.dungeon.boss['physical']
        self.fixture.sample(x,y+150,10899,layer=layer)
        self.assertFalse(self.c.portal._refresh()['mechanic']['operations'][0]['enabled'])
        self.clock.advance(2.01)
        self.fixture.sample(x,y+150,10899,layer=layer)
        self.c.poll_replies()
        self.clock.advance(.61)
        self.fixture.sample(x,y+150,10899,layer=layer)
        self.assertFalse(intro.blocked(1))
        self.assertTrue(self.c.portal._refresh()['mechanic']['operations'][0]['enabled'])
        self.fixture.mechanic_command('night:stab')
        self.assertEqual(self.c.dungeon.boss['hp'],(0,200))
        self.leave(origin)

    def test65_d47_intros_original_spawn_identity_hp_and_unresponsive_timeout_return(self):
        count=0
        for mid in sorted(supported_maps()):
            with self.subTest(map_id=mid):
                origin,expected=self.enter(mid);intro,command=self.offer(mid)
                self.assertEqual(command['mode'],expected['mode'])
                hp=self.c.dungeon.boss['hp'];player_hp=self.c.active[2].store.state.powers[0]
                self.clock.advance(2.01);self.sample(mid);packets=self.c.poll_replies()
                self.assertIsNone(intro.life.active);self.assertIsNone(intro.cue['token'])
                self.assertFalse(intro.cue['pending']);self.assertEqual(self.terrain.intros.pending,{})
                # No native prepared/started acknowledgement means this lease
                # never owned a camera. Only its scoped bridge job is stopped;
                # a global13A1 could cancel an unrelated original cutscene.
                self.assertNotIn(0x13a1,[op(p) for p in packets])
                self.assert_scoped_stop(command)
                self.assertEqual(self.c.dungeon.boss['hp'],hp);self.assertEqual(self.c.active[2].store.state.powers[0],player_hp)
                self.clock.advance(.61);self.sample(mid);self.assertFalse(intro.blocked(1))
                self.assertFalse(self.result('started',command))
                self.leave(origin);count+=1
        self.assertEqual(count,65)
    def test_original_prepared_started_dispatch_and_fallback_started_real_coordinator(self):
        # A prepared original event WAS dispatched,so even if its subsequent
        # started acknowledgement never arrives,the real Coordinator must send
        # original camera cleanup as well as the exact scoped bridge stop.
        origin,p=self.enter(10200);intro,cmd=self.offer(10200)
        self.assertTrue(self.result('prepared'))
        self.assertIn(0x138d,[op(x) for x in self.c.poll_replies()])
        self.assertTrue(intro.cue['prepared']);self.assertIsNone(intro.cue['started'])
        self.clock.advance(2.01);self.sample(10200);timed_out=self.c.poll_replies()
        self.assertIn(0x13a1,[op(x) for x in timed_out]);self.assert_scoped_stop(cmd)
        self.assertIsNone(intro.life.active);self.leave(origin)
        for mid,mode in ((10200,'original'),(10352,'fallback')):
            with self.subTest(mode=mode):
                origin,p=self.enter(mid);intro,cmd=self.offer(mid)
                self.assertEqual(p['mode'],mode);before=copy.deepcopy(self.c.active[2].store.state)
                if mode=='original':
                    self.assertFalse(self.result('started'))
                    self.assertTrue(self.result('prepared'));prepared=self.c.poll_replies()
                    events=[x for x in prepared if op(x)==0x138d];self.assertEqual(len(events),1)
                    self.assertEqual(struct.unpack_from('>iii',events[0],12),(0,p['logic_id'],p['function_id']))
                    self.assertFalse(self.result('prepared'));self.assertNotIn(0x138d,[op(x) for x in self.c.poll_replies()])
                else:self.assertFalse(self.result('prepared'))
                self.assertTrue(self.result('started'));started=self.c.poll_replies()
                self.assertEqual(intro.life.active['phase'],'playing')
                if p['born_steps']:
                    self.assertIn(0x15f,[op(x) for x in started])
                    self.clock.advance(2.16);self.sample(mid);self.assertIn(0x15f,[op(x) for x in self.c.poll_replies()])
                self.assertEqual(self.c.active[2].store.state.powers,before.powers)
                self.assertEqual(self.c.active[2].store.state.items,before.items)
                left=self.leave(origin)
                self.assertIn(0x13a1,[op(x) for x in left]);self.assert_scoped_stop(cmd)
                self.assertFalse(self.result('started',cmd))
    def test_exit_role_switch_and_close_cancel_active_leases_and_stale_native_results(self):
        origin,_=self.enter(10200);intro,cmd=self.offer(10200)
        self.assertTrue(self.result('prepared'));self.c.poll_replies();self.assertTrue(self.result('started'));self.c.poll_replies()
        left=self.leave(origin)
        self.assertIn(0x13a1,[op(x) for x in left]);self.assert_scoped_stop(cmd)
        self.assertFalse(self.result('started',cmd))
        origin,_=self.enter(10940);old,cmd=self.offer(10940)
        self.fixture.f.select(self.c,self.second);self.set_clocks()
        self.assertEqual(self.c.role['actor_id'],self.second['actor_id'])
        self.assertIsNone(old.life.active);self.assertFalse(old.cue['pending'])
        self.assertEqual(self.terrain.intros.pending,{});self.assertIsNone(self.terrain.intros.context)
        self.assertFalse(self.result('started',cmd))
        # Actual selected second-role lifecycle; its original level200 remains
        # the fixture's admission choice and is never written to a live role.
        self.fixture.role=self.second;self.role=self.second
        self.fixture.loaded(self.c.travel.location['map_id'])
        origin,_=self.enter(10940);intro,cmd=self.offer(10940)
        self.c.close();self.assertIsNone(intro.life.active)
        self.assertFalse(intro.cue['pending']);self.assertEqual(self.terrain.intros.pending,{})
        self.assertEqual(self.terrain.intros.events,[]);self.assertIsNone(self.terrain.intros.context)
        self.assertFalse(self.result('started',cmd))

if __name__=='__main__':unittest.main()
