"""仅原始分支需要预读根行，实际原计划仍完整校验来源。"""
from pathlib import Path
from unittest.mock import patch
import ast,copy,sys,unittest

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import test_career_sequence as fixture
import native_career_sequence as sequence
from native_entry_skills import EntrySkills

OLD=Path(__file__).with_name('sequence_unused_row_20261116')/'native_career_sequence.before.py'
tree=ast.parse(OLD.read_text(encoding='utf8'))
scope=dict(vars(sequence))
exec(compile(ast.Module(body=[next(node for node in tree.body if isinstance(node,ast.FunctionDef)and node.name=='base_plan')],type_ignores=[]),str(OLD),'exec'),scope)
original_base_plan=scope['base_plan']


class SequenceUnusedRowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.SequenceTests.setUpClass()

    def make(self,career):
        f=fixture.SequenceTests();f.make(career);return f

    def plan(self,f,root,function):
        calls=[];read=EntrySkills.row
        def row(e,sid):calls.append(sid);return read(e,sid)
        before=copy.deepcopy((f.e.state,f.e.pending,f.e.issued,f.e.serial,f.e.profile))
        with patch.object(EntrySkills,'row',row):result=function(f.e,root,71,0,copy.deepcopy(f.ctx))
        self.assertEqual((f.e.state,f.e.pending,f.e.issued,f.e.serial,f.e.profile),before)
        return result,calls

    def test_unbranched_original_plans_match_and_remove_only_the_unused_root_projection(self):
        for career,root in((0,18110001),(0,18108001),(1,16108001)):
            with self.subTest(root=root):
                f=self.make(career);self.assertIsNone(f.e.data['entries'][root].get('original_branch'))
                old,old_calls=self.plan(f,root,original_base_plan)
                new,new_calls=self.plan(f,root,sequence.base_plan)
                self.assertEqual(new,old);self.assertEqual(old_calls,[root,*new_calls])
                self.assertIn(root,new_calls)

    def test_actual_shenwei_branch_keeps_projection_order_and_full_plan(self):
        f=self.make(2);root=15303001
        self.assertIsNotNone(f.e.data['entries'][root].get('original_branch'))
        old,old_calls=self.plan(f,root,original_base_plan)
        new,new_calls=self.plan(f,root,sequence.base_plan)
        self.assertEqual(new,old);self.assertEqual(new_calls,old_calls)
        f.e.profile['branches'][root]=15309001
        for function in(original_base_plan,sequence.base_plan):
            with self.assertRaisesRegex(ValueError,'Original normal branch missing'):
                function(f.e,root,71,0,copy.deepcopy(f.ctx))

    def test_invalid_shenbing_and_knack_sources_still_reject_before_any_cast_state(self):
        for source in('shenbing','knack'):
            with self.subTest(source=source):
                f=self.make(0);root=18108001
                if source=='shenbing':f.e.profile['_shenbing_entry']={'policy':'forged','union':[],'owned':[]}
                else:
                    row=next(row for row in f.e.profile['resources']['rows']if row['id']==root)
                    row['_knack_semantics']={'original_row':{'id':root+1}}
                before=copy.deepcopy((f.e.state,f.e.pending,f.e.issued,f.e.serial,f.e.profile))
                errors=[]
                for function in(original_base_plan,sequence.base_plan):
                    with self.assertRaises(ValueError)as raised:function(f.e,root,71,0,copy.deepcopy(f.ctx))
                    errors.append(str(raised.exception))
                    self.assertEqual((f.e.state,f.e.pending,f.e.issued,f.e.serial,f.e.profile),before)
                self.assertEqual(errors[0],errors[1])

    def test_missing_learned_root_still_rejects_without_row_or_state_work(self):
        f=self.make(0);root=18108001;f.e.profile['skills'].remove(root)
        for function in(original_base_plan,sequence.base_plan):
            with patch.object(EntrySkills,'row',side_effect=AssertionError('unlearned row projected')):
                with self.assertRaisesRegex(ValueError,'Learned principal sequence root required'):
                    function(f.e,root,71,0,copy.deepcopy(f.ctx))


if __name__=='__main__':unittest.main()
