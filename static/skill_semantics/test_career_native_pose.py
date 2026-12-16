"""持续移动时，经真实职业入口提交施法和驱影；测试存档均为临时文件。"""
import math,struct,unittest
from career_session import create_career_handlers
from static.skill_semantics import test_career_sequence as sequences
from static.skill_semantics import test_career_driver_parent as drivers
from static.combat.audit_normal_skill_routes import CORE,fixture
from static.world_mobs.test_world_mob_runtime import request as world_request
import native_career_driver_parent as driver


class NativePoseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sequences.ActualTypedRouteTests.setUpClass();drivers.DriverParentTests.setUpClass()

    def moving_session(self,c,private):
        coordinator=create_career_handlers(CORE/'player_speed_candidate.dat',lambda *a,**kw:None)[0]
        coordinator.active=c.c.active;coordinator.profile=c.c.profile
        if private:coordinator.dungeon=c.r
        else:coordinator.world_mobs=c.r
        original=c.f.terrain.player_sample;reads=[]
        def sample(*args):
            value=original(*args);offset=(len(reads)%8+1)*3;reads.append(offset)
            return dict(value,physical_position=(value['physical_position'][0]+offset,*value['physical_position'][1:]),
                position=(value['position'][0]+offset,*value['position'][1:]))
        c.f.terrain.player_sample=sample
        return coordinator,reads

    def test_moving_cast_and_phases_through_real_session_public_and_private(self):
        for private in (False,True):
            for career,root in ((0,18108001),(1,16108001),(2,15303001)):
                with self.subTest(private=private,career=career):
                    cases=sequences.ActualTypedRouteTests();self.addCleanup(cases.doCleanups)
                    c=cases.case(career)if private else cases.world_case(career)
                    session,reads=self.moving_session(c,private)
                    target=c.r.boss['actor']if private else c.f.target()
                    raw=(fixture.request if private else world_request)(root,701,target)
                    if private:
                        origin=c.f.terrain.point;point=c.r.boss['physical']
                        direction=math.atan2(point[1]-origin[1],point[0]-origin[0])
                        oriented=bytearray(raw);struct.pack_into('>f',oriented,28+struct.calcsize('>IIHB'),direction);raw=bytes(oriented)
                    session.handle_request(0x172,raw)
                    e=c.skills.entry_skills
                    self.assertTrue(e.last_result['accepted'],e.last_result)
                    before=len(reads)
                    for _ in range(64):
                        if e.pending is None:break
                        c.clock.now=max(c.clock(),e.pending['next_at'])+.00001
                        c.r.accepted(c.skills.poll_replies())
                    self.assertIsNone(e.pending)
                    self.assertGreater(len(reads),before)
                    self.assertTrue(any(k in ('world_mob_hit','dungeon_player_hit')for k,v in c.events),c.events[-8:])
                    self.assertFalse(any(k=='career_description_phase_exception'for k,v in c.events))
                    self.doCleanups()

    def test_moving_driver_preserves_parent_stages_and_single_yin_cost(self):
        for parent in (18103001,18105001,18108001):
            with self.subTest(parent=parent):
                cases=drivers.DriverParentTests();self.addCleanup(cases.doCleanups)
                c,r,e=cases.ready();session,reads=self.moving_session(c,True)
                session.handle_request(0x172,fixture.request(parent,711,r.boss['actor']))
                self.assertTrue(e.last_result['accepted'],e.last_result)
                for _ in range(16):
                    if driver.can_cast(e)and driver._service(e).window.ordinal:break
                    c.clock.advance(max(.001,e.pending['next_at']-c.clock()+.00001))
                    r.accepted(c.skills.poll_replies())
                expected=len(driver._service(e).window.specs);yin=c.effect.powers[9][0]
                raw=fixture.request(18102001,712,r.boss['actor'])
                session.handle_request(0x172,raw)
                self.assertIsNotNone(driver._service(e).active)
                self.assertEqual(c.effect.powers[9][0],yin-50)
                session.handle_request(0x172,raw)
                self.assertEqual(c.effect.powers[9][0],yin-50)
                before=len(reads);cases.drain(c,r,e)
                self.assertGreater(len(reads),before)
                phases=[v for k,v in c.events if k=='career_driver_parent_phase_committed']
                self.assertEqual([v['ordinal']for v in phases],list(range(1,expected+1)))
                self.assertFalse(any(k=='career_driver_rejected'for k,v in c.events))
                self.doCleanups()

    def test_single_frame_never_crosses_scene_or_masks_missing_native_sample(self):
        for private in (False,True):
            cases=sequences.ActualTypedRouteTests();self.addCleanup(cases.doCleanups)
            c=cases.case(1)if private else cases.world_case(1)
            pose=c.r.wudu_entry_pose if private else c.r.basic_attack_pose
            with pose():
                self.assertIsNotNone(c.r._sample())
                c.r.scene='b'*32
                self.assertIsNone(c.r._sample())
            c.f.terrain.player_sample=lambda *a:None
            with pose():self.assertIsNone(c.r._sample())
            self.doCleanups()


if __name__=='__main__':unittest.main()
