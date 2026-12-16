"""Turn pre-merge candidate cases into explicit production-route regressions."""
from pathlib import Path
HERE=Path(__file__).resolve().parent
def emit(source,dest,changes):
    text=(HERE/source).read_text(encoding='utf8')
    for old,new in changes:
        if old not in text:raise ValueError('Test source anchor missing: '+old[:50])
        text=text.replace(old,new)
    (HERE/dest).write_text(text,encoding='utf8')
def main():
    emit('test_wudu_xp_area_candidate.py','test_wudu_xp_area_repair.py',[
        ('from static.combat import wudu_xp_area_candidate as a','import native_wudu_xp_area as a')])
    emit('test_wudu_xp_world_integration_candidate.py','test_wudu_xp_world_repair.py',[
        ('        p,_=build();s=importlib.util.spec_from_file_location(\'wudu_world_candidate\',p)\n        cls.adapter=importlib.util.module_from_spec(s);s.loader.exec_module(cls.adapter)',
         '        cls.adapter=live'),
        ('class WuduXPWorldCandidateTests','class WuduXPWorldRepairTests'),
        ('from static.combat.build_wudu_xp_world_candidate import build\n','')])
    emit('test_roll_hold_candidate_20261102.py','test_roll_completion_repair.py',[
        ('from roll_hold_candidate_20261102 import completed_single_roll,bind_candidate','from native_roll_completion import completed_single_roll'),
        ('bind_candidate(e,c.r);',''),('bind_candidate(e,f.rt)','None'),
        ('class RollHoldCandidate','class RollCompletionRepairTests')])
    emit('test_roll_motion_candidate_20261102.py','test_roll_motion_repair.py',[
        ('        fixture.CommonMotionTests.setUpClass();p=build()\n        spec=importlib.util.spec_from_file_location(\'roll_motion_candidate\',p)\n        cls.adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.adapter)',
         '        fixture.CommonMotionTests.setUpClass()'),
        ("        p=patch.object(motion,'prepare',self.adapter.prepare);p.start();self.addCleanup(p.stop)\n",''),
        ('from static.combat.build_roll_motion_candidate_20261102 import build\n',''),
        ('class RollMotionCandidateTests','class RollMotionRepairTests')])
if __name__=='__main__':main()
