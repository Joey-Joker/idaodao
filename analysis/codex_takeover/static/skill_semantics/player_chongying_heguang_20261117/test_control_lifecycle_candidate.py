"""生产精确跨职业控制随原死亡/诀要事务清理。"""
import copy,sys,unittest
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import patch

import native_player_combat_control as control
import native_career_lifecycle as lifecycle


class LifecycleControl(unittest.TestCase):
    def setUp(self):
        from native_career_mechanic_state import profile_fingerprint
        self.actor=(1<<48)+7;self.source=(1<<48)+8;self.scope=(self.actor,1,1,0)
        self.profile=dict(id=1,skills=[16112001],_description_semantics_enabled=True)
        self.e=NS(actor=self.actor,profile=self.profile,scope=self.scope,generation=1,clock=lambda:1.,
                  emit=lambda *a,**k:None)
        owner=NS(c=NS(active=[NS(entry_skills=self.e)],session_nonce='receiver',scene_ready=True),
                 store=NS(state=NS(powers={0:(100,100)})),active=lambda:True)
        row=dict(control='knockup',source=18108001,scope=self.scope,until=2.,source_actor=self.source,
                 buff_serial=42,cap='hit:control',policy=control.POLICY)
        buff=dict(id=1004,serial=42,source=self.source,until=2.,native=True,player_control_cap='hit:control',
                  career_effect_scope=self.scope,career_effect_source=18108001)
        self.e.state=dict(status={'career_controls':{str(self.actor):row}},buffs={str(self.actor):{'1004':buff}},combos={})
        self.lease=control.Lease(control._SEAL,owner,self.e,self.scope,profile_fingerprint(self.profile),
            'receiver',copy.deepcopy(row),copy.deepcopy(buff),(0,0,0,0),'')
        self.lease=replace(self.lease,signature=control._lease_signature(self.lease));setattr(self.e,control.ATTR,self.lease)

    def prepare(self,reason,**kwargs):
        before=copy.deepcopy(self.e.state)
        with patch.dict(sys.modules,native_player_combat_control=control):
            prepared=lifecycle.prepare_revoke(self.e,reason,state=self.e.state,powers={0:(0 if reason=='dead'else 100,100)},
                at=1.,**kwargs)
        self.assertEqual(self.e.state,before);self.assertIs(getattr(self.e,control.ATTR),self.lease)
        return prepared

    def install(self,reason,prepared):
        self.e.state=prepared['state']
        with patch.dict(sys.modules,native_player_combat_control=control):
            packets=lifecycle.install_revoke(self.e,reason,prepared)
        self.assertFalse(hasattr(self.e,control.ATTR))
        return packets

    def test_other_career_death_removes_attacker_instance_after_original_install(self):
        from native_buff_protocol import build_buff_remove
        self.lease.owner.store.state.powers[0]=(0,100)
        self.assertFalse(control.controlled(self.e,state=self.e.state,scope=self.scope,now=1.))
        prepared=self.prepare('dead')
        self.assertNotIn('1004',prepared['state']['buffs'].get(str(self.actor),{}))
        self.assertNotIn(str(self.actor),prepared['state']['status']['career_controls'])
        self.assertEqual(self.install('dead',prepared),[build_buff_remove(self.actor,1004,42)])

    def test_knack_update_cleans_old_lease_despite_changed_profile(self):
        from native_buff_protocol import build_buff_remove
        updated=dict(self.profile,deco_ids=[16112300])
        self.e.profile=updated
        self.assertFalse(control.controlled(self.e,state=self.e.state,scope=self.scope,now=1.))
        prepared=self.prepare('knack_update',new_profile=updated)
        self.assertEqual(self.install('knack_update',prepared),[build_buff_remove(self.actor,1004,42)])
        self.assertNotIn(str(self.actor),self.e.state['status']['career_controls'])

    def test_new_unknown_1004_instance_survives_old_control_revoke(self):
        foreign=dict(self.e.state['buffs'][str(self.actor)]['1004'],serial=99,source=self.source+1,
                     player_control_cap='another-source')
        self.e.state['buffs'][str(self.actor)]['1004']=foreign
        prepared=self.prepare('dead')
        self.assertEqual(prepared['state']['buffs'][str(self.actor)]['1004'],foreign)
        self.assertEqual(self.install('dead',prepared),[])
        self.assertEqual(self.e.state['buffs'][str(self.actor)]['1004'],foreign)


if __name__=='__main__':unittest.main()
