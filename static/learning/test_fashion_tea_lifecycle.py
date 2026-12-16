"""真实临时原动作书/Entry的茶戏因果清理；不代替空间或完整施法测试。"""
from pathlib import Path
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_literal_skill_books as fixture
import test_skill_books as books
import literal_skill_books as literal
import fashion_tea_skills as tea
from native_entry_skills import EntrySkills
from native_buff_protocol import build_buff_remove
from fashion_temporary_skills import grants


class TeaLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.LiteralBookTests.setUpClass.__func__(cls)

    def setUp(self):
        learned=fixture.LiteralBookTests.case(self,2020338,count=1,gender=0)
        packets=learned.handler.handle_request(0x3e80,books.use())
        self.assertEqual(fixture.LiteralBookTests.error(self,packets),0)
        self.profile=copy.deepcopy(learned.current[0]);self.e=EntrySkills(books.ACTOR,self.profile,clock=lambda:100.)
        self.scope=(books.ACTOR,10011,'a'*32,0);self.state=self.e.fresh_state(self.scope)
        self.e.scope=self.scope;self.e.state=self.state

    def rows(self):return self.state['buffs'].setdefault(str(self.e.actor),{})

    def action(self,skill):
        # 这里只执行原已捕获callback/SkillOut的同一草稿；不伪造空间proof或施法成功。
        row=self.e.row(skill);before=copy.deepcopy(self.state);packets=[]
        context=dict(scope=self.scope,powers={0:(100,100),1:(100,100)},target=0,battle=False,literal_book_root=skill)
        self.e.operations(row,'PreCastFunc',self.state,context,packets)
        self.e.operations(row,'LogicFunc',self.state,context,packets)
        literal.outgoing(self.e,row,self.state,context,packets,before)
        return packets

    def test_root_first_second_exit_bind_same_parent_and_clear_exact_old_variants(self):
        self.action(tea.ROOT);parent=self.rows()[str(tea.POSE)]['serial']
        self.assertEqual(self.rows()[str(tea.VARIANTS[0])][tea.PARENT],parent)
        self.action(tea.FIRST);self.assertNotIn(str(tea.VARIANTS[0]),self.rows())
        self.assertEqual(self.rows()[str(tea.VARIANTS[1])][tea.PARENT],parent)
        self.action(tea.SECOND);variant=copy.deepcopy(self.rows()[str(tea.VARIANTS[2])])
        self.assertEqual(variant[tea.PARENT],parent)
        packets=self.action(tea.STOP)
        self.assertIn(build_buff_remove(self.e.actor,tea.POSE,parent),packets)
        self.assertIn(build_buff_remove(self.e.actor,variant['id'],variant['serial']),packets)
        self.assertEqual(self.rows(),{})

    def test_foreign_replacement_does_not_inherit_parent_or_get_deleted(self):
        self.action(tea.ROOT);old=copy.deepcopy(self.rows()['402237']);packets=[]
        self.e.add_buff(self.state,self.e.actor,402237,0,packets,source=self.e.actor+1,
            lifetime='cosmetic-scene',literal_book=True)
        replacement=copy.deepcopy(self.rows()['402237'])
        self.assertNotIn(tea.PARENT,replacement);self.assertNotEqual(old['serial'],replacement['serial'])
        self.rows().pop(str(tea.POSE));retired=[];tea.reconcile(self.e,self.state,retired)
        self.assertEqual(self.rows()['402237'],replacement);self.assertEqual(retired,[])

    def test_new_unbound_own_instance_survives_old_parent_retirement(self):
        self.action(tea.ROOT);old=copy.deepcopy(self.rows()['402237'])
        self.e.add_buff(self.state,self.e.actor,402238,0,[],lifetime='cosmetic-scene',literal_book=True)
        replacement=copy.deepcopy(self.rows()['402238']);self.assertNotIn(tea.PARENT,replacement)
        self.rows().pop(str(tea.POSE));packets=[];tea.reconcile(self.e,self.state,packets)
        self.assertEqual(self.rows()['402238'],replacement);self.assertNotIn('402237',self.rows())
        self.assertEqual(packets,[build_buff_remove(self.e.actor,402237,old['serial'])])

    def test_root_replacement_retires_all_old_parent_variants_and_preserves_new_same_id(self):
        self.action(tea.ROOT);self.action(tea.SECOND)
        old={bid:copy.deepcopy(row)for bid,row in self.rows().items()}
        self.assertTrue({'402237','402239'}<=old.keys()) # 原15只清238，不凭空清237。
        packets=self.action(tea.ROOT);current=self.rows()
        self.assertEqual(set(current),{'402237',str(tea.POSE)})
        self.assertNotEqual(current[str(tea.POSE)]['serial'],old[str(tea.POSE)]['serial'])
        self.assertEqual(current['402237'][tea.PARENT],current[str(tea.POSE)]['serial'])
        for bid in('402237','402239',str(tea.POSE)):
            self.assertIn(build_buff_remove(self.e.actor,int(bid),old[bid]['serial']),packets)
        for bid,row in current.items():self.assertNotIn(build_buff_remove(self.e.actor,int(bid),row['serial']),packets)

    def test_permanent_four_skills_and_statuses_do_not_become_fake_temporary_grants(self):
        self.assertTrue({tea.ROOT,tea.FIRST,tea.SECOND,tea.STOP}<=set(self.profile['_literal_book_skills']))
        self.assertTrue(all(self.e.handles(sid)for sid in(tea.ROOT,tea.FIRST,tea.SECOND,tea.STOP)))
        self.action(tea.FIRST);unbound=self.rows()['402238']
        self.assertNotIn(tea.PARENT,unbound);self.assertEqual(grants(self.e,self.state),{})
        self.action(tea.ROOT)
        self.assertEqual(literal.status_parameters(tea.POSE,literal.buff_material()[tea.POSE]),((54,1),(12,1)))
        self.assertTrue(literal.in_status(self.e,self.state,'StatusInteraction'))
        self.assertTrue(literal.in_status(self.e,self.state,'StatusBind'));self.assertEqual(grants(self.e,self.state),{})
        self.action(tea.STOP)
        self.assertFalse(literal.in_status(self.e,self.state,'StatusInteraction'))
        self.assertFalse(literal.in_status(self.e,self.state,'StatusBind'))
        self.assertIn('402238',self.rows()) # ROOT前的无父实例不伪装成旧父的补偿债。

    def test_original_common_skill_out_retires_parent_and_bound_variant_in_same_detached_draft(self):
        from native_common_skills import material,apply_skill_out
        self.action(tea.ROOT);self.action(tea.FIRST)
        self.e.add_buff(self.state,self.e.actor,402237,0,[],source=self.e.actor+1,
            lifetime='cosmetic-scene',literal_book=True)
        foreign=copy.deepcopy(self.rows()['402237']);parent=copy.deepcopy(self.rows()[str(tea.POSE)])
        variant=copy.deepcopy(self.rows()['402238']);before=copy.deepcopy(self.state);draft=copy.deepcopy(self.state)
        event=material()['rows'][1101700];self.assertNotIn(event['id'],(tea.FIRST,tea.SECOND))
        context=dict(scope=self.scope,powers={0:(100,100),1:(100,100)},target=0,battle=False)
        packets=[];apply_skill_out(self.e,event,draft,context,packets,prior_state=before)
        self.assertEqual(self.state,before) # common操作只写调用方草稿，不预先修改live Entry。
        rows=draft['buffs'][str(self.e.actor)]
        self.assertEqual(rows,{'402237':foreign})
        self.assertEqual(set(packets),{build_buff_remove(self.e.actor,tea.POSE,parent['serial']),
            build_buff_remove(self.e.actor,402238,variant['serial'])})

    def test_original1012_buff_in_retires_exact_parent_variants_and_keeps_foreign_replacement(self):
        self.action(tea.ROOT);self.action(tea.SECOND)
        self.e.add_buff(self.state,self.e.actor,402237,0,[],source=self.e.actor+1,
            lifetime='cosmetic-scene',literal_book=True)
        foreign=copy.deepcopy(self.rows()['402237']);parent=copy.deepcopy(self.rows()[str(tea.POSE)])
        variant=copy.deepcopy(self.rows()['402239']);packets=[]
        self.e.add_buff(self.state,self.e.actor,1012,5000,packets)
        self.assertTrue(self.rows()['1012']['definition_captured'])
        self.assertEqual(self.rows()['402237'],foreign);self.assertEqual(set(self.rows()),{'1012','402237'})
        removed=[p for p in packets if int.from_bytes(p[4:8],'big')==0x162]
        self.assertEqual(set(removed),{build_buff_remove(self.e.actor,tea.POSE,parent['serial']),
            build_buff_remove(self.e.actor,402239,variant['serial'])})
        self.assertNotIn(build_buff_remove(self.e.actor,402237,foreign['serial']),packets)


if __name__=='__main__':unittest.main()
