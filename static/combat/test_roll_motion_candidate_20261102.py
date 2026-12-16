"""Actual issued Common phases, keeping original behavior/strike intact."""
from pathlib import Path
import importlib.util,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.learning import test_common_motion as fixture
from static.combat.build_roll_motion_candidate_20261102 import build
import native_entry_motion as motion
from common_motion_protocol import _one

def events(packet):
    data=packet[38:-8];off=0;out=[]
    for _ in range(packet[37]):
        end=_one(data,off);out.append(data[off:end]);off=end
    return out

class RollMotionCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CommonMotionTests.setUpClass();p=build()
        spec=importlib.util.spec_from_file_location('roll_motion_candidate',p)
        cls.adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.adapter)
    def setUp(self):
        self.fixture=fixture.CommonMotionTests();self.fixture.profiles=fixture.CommonMotionTests.profiles
        self.addCleanup(self.fixture.doCleanups)
        p=patch.object(motion,'prepare',self.adapter.prepare);p.start();self.addCleanup(p.stop)
    def case(self,sid,water=False):
        c=self.fixture.case();e=c.skills.entry_skills;original=e.authority
        def authority(action,proposal):
            result=original(action,proposal)
            if action=='snapshot':result['native_status']=dict(water=dict(known=True,value=water))
            return result
        e.bind_authority(authority);c.route(sid,200);return c
    def test_dry_all_original_rolls_preserve_behavior_and_append_only_one_path(self):
        for sid in(1107002,1107005,1107006,1107007,1107008):
            with self.subTest(skill=sid):
                c=self.case(sid);raw,out=self.fixture.phase(c)
                issued=c.skills.entry_skills.pending['plan']['stages'][0]['default']
                changed=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
                self.assertEqual(events(changed)[:-1],events(issued))
                self.assertEqual(events(changed)[-1][0],31)
                self.assertEqual(changed[12:38],issued[12:38-1]+bytes([issued[37]+1]))
    def test_water_original_behavior_and_strike_override_are_preserved_without_template_failure(self):
        c=self.case(1107005,water=True);raw,out=self.fixture.phase(c)
        issued=c.skills.entry_skills.pending['plan']['stages'][0]['default']
        old=events(issued);self.assertIn(bytes([58,1]),old)
        changed=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
        self.assertEqual(events(changed),[*old,events(changed)[-1]])
        self.assertEqual(events(changed)[-1][0],31)
        self.assertEqual(sum(x[0]==58 for x in events(changed)),1)
    def test_failed_ground_preserves_original_visual_without_an_extra_behavior_or_path(self):
        c=self.case(1107005);raw=c.skills.poll_replies();c.r.accepted(raw)
        for job in c.r._entry_motion_jobs.values():
            c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[])
        out=motion.poll(c.r);issued=c.skills.entry_skills.pending['plan']['stages'][0]['default']
        self.assertIn(issued,out);self.assertFalse(any(x[0]==31 for x in events(issued)))

if __name__=='__main__':unittest.main()
