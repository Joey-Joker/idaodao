"""Detached ordered career batches and caller-owned atomic pool composition."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
from native_career_mechanic_dispatch import Builder


class MechanicDispatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profile=load_profiles(130)[2]
    def setUp(self):
        self.p=copy.deepcopy(self.profile);self.state={'buffs':{},'other_owner':{'keep':True},
            'career_semantics':{'4':{'statuses':{},'counters':{},'once':[]}}}
        self.context=dict(scope=(281475032260659,10001,'a'*32,0),powers={0:(500,1000),1:(100,100),9:(5,100)},
            root=15311001,now=100.,flow=1,generation=1,ordinal=1,target=123,target_is_player=False)
    def test_builder_is_detached_and_preserves_other_owner_namespace(self):
        before=copy.deepcopy((self.p,self.state,self.context))
        b=Builder(self.p,self.state,self.context);b.add('cast');batch=b.finish()
        self.assertEqual((self.p,self.state,self.context),before)
        self.assertTrue(batch.validate(self.p,self.state,self.context))
        installed=batch.apply_to_state(self.state)
        self.assertEqual(installed['career_semantics']['4'],self.state['career_semantics']['4'])
        self.assertEqual(installed['other_owner'],self.state['other_owner'])
        self.assertEqual(batch.power_changes(),{9:(100,100)})
    def test_extra_delta_composes_with_existing_mp_cost_instead_of_overwriting(self):
        b=Builder(self.p,self.state,self.context);b.add('cast');batch=b.finish()
        after=batch.merge_powers({0:(500,1000),1:(70,100),9:(5,100)})
        self.assertEqual(after,{0:(500,1000),1:(70,100),9:(100,100)})
    def test_combined_overdraft_rejects_instead_of_granting_an_unpaid_cost(self):
        self.context.update(root=15303001,powers={0:(500,1000),1:(100,100),9:(30,100)})
        b=Builder(self.p,self.state,self.context);b.add('cast');batch=b.finish()
        self.assertEqual(batch.power_changes()[9],(10,100))
        with self.assertRaisesRegex(ValueError,'overdraft'):
            batch.merge_powers({0:(500,1000),1:(100,100),9:(10,100)})
    def test_namespace_resource_profile_scope_cas(self):
        b=Builder(self.p,self.state,self.context);b.add('cast');batch=b.finish()
        cases=[(self.p,self.state,dict(self.context,scope=(1,2,3,4))),
               (self.p,dict(self.state,career_semantics={}),self.context),
               (self.p,self.state,dict(self.context,powers={**self.context['powers'],9:(6,100)}))]
        changed=copy.deepcopy(self.p);changed['fight'][7]+=1
        cases.append((changed,self.state,self.context))
        for p,s,c in cases:
            with self.assertRaises(ValueError):batch.validate(p,s,c)
    def test_profile_digest_accepts_equivalent_order_and_rejects_in_place_edit(self):
        self.p['_manor_imprint_selection']={'left':[1,2],'right':3}
        batch=Builder(self.p,self.state,self.context).finish()
        self.p['_manor_imprint_selection']={'right':3,'left':[1,2]}
        self.assertTrue(batch.validate(self.p,self.state,self.context))
        self.p['_manor_imprint_selection']['left'][0]=4
        with self.assertRaisesRegex(ValueError,'profile changed'):
            batch.validate(self.p,self.state,self.context)
    def test_ledger_accepts_equivalent_order_and_rejects_in_place_edit(self):
        ledger=self.state['career_semantics']['4']
        ledger['once'].extend(f'event-{i}' for i in range(512))
        b=Builder(self.p,self.state,self.context);plan=b.add('cast');batch=b.finish()
        self.state['career_semantics']['4']=dict(reversed(tuple(ledger.items())))
        self.assertTrue(plan.validate(self.p,self.state,self.context))
        self.assertTrue(batch.validate(self.p,self.state,self.context))
        installed=batch.apply_to_state(self.state)
        ledger['once'][0]='changed'
        self.assertEqual(installed['career_semantics']['4']['once'][0],'event-0')
        with self.assertRaisesRegex(ValueError,'ledger changed'):
            plan.validate(self.p,self.state,self.context)
        with self.assertRaisesRegex(ValueError,'installation stale'):
            plan.install(self.state)
        with self.assertRaisesRegex(ValueError,'namespace changed'):
            batch.validate(self.p,self.state,self.context)
        with self.assertRaisesRegex(ValueError,'installation stale'):
            batch.apply_to_state(self.state)
    def test_plan_keeps_other_owner_aliases_within_each_detached_state(self):
        paths=[{'points':[(1,2,3,0)]}]
        self.state['other_owner'].update(current=paths,previous=paths)
        builder=Builder(self.p,self.state,self.context)
        plan=builder.add('cast')
        batch=builder.finish()
        for draft in (builder.source,builder.state,plan.install(self.state),batch.apply_to_state(self.state)):
            owned=draft['other_owner']
            self.assertIs(owned['current'],owned['previous'])
            self.assertEqual(owned['current'],[{'points':[(1,2,3,0)]}])
            owned['current'][0]['points'].append((2,3,4,0))
            self.assertEqual(paths,[{'points':[(1,2,3,0)]}])
    def test_replayed_cast_receipt_is_no_second_fill_or_action(self):
        b=Builder(self.p,self.state,self.context);b.add('cast');batch=b.finish()
        installed=batch.apply_to_state(self.state);c=dict(self.context,powers=batch.merge_powers(self.context['powers']))
        retry=Builder(self.p,installed,c);plan=retry.add('cast')
        self.assertTrue(plan.duplicate)
        self.assertEqual(retry.finish().power_changes(),{});self.assertEqual(retry.finish().actions,[])
    def test_no_cross_scope_event_override_or_hidden_root_authorization(self):
        b=Builder(self.p,self.state,self.context)
        with self.assertRaisesRegex(ValueError,'scope'):b.add('cast',scope=(1,2,3,4))
        with self.assertRaisesRegex(ValueError,'learned'):b.add('cast',root=99999)
        with self.assertRaisesRegex(ValueError,'passive'):b.add('cast',root=15313001)


if __name__=='__main__':unittest.main()
