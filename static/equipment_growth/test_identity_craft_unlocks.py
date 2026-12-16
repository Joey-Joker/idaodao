"""用户批准的打造资格开放，不改变实际成本或已有进度。"""
import copy,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import identity_craft_unlocks as unlocks
import identity_craft_catalog as resources
import identity_crafting as crafting


class CraftUnlockTests(unittest.TestCase):
    def test_exact_public_manifest_and_original_sources(self):
        m=unlocks.manifest()
        self.assertEqual(m['counts'],dict(unlocked=2367,manual_learning_bypassed=2189,missing_materials_excluded=237,disabled_excluded=8))
        self.assertEqual(unlocks.eligible(),m['recipe_ids'])
        self.assertGreater(len(unlocks.source_files()),22)

    def test_open_qualified_original_levels_and_manual_recipes(self):
        state=unlocks.authorize(crafting.initial_state());m=unlocks.manifest()
        for key,level in m['required_skill_levels'].items():self.assertEqual(state['skills'][key]['level'],level)
        self.assertIn(2007,state['skills']['2']['recipes'])
        self.assertEqual(sum(len(row['recipes'])for row in state['skills'].values()),2367)
        self.assertTrue(all(row['level']<=3 for row in state['skills'].values()))

    def test_pure_idempotent_preserves_proficiency_experience_and_completion(self):
        state=crafting.initial_state();state['proficiency']['2']=dict(level=2,exp=20)
        state['skills']['2']['exp']=7;state['completed']['16000']=3
        before=copy.deepcopy(state);after=unlocks.authorize(state)
        self.assertEqual(state,before);self.assertEqual(after['proficiency'],before['proficiency'])
        self.assertEqual(after['completed'],before['completed']);self.assertEqual(after['skills']['2']['exp'],7)
        self.assertEqual(unlocks.authorize(after),after)

    def test_existing_level_four_and_old_knowledge_are_not_downgraded(self):
        state=crafting.initial_state();state['skills']['2'].update(level=4,recipes=[2001])
        after=unlocks.authorize(state)
        self.assertEqual(after['skills']['2']['level'],4);self.assertIn(2001,after['skills']['2']['recipes'])

    def test_material_missing_and_disabled_are_not_newly_authorized(self):
        c=resources.catalog();state=unlocks.authorize(crafting.initial_state())
        granted={rid for row in state['skills'].values()for rid in row['recipes']}
        self.assertFalse(granted&set(unlocks.manifest()['missing_material_recipe_ids']))
        self.assertTrue(all(c.raw_recipe(rid)['bEnable']=='TRUE'for rid in granted))
        self.assertEqual(set(state),{'skills','proficiency','completed'})

    def test_unlocked_recipe_still_requires_exact_original_costs(self):
        c=resources.catalog();rid=2007;rows=c.material_requirements(rid)
        state=unlocks.authorize(crafting.initial_state())
        inventory=[dict(container=2,slot=i,template_id=r['template_id'],amount=r['amount'],uid=i+1,flags=0)for i,r in enumerate(rows)]
        command=dict(action='manufacture',recipe_id=rid,materials=[dict(bag_type=1,bag_slot=i,item_num=r['amount'])for i,r in enumerate(rows)],catalyst_type=0,use_bound=0)
        q=crafting.quote_craft(state,command,inventory,ticket=0,currencies={0:int(c.raw_recipe(rid)['nMoneyCost'])})
        self.assertEqual(q['grants'][0]['template_id'],c.products(rid)[0]['template_id'])
        self.assertEqual(sum(r['amount']for r in q['consumes']),sum(r['amount']for r in rows))
        with self.assertRaisesRegex(ValueError,'money_lacking'):
            crafting.quote_craft(state,command,inventory,ticket=0,currencies={0:0})
        with self.assertRaisesRegex(ValueError,'material_slot_empty'):
            crafting.quote_craft(state,command,[],ticket=0)

    def test_publication_is_projection_and_does_not_erase_saved_fields(self):
        state=crafting.initial_state();before=copy.deepcopy(state)
        rows=unlocks.book_projection(state)
        self.assertEqual(state,before);self.assertIn(2007,next(r for r in rows if r['skill_type']==2)['recipes'])

    def test_construction_and_disabled_custom_rows_do_not_gain_qualification(self):
        data=copy.deepcopy(resources.catalog().data)
        data['recipes']['2007']['raw']['enConstructionType']='CRAFT_CONSTRUCTION_TEST'
        data['recipes']['2008']['raw']['bEnable']='FALSE'
        c=resources.CraftCatalog(data);ids=unlocks.eligible(c)
        self.assertNotIn(2007,ids);self.assertNotIn(2008,ids)


if __name__=='__main__':unittest.main()
