"""延迟时装动作经真实学习、Entry事务和原DEFAULT阶段执行。"""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/learning')]
import audit_normal_skill_routes as audit
import test_literal_skill_books as literal
import test_skill_books as books
from literal_skill_books import material

CANDIDATES=((2020343,20201837),(2020344,20201842),(2020355,20201914),
    (2020356,20201919),(2020363,20201954),(2020364,20201958),
    (2020375,20202005),(2020376,20202009),(2020383,20202041),(2020384,20202045))


class FashionDelayedTests(unittest.TestCase):
    case=literal.LiteralBookTests.case
    error=literal.LiteralBookTests.error

    @classmethod
    def setUpClass(cls):
        literal.LiteralBookTests.setUpClass();audit.fixture.RuntimeTests.setUpClass()
        cls.catalog=literal.LiteralBookTests.catalog;cls.profiles=literal.LiteralBookTests.profiles

    def start(self,tid=2020343,gender=1):
        c=self.case(tid,gender=gender,count=1)
        self.assertEqual(self.error(c.handler.handle_request(0x3e80,books.use())),0)
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        return route,route.skills.entry_skills

    def visuals(self,packets,skill):
        return [p for p in packets if p[4:8]==b'\0\0\x01\x5f'and int.from_bytes(p[12:16],'big')==skill]

    def poll(self,route):
        packets=route.r.accepted(route.skills.poll_replies());route.outputs.extend(packets)
        return packets

    def test_ten_books_three_genders_select_one_original_child_and_commit(self):
        for tid,root in CANDIDATES:
            for gender in range(3):
                with self.subTest(item=tid,gender=gender):
                    route,e=self.start(tid,gender);route.route(root,1)
                    self.assertTrue(e.last_result['accepted'],route.events[-10:])
                    plan=e.pending['plan'];self.assertEqual(len(plan['stages']),1)
                    child=plan['stages'][0]['skill']
                    self.assertIn(child,material()['books'][tid]['learns'])
                    self.assertEqual(plan['literal_book_anchor'],root)
                    self.assertEqual(plan['literal_cast_delay_ms'],100)
                    self.assertEqual(plan['literal_cast_delay_policy'],'offline-literal-delay-ms-v1')
                    self.assertFalse(self.visuals(route.outputs,child))
                    self.assertFalse(e.state['buffs'].get(str(e.actor)))
                    route.drain()
                    self.assertEqual(len(self.visuals(route.outputs,child)),1)
                    self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==root
                        and v['reason']is None for k,v in route.events),route.events[-12:])
                    self.assertFalse([v for k,v in route.events if 'exception'in k
                        or k=='career_entry_phase_committed'and v['reason']],route.events[-12:])
                    self.assertTrue(e.state['buffs'].get(str(e.actor)),route.events[-12:])

    def test_no_early_effect_duplicate_or_extra_learning(self):
        route,e=self.start();profile=copy.deepcopy(route.profile);route.route(20201837,1)
        child=e.pending['plan']['stages'][0]['skill'];deadline=e.pending['next_at']
        route.route(20201837,1);self.assertEqual(e.pending['next_at'],deadline)
        route.clock.advance(.099);self.poll(route)
        self.assertFalse(self.visuals(route.outputs,child));self.assertFalse(e.state['buffs'].get(str(e.actor)))
        route.clock.advance(.002);self.poll(route)
        self.assertEqual(len(self.visuals(route.outputs,child)),1)
        self.assertTrue(e.state['buffs'].get(str(e.actor)))
        route.drain();self.assertEqual(len(self.visuals(route.outputs,child)),1)
        self.assertEqual(route.profile,profile)
        self.assertFalse(any(p[4:8]in(b'\0\0\x01\x87',b'\0\0\x10\xcf')for p in route.outputs))

    def test_real_attack_before_deadline_revokes_delayed_child(self):
        route,e=self.start();route.route(20201837,1)
        child=e.pending['plan']['stages'][0]['skill'];generation=e.generation
        attack=next(s for s,m in e.data['entries'].items()if m.get('basic_attack')and e.handles(s))
        route.clock.advance(.05);route.route(attack,2);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:])
        self.assertGreater(e.generation,generation);self.assertFalse(self.visuals(route.outputs,child))
        self.assertFalse(e.state['buffs'].get(str(e.actor)))
        self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==attack
            and v['reason']is None for k,v in route.events),route.events[-12:])

    def test_learned_exits_clear_each_original_pose_and_keep_the_learned_button(self):
        from native_buff_protocol import build_buff_remove

        cases=((2020315,20201711,20201733,402104),(2020320,20201732,20201733,402112),
               (2020343,20201837,20201838,402278),(2020344,20201842,20201838,402279),
               (2020355,20201914,20201915,402423),(2020356,20201919,20201915,402424),
               (2020363,20201954,20201962,402495),(2020364,20201958,20201962,402496),
               (2020375,20202005,20202013,402573),(2020376,20202009,20202013,402574),
               (2020383,20202041,20202049,402630),(2020384,20202045,20202049,402631),
               (2020392,20202089,20202091,402714),(2020393,20202090,20202091,402715))
        for tid,root,stop,buff in cases:
            with self.subTest(item=tid):
                route,e=self.start(tid)
                self.assertTrue(e.handles(stop))
                route.route(root,1);route.drain()
                row=e.state['buffs'][str(e.actor)][str(buff)]
                self.assertEqual(row['literal_book_anchor'],root)
                route.outputs.clear()
                route.route(stop,2);route.drain()
                self.assertTrue(e.last_result['accepted'],route.events[-10:])
                self.assertEqual(e.last_result['flow'],2)
                self.assertNotIn(str(buff),e.state['buffs'].get(str(e.actor),{}))
                self.assertIn(build_buff_remove(e.actor,buff,row['serial']),route.outputs)
                self.assertTrue(e.handles(stop))

    def test_learned_exit_before_deadline_revokes_delayed_child(self):
        route,e=self.start()
        route.route(20201837,1)
        child=e.pending['plan']['stages'][0]['skill']
        route.clock.advance(.05);route.route(20201838,2);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-10:])
        self.assertEqual(e.last_result['flow'],2)
        route.clock.advance(.11);self.poll(route)
        self.assertFalse(self.visuals(route.outputs,child))
        self.assertFalse(e.state['buffs'].get(str(e.actor)))

    def test_scene_clear_before_deadline_never_publishes_child(self):
        route,e=self.start();route.route(20201837,1);child=e.pending['plan']['stages'][0]['skill']
        e.clear();route.clock.advance(1);self.poll(route)
        self.assertIsNone(e.pending);self.assertFalse(self.visuals(route.outputs,child))
        self.assertFalse(e.state['buffs'])

    def test_failed_entry_store_never_installs_a_delayed_job(self):
        route,e=self.start();before=route.store.path.read_bytes()
        with patch.object(route.store,'_commit',side_effect=OSError('delayed cast save failed')):
            route.route(20201837,1)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.pending);self.assertIsNone(e.state)
        route.clock.advance(1);self.poll(route)
        self.assertEqual(route.store.path.read_bytes(),before)
        self.assertFalse(any(p[4:8]==b'\0\0\x01\x61'for p in route.outputs))

    def test_public_world_keeps_original_entry_and_delayed_default_binding(self):
        import test_entry_world as public
        c=self.case(2020343,count=1);c.handler.handle_request(0x3e80,books.use())
        public.WorldEntryTests.setUpClass();world=public.WorldEntryTests()
        world.setUp();self.addCleanup(world.doCleanups)
        world.c.npcs.scene='c'*32;world.f.spawn();world.c.profile=c.current[0]
        world.skills.update_profile(world.c.profile);e=world.skills.entry_skills
        sample=world.f.terrain.player_sample
        def nonbattle_sample(*args):
            current=sample(*args)
            return dict(current,native_status=dict(current.get('native_status',{}),
                battle=dict(known=True,value=False,actor_state=0)))
        world.f.terrain.player_sample=nonbattle_sample
        raw=public.fixture.request(20201837,1,0);pre=world.w.preflight(0x172,raw)
        packets=pre if pre is not None else world.w.accepted(world.skills.handle_request(0x172,raw)or[])
        self.assertTrue(e.last_result['accepted'],world.events[-10:])
        child=e.pending['plan']['stages'][0]['skill'];self.assertFalse(self.visuals(packets,child))
        world.f.clock.now+=.099;packets.extend(world.w.accepted(world.skills.poll_replies()))
        self.assertFalse(self.visuals(packets,child));packets.extend(world.drain(2))
        self.assertEqual(len(self.visuals(packets,child)),1)
        self.assertTrue(e.state['buffs'].get(str(e.actor)))
        self.assertTrue(any(k=='career_world_entry_phase_committed'and v['root']==20201837
            and v['reason']is None for k,v in world.events),world.events[-12:])


if __name__=='__main__':unittest.main()
