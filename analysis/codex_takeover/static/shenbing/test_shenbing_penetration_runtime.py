from pathlib import Path
from types import SimpleNamespace
import copy,random,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_penetration_runtime import handles,quote_phase
from native_shenbing_entry import profile_decorators
from native_common_skills import material
from native_dungeon_damage import Combatant,CombatStats
from skill_protocol import build_cast_visual_probe
from shenbing_state import default_progress

P=(1<<48)|100;M=(2<<48)|200;S=2101001

def fixture():
    p=default_progress();p['rows'][10]=dict(level=16,zhiliao={},zhuhun=0)
    profile=profile_decorators(dict(id=0,deco_ids=[999],skills=[S]),p)
    e=SimpleNamespace(actor=P,profile=profile,handles=lambda root:root==S)
    row=copy.deepcopy(material()['rows'][S]);position=(0,0,0,0)
    c=Combatant(P,'player',100,100,position=position,learned_skills=(S,),skill_catalog={'nodes':{}},
        stats=CombatStats(external_attack=(1000,1000),internal_attack=(1000,1000)))
    mobs={}
    for i in range(3):
        attrs=dict(dwNpcID='77',nMAX_HP='1000',nMAX_DINGLI='0',nLevel='1')
        if i==1:attrs.update(nWAIGONG_DEF='10000',nNEIGONG_DEF='10000')
        mobs[M+i]=dict(actor=M+i,template_id=77,map_id=10001,scene='scene',generation=1,service=False,
            enemy=True,visible=True,alive=True,physical_position=(100+100*i,0 if i<2 else 100,0,0),
            hp=(1000,1000),dingli=(0,0),original_definition={'attributes':attrs})
    state=dict(owner=P,map_id=10001,scene='scene',mobs=mobs,receipts=[],deaths=[])
    w=SimpleNamespace(state=state,map_id=10001,scene='scene',visible=set(mobs),rng=random.Random(1),clock=lambda:100.,
        c=SimpleNamespace(npcs=SimpleNamespace(by_actor={})),_sample=lambda:{'stamp':1},_caster=lambda sample:c)
    cast=dict(request=dict(spell_id=S,request_flow=7,selected_target_id=M,target_type=1,target_raw=f'{M:016x}'),
        serial=1,generation_map={a:1 for a in mobs},entry_controller=id(e),charged=True)
    context=dict(scope=(P,10001,'scene',0),position=position)
    packet=build_cast_visual_probe(S,P,7,routine=0)
    return w,e,cast,row,context,packet

class PenetrationRuntimeTests(unittest.TestCase):
    def test_actual_calculator_batch_is_pure_and_preserves_target_defense(self):
        w,e,cast,row,ctx,packet=fixture();before=copy.deepcopy(w.state)
        state,quotes,feedback=quote_phase(w,e,cast,row,ctx,'entry:test',packet,now=100)
        self.assertEqual(w.state,before);self.assertTrue(cast['charged'])
        self.assertEqual([q['target']for q in quotes],[M,M+1])
        self.assertGreater(quotes[0]['damage_plan']['damage'],quotes[1]['damage_plan']['damage'])
        self.assertEqual(state['mobs'][M+2]['hp'],(1000,1000))
        self.assertEqual(state['receipts'].count('entry:test'),1)
        self.assertGreater(len(feedback),1)
        w.state=state
        with self.assertRaisesRegex(ValueError,'duplicate'):quote_phase(w,e,cast,row,ctx,'entry:test',packet)

    def test_only_target_with_active_block_prevention_cannot_block_penetration(self):
        w,e,cast,row,ctx,packet=fixture()
        for actor,until in ((M,101.),(M+1,100.)):
            mob=w.state['mobs'][actor]
            mob['original_definition']['attributes']['fDodgeRate']='20'
            mob['cannot_block_until']=until
        _,quotes,_=quote_phase(w,e,cast,row,ctx,'entry:test',packet,now=500)
        active,expired=[q['damage_plan']['hits'][0] for q in quotes]
        self.assertEqual(active['block_chance'],0)
        self.assertGreater(expired['block_chance'],0)

    def test_missing_authority_or_current_scope_cannot_deal_damage(self):
        for change in ('uncharged','wrongowner','wrongscope','unowned'):
            w,e,cast,row,ctx,packet=fixture()
            if change=='uncharged':cast['charged']=False
            if change=='wrongowner':cast['entry_controller']=0
            if change=='wrongscope':ctx['scope']=(P,10002,'scene',0)
            if change=='unowned':e.profile=dict(id=0,deco_ids=[251021110])
            with self.subTest(change=change),self.assertRaises(ValueError):quote_phase(w,e,cast,row,ctx,'entry:test',packet)

    def test_primary_generation_change_rejects_entire_batch(self):
        w,e,cast,row,ctx,packet=fixture();w.state['mobs'][M]['generation']=2
        before=copy.deepcopy(w.state)
        with self.assertRaisesRegex(ValueError,'selected'):quote_phase(w,e,cast,row,ctx,'entry:test',packet)
        self.assertEqual(w.state,before)

    def test_receipts_and_all_encodings_precede_owner_install(self):
        from unittest.mock import patch
        w,e,cast,row,ctx,packet=fixture();before=copy.deepcopy(w.state)
        with patch('native_shenbing_penetration_runtime.build_unit_powers',side_effect=ValueError('encode')):
            with self.assertRaisesRegex(ValueError,'encode'):quote_phase(w,e,cast,row,ctx,'entry:test',packet)
        self.assertEqual(w.state,before)

if __name__=='__main__':unittest.main()
