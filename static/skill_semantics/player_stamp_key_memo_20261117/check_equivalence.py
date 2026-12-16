"""只提取准确旧/候选纯函数；不导入游戏运行时，不创建 Coordinator。"""
from pathlib import Path
from collections import Counter
import ast,copy,hashlib,itertools,json,math,random,sys,time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BEFORE=HERE/'native_player_combat_transfer.py.before'
CANDIDATE=HERE/'candidate/native_player_combat_transfer.py'
PRODUCTION=ROOT/'native_player_combat_transfer.py'


def load(path,*,repr_function=repr):
    tree=ast.parse(path.read_text(encoding='utf8'))
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name in('_plain','_stamp')]
    namespace=dict(math=math,hashlib=hashlib,repr=repr_function)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),namespace)
    return namespace['_plain'],namespace['_stamp']


def main():
    report=HERE/'equivalence.json'
    if report.exists():raise FileExistsError('保留已有验证轮次')
    started=time.perf_counter();production_before=PRODUCTION.read_bytes();candidate_before=CANDIDATE.read_bytes()
    old,old_stamp=load(BEFORE);new,new_stamp=load(CANDIDATE)
    rng=random.Random(20261117);alphabet="a1,'\"\\()\n"
    keys=set(range(-1000,1001));keys.update((-10**100,10**100,10**100+1))
    keys.update(''.join(chars)for length in range(5)for chars in itertools.product(alphabet,repeat=length))
    keys.update(('真武','\x00','\x7f','\ud800','\U0001f600','a\r\t\b','\u2028','\u200d'))
    keys.update(''.join(chr(rng.randrange(0x110000))for _ in range(rng.randrange(12)))for _ in range(1000))
    key_list=list(keys)
    data={key:(i,{'nested':[1,True,None,b'abc']})for i,key in enumerate(key_list)}
    assert old(data)==new(data) and repr(old(data))==repr(new(data)) and old_stamp(data)==new_stamp(data)
    scalars=[None,True,False,-11,0,100,.5,-0.,1e300,b'\xff\x00','文字',"'\\\"",'\ud800']
    def value(depth):
        if depth==0 or rng.randrange(4)==0:return rng.choice(scalars)
        kind=rng.randrange(3)
        if kind==0:return {key:value(depth-1)for key in rng.sample(key_list,rng.randrange(10))}
        children=[value(depth-1)for _ in range(rng.randrange(10))]
        return children if kind==1 else tuple(children)
    for _ in range(600):
        item=value(4)
        assert old(item)==new(item) and repr(old(item))==repr(new(item)) and old_stamp(item)==new_stamp(item)
    empty=[{},[],(),[None],(None,),{'nested':{},1:[], '1':()}]
    for item in empty:assert old_stamp(item)==new_stamp(item)
    assert new_stamp([])!=new_stamp(()) and new_stamp([1])!=new_stamp((1,))
    assert new_stamp({1:0})!=new_stamp({'1':0})
    assert new_stamp({'x':0.})!=new_stamp({'x':-0.})

    class IntChild(int):pass
    class StrChild(str):pass
    class DictChild(dict):pass
    class ListChild(list):pass
    class TupleChild(tuple):pass
    class FloatChild(float):pass
    class BytesChild(bytes):pass
    invalid=[float('nan'),float('inf'),float('-inf'),object(),{True:1},{1.:1},{None:1},{b'a':1},
        {('a',):1},{IntChild(1):1},{StrChild('a'):1},IntChild(1),StrChild('a'),{1:{'deep':[float('nan')]}},
        {1:{'deep':[object()]}},{1:set()},1j,DictChild(a=1),ListChild([1]),TupleChild((1,)),FloatChild(.5),
        BytesChild(b'a'),{'ok':{1:0},'bad':{True:0}}, {'ok':{'1':0},'bad':{StrChild('1'):0}},
        {'first':object(),True:1}, {'first':float('nan'),'second':object()},
        {'first':object(),'second':float('nan')}, {'first':{'x':object()},'second':{True:0}}]
    limit=sys.get_int_max_str_digits()
    if limit:
        huge=10**(limit+1)
        invalid.extend([huge,{huge:0},[huge,object()],{huge:object()},
            {'first':{huge:0},'second':object()}, {'first':object(),'second':{huge:0}}])
    errors=[]
    for item in invalid:
        outcomes=[]
        for stamp in(old_stamp,new_stamp):
            try:stamp(item)
            except Exception as error:outcomes.append((type(error).__name__,str(error)))
            else:raise AssertionError('非法输入被接受')
        assert outcomes[0]==outcomes[1],outcomes
        errors.append(outcomes[0])

    original={'source':{'facts':{'powers':{0:[100,100],9:[20,100]},'nested':[{'value':1}]}},
              'other':{'facts':{'powers':{0:[90,100],9:[30,100]},'nested':[{'value':2}]}}}
    shared={'value':[1]};aliased={'first':shared,'second':shared}
    for item,path in((original,('source','facts','nested',0,'value')),(aliased,('first','value',0))):
        previous=new_stamp(item);target=item
        for key in path[:-1]:target=target[key]
        target[path[-1]]+=1
        assert new_stamp(item)==old_stamp(item) and new_stamp(item)!=previous
        assert old(item)==new(item)
    for depth in(1,20,80):
        deep='value'
        for _ in range(depth):deep={'repeat':[deep]}
        assert old_stamp(deep)==new_stamp(deep)

    # 仅数调用，不测耗时：真实静态技能目录展示前缀重复量。
    catalog_path=ROOT/'static/combat/minimal_damage_action_plans.json'
    catalog=json.loads(catalog_path.read_text(encoding='utf8'));counts=Counter()
    def count_repr(which):
        def counted(value):
            counts[which]+=1
            return repr(value)
        return counted
    old_count,_=load(BEFORE,repr_function=count_repr('before'))
    new_count,_=load(CANDIDATE,repr_function=count_repr('after'))
    before_input=copy.deepcopy(catalog)
    assert old_count(catalog)==new_count(catalog) and catalog==before_input
    first=dict(counts);assert first==dict(before=2011,after=129),first
    # 下一次调用必须重建memo；不能跨Request保留“已经校验”的数据。
    assert new_count(catalog)==old(catalog)
    assert counts['after']==2*first['after']
    assert production_before==PRODUCTION.read_bytes() and candidate_before==CANDIDATE.read_bytes()
    result=dict(successful=True,key_count=len(keys),random_nested_values=600,invalid_cases=len(invalid),
        invalid_errors=errors,deep_cases=[1,20,80],mutation_changes_signature=True,
        prefix_repr_calls=first,memo_rebuilt_per_top_level=True,catalog_sha256=hashlib.sha256(catalog_path.read_bytes()).hexdigest(),
        production_sha256=hashlib.sha256(production_before).hexdigest(),candidate_sha256=hashlib.sha256(candidate_before).hexdigest(),
        production_unchanged=True,candidate_unchanged=True,seconds=time.perf_counter()-started,
        scope='AST纯函数等价与拒绝顺序；未应用生产，未运行Coordinator/服务/客户端；次数不是性能收益')
    report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({key:result[key]for key in('successful','key_count','random_nested_values','invalid_cases','prefix_repr_calls','memo_rebuilt_per_top_level','production_unchanged','seconds')},ensure_ascii=False))


if __name__=='__main__':main()
