"""合同只接受当前完整选择集及已验证稳定的回归证据。"""
from pathlib import Path
import ast,copy,hashlib,tempfile,unittest


HERE=Path(__file__).resolve().parent


class CurrentContractRegressionInputTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name);self.input=self.root/'source.py';self.input.write_bytes(b'current-source')
  self.hashes={'source.py':hashlib.sha256(self.input.read_bytes()).hexdigest()}
  self.modules=['static.skill_semantics.test_current']
  self.expected=[self.modules[0]+'.Cases.test_first',self.modules[0]+'.Cases.test_second',
   'static.skill_semantics.test_extra.Cases.test_only']
  self.functions={}
  for career in ('taibai','tianxiang','tangmen'):
   p=HERE/('build_'+career+'_current_contract.py');tree=ast.parse(p.read_text(encoding='utf-8-sig'))
   fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='current_regression')
   ns=dict(ROOT=self.root,hashlib=hashlib,DEDICATED_SCHEMA=career+'-current-description-regression-v1')
   exec(compile(ast.Module(body=[fn],type_ignores=[]),str(p),'exec'),ns)
   self.functions[career]=ns['current_regression']

 def shared(self):
  return dict(schema='all-school-current-description-unique-regression-v1',modules=self.modules+['unrelated.module'],
   successful=True,source_stable=True,selection_reports_stable=True,real_character_unchanged=True,
   changed_sources=[],source_before=dict(self.hashes),source_after=dict(self.hashes),
   failures=[],errors=[],skipped=[],tests=4,test_ids=self.expected+['unrelated.module.Cases.test_extra'],
   seconds=7,command=['python','shared.py'])

 def dedicated(self,career):
  return dict(schema=career+'-current-description-regression-v1',modules=self.modules,
   successful=True,changed_during_run=[],source_sha256_before=dict(self.hashes),source_sha256_after=dict(self.hashes),
   failures=[],errors=[],skipped=[],tests=list(self.expected),testsRun=3,unique_tests=3,seconds=3,command='dedicated')

 def check_rejects(self,source,pattern):
  for career,check in self.functions.items():
   with self.subTest(career=career):
    with self.assertRaisesRegex(AssertionError,pattern):check(source,self.modules,self.expected,self.hashes)

 def test_shared_complete_superset_preserves_extras_and_records_whole_run_time(self):
  source=self.shared();saved=copy.deepcopy(source)
  for career,check in self.functions.items():
   with self.subTest(career=career):
    run=check(source,self.modules,self.expected,self.hashes)
    self.assertEqual(run['tests'],sorted(self.expected));self.assertEqual(run['testsRun'],3)
    self.assertEqual(run['unique_tests'],3);self.assertEqual(run['command'],source['command'])
    self.assertEqual(run['seconds'],7);self.assertEqual(run['source_sha256_after'],self.hashes)
  self.assertEqual(source,saved)

 def test_shared_rejects_missing_individual_test_in_present_module_and_extra_selector(self):
  for missing in self.expected:
   with self.subTest(missing=missing):
    source=self.shared();source['test_ids'].remove(missing);source['tests']-=1
    self.check_rejects(source,'Missing current verifier tests')

 def test_shared_rejects_missing_module_duplicate_module_and_source_hash_entry(self):
  source=self.shared();source['modules']=[];self.check_rejects(source,'Missing regression modules')
  source=self.shared();source['modules'].append(self.modules[0])
  with self.assertRaisesRegex(AssertionError,'module selectors must be unique'):
   self.functions['tangmen'](source,self.modules,self.expected,self.hashes)
  source=self.shared();source['source_before']={};source['source_after']={}
  self.check_rejects(source,'Missing verifier source hashes')

 def test_shared_rejects_duplicate_ids_and_inconsistent_count(self):
  source=self.shared();source['test_ids'].append(self.expected[0]);source['tests']+=1
  self.check_rejects(source,'complete and unique')
  source=self.shared();source['tests']+=1;self.check_rejects(source,'complete and unique')

 def test_shared_rejects_unsuccessful_unstable_skipped_or_failed_reports(self):
  for flag in ('successful','source_stable','selection_reports_stable','real_character_unchanged'):
   with self.subTest(flag=flag):
    source=self.shared();source[flag]=False;self.check_rejects(source,'')
  for field in ('changed_sources','failures','errors','skipped'):
   with self.subTest(field=field):
    source=self.shared();source[field]=['failure'];self.check_rejects(source,'')
  source=self.shared();source['source_before']={'source.py':'old'};self.check_rejects(source,'')

 def test_shared_and_dedicated_reject_current_source_change_after_run(self):
  self.input.write_bytes(b'changed-after-run')
  self.check_rejects(self.shared(),'Source changed')
  for career,check in self.functions.items():
   with self.subTest(career=career):
    with self.assertRaisesRegex(AssertionError,'Source changed'):
     check(self.dedicated(career),self.modules,self.expected,self.hashes)

 def test_dedicated_original_schema_accepts_complete_current_tests_and_preserves_fields(self):
  for career,check in self.functions.items():
   with self.subTest(career=career):
    source=self.dedicated(career)
    self.assertIs(check(source,self.modules,self.expected,self.hashes),source)

 def test_dedicated_rejects_missing_tests_skips_duplicates_and_changed_sources(self):
  for career,check in self.functions.items():
   for mode in ('missing','skipped','duplicate','duplicate_module','changed','empty_hashes','count','failure','success'):
    with self.subTest(career=career,mode=mode):
     source=self.dedicated(career)
     if mode=='missing':source['tests'].pop();source['testsRun']=source['unique_tests']=2
     elif mode=='skipped':source['skipped']=['reason']
     elif mode=='duplicate':source['tests'].append(self.expected[0]);source['testsRun']=source['unique_tests']=4
     elif mode=='duplicate_module':source['modules'].append(self.modules[0])
     elif mode=='changed':source['source_sha256_before']={'source.py':'old'}
     elif mode=='empty_hashes':source['source_sha256_before']=source['source_sha256_after']={}
     elif mode=='count':source['testsRun']=4
     elif mode=='failure':source['failures']=['failure']
     else:source['successful']=False
     if mode=='duplicate_module':
      if career=='tangmen':
       with self.assertRaisesRegex(AssertionError,'module selectors must be unique'):
        check(source,self.modules,self.expected,self.hashes)
      else:check(source,self.modules,self.expected,self.hashes)
     else:
      with self.assertRaises(AssertionError):check(source,self.modules,self.expected,self.hashes)

 def test_unknown_schema_is_rejected(self):
  source=self.shared();source['schema']='arbitrary-successful-report'
  self.check_rejects(source,'Unsupported regression schema')

 def test_generators_keep_default_paths_and_use_current_loader_ids(self):
  for career in self.functions:
   p=HERE/('build_'+career+'_current_contract.py');tree=ast.parse(p.read_text(encoding='utf-8-sig'))
   argument=next(n for n in ast.walk(tree)if isinstance(n,ast.Call)and isinstance(n.func,ast.Attribute)
    and n.func.attr=='add_argument'and n.args and isinstance(n.args[0],ast.Constant)and n.args[0].value=='--regression')
   default=next(k.value for k in argument.keywords if k.arg=='default')
   self.assertEqual(ast.unparse(default),"HERE / '"+career+"_current_regression.json'")
   assignments={v.id:n.value for n in tree.body if isinstance(n,ast.Assign)for v in n.targets if isinstance(v,ast.Name)}
   self.assertEqual(ast.unparse(assignments['expected_tests']),'ids(suite)')
   self.assertEqual(ast.unparse(assignments['names']),'modules + EXTRA_TESTS'if career=='taibai'else'modules')

 def test_tangmen_verifier_deduplicates_test_cases_and_does_not_hash_generated_matrix(self):
  path=HERE/'verify_tangmen_current.py';tree=ast.parse(path.read_text(encoding='utf-8-sig'))
  names={'cases','ids','unique_suite'}
  definitions=[node for node in tree.body if isinstance(node,ast.FunctionDef)and node.name in names]
  ns={'unittest':unittest};exec(compile(ast.Module(body=definitions,type_ignores=[]),str(path),'exec'),ns)
  class Case(unittest.TestCase):
   def test_once(self):pass
  suite=unittest.TestSuite([unittest.TestSuite([Case('test_once')]),unittest.TestSuite([Case('test_once')])])
  unique,selected=ns['unique_suite'](suite);result=unittest.TestResult();unique.run(result)
  self.assertEqual(selected,[Case('test_once').id()]);self.assertEqual(result.testsRun,1)
  assignment=next(node for node in tree.body if isinstance(node,ast.Assign)
   and any(isinstance(target,ast.Name)and target.id=='FILES'for target in node.targets))
  self.assertNotIn('tangmen_feature_matrix.json',ast.unparse(assignment.value))


if __name__=='__main__':unittest.main()
