"""实际Skills普通Entry成功收尾；失败保留原待发动作。"""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from career_profiles import load_profiles
from native_gameplay import Skills


class SkillsFinishEntryTests(unittest.TestCase):
    def test_normal_entry_finishes_only_after_acceptance(self):
        profile=load_profiles(130)[5];actor=(1<<48)|70707;spell=17110001;flow=71
        body=struct.pack('>IIHBffQB',spell,spell,flow,3,0.,0.,0,0)
        request=struct.pack('>IIIIQI',28+len(body),0x172,0,flow,actor,0x172)+body
        for accepted in(False,True):
            with self.subTest(accepted=accepted):
                skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,
                    profile=copy.deepcopy(profile),actor=actor,clock=lambda:100.)
                previous=[(200.,[],17100001,88,0.)];skills.pending=previous
                def handle(*args,**kwargs):
                    skills.entry_skills.last_result=dict(accepted=accepted)
                    return []
                with patch.object(skills.entry_skills,'handle_entry',side_effect=handle),patch.object(
                    skills,'finish_entry',wraps=skills.finish_entry)as finish:
                    packets=skills.handle_request(0x172,request)
                self.assertEqual(finish.call_count,int(accepted))
                if accepted:
                    self.assertEqual(skills.pending,[])
                    self.assertEqual(skills.seen[(17100001,88)],[])
                    self.assertIs(skills.seen[(spell,flow)],packets)
                else:
                    self.assertIs(skills.pending,previous)
                    self.assertEqual(skills.seen,{})


if __name__=='__main__':unittest.main()
