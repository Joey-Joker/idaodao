"""从明确源码清单解析固定 Path 表达式，不导入或执行项目源码。"""
import argparse,ast,datetime,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
EXTENSIONS={'.json','.xml','.bin','.dat','.jsonl','.tsv','.csv'}
GENERATED_OUTPUTS={'static/dungeons/all_entry_exit_bindings.json'}


def value(node,env):
    if isinstance(node,ast.Constant):return node.value
    if isinstance(node,ast.Name):return env.get(node.id)
    if isinstance(node,(ast.Tuple,ast.List)):
        values=[value(n,env)for n in node.elts]
        return tuple(values)if all(v is not None for v in values)else None
    if isinstance(node,ast.Dict):
        keys=[value(n,env)for n in node.keys];items=[value(n,env)for n in node.values]
        if all(isinstance(k,(str,int))for k in keys)and all(v is not None for v in items):return dict(zip(keys,items))
    if isinstance(node,ast.Attribute):
        item=value(node.value,env)
        if isinstance(item,Path)and node.attr=='parent':return item.parent
        if isinstance(item,Path)and node.attr=='parents':return tuple(item.parents)
    if isinstance(node,ast.Subscript):
        item=value(node.value,env);index=value(node.slice,env)
        if isinstance(item,tuple)and isinstance(index,int)and -len(item)<=index<len(item):return item[index]
    if isinstance(node,ast.BinOp):
        left=value(node.left,env);right=value(node.right,env)
        if isinstance(node.op,ast.Div)and isinstance(left,Path)and isinstance(right,str):return left/right
        if isinstance(node.op,ast.Add)and isinstance(left,str)and isinstance(right,str):return left+right
    if isinstance(node,ast.JoinedStr):
        pieces=[]
        for part in node.values:
            item=value(part.value if isinstance(part,ast.FormattedValue)else part,env)
            if not isinstance(item,(str,int)):return None
            pieces.append(str(item))
        return ''.join(pieces)
    if isinstance(node,ast.Call):
        args=[value(n,env)for n in node.args]
        if any(a is None for a in args)or node.keywords:return None
        function=node.func
        if isinstance(function,ast.Name)and function.id in('Path','PurePath')and len(args)==1 and isinstance(args[0],(str,Path)):
            path=Path(args[0]);return path if path.is_absolute()else ROOT/path
        if isinstance(function,ast.Attribute):
            item=value(function.value,env)
            if isinstance(item,dict)and not args:
                if function.attr=='items':return tuple(item.items())
                if function.attr=='keys':return tuple(item)
                if function.attr=='values':return tuple(item.values())
            if isinstance(item,Path):
                if function.attr in('resolve','absolute')and not args:return item
                if function.attr=='joinpath'and all(isinstance(a,str)for a in args):return item.joinpath(*args)
                if function.attr=='with_name'and len(args)==1 and isinstance(args[0],str):return item.with_name(args[0])
                if function.attr=='with_suffix'and len(args)==1 and isinstance(args[0],str):return item.with_suffix(args[0])
    return None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    assert args.output.resolve().parent==HERE and not args.output.exists()
    known=set()
    for name in('zhenwu_source_dependency_closure_20261126.json','description_isolation_fixed_inputs_20261126.json',
                'description_isolation_binary_inputs_20261126.json'):
        known.update(json.loads((HERE/name).read_bytes())['files'])
    known.update(json.loads((HERE/'zhenwu_complete_revalidation_plan_20261126.json').read_bytes())['source_paths'])
    rows={};missing={}

    def collect(tree,env,name):
        for node in ast.walk(tree):
            if not isinstance(node,(ast.BinOp,ast.Call,ast.Name)):continue
            path=value(node,env)
            if not isinstance(path,Path)or path.suffix.casefold()not in EXTENSIONS:continue
            if not path.is_relative_to(ROOT):continue
            relative=path.relative_to(ROOT).as_posix()
            if not relative.startswith('static/')or 'description_validation_snapshots_'in relative or '..'in Path(relative).parts:continue
            if relative in GENERATED_OUTPUTS:continue
            if relative in known:continue
            record=dict(source=name,line=node.lineno,expression=ast.unparse(node))
            references=(rows if path.is_file()else missing).setdefault(relative,[])
            if record not in references:references.append(record)

    def scope(body,env,name):
        for statement in body:
            if isinstance(statement,(ast.Assign,ast.AnnAssign)):
                item=value(statement.value,env)
                targets=statement.targets if isinstance(statement,ast.Assign)else[statement.target]
                for target in targets:
                    if isinstance(target,ast.Name):env[target.id]=item
            collect(statement,env,name)
            if isinstance(statement,(ast.FunctionDef,ast.AsyncFunctionDef)):
                local=env.copy();params=statement.args.posonlyargs+statement.args.args
                for param in params+statement.args.kwonlyargs:local.pop(param.arg,None)
                for param,default in zip(params[len(params)-len(statement.args.defaults):],statement.args.defaults):
                    local[param.arg]=value(default,env)
                for param,default in zip(statement.args.kwonlyargs,statement.args.kw_defaults):
                    if default is not None:local[param.arg]=value(default,env)
                scope(statement.body,local,name)
            elif isinstance(statement,ast.ClassDef):scope(statement.body,env.copy(),name)
            elif isinstance(statement,ast.For):
                items=value(statement.iter,env)
                if isinstance(items,(tuple,dict)):
                    for item in items:
                        local=env.copy()
                        if isinstance(statement.target,ast.Name):local[statement.target.id]=item
                        elif isinstance(statement.target,(ast.Tuple,ast.List))and isinstance(item,tuple)and len(statement.target.elts)==len(item):
                            for target,part in zip(statement.target.elts,item):
                                if isinstance(target,ast.Name):local[target.id]=part
                        scope(statement.body,local,name)
                else:scope(statement.body,env.copy(),name)
                scope(statement.orelse,env.copy(),name)
            elif isinstance(statement,(ast.If,ast.With,ast.Try,ast.While)):
                scope(statement.body,env.copy(),name)
                if hasattr(statement,'orelse'):scope(statement.orelse,env.copy(),name)

    for name in sorted(known):
        if name.endswith('.py'):
            scope(ast.parse((ROOT/name).read_bytes()).body,{'__file__':str(ROOT/name)},name)
    data=dict(schema='description-isolation-resolved-fixed-paths-v2',
        created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        source_paths=sorted(rows),references=rows,missing_statically_resolved_paths=missing,
        resolver=Path(__file__).relative_to(ROOT).as_posix(),
        basis='Explicit source manifests only; module and function-local fixed paths and default arguments. No project imports or execution. Only static/ resources are inspected.',
        behavior_tests_executed=0,complete_runtime_closure=False)
    args.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
    print(json.dumps(dict(added=len(rows),files=sorted(rows),missing_count=len(missing)),ensure_ascii=False))


if __name__=='__main__':main()
