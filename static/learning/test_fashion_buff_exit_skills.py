"""星云类别回调、鱼梦无动画退出经真实学习与现有Entry事务。"""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/learning')]
import test_fashion_speed_skills as speed_fixture
from literal_skill_books import buff_material,entry_resources,material
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_remove


class FashionBuffExitTests(unittest.TestCase):
    case=speed_fixture.FashionSpeedTests.case
    error=speed_fixture.FashionSpeedTests.error
    start=speed_fixture.FashionSpeedTests.start
    speeds=speed_fixture.FashionSpeedTests.speeds

    @classmethod
    def setUpClass(cls):
        speed_fixture.FashionSpeedTests.setUpClass()
        cls.catalog=speed_fixture.FashionSpeedTests.catalog;cls.profiles=speed_fixture.FashionSpeedTests.profiles

    def pose(self,tid=2020020,gender=1):
        route,e,base=self.start(tid,gender);root=20200799 if tid==2020020 else 20201456
        route.route(root,1);route.drain();self.assertTrue(e.last_result['accepted'],route.events[-12:])
        return route,e,base

    def test_original_gender_pose_and_source_exit_restore_actual_speed(self):
        for tid,root,stop,buffs in((2020020,20200799,20200802,(400879,400885,400886)),
                                  (2020131,20201456,20201457,(401703,)*3)):
            for gender,bid in enumerate(buffs):
                with self.subTest(book=tid,gender=gender):
                    route,e,base=self.pose(tid,gender);profile=copy.deepcopy(route.profile)
                    row=copy.deepcopy(e.state['buffs'][str(e.actor)][str(bid)])
                    self.assertEqual(row['literal_book_anchor'],root);self.assertEqual(row['original_lifetime_literal'],0)
                    self.assertTrue(e.handles(stop));self.assertIn(build_skill_change(stop,forget=False,source_type=1),route.outputs)
                    speed=self.speeds(route.outputs)[-1]
                    deltas={o['arguments'][0]['value']:int(o['arguments'][2]['value'])
                        for f in buff_material()[bid]['functions']['PersistFunc']['frames']for o in f['operations']
                        if o['operation_name']=='ModifyProperty'}
                    self.assertEqual((speed['walk'],speed['back']),
                        (max(0,base['walk']+deltas['SpeedWalk']),max(0,base['back']+deltas['SpeedBack'])))
                    route.outputs.clear();route.route(stop,2);route.drain()
                    self.assertTrue(e.last_result['accepted'],route.events[-12:]);self.assertNotIn(str(bid),e.state['buffs'].get(str(e.actor),{}))
                    self.assertIn(build_buff_remove(e.actor,bid,row['serial']),route.outputs)
                    self.assertIn(build_skill_change(stop,forget=True,source_type=1),route.outputs)
                    self.assertEqual(self.speeds(route.outputs)[-1]['walk'],base['walk']);self.assertEqual(route.profile,profile)
                    if tid==2020020:self.assertFalse(e.handles(stop));self.assertNotIn(stop,profile['skills'])
                    else:self.assertIn(stop,profile['_literal_book_skills'])
                    self.assertFalse([v for k,v in route.events if 'exception'in k or k=='career_entry_phase_committed'and v['reason']])

    def test_fishdream_empty_exit_is_admitted_only_by_original_source_callback(self):
        data=material();self.assertFalse(data['rows'][20201457]['behaviorID'])
        self.assertFalse(any(f['operations']for fn in data['rows'][20201457]['functions'].values()for f in fn['frames']))
        profile=dict(id=5,_literal_book_skills=[20201456]);registered=entry_resources(profile)
        self.assertEqual(registered['entries'][20201457]['literal_temporary_sources'],{20201456:[401703]})
        route,e,base=self.pose(2020131);serial=e.serial;route.outputs.clear();route.route(20201457,2);route.drain()
        self.assertEqual(e.serial,serial);self.assertNotIn('401703',e.state['buffs'].get(str(e.actor),{}))
        changed=copy.deepcopy(buff_material());changed[401703]['functions']['SkillOutFunc']['frames']=[
            f for f in changed[401703]['functions']['SkillOutFunc']['frames']
            if not any(c['operation_name']=='IsEventSkillAttrib'and [a['value']for a in c['arguments']]==['ID','20201457']for c in f['conditions'])]
        with patch('literal_skill_books.buff_material',return_value=changed):
            self.assertNotIn(20201456,entry_resources(profile)['entries'])

    def test_starcloud_original_extra_category105_and_water_id_callbacks_keep_subject_scope(self):
        self.assertNotIn(105,buff_material()[12080]['categories']);self.assertIn(105,buff_material()[12080]['all_categories'])
        for incoming in(12080,1012):
            for gender,bid in enumerate((400879,400885,400886)):
                with self.subTest(incoming=incoming,gender=gender):
                    route,e,base=self.pose(gender=gender);before=copy.deepcopy(e.state);packets=[]
                    e.add_buff(before,e.actor+1,incoming,5000,packets,source=e.actor+1)
                    self.assertIn(str(bid),before['buffs'][str(e.actor)])
                    own=copy.deepcopy(before['buffs'][str(e.actor)][str(bid)])
                    e.add_buff(before,e.actor,incoming,5000,packets,source=e.actor)
                    self.assertNotIn(str(bid),before['buffs'][str(e.actor)])
                    self.assertIn(build_buff_remove(e.actor,bid,own['serial']),packets)
                    self.assertIn(str(bid),e.state['buffs'][str(e.actor)])

    def test_nonmatching_category_does_not_remove_pose_and_unknown_category_is_explicit(self):
        route,e,base=self.pose();state=copy.deepcopy(e.state);packets=[]
        e.add_buff(state,e.actor,401060,5000,packets,source=e.actor)
        self.assertIn('400885',state['buffs'][str(e.actor)])
        before=copy.deepcopy(e.state);serial=e.serial;packets=[]
        with self.assertRaisesRegex(ValueError,'Original incoming cosmetic Buff categories unavailable'):
            e.add_buff(e.state,e.actor,2147000000,5000,packets,source=e.actor)
        self.assertEqual(e.state,before);self.assertEqual(e.serial,serial);self.assertEqual(packets,[])

    def test_failed_enter_or_exit_preserves_pose_source_grant_and_speed(self):
        for tid,root,stop in((2020020,20200799,20200802),(2020131,20201456,20201457)):
            with self.subTest(book=tid):
                route,e,base=self.start(tid);disk=route.store.path.read_bytes()
                with patch.object(route.store,'_commit',side_effect=OSError('pose save failed')):route.route(root,1)
                self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state);self.assertEqual(route.store.path.read_bytes(),disk)
                route,e,base=self.pose(tid);before=copy.deepcopy(e.state);disk=route.store.path.read_bytes();serial=e.serial;route.outputs.clear()
                with patch.object(route.store,'_commit',side_effect=OSError('exit save failed')):route.route(stop,2)
                self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state,before);self.assertEqual(e.serial,serial)
                self.assertEqual(route.store.path.read_bytes(),disk);self.assertFalse(self.speeds(route.outputs))
                self.assertNotIn(build_skill_change(stop,forget=True,source_type=1),route.outputs)

    def test_scene_clear_forgets_instance_action_without_late_speed_or_grant(self):
        route,e,base=self.pose();packets=e.clear()
        self.assertFalse(e.handles(20200802));self.assertIn(build_skill_change(20200802,forget=True,source_type=1),packets)
        self.assertEqual(self.speeds(packets)[-1]['walk'],base['walk'])
        route.clock.advance(3600);packets=route.r.accepted(route.skills.poll_replies())
        self.assertNotIn(build_skill_change(20200802,forget=False,source_type=1),packets)

    def test_public_world_original_starcloud_menu_and_exit(self):
        import test_entry_world as public
        import test_skill_books as books
        from native_roles import Roles
        c=self.case(2020020,count=1);self.assertEqual(self.error(c.handler.handle_request(0x3e80,books.use())),0)
        public.WorldEntryTests.setUpClass();world=public.WorldEntryTests();world.setUp();self.addCleanup(world.doCleanups)
        world.c.npcs.scene='c'*32;world.f.spawn();world.c.profile=dict(c.current[0],_description_semantics_enabled=True)
        world.skills.update_profile(world.c.profile);e=world.skills.entry_skills;world.c.role=dict(actor_id=e.actor,career=e.profile['id'])
        world.c.roles=Roles(CORE/'player_speed_candidate.dat',Path(world.f.tmp.name)/'roles.json',e.emit,
            lambda *a:None,lambda *a:True,lambda *a:[])
        def cast(sid,flow):
            raw=public.fixture.request(sid,flow,0);pre=world.w.preflight(0x172,raw)
            packets=pre if pre is not None else world.w.accepted(world.skills.handle_request(0x172,raw)or[])
            packets.extend(world.drain(1));self.assertTrue(e.last_result['accepted'],world.events[-12:]);return packets
        packets=cast(20200799,1);self.assertTrue(e.handles(20200802));self.assertTrue(self.speeds(packets))
        packets=cast(20200802,2);self.assertFalse(e.handles(20200802));self.assertEqual(self.speeds(packets)[-1]['walk'],500)


if __name__=='__main__':unittest.main()
