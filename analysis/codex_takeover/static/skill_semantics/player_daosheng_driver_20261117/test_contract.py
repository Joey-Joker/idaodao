"""霸体时效/序列归属和道生父事实约束；纯契约，不等同客户端验证。"""
import copy,unittest
from types import SimpleNamespace as NS
from native_career_mechanic_state import profile_fingerprint
from native_career_sequence_immunity import POLICY
from native_player_combat_driver import request_facts
from native_player_combat_control import superarmor
from native_player_combat_skills import DRIVER,DAOSHENG,WEIMING,check


class DriverContractTests(unittest.TestCase):
    def setUp(self):
        self.e=NS(actor=100,scope=(100,1,2,0),profile={'id':0},generation=7,pending=None)
        self.lease=dict(kind='superarmor',target=100,scope=self.e.scope,until=12.,modifiers={'immune_control':1})

    def armor(self,lease,at=10.):
        return superarmor(self.e,dict(status=dict(career_effect_leases={'original':lease})),self.e.scope,at)

    def test_explicit_armor_only_during_original_lifetime(self):
        self.assertTrue(self.armor(self.lease));self.assertFalse(self.armor(self.lease,12.))
        self.assertFalse(superarmor(self.e,{},self.e.scope,10.))
        for fields in(dict(kind='immunity'),dict(kind='stats'),dict(target=101),dict(scope=(100,1,3,0))):
            with self.subTest(fields=fields):self.assertFalse(self.armor(dict(self.lease,**fields)))

    def test_until_sequence_end_requires_actual_current_paid_sequence(self):
        meta=dict(policy=POLICY,generation=7,root=18105001,flow=3,scope=self.e.scope,until=12.,profile=profile_fingerprint(self.e.profile))
        lease=dict(self.lease,sequence_owner=meta)
        self.assertFalse(self.armor(lease))
        self.e.pending={'plan':dict(spell=18105001,flow=3,generation=7)}
        self.assertTrue(self.armor(lease));self.assertFalse(self.armor(lease,12.))
        for field,value in(('generation',8),('flow',4),('spell',18108001)):
            with self.subTest(field=field):
                original=self.e.pending['plan'][field];self.e.pending['plan'][field]=value
                self.assertFalse(self.armor(lease));self.e.pending['plan'][field]=original
        self.e.profile={'id':0,'skills':[18105001]};self.assertFalse(self.armor(lease))

    def relation(self):
        marker=dict(daosheng_empowered=True,sequence_sha256='a'*64)
        facts=dict(root=DRIVER,phase=DAOSHENG,ordinal=1,last_phase=True,flow=9,generation=7,
            driver_parent_root=DAOSHENG,driver_parent_flow=8,driver_parent_generation=6,
            daosheng_driver_source=marker,daosheng_driver_battlefield=None,target=101)
        job=NS(request=NS(payload={'source':{'facts':copy.deepcopy(facts)}}))
        relation=NS(root=DRIVER,driver=dict(parent=DAOSHENG,skill=DAOSHENG,ordinal=1,count=1,parent_flow=8,
            parent_generation=6,daosheng=copy.deepcopy(marker)),
            flow=9,source_snapshot=NS(generation=7),target=NS(actor=101),battlefield_facts=None,
            service=NS(_reservation=lambda _:job))
        return relation,facts

    def test_source_facts_cannot_be_replaced_after_signed_request(self):
        relation,facts=self.relation();self.assertEqual(request_facts(relation,facts),facts)
        for key,value in(('phase',18103101),('root',DAOSHENG),('ordinal',2),('last_phase',False),('flow',10),
                          ('generation',8),('driver_parent_root',WEIMING),('driver_parent_flow',10),
                          ('driver_parent_generation',8),('daosheng_driver_source',{}),
                          ('daosheng_driver_battlefield',()),('target',102)):
            with self.subTest(key=key),self.assertRaises(ValueError):request_facts(relation,dict(facts,**{key:value}))

    def test_original_request_still_requires_matching_parent_metadata_and_target(self):
        for key,value in(('parent_flow',10),('parent_generation',8),('daosheng',{})):
            relation,facts=self.relation();relation.driver[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):request_facts(relation,facts)
        relation,facts=self.relation();relation.target.actor=102
        with self.assertRaises(ValueError):request_facts(relation,facts)
        relation.driver['parent']=WEIMING;self.assertIsNone(request_facts(relation,facts))

    def test_whitelist_does_not_admit_presentation_child_as_damage(self):
        check(DRIVER,DAOSHENG);check(18114001,18115201)
        for root,leaf in((DRIVER,18105101),(DRIVER,18108101),(DAOSHENG,18105101),(18114001,18115101)):
            with self.subTest(root=root,leaf=leaf),self.assertRaises(ValueError):check(root,leaf)


if __name__=='__main__':unittest.main()
