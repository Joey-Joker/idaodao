"""功力礼包专属：原公式边界、原生gate和父席资源编译；不加载全目录。"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path
import re
import sys
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
WORKSPACE=ROOT.parents[1]
OUT=WORKSPACE/'analysis/mall_purchase_repair_nine_agents_20261127/dynamic_power54_20261207'
sys.path.insert(0,str(ROOT))
from gift_dynamic_power_rules import HEADER,GLLINE_HEADER,NOTICE,compile_source,passes_gate,split_source,threshold


def gate_code():
    text=(ROOT/'native_gifts.py').read_text('utf8')
    start=text.index('        power_reason=None\n')
    return textwrap.dedent(text[start:text.index('        unsupported=',start)])


class DynamicPowerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=WORKSPACE/'outputs/goal_continue_20261206/probe_random_646_recovered.py'
        spec=spec_from_file_location('parent_random_recovered',path)
        parent=module_from_spec(spec);spec.loader.exec_module(parent)
        cls.ctx=parent.context()
        cls.rows=cls.ctx[0]
        design=json.loads(parent.DESIGN.read_text('utf8').removesuffix(chr(92)+'n'))
        dynamic={'LuaActorGetHighestGongli','LuaActorUseRandomBox','LuaGetServerTopAvgRecord'}
        fixed={'LuaActorGetHighestGongli','LuaActorUseRandomBox','LuaActorGetHighestZhanli'}
        cls.dynamic=[key for key,e in design['items'].items() if e['primary_mode']=='random_pool' and set(e['functions'])==dynamic]
        cls.fixed=[key for key,e in design['items'].items() if e['primary_mode']=='random_pool' and set(e['functions'])==fixed]
        cls.scope=cls.dynamic+cls.fixed
        cls.native=gate_code()
        cls.report={}

    def test_01_scope_and_original_formula_distribution(self):
        self.assertEqual(len(self.dynamic),54)
        self.assertEqual(len(self.fixed),10)
        counts=Counter()
        for key in self.scope:
            parsed=split_source(self.rows[key])
            counts['fixed_or' if 'fixed_threshold'in parsed else
                   'glline' if 'glline'in parsed['header'] else 'gl']+=1
        self.assertEqual(counts,dict(gl=31,glline=23,fixed_or=10))

    def test_02_original_piecewise_boundary_values(self):
        cases=(
            (HEADER,((0,17860),(19999,17860),(20000,17859),(20001,17859.893),
                     (35999,32146.107),(36000,32149),(36001,32149.65))),
            (GLLINE_HEADER,((0,18000),(19999,18000),(20000,18000),(20001,18000.9),
                            (27180,24462),(27181,24463.35),(27182,24463.7),
                            (42999,29999.65),(43000,30000),(43001,30000),
                            (44099,30000),(44100,30000),(44101,30000.75),
                            (97294,69895.5),(97295,69896.35),(97296,69896.88))))
        for header,points in cases:
            for average,expected in points:
                with self.subTest(average=average,formula=header[:20]):
                    self.assertAlmostEqual(threshold(average,header),expected,places=7)
                    gate=dict(header=header,comparison='>=',kind='branch_script')
                    first=math.ceil(expected)
                    self.assertFalse(passes_gate(gate,dict(average=average,highest_gongli=first-1)))
                    self.assertTrue(passes_gate(gate,dict(average=average,highest_gongli=first)))
        self.assertEqual(threshold(19999),17860)
        self.assertEqual(threshold(19999,GLLINE_HEADER),18000)
        self.assertEqual(threshold(44099,GLLINE_HEADER),30000)

    def test_03_invalid_inputs_and_formula_changes_rejected(self):
        for average in (-1,2**31,1.5,True,None,'20000'):
            with self.subTest(average=average),self.assertRaises(ValueError):threshold(average)
        for header in (HEADER.replace('0.893','0.9'),GLLINE_HEADER.replace('43000','43001'),
                       GLLINE_HEADER+'\nglline = glline - 1'):
            with self.assertRaisesRegex(ValueError,'formula changed'):threshold(20000,header)
        original=self.rows['88742']
        for script in (original['other_effect'].replace('>= glline','> glline'),
                       original['other_effect'].replace('>= glline','>= gl'),
                       original['other_effect']+'\nAddGoods(150242,1)'):
            with self.assertRaises(ValueError):split_source(dict(original,other_effect=script))

    def test_04_boolean_parameters_preserved_and_never_compiled(self):
        blocked=[]
        for key in self.dynamic:
            row=self.rows[key];parsed=split_source(row)
            if ', false)' not in parsed['scripts'][0]:continue
            self.assertIn(', true)',parsed['scripts'][1])
            with self.assertRaisesRegex(ValueError,'unrecovered_dynamic_random_box_boolean'):
                compile_source(row,*self.ctx[1:6])
            self.assertIn(parsed['scripts'][0],row['other_effect'])
            self.assertIn(parsed['scripts'][1],row['other_effect'])
            blocked.append(key)
        self.assertEqual(len(blocked),22)

    def test_05_fixed_or_strict_greater_than_all_ten_sources(self):
        for key in self.fixed:
            parsed=split_source(self.rows[key]);n=parsed['fixed_threshold']
            gate=dict(fixed_threshold=n,comparison='>',kind='branch_script')
            for z,g,expected in ((n-1,n-1,False),(n,n,False),(n+1,n,True),
                                 (n,n+1,True),(0,n+1,True),(n+1,0,True)):
                with self.subTest(source=key,zhanli=z,gongli=g):
                    self.assertEqual(passes_gate(gate,dict(highest_zhanli=z,highest_gongli=g)),expected)

    def test_06_unknown_conditions_and_binding_branches_rejected(self):
        for key in ('19804','1001911','1001912','1002112','1002113','1002130','20251035'):
            with self.subTest(source=key),self.assertRaises(ValueError):
                compile_source(self.rows[key],*self.ctx[1:6])
        row=self.rows['1001897']
        for script in (row['other_effect'].replace('HighestGongli()>50000','HighestGongli()>50001'),
                       row['other_effect'].replace('HighestGongli()>50000 then LuaActorUseRandomBox(6916)',
                                                   'HighestGongli()>50000 then LuaActorUseRandomBox(6917)'),
                       row['other_effect'].replace('>50000','>=50000')):
            with self.assertRaises(ValueError):split_source(dict(row,other_effect=script))

    def test_07_branch_compilation_and_forwarded_resource_contract(self):
        # 这里只隔离奖池编译，检查两个原分支及父席资源入参；真实编译另列。
        for key in self.scope:
            row=self.rows[key];parsed=split_source(row)
            if ', false)'in parsed['scripts'][0]:continue
            def compile_part(part,*args,**kwargs):
                return dict(id=part['id'],selected_script=part['other_effect'],grants=[])
            with patch('gift_cached_random_rules.compile_cached',side_effect=compile_part) as cached:
                rule=compile_source(row,*self.ctx[1:6],allow_random_counts=True,
                                    conditional_bindings=self.ctx[6],additional_money_types=(5,11))
            self.assertEqual([v['selected_script']for v in rule['power_variants']],parsed['scripts'])
            self.assertEqual(cached.call_count,2)
            self.assertIs(cached.call_args.kwargs['conditional_bindings'],self.ctx[6])
            self.assertTrue(cached.call_args.kwargs['allow_random_counts'])
            self.assertEqual(cached.call_args.kwargs['additional_money_types'],(5,11))
            for variant in [rule,*rule['power_variants']]:
                self.assertEqual(variant['script'],row['other_effect'])
                self.assertEqual(variant['condition'],row['condition'])

    def test_08_actual_native_gate_branch_selection_and_context_missing(self):
        for key in ('88742','1002156',*self.fixed):
            parsed=split_source(self.rows[key])
            gate=(dict(fixed_threshold=parsed['fixed_threshold'],comparison='>',kind='branch_script')
                  if 'fixed_threshold'in parsed else
                  dict(header=parsed['header'],comparison='>=',kind='branch_script'))
            n=gate.get('fixed_threshold',threshold(19999,parsed.get('header',HEADER)))
            for highest,expected in ((n-1,'low'),(n,'low'if 'fixed_threshold'in gate else'high'),(n+1,'high')):
                row=dict(power_gate=gate,power_variants=[dict(branch='high'),dict(branch='low')])
                power=dict(average=19999,highest_gongli=highest,highest_zhanli=0)
                env=dict(row=row,self=SimpleNamespace(power_inputs=lambda:power))
                exec(self.native,env)
                self.assertEqual(env['row']['branch'],expected)
                self.assertIsNone(env['power_reason'])
            env=dict(row=row,self=SimpleNamespace(power_inputs=None))
            exec(self.native,env)
            self.assertEqual(env['power_reason'],'dynamic_power_context_missing')
        gate=dict(header=HEADER,comparison='>=',kind='condition',notice=NOTICE)
        env=dict(row=dict(power_gate=gate),self=SimpleNamespace(power_inputs=lambda:dict(average=0,highest_gongli=0)))
        exec(self.native,env)
        self.assertEqual(env['power_reason'],NOTICE)

    def test_09_rich_context_compile_all_64_and_preserve_rejections(self):
        from gift_cached_random_rules import compile_cached
        for key in self.scope:
            row=self.rows[key];parsed=split_source(row)
            frozen=deepcopy(row)
            entry=dict(original=row,parsed=parsed)
            try:
                rule=compile_source(row,*self.ctx[1:6],allow_random_counts=True,
                                    conditional_bindings=self.ctx[6],additional_money_types=(5,11))
            except (ValueError,KeyError) as error:
                entry.update(status='blocked',reason=type(error).__name__+':'+str(error))
            else:
                entry.update(status='compiled',rule=rule)
                self.assertEqual(rule['script'],row['other_effect'])
                expected=[int(re.search(r'\((\d+)\)',s)[1])for s in parsed['scripts']]
                self.assertEqual([[p['pool_id']for p in v['cached_pools']]for v in rule['power_variants']],[[p]for p in expected])
            self.assertEqual(row,frozen)
            if not any(', false)'in s or ', true)'in s for s in parsed['scripts']):
                entry['branches']=[]
                for script in parsed['scripts']:
                    branch=dict(script=script)
                    try:
                        compile_cached(dict(row,condition='',other_effect=script),self.ctx[1],self.ctx[2],
                            decoded_pools=self.ctx[3],restored_lifetimes=self.ctx[4],restored_use_limits=self.ctx[5],
                            allow_random_counts=True,conditional_bindings=self.ctx[6],additional_money_types=(5,11))
                    except (ValueError,KeyError) as error:branch.update(status='blocked',reason=type(error).__name__+':'+str(error))
                    else:branch['status']='compiled'
                    entry['branches'].append(branch)
            self.report[key]=entry
        self.assertEqual(self.report['88742']['status'],'compiled')
        self.assertEqual(sum('unrecovered_dynamic_random_box_boolean'in e.get('reason','')for e in self.report.values()),22)

    def test_10_previous_installed_power_rules_unchanged(self):
        from gift_inventory_rules import resources
        spec=spec_from_file_location('before_power54',OUT/'before_gift_dynamic_power_rules.py')
        before=module_from_spec(spec);spec.loader.exec_module(before)
        previous=[key for key,e in resources()['sources'].items()if e.get('compiler')=='dynamic_power']
        self.assertEqual(len(previous),32)
        for key in previous:
            row=self.rows[key]
            expected=before.compile_source(row,*self.ctx[1:6])
            self.assertEqual(compile_source(row,*self.ctx[1:6]),expected,key)


if __name__=='__main__':
    outcome=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(DynamicPowerTests))
    report=DynamicPowerTests.report
    summary=dict(tests=outcome.testsRun,success=outcome.wasSuccessful(),
        formulas_recognized=len(report),compiled_sources=[k for k,e in report.items()if e['status']=='compiled'],
        blocked_reasons=dict(Counter(e['reason'].split(': LuaActorUseRandomBox')[0]for e in report.values()if e['status']=='blocked')))
    doc=dict(summary=summary,items=report,native_gate_sha256=sha256(gate_code().encode()).hexdigest(),
        tested_sources={name:sha256((ROOT/name).read_bytes()).hexdigest()for name in ('gift_dynamic_power_rules.py','native_gifts.py')},
        parent_context_path='outputs/goal_continue_20261206/probe_random_646_recovered.py')
    OUT.mkdir(exist_ok=True)
    (OUT/'verify.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(summary,ensure_ascii=True))
    sys.exit(0 if outcome.wasSuccessful() else 1)
