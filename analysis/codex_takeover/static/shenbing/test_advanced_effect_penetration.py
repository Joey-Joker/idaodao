from pathlib import Path
from dataclasses import replace,FrozenInstanceError
import copy,math,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_advanced_penetration import *
from native_dungeon_damage import CombatStats
from world_mob_combat import quote_selected_cast,apply_batch_quote

P=(1<<48)|100;M=(2<<48)|200
CTX=dict(owner=P,map_id=10001,scene='generation-locked-world')
def mob(actor=M,**kw):
    row=dict(actor=actor,template_id=77,map_id=10001,scene=CTX['scene'],generation=1,
        service=False,enemy=True,visible=True,alive=True,physical_position=(100,0,0,0),
        hp=(100,100),dingli=(0,0),original_definition={'attributes':{'dwNpcID':'77','nMAX_HP':'100','nMAX_DINGLI':'0','nLevel':'1'}})
    row.update(kw);return row
def caster(**kw):return Combatant(P,'player',100,100,position=(0,0,0,0),learned_skills=(SKILL,),**kw)
def req():return dict(spell_id=SKILL,request_flow=7,selected_target_id=M,target_type=1,target_raw=f'{M:016x}')
def resolve(mobs,**kw):
    args=dict(accepted_spell=SKILL,cast_serial=1,generation_map={r['actor']:r['generation']for r in mobs.values()},deco_ids=[DECO],policy=load_penetration_policy())
    args.update(kw)
    return quote_targets(CTX,caster(),req(),mobs,**args)

class PenetrationTests(unittest.TestCase):
    def test_original_reach_local_policy_and_immutable_proposal(self):
        self.assertEqual(original_reach(),(0,4000));p=load_penetration_policy()
        self.assertEqual((p.half_width,p.max_targets),(30,8))
        before={M:mob()};snapshot=copy.deepcopy(before);plan=resolve(before)
        self.assertEqual(before,snapshot);self.assertFalse(plan.resources_consumed)
        with self.assertRaises(FrozenInstanceError):plan.receipt='mutated'
        self.assertEqual(plan.to_selection()['geometry']['defense_effect'],'unchanged')
        self.assertFalse(capability(p)['original_server_shape_recovered'])
        from native_shenbing_advanced import capability_report
        report=capability_report([DECO,251021141],allow_original_empty=True,penetration_policy=p)
        self.assertTrue(report[DECO]['supported']);self.assertFalse(report[DECO]['complete_original_client_rule'])
        self.assertEqual(report[DECO]['path'],'local_targeting')
        self.assertTrue(report[251021141]['complete_original_client_rule'])
        self.assertFalse(report[251021141]['original_server_execution_recovered'])

    def test_forward_finite_ray_cylinder_not_unbounded_radius(self):
        positions=[(100,0,0,0),(500,30,0,0),(500,30.01,0,0),(-1,0,0,0),
            (4000,0,0,0),(4000.01,0,0,0),(500,0,30.01,0),(500,0,0,1)]
        mobs={M+i:mob(M+i,physical_position=p)for i,p in enumerate(positions)}
        plan=resolve(mobs)
        self.assertEqual([t.actor for t in plan.targets],[M,M+1,M+4])

    def test_axis_uses_selected_enemy_not_camera_or_previous_direction(self):
        mobs={M:mob(physical_position=(0,100,0,0)),M+1:mob(M+1,physical_position=(0,1000,0,0)),M+2:mob(M+2,physical_position=(1000,0,0,0))}
        plan=resolve(mobs)
        self.assertEqual([t.actor for t in plan.targets],[M,M+1])
        self.assertEqual(plan.unit_direction,(0.,1.,0.))

    def test_primary_must_be_legal_and_locked_no_nearest_fallback(self):
        for changes in(dict(service=True),dict(enemy=False),dict(visible=False),dict(alive=False),
            dict(scene='old'),dict(map_id=9),dict(hp=(0,100)),dict(physical_position=(100,0,0,1))):
            with self.subTest(changes=changes),self.assertRaisesRegex(PenetrationRejected,'selected'):
                resolve({M:mob(**changes),M+1:mob(M+1)})
        with self.assertRaisesRegex(PenetrationRejected,'selected'):
            resolve({M:mob()},generation_map={M:2})
        with self.assertRaisesRegex(PenetrationRejected,'selected'):
            resolve({M:mob()},service_actor_ids=[M])

    def test_other_illegal_generations_never_enter_target_set(self):
        mobs={M:mob(),M+1:mob(M+1,service=True),M+2:mob(M+2,enemy=False),M+3:mob(M+3,scene='old'),M+4:mob(M+4)}
        plan=resolve(mobs,generation_map={M:1,M+1:1,M+2:1,M+3:1})
        self.assertEqual([t.actor for t in plan.targets],[M])
        self.assertEqual(len(plan.excluded),4)

    def test_maximum_includes_primary_and_order_is_stable_independent_of_mapping_order(self):
        mobs={M:mob(physical_position=(1500,0,0,0))}
        mobs.update({M+i:mob(M+i,physical_position=(100*i,0,0,0))for i in range(1,12)})
        one=resolve(mobs);two=resolve(dict(reversed(list(mobs.items()))))
        self.assertEqual(one,two);self.assertEqual(len(one.targets),8)
        self.assertEqual(one.targets[0].actor,M)
        self.assertEqual([t.actor for t in one.targets[1:]],list(range(M+1,M+8)))

    def test_receipts_bind_cast_actor_and_spawn_generation(self):
        mobs={M:mob(),M+1:mob(M+1)};plan=resolve(mobs)
        with self.assertRaisesRegex(PenetrationRejected,'duplicate_cast'):resolve(mobs,receipts=[plan.receipt])
        with self.assertRaisesRegex(PenetrationRejected,'target_generation'):resolve(mobs,target_receipts=[plan.targets[1].receipt])
        fresh=resolve({M:mob(generation=2)},cast_serial=2)
        self.assertNotEqual(fresh.targets[0].receipt,plan.targets[0].receipt)

    def test_ownership_accepted_root_and_explicit_policy_required(self):
        for kwargs,reason in ((dict(deco_ids=[]),'not_owned'),(dict(policy=None),'explicit'),
            (dict(accepted_spell=SKILL+1),'not_accepted')):
            with self.assertRaisesRegex(PenetrationRejected,reason):resolve({M:mob()},**kwargs)
        with self.assertRaises(PenetrationRejected):PenetrationPolicy(half_width=float('nan'))
        with self.assertRaises(PenetrationRejected):PenetrationPolicy(max_targets=256)

    def test_per_target_actual_original_leaf_keeps_mitigation_and_one_batch_receipt(self):
        from native_common_skills import material
        root=material()['rows'][SKILL];w=root['words'];f=lambda i:struct.unpack('<f',struct.pack('<I',w[i]))[0]
        data=dict(nodes={str(SKILL):dict(id=SKILL,fields=dict(m_eLifeDamageType=w[24],
            m_nLifeDamageValue=w[25],m_fLifeDamageFactor=f(26),m_fLifeDamageParam=f(27),m_fGongLiDamageFactor=f(28)),
            selection=root['selection'],functions={},declared_subskills=[])})
        mobs={M:mob(),M+1:mob(M+1,physical_position=(200,0,0,0))}
        mobs[M+1]['original_definition']['attributes'].update(nWAIGONG_DEF='10000',nNEIGONG_DEF='10000')
        c=caster(stats=CombatStats(external_attack=(1000,1000),internal_attack=(1000,1000)))
        selection=quote_targets(CTX,c,req(),mobs,accepted_spell=SKILL,cast_serial=1,generation_map={M:1,M+1:1},deco_ids=[DECO],policy=load_penetration_policy())
        quotes=[quote_selected_cast(CTX,c,dict(req(),selected_target_id=t.actor),mobs,
            accepted_spell=SKILL,cast_serial=1,target_generation=t.generation,catalog_data=data,rng=lambda:.5)for t in selection.targets]
        self.assertGreater(quotes[0]['damage_plan']['damage'],quotes[1]['damage_plan']['damage'])
        state=dict(CTX,mobs=mobs,receipts=[],deaths=[])
        batch=dict(context=CTX,receipt=selection.receipt,quotes=quotes)
        out,_=apply_batch_quote(state,batch)
        self.assertEqual(len(out['receipts']),1)
        self.assertTrue(all(out['mobs'][actor]['hp'][0]<100 for actor in mobs))
        self.assertEqual(state['mobs'][M]['hp'],(100,100))

if __name__=='__main__':unittest.main()
