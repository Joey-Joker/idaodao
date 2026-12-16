"""控制并存的内存凭据契约；不代替真实双Coordinator安装验证。"""
import copy,unittest
from dataclasses import replace
from static.skill_semantics.player_chongying_heguang_20261117 import test_control_contract as fixture
import native_player_combat_control as control


class ControlOverlapTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.ControlContract();self.x.setUp();self.e=self.x.e
        row=dict(self.x.proposal.row,control='suppression',until=3.,source=control.DAOSHENG,
            buff_serial=None,cap='daosheng:control')
        p=replace(self.x.proposal,row=row,buff=None,signature='')
        self.suppression=replace(p,signature=control._lease_signature(p))
        setattr(self.e,control.SUPPRESSION_ATTR,self.suppression)
        self.e.state['status'][control.LAYERS]={'knockup':copy.deepcopy(self.x.proposal.row),'suppression':copy.deepcopy(row)}
        self.e.state['status']['career_controls'][str(self.e.actor)]=copy.deepcopy(row)

    def test_suppression_only_clear_preserves_original_knockup_buff_and_lease(self):
        draft=copy.deepcopy(self.e.state);packets=[]
        self.assertTrue(control.clear_action(self.e,dict(kind='clear_control',states=['suppression']),
            draft,dict(scope=self.e.scope,now=1.),packets))
        self.assertEqual(packets,[])
        self.assertEqual(draft['buffs'],self.e.state['buffs'])
        self.assertEqual(draft['status']['career_controls'][str(self.e.actor)]['control'],'knockup')
        self.assertEqual(len(control._lives(self.e,self.e.state,self.e.scope,1.)),2)
        self.e.state=draft
        self.assertEqual([r['control']for _,r in control._lives(self.e,self.e.state,self.e.scope,1.)],['knockup'])
        self.assertIs(getattr(self.e,control.ATTR),self.x.proposal)

    def test_airborne_clear_removes_only_exact_float_and_keeps_suppression(self):
        draft=copy.deepcopy(self.e.state);packets=[]
        self.assertTrue(control.clear_action(self.e,dict(kind='clear_control',states=['airborne']),
            draft,dict(scope=self.e.scope,now=1.),packets))
        self.assertEqual(len(packets),1);self.assertNotIn('1004',draft['buffs'][str(self.e.actor)])
        self.e.state=draft
        self.assertEqual([r['control']for _,r in control._lives(self.e,self.e.state,self.e.scope,1.)],['suppression'])

    def test_suppressed_usable_cleanse_keeps_knockup_buff_and_lease(self):
        draft=copy.deepcopy(self.e.state);packets=[]
        action=dict(kind='cleanse',control=True,usable_while_suppressed=True,usable_while_launched=False)
        self.assertTrue(control.clear_action(self.e,action,draft,dict(scope=self.e.scope,now=1.),packets))
        self.assertEqual(packets,[]);self.assertEqual(draft['buffs'],self.e.state['buffs'])
        self.assertNotIn('suppression',draft['status'][control.LAYERS])
        self.assertEqual(draft['status']['career_controls'][str(self.e.actor)]['control'],'knockup')
        self.assertEqual(len(control._lives(self.e,self.e.state,self.e.scope,1.)),2)
        self.e.state=draft
        self.assertEqual([r['control']for _,r in control._lives(self.e,self.e.state,self.e.scope,1.)],['knockup'])
        self.assertIs(getattr(self.e,control.ATTR),self.x.proposal)

    def test_cleanse_covers_contract_requires_capability_for_each_live_control(self):
        # 仅检验 _covers 的全层能力契约，不声称执行真实 Builder 或施放路径。
        owned=control._lives(self.e,self.e.state,self.e.scope,1.)
        for suppressed,launched in((True,False),(False,True),(True,True),(False,False)):
            with self.subTest(suppressed=suppressed,launched=launched):
                action=dict(kind='cleanse',control=True,usable_while_suppressed=suppressed,usable_while_launched=launched)
                self.assertEqual(control._covers(action,'suppression'),suppressed)
                self.assertEqual(control._covers(action,'knockup'),launched)
                self.assertEqual(all(control._covers(action,row['control'])for _,row in owned),suppressed and launched)
        self.assertFalse(control._covers(dict(kind='cleanse',control=False,usable_while_suppressed=True),'suppression'))

    def test_each_control_expires_without_releasing_the_other(self):
        self.assertEqual([r['control']for _,r in control._lives(self.e,self.e.state,self.e.scope,2.1)],['suppression'])
        self.assertFalse(hasattr(self.e,control.ATTR));self.assertTrue(hasattr(self.e,control.SUPPRESSION_ATTR))
        self.assertFalse(control.controlled(self.e,state=self.e.state,scope=self.e.scope,now=3.))

    def test_lifecycle_cleans_both_sources_and_only_their_float_instance(self):
        before=copy.deepcopy(self.e.state)
        draft,packets,leases=control.prepare_revoke(self.e,self.e.state,self.e.scope)
        self.assertEqual(self.e.state,before);self.assertEqual(len(leases),2);self.assertEqual(len(packets),1)
        self.assertEqual(draft['status'][control.LAYERS],{})
        self.assertNotIn(str(self.e.actor),draft['status']['career_controls'])
        self.e.state=draft;self.assertTrue(control.revoked(self.e,leases))
        self.assertFalse(hasattr(self.e,control.ATTR));self.assertFalse(hasattr(self.e,control.SUPPRESSION_ATTR))

    def test_new_foreign_float_cannot_reuse_knockup_but_suppression_survives(self):
        self.e.state['buffs'][str(self.e.actor)]['1004']['serial']=99
        self.assertEqual([r['control']for _,r in control._lives(self.e,self.e.state,self.e.scope,1.)],['suppression'])


if __name__=='__main__':unittest.main()
