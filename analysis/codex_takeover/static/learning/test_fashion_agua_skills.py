"""阿瓜原共享CHANT、实例子动作与事务失败恢复。"""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/learning')]
import test_fashion_speed_skills as speed_fixture
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add,build_buff_remove
from literal_skill_books import in_status

ROOT=20200948
TEMP=20200949
BUFF=401060


class FashionAguaTests(unittest.TestCase):
    case=speed_fixture.FashionSpeedTests.case
    error=speed_fixture.FashionSpeedTests.error
    start=speed_fixture.FashionSpeedTests.start
    speeds=speed_fixture.FashionSpeedTests.speeds

    @classmethod
    def setUpClass(cls):
        speed_fixture.FashionSpeedTests.setUpClass()
        cls.catalog=speed_fixture.FashionSpeedTests.catalog;cls.profiles=speed_fixture.FashionSpeedTests.profiles

    def begin(self,gender=1):return self.start(2020036,gender)

    def pose(self):
        route,e,base=self.begin();route.route(ROOT,1);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:]);self.assertTrue(e.handles(TEMP))
        return route,e,base

    def poll(self,route):
        packets=route.r.accepted(route.skills.poll_replies());route.outputs.extend(packets)
        return packets

    def test_three_original_chants_finish_before_granting_buff_menu_and_speed(self):
        for gender,child,length in((0,20200954,1500),(1,20200955,1900),(2,20200956,1900)):
            with self.subTest(gender=gender):
                route,e,base=self.begin(gender);profile=copy.deepcopy(route.profile)
                self.assertFalse(e.handles(TEMP));self.assertFalse(e.handles(child))
                route.route(ROOT,1);self.assertTrue(e.last_result['accepted'],route.events[-12:])
                self.poll(route)
                stage=e.pending['plan']['stages'][0]
                self.assertEqual((stage['skill'],stage['delay'],stage['open_routine']),(child,length,3))
                self.assertFalse(e.state['buffs']);self.assertFalse(e.handles(TEMP));self.assertFalse(self.speeds(route.outputs))
                route.clock.advance(length/1000-.001);self.poll(route)
                self.assertFalse(e.state['buffs']);self.assertFalse(e.handles(TEMP))
                route.drain();buff=e.state['buffs'][str(e.actor)][str(BUFF)]
                self.assertEqual((buff['literal_book_source'],buff['literal_book_anchor'],buff['original_lifetime_literal']),(child,ROOT,600000))
                self.assertTrue(in_status(e,e.state,'StatusInteraction'));self.assertTrue(e.handles(TEMP))
                self.assertIn(build_buff_add(e.actor,BUFF,e.actor,buff['serial'],600000,layers=1,
                    statuses=((54,1),)),route.outputs)
                self.assertIn(build_skill_change(TEMP,forget=False,source_type=1),route.outputs)
                speed=self.speeds(route.outputs)[-1]
                self.assertEqual((speed['walk'],speed['back']),(base['walk']-150,base['back']-150))
                self.assertEqual(route.profile,profile);self.assertNotIn(TEMP,route.profile['skills'])
                self.assertFalse([v for k,v in route.events if 'exception'in k or k=='career_entry_phase_committed'and v['reason']])

    def test_original_empty_subaction_retains_buff_and_does_not_become_exit(self):
        route,e,base=self.pose();before=copy.deepcopy(e.state['buffs']);serial=e.serial;route.outputs.clear()
        route.route(TEMP,2);route.drain();self.assertTrue(e.last_result['accepted'],route.events[-12:])
        self.assertEqual(e.state['buffs'],before);self.assertEqual(e.serial,serial);self.assertTrue(e.handles(TEMP))
        self.assertFalse(self.speeds(route.outputs));self.assertFalse(any(p[4:8]==b'\0\0\x01\x62'for p in route.outputs))
        route.clock.advance(20);route.route(ROOT,3)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state['buffs'],before)

    def test_original_battle_gate_and_attack_before_chant_completion_never_grant_menu(self):
        route,e,base=self.begin()
        context=e.authority('snapshot',dict(spell=ROOT,flow=1,target=0))
        with self.assertRaisesRegex(ValueError,'original_NeedsStatusFunc_blocked'):
            e.plan(ROOT,1,0,dict(context,native_status=dict(context['native_status'],
                battle=dict(known=True,value=True,actor_state=2))))
        self.assertIsNone(e.state);self.assertFalse(e.handles(TEMP))
        route.route(ROOT,2);self.poll(route);route.clock.advance(.1)
        attack=next(s for s,m in e.data['entries'].items()if m.get('basic_attack')and e.handles(s))
        route.route(attack,3);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:]);self.assertFalse(e.handles(TEMP))
        self.assertNotIn(str(BUFF),e.state['buffs'].get(str(e.actor),{}));self.assertFalse(self.speeds(route.outputs))
        self.assertNotIn(build_skill_change(TEMP,forget=False,source_type=1),route.outputs)

    def test_failed_root_and_failed_selected_default_publish_nothing_then_retry_once(self):
        route,e,base=self.begin();disk=route.store.path.read_bytes();serial=e.serial
        with patch.object(route.store,'_commit',side_effect=OSError('agua root Store failed')):route.route(ROOT,1)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state);self.assertEqual(e.serial,serial)
        self.assertEqual(route.store.path.read_bytes(),disk);self.assertFalse(e.handles(TEMP))
        route,e,base=self.begin();route.route(ROOT,1);self.poll(route);before=copy.deepcopy(e.state);serial=e.serial
        route.clock.advance(1.901);route.outputs.clear();disk=route.store.path.read_bytes()
        with patch.object(route.store,'_commit',side_effect=OSError('agua child Store failed')):self.poll(route)
        self.assertEqual(e.state,before);self.assertEqual(e.serial,serial);self.assertFalse(e.handles(TEMP))
        self.assertEqual(route.store.path.read_bytes(),disk);self.assertFalse(self.speeds(route.outputs))
        self.assertTrue(any(v.get('retry')for k,v in route.events if k=='career_description_phase_exception'))
        route.clock.advance(.251);self.poll(route);self.assertTrue(e.handles(TEMP))
        buff=e.state['buffs'][str(e.actor)][str(BUFF)];self.assertEqual(e.serial,serial+1)
        self.assertEqual(buff['serial'],e.serial);self.assertEqual(len(self.speeds(route.outputs)),1)
        route.clock.advance(.3);self.poll(route)
        self.assertEqual(e.serial,serial+1);self.assertEqual(len(self.speeds(route.outputs)),1)

    def test_original_ten_minute_expiry_forgets_menu_and_restores_baseline_once(self):
        route,e,base=self.pose();buff=copy.deepcopy(e.state['buffs'][str(e.actor)][str(BUFF)])
        route.outputs.clear();route.clock.advance(buff['until']-route.clock()-.001);self.poll(route)
        self.assertTrue(e.handles(TEMP));route.clock.advance(.002);self.poll(route)
        self.assertFalse(e.handles(TEMP));self.assertFalse(in_status(e,e.state,'StatusInteraction'))
        self.assertIn(build_buff_remove(e.actor,BUFF,buff['serial']),route.outputs)
        self.assertIn(build_skill_change(TEMP,forget=True,source_type=1),route.outputs)
        route.clock.advance(1.001);self.poll(route)
        speed=self.speeds(route.outputs)[-1];self.assertEqual((speed['walk'],speed['back']),(base['walk'],base['back']))
        route.outputs.clear();route.clock.advance(1);self.poll(route);self.assertFalse(self.speeds(route.outputs))

    def test_original_buff_in_water_event_clears_only_matching_subject_and_scene_clear_revokes(self):
        route,e,base=self.pose();foreign=e.actor+1;packets=[]
        e.add_buff(e.state,foreign,1012,10000,packets,source=foreign)
        self.assertTrue(e.handles(TEMP))
        own=copy.deepcopy(e.state['buffs'][str(e.actor)][str(BUFF)])
        e.add_buff(e.state,e.actor,1012,10000,packets,source=e.actor)
        self.assertNotIn(str(BUFF),e.state['buffs'][str(e.actor)])
        self.assertIn(build_buff_remove(e.actor,BUFF,own['serial']),packets);self.assertFalse(e.handles(TEMP))
        route,e,base=self.pose();packets=e.clear()
        self.assertIn(build_skill_change(TEMP,forget=True,source_type=1),packets);self.assertFalse(e.handles(TEMP))
        self.assertEqual(self.speeds(packets)[-1]['walk'],base['walk'])

    def test_public_world_child_store_failure_retries_without_allocator_or_grant_leak(self):
        import test_entry_world as public
        import test_skill_books as books
        from native_roles import Roles
        c=self.case(2020036,count=1);self.assertEqual(self.error(c.handler.handle_request(0x3e80,books.use())),0)
        public.WorldEntryTests.setUpClass();world=public.WorldEntryTests()
        world.setUp();self.addCleanup(world.doCleanups)
        world.c.npcs.scene='d'*32;world.f.spawn();world.c.profile=dict(c.current[0],_description_semantics_enabled=True)
        world.skills.update_profile(world.c.profile);e=world.skills.entry_skills
        sample=world.f.terrain.player_sample
        def nonbattle_sample(*args):
            current=sample(*args)
            return dict(current,native_status=dict(current.get('native_status',{}),
                battle=dict(known=True,value=False,actor_state=0)))
        world.f.terrain.player_sample=nonbattle_sample
        world.c.role=dict(actor_id=e.actor,career=e.profile['id'])
        world.c.roles=Roles(CORE/'player_speed_candidate.dat',Path(world.f.tmp.name)/'roles.json',e.emit,
            lambda *a:None,lambda *a:True,lambda *a:[])
        raw=public.fixture.request(ROOT,1,0);pre=world.w.preflight(0x172,raw)
        packets=pre if pre is not None else world.w.accepted(world.skills.handle_request(0x172,raw)or[])
        self.assertTrue(e.last_result['accepted'],world.events[-12:]);packets.extend(world.w.accepted(world.skills.poll_replies()))
        before=copy.deepcopy(e.state);serial=e.serial
        world.f.clock.now+=1.901;disk=world.w.store.path.read_bytes()
        with patch.object(world.w.store,'_commit',side_effect=OSError('public agua Store failed')):
            packets.extend(world.w.accepted(world.skills.poll_replies()))
        self.assertEqual(e.state,before);self.assertEqual(e.serial,serial);self.assertFalse(e.handles(TEMP))
        self.assertEqual(world.w.store.path.read_bytes(),disk);self.assertFalse(self.speeds(packets))
        world.f.clock.now+=.251;packets.extend(world.w.accepted(world.skills.poll_replies()))
        self.assertTrue(e.handles(TEMP));self.assertEqual(e.serial,serial+1)
        self.assertEqual(self.speeds(packets)[-1]['walk'],350)
        self.assertTrue(any(k=='career_world_entry_phase_committed'and v['root']==ROOT and v['reason']is None for k,v in world.events))


if __name__=='__main__':unittest.main()
