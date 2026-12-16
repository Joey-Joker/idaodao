"""风雷等待地形时，已提交NPC行走路径的当前落点。"""
import unittest

from native_taibai_mechanics import FENGLEI
from static.skill_semantics import test_taibai_current_description as fixture


class FengleiWalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CurrentDescriptionTests.setUpClass()
        cls.profiles=fixture.CurrentDescriptionTests.profiles

    ready=fixture.CurrentDescriptionTests.ready
    cast=fixture.CurrentDescriptionTests.cast
    pump=fixture.CurrentDescriptionTests.pump

    def pending_walk(self,end):
        f,e=self.ready();x,y,z,layer=f.f.terrain.point
        f.r.boss.update(physical=(x+300,y,z,layer),wire=(x+300,y,10,layer))
        f.r.boss['step']=dict(begin=f.clock(),end_at=f.clock()+.4,
            start=(x+300,y,z,layer),end=(x+end,y,z,layer),
            wire_start=(x+300,y,10,layer),wire_end=(x+end,y,10,layer))
        self.cast(f,e,FENGLEI,6080)
        for _ in range(20):
            f.r.accepted(f.skills.poll_replies())
            if f.f.terrain.calls:break
            f.clock.advance(.05)
        job=next(iter(e._career_motion_bridge.service.jobs.values()))
        f.clock.advance(.4)
        return f,e,job

    def test_committed_walk_requeries_ground_and_passes_current_position(self):
        f,e,old=self.pending_walk(400)
        hp=f.r.boss['hp'];self.pump(f,1.)
        x,y,_,layer=f.f.terrain.point
        self.assertEqual(e.state['status']['career_motion_issued']['endpoint'],(x+550,y,10,layer))
        self.assertLess(f.r.boss['hp'][0],hp[0])
        self.assertEqual(len(f.f.terrain.calls),2)
        self.assertEqual(f.f.terrain.calls[-1]['points'][-1]['x'],x+550)
        self.assertFalse(e._career_motion_bridge.failures)

    def test_walk_outside_original_range_does_not_hit_or_issue_old_endpoint(self):
        f,e,old=self.pending_walk(501)
        hp=f.r.boss['hp'];self.pump(f,1.)
        self.assertEqual(f.r.boss['hp'],hp)
        self.assertNotIn('career_motion_issued',e.state['status'])
        self.assertFalse(e._career_motion_bridge.service.jobs)

    def test_unreceipted_npc_relocation_is_rejected(self):
        f,e,old=self.pending_walk(400)
        f.r.boss['step']=None
        x,y,z,layer=f.f.terrain.point
        f.r.boss.update(physical=(x+350,y,z,layer),wire=(x+350,y,10,layer))
        hp=f.r.boss['hp'];self.pump(f,1.)
        self.assertEqual(f.r.boss['hp'],hp)
        self.assertNotIn('career_motion_issued',e.state['status'])
        self.assertFalse(e._career_motion_bridge.service.jobs)


if __name__=='__main__':unittest.main()
