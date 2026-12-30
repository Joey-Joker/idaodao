from pathlib import Path
import copy,sys,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import native_langwen as n
import longzhu_protocol as lp


class LangwenPlans(unittest.TestCase):
    def setUp(self):
        self.role=dict(actor_id=281475032260659,career=7,level=130,inventory=[dict(guid=111,container=2,position=35,template_id=432110101,count=3,subtype=0,flags=2),dict(guid=112,container=2,position=36,template_id=432110201,count=2,subtype=0,flags=2)])
        self.progress=lp.read_slot_info(lp.slot_info([dict(jinggong_level=3,zhuomo_level=2,teji_id=0,fumo=[])for _ in range(13)])[12:])
    def unlock(self,progress=None,slot=0,position=0):
        return n.quote(self.role,progress or self.progress,dict(action='langwen_unlock',slot=slot,position=position),0)['progress']
    def operation(self,progress,ops,costs=()):
        return n.quote(self.role,progress,dict(action='langwen_operation',operations=ops,costs=list(costs)),0)
    def op(self,kind,slot=0,position=0,tid=432110101):return dict(type=kind,slot=slot,position=position,id=tid,source_id=0)
    def test_unlock_original_level_and_idempotency(self):
        old=copy.deepcopy(self.progress);self.role['level']=80
        with self.assertRaisesRegex(ValueError,'等级'):self.unlock()
        self.role['level']=81;p=self.unlock()
        self.assertEqual(p['slots'][0]['langwen'],[[0,0]])
        self.assertEqual(self.unlock(p),p);self.assertEqual(self.progress,old)
    def test_mount_preserves_shared_fields_and_exact_guid_consume(self):
        p=self.unlock();old=copy.deepcopy(p)
        plan=self.operation(p,[self.op(0)],[dict(position=35,count=1,in_bag=1)])
        self.assertEqual(plan['consumes'],[dict(guid=111,count=1)])
        self.assertEqual(plan['progress']['slots'][0]['langwen'],[[0,432110101]])
        self.assertEqual(plan['progress']['slots'][0]['jinggong_level'],3)
        self.assertEqual(plan['progress']['slots'][0]['zhuomo_level'],2)
        self.assertEqual(p,old);self.assertEqual(n.base_attribute_ids(plan['progress']),[1301001])
    def test_phantom_or_excess_material_fails_before_mutation(self):
        p=self.unlock();old=copy.deepcopy(p)
        for costs in([], [dict(position=35,count=2,in_bag=1)], [dict(position=35,count=1,in_bag=1)]*2):
            with self.assertRaises(ValueError):self.operation(p,[self.op(0)],costs)
        self.assertEqual(p,old)
    def test_unmount_to_managed_inventory_and_remount(self):
        p=self.operation(self.unlock(),[self.op(0)],[dict(position=35,count=1,in_bag=1)])['progress']
        plan=self.operation(p,[self.op(1)])
        self.assertEqual(plan['progress']['langwen']['bag'],[[432110101,1]])
        self.assertEqual(plan['consumes'],[])
        plan=self.operation(plan['progress'],[self.op(0)],[dict(position=432110101,count=1,in_bag=0)])
        self.assertEqual(plan['progress']['langwen']['bag'],[])
        self.assertEqual(plan['progress']['slots'][0]['langwen'],[[0,432110101]])
    def test_two_operation_move_needs_no_second_item(self):
        p=self.operation(self.unlock(),[self.op(0)],[dict(position=35,count=1,in_bag=1)])['progress']
        p=self.unlock(p,slot=1)
        plan=self.operation(p,[self.op(1),self.op(0,slot=1)])
        self.assertEqual(plan['progress']['slots'][0]['langwen'],[[0,0]])
        self.assertEqual(plan['progress']['slots'][1]['langwen'],[[0,432110101]])
        self.assertEqual(plan['consumes'],[]);self.assertEqual(plan['progress']['langwen']['bag'],[])
    def test_replace_returns_old_and_consumes_only_new(self):
        p=self.operation(self.unlock(),[self.op(0)],[dict(position=35,count=1,in_bag=1)])['progress']
        plan=self.operation(p,[self.op(2,tid=432110201)],[dict(position=36,count=1,in_bag=1)])
        self.assertEqual(plan['progress']['langwen']['bag'],[[432110101,1]])
        self.assertEqual(plan['progress']['slots'][0]['langwen'],[[0,432110201]])
        self.assertEqual(plan['consumes'],[dict(guid=112,count=1)])
    def test_wrong_element_locked_stale_and_unknown_operation(self):
        # Body armor only permits Earth/Chaos, not this Heaven rune.
        earth=next((s,p)for (s,p),r in n.catalog()['sockets'].items()if '1'not in r['nAllowLangwenTypeId'].split(';'))
        p=self.unlock(slot=earth[0],position=earth[1])
        with self.assertRaisesRegex(ValueError,'类型'):self.operation(p,[self.op(0,slot=earth[0],position=earth[1])],[dict(position=35,count=1,in_bag=1)])
        for op in [self.op(0),self.op(1,tid=432110201),self.op(3),dict(self.op(0),source_id=9)]:
            with self.assertRaises(ValueError):self.operation(p,[op])
    def test_saved_active_scheme_mismatch_rejects(self):
        p=self.unlock();p['langwen']['schemes'][0]['slots'][0]=[[0,432110101]]
        with self.assertRaisesRegex(ValueError,'differs'):n.state(p)

if __name__=='__main__':unittest.main()
