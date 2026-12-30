"""玩家击飞凭据、精确解除和草稿纯度的小范围契约检查。"""
import copy,unittest
from dataclasses import replace
from types import SimpleNamespace as NS
import native_player_combat_control as control


class ControlContract(unittest.TestCase):
    def setUp(self):
        from native_career_mechanic_state import profile_fingerprint
        self.actor=(1<<48)+7;self.attacker=(1<<48)+8;self.scope=(self.actor,1,1,0)
        self.e=NS(actor=self.actor,profile={'id':0,'skills':[18106001]},scope=self.scope,clock=lambda:1.)
        c=NS(active=[NS(entry_skills=self.e)],session_nonce='receiver',scene_ready=True)
        owner=NS(c=c,store=NS(state=NS(powers={0:(100,100)})),active=lambda:True)
        buff=dict(id=1004,serial=42,source=self.attacker,native=True,until=2.,player_control_cap='hit:control')
        row=dict(control='knockup',until=2.,scope=self.scope,source=18108001,source_actor=self.attacker,
                 source_event='hit',buff_serial=42,cap='hit:control',policy=control.POLICY)
        self.e.state={'status':{'career_controls':{str(self.actor):row}},'buffs':{str(self.actor):{'1004':buff}}}
        self.proposal=control.Lease(control._SEAL,owner,self.e,self.scope,profile_fingerprint(self.e.profile),
            'receiver',copy.deepcopy(row),copy.deepcopy(buff),(0,0,0,0),'')
        self.proposal=replace(self.proposal,signature=control._lease_signature(self.proposal))
        setattr(self.e,control.ATTR,self.proposal)

    def test_copied_self_control_without_installed_source_is_false(self):
        delattr(self.e,control.ATTR)
        self.assertFalse(control.controlled(self.e,state=self.e.state,scope=self.scope,now=1.))

    def test_exact_source_buff_removal_unlocks_and_retires_live_reference(self):
        self.assertTrue(control.controlled(self.e,state=self.e.state,scope=self.scope,now=1.))
        self.e.state['buffs'][str(self.actor)].pop('1004')
        self.assertFalse(control.controlled(self.e,state=self.e.state,scope=self.scope,now=1.))
        self.assertFalse(hasattr(self.e,control.ATTR))

    def test_same_buff_id_new_serial_cannot_reuse_control(self):
        self.e.state['buffs'][str(self.actor)]['1004']['serial']=43
        self.assertFalse(control.controlled(self.e,state=self.e.state,scope=self.scope,now=1.))

    def test_clear_proposal_does_not_mutate_live_source(self):
        from native_buff_protocol import build_buff_remove
        draft=copy.deepcopy(self.e.state);packets=[]
        self.assertTrue(control.clear_action(self.e,{'kind':'clear_control','states':['airborne']},
            draft,{'scope':self.scope,'now':1.},packets))
        self.assertEqual(packets,[build_buff_remove(self.actor,1004,42)])
        self.assertTrue(control.controlled(self.e,state=self.e.state,scope=self.scope,now=1.))
        self.assertIs(getattr(self.e,control.ATTR),self.proposal)

    def test_launch_cleanse_preserves_unrelated_down_state(self):
        from native_buff_protocol import build_buff_remove
        state=self.e.state;row=self.proposal.row
        down=dict(row,control='knockdown',slot=control.COUNTER_DOWN,buff_id=1001,
                  buff_serial=43,source_event='another_hit',cap='another_hit:down')
        buff=dict(self.proposal.buff,id=1001,serial=43,player_control_cap=down['cap'])
        state['status'][control.LAYERS]={'knockup':copy.deepcopy(row),control.COUNTER_DOWN:down}
        state['buffs'][str(self.actor)]['1001']=buff
        lease=replace(self.proposal,row=copy.deepcopy(down),buff=copy.deepcopy(buff))
        lease=replace(lease,signature=control._lease_signature(lease))
        setattr(self.e,control.CONTROL_ATTRS[control.COUNTER_DOWN],lease)
        draft=copy.deepcopy(state);packets=[]
        self.assertTrue(control.clear_action(self.e,{'kind':'clear_control','states':['airborne']},
            draft,{'scope':self.scope,'now':1.},packets))
        self.assertEqual(packets,[build_buff_remove(self.actor,1004,42)])
        self.assertEqual(draft['status'][control.LAYERS],{control.COUNTER_DOWN:down})
        self.assertEqual(draft['buffs'][str(self.actor)],{'1001':buff})

    def test_suppression_only_clear_cannot_remove_knockup(self):
        draft=copy.deepcopy(self.e.state);packets=[]
        self.assertFalse(control.clear_action(self.e,{'kind':'clear_control','states':['suppression']},
            draft,{'scope':self.scope,'now':1.},packets))
        self.assertEqual(draft,self.e.state);self.assertEqual(packets,[])

    def test_expired_draft_does_not_retire_live_but_live_read_does(self):
        self.assertFalse(control.controlled(self.e,state=copy.deepcopy(self.e.state),scope=self.scope,now=3.))
        self.assertIs(getattr(self.e,control.ATTR),self.proposal)
        self.assertFalse(control.controlled(self.e,state=self.e.state,scope=self.scope,now=3.))
        self.assertFalse(hasattr(self.e,control.ATTR))

    def test_slow_store_installs_full_two_second_lease_without_retaining_proposal(self):
        owner=self.proposal.owner;store=owner.store.state
        self.e.generation=1;self.e.serial=41;self.e.clock=lambda:10.
        self.e.cancel=lambda reason:setattr(self.e,'cancelled',reason)
        token=object();effect_token=object()
        transition=NS(receipt=('incoming',),token=token,payload_sha256='incoming',
            effects=NS(token=effect_token),controller=NS(context={'wire_position':(0,0,0,0)}))
        self.e._career_incoming_receipts={transition.receipt:{'token':token,'installed':True}}
        self.e._career_action_installed={effect_token:True}
        after=copy.deepcopy(self.e.state);base={'status':{},'buffs':{}}
        after['status'][control.LAYERS]={'knockup':after['status']['career_controls'][str(self.actor)]}
        self.e.state=copy.deepcopy(base)
        values={field:None for field in control.Control.__dataclass_fields__}
        values.update(seal=control._SEAL,token=object(),owner=owner,entry=self.e,relation=NS(token='relation'),
            transition=transition,incoming=object(),original={},plan={},facts={},store=store,
            store_snapshot=copy.deepcopy(store),before_store=NS(),before_state=base,before_scope=self.scope,
            generation=1,before_serial=41,allocator=41,after_serial=42,state_base=base,state_after=after,
            scope=self.scope,profile=self.proposal.profile,nonce='receiver',at=0.,slots=('knockup',),resisted=False,
            packets=(),signature='')
        proposal=control.Control(**values);proposal=replace(proposal,signature=control._signature(proposal))
        self.assertTrue(control.installed(proposal,committed_store=store))
        live=getattr(self.e,control.ATTR)
        self.assertIs(type(live),control.Lease)
        self.assertEqual(live.row['until'],12.);self.assertEqual(live.buff['until'],12.)
        self.assertTrue(control.controlled(self.e,state=self.e.state,scope=self.scope,now=11.999))
        with self.assertRaises(ValueError):control.installed(proposal,committed_store=store)
        self.assertFalse(control.controlled(self.e,state=self.e.state,scope=self.scope,now=12.))


if __name__=='__main__':unittest.main()
