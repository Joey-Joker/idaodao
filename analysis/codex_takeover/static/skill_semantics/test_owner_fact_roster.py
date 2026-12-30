"""同次公共敌人快照复用；跨事件仍读取当前来源，输出保留深隔离。"""
from pathlib import Path
import ast,copy,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import test_career_owner_facts as fixture
from native_entry_world import snapshot
from native_entry_runtime import _snapshot
import native_career_owner_facts as facts

BEFORE=Path(__file__).with_name('owner_fact_roster_20261117')/'native_career_owner_facts.before.py'
tree=ast.parse(BEFORE.read_text(encoding='utf8'));old_scope=dict(vars(facts))
original_functions=[n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name in ('_controls','augment')]
exec(compile(ast.Module(body=original_functions,type_ignores=[]),str(BEFORE),'exec'),old_scope)
original_augment=old_scope['augment']


class OwnerFactRosterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.OwnerFactTests.setUpClass();cls.profiles=fixture.OwnerFactTests.profiles

    world=fixture.OwnerFactTests.world
    dungeon=fixture.OwnerFactTests.dungeon

    def context(self,w,e,private=False):
        c=(_snapshot if private else snapshot)(w,dict(spell=0,flow=0,target=0,observe_only=True))
        c.update(root=20002001,flow=1,generation=e.generation+1,ordinal=1,phase=20002001,now=e.clock())
        return c

    def compare(self,w,e,c):
        expected=original_augment(w,e,c);actual=facts.augment(w,e,c)
        if e.profile.get('_description_semantics_enabled')is True:
            expected['owned_combat']=expected['battle']
        self.assertEqual(actual,expected)
        return actual

    def test_public_and_private_outputs_match_with_one_current_scan(self):
        for private in(False,True):
            with self.subTest(private=private):
                f,w,e=(self.dungeon if private else self.world)()
                c=self.context(w,e,private);within=facts.within
                with patch.dict(old_scope,within=within),patch.object(facts,'within',wraps=within)as scan:
                    self.compare(w,e,c)
                self.assertEqual(scan.call_count,1)
                self.assertEqual(scan.call_args.args[2],10000)

    def test_one_quote_reuses_geometry_and_still_rechecks_timed_control(self):
        for private in(False,True):
            with self.subTest(private=private):
                f,w,e=(self.dungeon if private else self.world)()
                c=self.context(w,e,private);clock=f.clock if private else f.f.clock
                if private:c['_npc_position_at']=clock()
                node=w.boss if private else w.state['mobs'][next(iter(w.visible))]
                node['super_armor_until']=clock()+.1
                cache={}
                with patch.object(facts,'within',wraps=facts.within)as scan:
                    first=facts.augment(w,e,c,nearby_by_pose=cache)
                    clock.now+=.2
                    later=facts.augment(w,e,c,nearby_by_pose=cache)
                self.assertEqual(scan.call_count,1)
                self.assertTrue(next(r for r in first['hostiles']if r['actor']==node['actor'])['super_armor'])
                self.assertFalse(next(r for r in later['hostiles']if r['actor']==node['actor'])['super_armor'])
                self.assertEqual(later,facts.augment(w,e,c))

    def test_next_event_reads_actual_hp_generation_battle_and_visibility(self):
        f,w,e=self.world();c=self.context(w,e);c['target']=0
        actor=next(iter(w.visible));node=w.state['mobs'][actor]
        initial=self.compare(w,e,c);old=copy.deepcopy(node)
        node.update(hp=(1,node['hp'][1]),generation=node['generation']+1,aggro=True)
        current=self.compare(w,e,c)
        row=next(r for r in current['hostiles']if r['actor']==actor)
        self.assertEqual(row['hp'][0],1);self.assertEqual(row['generation'],node['generation'])
        self.assertTrue(current['battle']);self.assertNotEqual(current,initial)
        for change in(dict(alive=False),dict(visible=False),dict(service=True),dict(map_id=1),
                       dict(physical_position=(*old['physical_position'][:3],1))):
            with self.subTest(change=change):
                node.clear();node.update(copy.deepcopy(old));node.update(change)
                result=self.compare(w,e,c)
                self.assertNotIn(actor,{r['actor']for r in result['hostiles']})
        node.clear();node.update(old)
        self.assertEqual(self.compare(w,e,c),initial)

    def test_output_keeps_input_and_current_world_detached(self):
        f,w,e=self.world();c=self.context(w,e);c['custom']={'nested':[{'value':1}]}
        before=copy.deepcopy((c,w.state,e.state,w.store.state,w.rng.getstate()))
        result=self.compare(w,e,c)
        self.assertEqual((c,w.state,e.state,w.store.state,w.rng.getstate()),before)
        result['custom']['nested'][0]['value']=999
        result['hostiles'][0]['hp']=(0,1);result['hostiles'][0]['generation']=-1
        result['fact_origins']['party']='modified result'
        self.assertEqual((c,w.state,e.state,w.store.state,w.rng.getstate()),before)
        self.assertEqual(self.compare(w,e,c)['custom'],c['custom'])

    def test_wrong_owner_still_rejected_and_disabled_output_still_detached(self):
        f,w,e=self.world();c=self.context(w,e);original=w.c.profile
        w.c.profile=copy.deepcopy(original)
        try:
            for function in(original_augment,facts.augment):
                with self.assertRaisesRegex(ValueError,'owner unavailable'):function(w,e,c)
        finally:w.c.profile=original
        e.profile['_description_semantics_enabled']=False;c['custom']={'values':[1]}
        out=self.compare(w,e,c);out['custom']['values'].append(2)
        self.assertEqual(c['custom']['values'],[1])


if __name__=='__main__':unittest.main()
