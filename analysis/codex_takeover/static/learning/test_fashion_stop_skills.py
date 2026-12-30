"""真实自有姿态经原取消、CHANT和DEFAULT完成停止事务。"""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/learning')]
from static.learning import test_fashion_speed_skills as speed_fixture
from fashion_stop_skills import CANCEL

CASES=((1090115,20182636,20182637,(400430,400431,400432),1500),
       (2490713,20182659,20182660,(400485,400486,400487),4500),
       (2490829,20182815,20182816,(400652,400652,400652),4500))


class FashionStopTests(unittest.TestCase):
    case=speed_fixture.FashionSpeedTests.case
    error=speed_fixture.FashionSpeedTests.error
    start=speed_fixture.FashionSpeedTests.start
    speeds=speed_fixture.FashionSpeedTests.speeds

    @classmethod
    def setUpClass(cls):
        speed_fixture.FashionSpeedTests.setUpClass()
        cls.catalog=speed_fixture.FashionSpeedTests.catalog;cls.profiles=speed_fixture.FashionSpeedTests.profiles

    def pose(self,index=0,gender=1):
        tid,root,stop,buffs,delay=CASES[index];route,e,base=self.start(tid,gender)
        route.route(root,1);route.drain();self.assertTrue(e.last_result['accepted'],route.events[-12:])
        self.assertIn(str(buffs[gender]),e.state['buffs'][str(e.actor)])
        route.outputs.clear();return route,e,base

    def visuals(self,packets,skill,routine):
        return[p for p in packets if p[4:8]==b'\0\0\x01\x5f'and int.from_bytes(p[12:16],'big')==skill
            and int.from_bytes(p[35:37],'big')==routine]

    def test_held_butterflies_use_original_delayed_clear_without_second_animation(self):
        from native_buff_protocol import build_buff_remove

        route, entry, base = self.start(2460109, fashions=(4615,))
        route.route(20182894, 1)
        route.drain()
        route.route(20200818, 2)
        route.drain()
        pose = entry.state['buffs'][str(entry.actor)]['400934']
        route.clock.advance(2)
        route.route(CANCEL, 3)
        start = route.r.accepted(route.skills.poll_replies())
        self.assertTrue(self.visuals(start, 20200826, 0x101))
        self.assertIn('1002', entry.state['buffs'][str(entry.actor)])
        self.assertFalse(entry.handles(20200915))
        route.clock.advance(4.499)
        self.assertFalse(route.r.accepted(route.skills.poll_replies()))
        self.assertIn('400934', entry.state['buffs'][str(entry.actor)])
        route.clock.advance(.001)
        end = route.r.accepted(route.skills.poll_replies())
        self.assertIn(build_buff_remove(entry.actor, 400934, pose['serial']), end)
        self.assertNotIn('400934', entry.state['buffs'][str(entry.actor)])
        self.assertFalse(self.visuals(end, 20200915, 0x101))
        self.assertEqual(self.speeds(end)[-1]['walk'], base['walk'])

    def test_original_umbrella_fold_restores_walk_speed_at_cast_end(self):
        from fashion_held_props import FOLD_UMBRELLA, UMBRELLAS, original
        from native_buff_protocol import build_buff_remove

        data = original()
        cases = [(spell, buffs[0]) for spell, buffs in data['effects'].items() if set(buffs) & UMBRELLAS]
        self.assertEqual(len(cases), 5)
        for spell, buff in cases:
            with self.subTest(spell=spell):
                route, entry, base = self.start(2460109, fashions=(data['garments'][spell],))
                route.route(20182894, 1)
                route.drain()
                route.route(spell, 2)
                route.drain()
                pose = entry.state['buffs'][str(entry.actor)][str(buff)]
                route.clock.advance(2)
                route.route(CANCEL, 3)
                opening = route.r.accepted(route.skills.poll_replies())
                self.assertTrue(self.visuals(opening, FOLD_UMBRELLA, 0x21))
                self.assertIn(str(buff), entry.state['buffs'][str(entry.actor)])
                route.clock.advance(4.5)
                end = route.r.accepted(route.skills.poll_replies())
                self.assertTrue(self.visuals(end, FOLD_UMBRELLA, 0x101))
                self.assertIn(build_buff_remove(entry.actor, buff, pose['serial']), end)
                self.assertNotIn(str(buff), entry.state['buffs'][str(entry.actor)])
                self.assertEqual(self.speeds(end)[-1]['walk'], base['walk'])

    def test_three_original_stops_all_genders_chant_then_cleanup_speed_and_no_learning(self):
        for index,(tid,root,stop,buffs,delay)in enumerate(CASES):
            for gender in range(3):
                with self.subTest(root=root,gender=gender):
                    route,e,base=self.pose(index,gender);profile=copy.deepcopy(route.profile)
                    self.assertFalse(e.handles(stop));route.route(CANCEL,2)
                    self.assertTrue(e.last_result['accepted'],route.events[-12:])
                    plan=e.pending['plan'];source=plan['literal_stop_source']
                    self.assertEqual((source.buff,source.anchor,source.skill),(buffs[gender],root,stop))
                    self.assertEqual(plan['stages'][0]['delay'],delay)
                    self.assertIn(str(buffs[gender]),e.state['buffs'][str(e.actor)])
                    self.assertEqual('1002'in e.state['buffs'][str(e.actor)],index!=0)
                    opening=route.r.accepted(route.skills.poll_replies());route.outputs.extend(opening)
                    self.assertEqual(len(self.visuals(opening,stop,0x21)),1)
                    self.assertFalse(self.visuals(opening,stop,0x101));self.assertFalse(self.speeds(opening))
                    route.clock.advance(delay/1000-.01)
                    early=route.r.accepted(route.skills.poll_replies());route.outputs.extend(early)
                    self.assertFalse(self.visuals(early,stop,0x101))
                    self.assertIn(str(buffs[gender]),e.state['buffs'][str(e.actor)])
                    route.drain();self.assertEqual(len(self.visuals(route.outputs,stop,0x101)),1)
                    self.assertNotIn(str(buffs[gender]),e.state['buffs'].get(str(e.actor),{}))
                    speeds=self.speeds(route.outputs);self.assertTrue(speeds,route.events[-12:])
                    self.assertEqual((speeds[-1]['walk'],speeds[-1]['back']),(base['walk'],base['back']))
                    self.assertFalse(e.handles(stop));self.assertEqual(route.profile,profile)
                    self.assertFalse(any(p[4:8]in(b'\0\0\x01\x87',b'\0\0\x10\xcf')for p in route.outputs))
                    self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==CANCEL
                        and v['skill']==stop and v['reason']is None for k,v in route.events),route.events[-12:])

    def test_no_pose_original_gate_and_hidden_stop_request_rejected(self):
        route,e,base=self.start(CASES[0][0]);route.route(CANCEL,1)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.pending)
        for _,_,stop,_,_ in CASES:self.assertFalse(e.handles(stop))

    def test_direct_hidden_stop_cannot_bypass_source_callback(self):
        route,e,base=self.pose();before=copy.deepcopy(e.state);disk=route.store.path.read_bytes()
        route.route(20182637,2);route.drain()
        self.assertEqual(e.state,before);self.assertEqual(route.store.path.read_bytes(),disk)
        self.assertFalse(self.visuals(route.outputs,20182637,0x21))
        self.assertFalse(self.visuals(route.outputs,20182637,0x101));self.assertFalse(self.speeds(route.outputs))

    def test_stop_only_clears_current_own_pose_not_same_buff_on_other_actor(self):
        route,e,base=self.pose();foreign=e.actor+1
        e.add_buff(e.state,foreign,400431,20000,[],source=foreign,literal_book=True)
        buff=e.state['buffs'][str(foreign)]['400431']
        buff.update(literal_book_source=20182636,literal_book_anchor=20182636)
        before=copy.deepcopy(buff);route.route(CANCEL,2);route.drain()
        self.assertNotIn('400431',e.state['buffs'].get(str(e.actor),{}))
        self.assertEqual(e.state['buffs'][str(foreign)]['400431'],before)

    def test_failed_cancel_entry_preserves_pose_speed_and_precast_bind(self):
        route,e,base=self.pose(1);before=copy.deepcopy(e.state);disk=route.store.path.read_bytes()
        with patch.object(route.store,'_commit',side_effect=OSError('stop entry save failed')):route.route(CANCEL,2)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state,before)
        self.assertEqual(route.store.path.read_bytes(),disk)
        self.assertNotIn('1002',e.state['buffs'][str(e.actor)])
        self.assertFalse(self.visuals(route.outputs,20182660,0x21));self.assertFalse(self.speeds(route.outputs))

    def test_default_store_failure_keeps_pose_and_speed_then_one_original_retry(self):
        route,e,base=self.pose();route.route(CANCEL,2)
        opening=route.r.accepted(route.skills.poll_replies());self.assertTrue(self.visuals(opening,20182637,0x21))
        route.clock.advance(1.501);before=copy.deepcopy(e.state);disk=route.store.path.read_bytes()
        with patch.object(route.store,'_commit',side_effect=OSError('stop phase save failed')):
            failed=route.r.accepted(route.skills.poll_replies())
        self.assertEqual(e.state,before);self.assertEqual(route.store.path.read_bytes(),disk)
        self.assertFalse(self.visuals(failed,20182637,0x101));self.assertFalse(self.speeds(failed))
        route.clock.advance(.3);ready=route.r.accepted(route.skills.poll_replies())
        self.assertEqual(len(self.visuals(ready,20182637,0x101)),1)
        self.assertNotIn('400431',e.state['buffs'].get(str(e.actor),{}))
        self.assertEqual(self.speeds(ready)[-1]['walk'],base['walk'])
        again=route.r.accepted(route.skills.poll_replies());self.assertFalse(self.visuals(again,20182637,0x101))

    def test_replaced_pose_serial_cannot_be_cleared_by_old_stop(self):
        route,e,base=self.pose();route.route(CANCEL,2);route.r.accepted(route.skills.poll_replies())
        old=e.state['buffs'][str(e.actor)]['400431'];old['serial']+=1
        replacement=copy.deepcopy(old);route.clock.advance(1.501)
        result=route.r.accepted(route.skills.poll_replies())
        self.assertEqual(e.state['buffs'][str(e.actor)]['400431'],replacement)
        self.assertFalse(self.speeds(result));self.assertFalse(self.visuals(result,20182637,0x101))

    def test_new_attack_during_chant_keeps_its_original_phase_and_revokes_stop_default(self):
        route,e,base=self.pose();route.route(CANCEL,2);route.r.accepted(route.skills.poll_replies())
        attack=next(s for s,m in e.data['entries'].items()if m.get('basic_attack')and e.handles(s))
        route.clock.advance(.1);route.route(attack,3);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:]);self.assertFalse(self.visuals(route.outputs,20182637,0x101))
        self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==attack and v['reason']is None
            for k,v in route.events),route.events[-12:])

    def test_scene_clear_releases_pose_and_pending_stop_without_late_visual(self):
        route,e,base=self.pose();route.route(CANCEL,2);route.r.accepted(route.skills.poll_replies())
        released=e.clear();self.assertEqual(self.speeds(released)[-1]['walk'],base['walk'])
        route.clock.advance(2);result=route.r.accepted(route.skills.poll_replies())
        self.assertIsNone(e.pending);self.assertFalse(self.visuals(result,20182637,0x101))

    def public_scene(self, book, fashions=()):
        import test_entry_world as public
        import test_skill_books as books
        from native_roles import Roles
        c=self.case(book,count=1)
        self.assertEqual(self.error(c.handler.handle_request(0x3e80,books.use())),0)
        public.WorldEntryTests.setUpClass();world=public.WorldEntryTests()
        world.setUp();self.addCleanup(world.doCleanups)
        world.c.npcs.scene='d'*32;world.f.spawn()
        world.c.profile=dict(c.current[0],_description_semantics_enabled=True,_literal_fashion_equipped=list(fashions))
        world.skills.update_profile(world.c.profile);e=world.skills.entry_skills
        world.c.role=dict(actor_id=e.actor,career=e.profile['id'])
        world.c.roles=Roles(CORE/'player_speed_candidate.dat',Path(world.f.tmp.name)/'roles.json',e.emit,
            lambda *a:None,lambda *a:True,lambda *a:[])
        def cast(sid,flow):
            raw=public.fixture.request(sid,flow,0);pre=world.w.preflight(0x172,raw)
            return pre if pre is not None else world.w.accepted(world.skills.handle_request(0x172,raw)or[])
        return world, e, cast

    def test_public_original_stop_cleanup_and_failed_phase_retry(self):
        world,e,cast=self.public_scene(1090115)
        cast(20182636,1);world.drain(1);self.assertIn('400431',e.state['buffs'][str(e.actor)])
        cast(CANCEL,2);opening=world.w.accepted(world.skills.poll_replies())
        self.assertEqual(len(self.visuals(opening,20182637,0x21)),1)
        world.f.clock.now+=1.501;before=copy.deepcopy(e.state);disk=world.w.store.path.read_bytes()
        with patch.object(world.w.store,'_commit',side_effect=OSError('public stop phase save failed')):
            failed=world.w.accepted(world.skills.poll_replies())
        self.assertEqual(e.state,before);self.assertEqual(world.w.store.path.read_bytes(),disk)
        self.assertFalse(self.visuals(failed,20182637,0x101));self.assertFalse(self.speeds(failed))
        packets=world.drain(1)
        self.assertEqual(len(self.visuals(packets,20182637,0x101)),1)
        self.assertNotIn('400431',e.state['buffs'].get(str(e.actor),{}));self.assertEqual(self.speeds(packets)[-1]['walk'],500)
        self.assertTrue(any(k=='career_world_entry_phase_committed'and v['root']==CANCEL
            and v['skill']==20182637 and v['reason']is None for k,v in world.events),world.events[-12:])

    def test_public_held_poses_clear_at_original_stop_timing(self):
        from native_buff_protocol import build_buff_remove

        cases = ((4615, 20200818, 400934, 20200826, 0x101),
                 (4107, 20200738, 400803, 20200740, 0x21))
        for garment, skill, pose, stop, first_routine in cases:
            with self.subTest(skill=skill):
                world, entry, cast = self.public_scene(2460109, (garment,))
                sample = world.f.terrain.player_sample
                def nonbattle_sample(*args):
                    native = sample(*args)
                    return dict(native,native_status=dict(native.get('native_status',{}),
                        battle=dict(known=True,value=False,actor_state=0)))
                world.f.terrain.player_sample = nonbattle_sample
                cast(20182894, 1)
                world.drain(2)
                cast(skill, 2)
                world.drain(2)
                self.assertTrue(entry.last_result['accepted'], world.events[-10:])
                buff = entry.state['buffs'][str(entry.actor)][str(pose)]
                cast(CANCEL, 3)
                opening = world.w.accepted(world.skills.poll_replies())
                self.assertTrue(self.visuals(opening, stop, first_routine), world.events[-10:])
                world.f.clock.now += 4.499
                world.w.accepted(world.skills.poll_replies())
                self.assertIn(str(pose), entry.state['buffs'][str(entry.actor)])
                world.f.clock.now += .001
                end = world.w.accepted(world.skills.poll_replies())
                self.assertIn(build_buff_remove(entry.actor, pose, buff['serial']), end)
                self.assertNotIn(str(pose), entry.state['buffs'][str(entry.actor)])
                self.assertEqual(self.speeds(end)[-1]['walk'], 500)
                self.assertFalse(self.visuals(end, 20200915, 0x101))


if __name__=='__main__':unittest.main()
