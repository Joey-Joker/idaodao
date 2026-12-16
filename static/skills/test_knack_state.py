"""Original presets, role/level boundaries, switching and read-only page rules."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import knack_state as s

def setup(career=5,level=130):
    role={'career':career,'level':level,'actor_id':0x10000034fa033}
    defaults=[{'name':p['name'],'is_default':1} for p in s.catalog().default_plans(career)]
    state=s.change(role,{},dict(action='batch_create',pages=defaults+[{'name':'诀要配置1','is_default':0}]))
    return role,state

class KnackStateTests(unittest.TestCase):
    def test_fourteen_original_presets_and_custom_page(self):
        for career in range(14):
            role,state=setup(career)
            self.assertEqual(len(state['pages']),4)
            self.assertEqual(state['pages'][3]['knack_ids'],[0]*6)
            for i,p in enumerate(s.catalog().default_plans(career)):
                self.assertEqual(state['pages'][i]['knack_ids'],p['knack_ids'])
                state=s.change(role,state,dict(action='switch',page=i))
                self.assertEqual(len(s.active_deco_ids(state,career,130)),6)
    def test_custom_choices_switch_and_replace_without_input_mutation(self):
        role,state=setup();before=copy.deepcopy(state)
        active=s.change(role,state,dict(action='switch',page=3))
        one=s.catalog().options(5,0)[0]['iKnackID'];two=s.catalog().options(5,0)[1]['iKnackID']
        active=s.change(role,active,dict(action='select',slot=0,knack_id=one))
        active=s.change(role,active,dict(action='select',slot=0,knack_id=two))
        self.assertEqual(active['pages'][3]['knack_ids'],[two,0,0,0,0,0])
        self.assertEqual(state,before)
        self.assertEqual(s.active_deco_ids(active,5,130),s.catalog().selection_deco_ids(5,130,0,two))
    def test_reject_foreign_locked_wrong_slot_and_readonly_changes(self):
        role,state=setup()
        for command in [dict(action='rename',page=0,name='bad'),dict(action='select',slot=0,knack_id=50202),dict(action='switch',page=99)]:
            with self.assertRaises(ValueError):s.change(role,state,command)
        state=s.change(role,state,dict(action='switch',page=3))
        for level,slot,kid in [(1,0,50202),(130,0,50402),(130,0,36102)]:
            with self.assertRaises(ValueError):s.change(dict(role,level=level),state,dict(action='select',slot=slot,knack_id=kid))
    def test_level_down_preserves_saved_choices_but_masks_wire_and_effects(self):
        role,state=setup()
        wire=s.runtime_pages(state,5,1)
        self.assertEqual(wire['pages'][0]['knack_ids'],[0]*6)
        self.assertEqual(s.active_deco_ids(state,5,1),[])
        self.assertTrue(all(state['pages'][0]['knack_ids']))
    def test_repeat_initial_batch_never_erases_custom_selections(self):
        role,state=setup();state=s.change(role,state,dict(action='switch',page=3))
        state=s.change(role,state,dict(action='select',slot=0,knack_id=50202))
        request=dict(action='batch_create',pages=[{k:p[k] for k in ('name','is_default')} for p in state['pages']])
        self.assertEqual(s.change(role,state,request),state)
    def test_empty_native_create_name_and_rename_bounds(self):
        role,state=setup()
        state=s.change(role,state,dict(action='create',name='',is_default=0))
        self.assertEqual(state['pages'][-1]['name'],'诀要配置2')
        with self.assertRaises(ValueError):s.change(role,state,dict(action='rename',page=4,name='中'*11))
        with self.assertRaises(ValueError):s.change(role,state,dict(action='create',name='fake',is_default=1))

if __name__=='__main__':unittest.main()
