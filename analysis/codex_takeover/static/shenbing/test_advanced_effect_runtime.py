from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_combat_runtime import *
from native_shenbing_advanced_qls import QlsController,load_qls_policy
from shenbing_state import default_progress
ACTOR=0x1000000001234
def qls():
    p=default_progress();p['rows'][15]=dict(level=8,zhiliao={},zhuhun=0);p['qls_enabled']=1
    c=QlsController(ACTOR,lambda:p,policy=load_qls_policy(),clock=lambda:100.)
    return c.quote_damage((ACTOR,10940,'scene',0),'npc:1',100,{0:(10,100),1:(50,100)}).after_state
def rose():return dict(schema=ROSE_SCHEMA,actor=ACTOR,version=1,last_cast_serial=7,ready_at=130.,events=['accepted:7'])
class RuntimeTests(unittest.TestCase):
    def test_old_flat21_is_read_only_migration(self):
        old=qls();before=copy.deepcopy(old);out=validate_runtime(old,actor=ACTOR)
        self.assertEqual(old,before);self.assertEqual(out['qls'],old);self.assertEqual(out['rose'],{})
    def test_two_independent_replacements_never_erase_other_icd(self):
        one=replace_part({},'qls',qls(),actor=ACTOR)
        both=replace_part(one,'rose',rose(),actor=ACTOR,expected={})
        self.assertEqual(both['qls']['ready_at'],400.);self.assertEqual(both['rose']['ready_at'],130.)
        new=copy.deepcopy(both['qls']);new['version']+=1;new['ready_at']=999.
        newer=replace_part(both,'qls',new,actor=ACTOR,expected=both['qls'])
        self.assertEqual(newer['rose'],rose());self.assertEqual(both['qls']['ready_at'],400.)
        with self.assertRaisesRegex(RuntimeRejected,'part_changed'):
            replace_part(newer,'qls',new,actor=ACTOR,expected=both['qls'])
    def test_empty_is_not_a_shared_mutable_default(self):
        one=validate_runtime({},actor=ACTOR);two=validate_runtime({},actor=ACTOR)
        one['rose']['x']=1;self.assertEqual(two['rose'],{})
        detached=runtime_part(replace_part({},'rose',rose(),actor=ACTOR),'rose',actor=ACTOR)
        detached['events'].append('new');self.assertEqual(rose()['events'],['accepted:7'])
    def test_corrupt_foreign_or_unbounded_parts_fail_closed(self):
        good=rose()
        for key,value in(('actor',ACTOR+1),('ready_at',float('nan')),('events',['x','x']),
            ('events',['x']*129),('version',True),('last_cast_serial',-1),('schema','other')):
            with self.subTest(key=key),self.assertRaises(ValueError):
                replace_part({},'rose',dict(good,**{key:value}),actor=ACTOR)
        with self.assertRaises(ValueError):validate_runtime(qls(),actor=ACTOR+1)
        with self.assertRaises(ValueError):validate_runtime({'schema':'future'},actor=ACTOR)
        with self.assertRaises(ValueError):runtime_part({},'future',actor=ACTOR)

if __name__=='__main__':unittest.main()
