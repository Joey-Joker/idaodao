"""冲盈入口仅允许施放批次的原三阳消费，不扩大命中资源写权限。"""
import copy,json,unittest
from dataclasses import replace
from static.skill_semantics import test_player_combat_phase as fixture
from native_career_mechanic_dispatch import Builder
from native_player_combat_phase import _allowed
from native_player_combat_skills import WEIMING,HEGUANG

class CastContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.PlayerSourceTests.setUpClass()

    def setUp(self):
        f=fixture.PlayerSourceTests();f.setUp();self.f=f
        f.status('chongying_armed')
        self.facts=dict(f.context,root=WEIMING,phase=18103101,generation=2,ordinal=1,accepted=True,now=f.now)
        b=Builder(f.e.profile,f.e.state,self.facts);b.add('cast');self.batch=b.finish()

    def test_exact_cast_passes_without_installing_and_hit_or_heguang_rejects(self):
        before=copy.deepcopy((self.f.e.state,self.f.effect.powers))
        _allowed(self.batch,cast=True,root=WEIMING)
        for cast,root in((False,WEIMING),(True,HEGUANG)):
            with self.subTest(cast=cast,root=root),self.assertRaises(ValueError):_allowed(self.batch,cast=cast,root=root)
        self.assertEqual((self.f.e.state,self.f.effect.powers),before)

    def test_inexact_yang_or_extra_resource_or_changed_action_rejects(self):
        cases=[]
        for delta in(-2,-1,0,1):
            before={i:(v,mx)for i,v,mx in self.batch.before_powers}
            rows=tuple((i,before[i][0]+delta if i==10 else v,mx)for i,v,mx in self.batch.after_powers)
            cases.append(replace(self.batch,after_powers=rows))
        rows=tuple((i,v-1 if i==0 else v,mx)for i,v,mx in self.batch.after_powers)
        cases.append(replace(self.batch,after_powers=rows))
        for field,value in(('source_root',HEGUANG),('active',True)):
            actions=self.batch.actions;actions[0][field]=value
            cases.append(replace(self.batch,actions_blob=json.dumps(actions)))
        actions=self.batch.actions;actions.append(copy.deepcopy(actions[0]))
        cases.append(replace(self.batch,actions_blob=json.dumps(actions)))
        for i,batch in enumerate(cases):
            with self.subTest(i=i),self.assertRaises(ValueError):_allowed(batch,cast=True,root=WEIMING)

if __name__=='__main__':unittest.main()
