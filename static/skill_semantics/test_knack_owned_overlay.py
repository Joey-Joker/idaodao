"""经脉内部复用独占行，公开结果和历史基线继续深层隔离。"""
from pathlib import Path
import ast,copy,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import native_knack_semantics as n
from static.skill_semantics import test_knack_semantics as fixture

BASELINE=Path(__file__).with_name('knack_owned_overlay_20261117')/'native_knack_semantics.before.py'
tree=ast.parse(BASELINE.read_text(encoding='utf8'))
old_scope=dict(vars(n))
exec(compile(ast.Module(body=[node for node in tree.body if isinstance(node,ast.FunctionDef)
    and node.name in('overlay','runtime_row_overlay')],type_ignores=[]),str(BASELINE),'exec'),old_scope)
original_overlay=old_scope['overlay'];original_runtime=old_scope['runtime_row_overlay']


def mutable_ids(value):
    found=set()
    def visit(item):
        if isinstance(item,(dict,list,set)):
            if id(item)in found:return
            found.add(id(item))
        if isinstance(item,dict):
            for child in item.values():visit(child)
        elif isinstance(item,(list,tuple,set)):
            for child in item:visit(child)
    visit(value);return found


class KnackOwnedOverlayTests(unittest.TestCase):
    def test_public_outputs_detach_every_mutable_node_and_preserve_baseline(self):
        p=fixture.selection(19001200);row=fixture.base_row(19001200)
        row['functions']['LogicFunc']['frames']=[dict(index=0,conditions=[],operations=[])]
        for function in(n.overlay,lambda p,row:n.runtime_row_overlay(p,row,row)):
            with self.subTest(function=function):
                before=copy.deepcopy(row);out=function(p,row)
                self.assertFalse(mutable_ids(out)&mutable_ids(row))
                baseline=out['_knack_semantics']['original_row']
                effective={k:v for k,v in out.items()if k!='_knack_semantics'}
                self.assertFalse(mutable_ids(baseline)&mutable_ids(effective))
                out['functions']['LogicFunc']['frames'][0]['operations'].append({'changed':True})
                out['selection']['distanceMax']=999
                out['_knack_semantics']['applied'][0]['field']=-1
                self.assertEqual(row,before);self.assertEqual(baseline,before)

    def test_composed_input_and_repeated_runtime_keep_independent_graphs(self):
        p=fixture.selection(11013014);raw=fixture.base_row(11013014)
        current=n.overlay(p,raw);snapshot=copy.deepcopy(current)
        first=n.runtime_row_overlay(p,raw,current)
        second=n.runtime_row_overlay(p,first,current)
        self.assertEqual(second,first)
        self.assertFalse(mutable_ids(second)&(mutable_ids(first)|mutable_ids(current)|mutable_ids(raw)))
        second['effective_knack_gcd']['gcd_groups']['operands'].append(999)
        second['_knack_semantics']['original_row']['selection']['distanceMax']=-1
        self.assertEqual(current,snapshot)
        self.assertEqual(first,n.runtime_row_overlay(p,raw,current))

    def test_all_selected_physical_definitions_match_previous_overlay_and_runtime(self):
        count=0
        for did in n.resources()['catalog']['definitions']:
            p=fixture.selection(int(did));raw=fixture.base_row(int(did),cd=12000)
            with self.subTest(did=did):
                current=original_overlay(p,raw)
                self.assertEqual(n.overlay(p,raw),current)
                self.assertEqual(n.overlay(p,current),original_overlay(p,current))
                self.assertEqual(n.runtime_row_overlay(p,raw,current),original_runtime(p,raw,current))
                self.assertEqual(n.runtime_row_overlay(p,current,current),original_runtime(p,current,current))
                away=dict(p,_knack_deco_groups=[],deco_ids=[])
                self.assertEqual(n.runtime_row_overlay(away,current,current),original_runtime(away,current,current))
                count+=1
        self.assertEqual(count,369)

    def test_source_selection_is_revalidated_each_call_and_failure_keeps_inputs(self):
        p=fixture.selection(19001200);raw=fixture.base_row(19001200);current=n.overlay(p,raw)
        before=copy.deepcopy((raw,current))
        with patch.object(n,'selected',wraps=n.selected)as selected:
            n.runtime_row_overlay(p,raw,current);n.runtime_row_overlay(p,raw,current)
            self.assertEqual(selected.call_count,2)
            p['deco_ids']=[]
            with self.assertRaisesRegex(ValueError,'incomplete committed Knack physical IDs'):
                n.runtime_row_overlay(p,raw,current)
            self.assertEqual(selected.call_count,3)
        self.assertEqual((raw,current),before)
        p=fixture.selection(19001200)
        current['_knack_semantics']['original_row']['id']+=1
        before=copy.deepcopy((raw,current))
        with self.assertRaisesRegex(ValueError,'runtime and composed Knack row identity mismatch'):
            n.runtime_row_overlay(p,raw,current)
        self.assertEqual((raw,current),before)

    def test_unselected_result_remains_detached(self):
        p=dict(id=0,_knack_deco_groups=[],deco_ids=[]);row=fixture.base_row(19001200)
        for function in(n.overlay,n.runtime_row_overlay):
            out=function(p,row)
            self.assertEqual(out,row);self.assertFalse(mutable_ids(out)&mutable_ids(row))


if __name__=='__main__':unittest.main()
