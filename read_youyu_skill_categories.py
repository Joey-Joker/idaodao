"""只读已登记离线会话的200/204原技能类别；不执行函数或读取角色存档。"""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as owned_reader
from read_fashion_skill_resources import read_additional_categories
from static.shenbing import active_resource_reader as skills

HERE=Path(__file__).resolve().parent
IDS=(20201200,20201204)
ORIGINAL=HERE/'static/mall/fashion_resources/youyu_source_category_static_addendum_20261112.json'
REQUEST=dict(skill_ids=list(IDS),source=dict(path=str(ORIGINAL.relative_to(HERE)),sha256=hashlib.sha256(ORIGINAL.read_bytes()).hexdigest()))


def source_hashes(request):
    names=('read_youyu_skill_categories.py','read_fashion_skill_resources.py',
        'read_entry_buff_conditions.py','read_tiger_tail_skill_conditions.py',
        'static/shenbing/active_resource_reader.py','static/combat/gaibang_skill_lookup_native.json',
        'static/mall/fashion_resources/youyu_source_category_static_addendum_20261112.json')
    return {name:hashlib.sha256((HERE/name).read_bytes()).hexdigest()for name in names}


def capture(rd,base,proof,exe_hash,request):
    guards=owned_reader.validate_code_guards(rd,base,proof,exe_hash)
    namespace=dict(skills.read_active_resources.__globals__,load_request=lambda:REQUEST,MAX_ROWS=2)
    reader=types.FunctionType(skills.read_active_resources.__code__,namespace)
    reader.__kwdefaults__=skills.read_active_resources.__kwdefaults__
    data=reader(rd,base,max_seconds=5.)
    if sorted(row['id']for row in data['rows'])!=list(IDS)or not data['capture_complete']:
        raise ValueError('Exact two original Youyu category definitions required')
    for row in data['rows']:
        row['additional_categories']=read_additional_categories(rd,row)
        row['additional_categories_field']='original stSkillElement.m_nCategoryArray at +0x10'
    owned_reader.validate_code_guards(rd,base,proof,exe_hash)
    return dict(conditions=dict(skills=data,capture_complete=True),native_lookup_code_guards=guards)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    args=parser.parse_args();owned_reader.validate_session(args.session)
    path=HERE/'static/mall/fashion_resources'/(args.session+'_youyu_skill_categories_v2.json')
    error=path.with_suffix('.error.json')
    if path.exists()or error.exists():raise FileExistsError('This session category read already exists')
    namespace=dict(owned_reader.run.__globals__,load_request=lambda:REQUEST,source_hashes=source_hashes,capture=capture)
    runner=types.FunctionType(owned_reader.run.__code__,namespace)
    try:result=runner(args.session)
    except Exception as exc:
        error.write_text(json.dumps(dict(session=args.session,read_only=True,error=repr(exc)),ensure_ascii=False),encoding='utf-8')
        raise
    result['schema']='owned-two-youyu-skill-categories-v1'
    result['requested_ids']=list(IDS)
    with path.open('x',encoding='utf-8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(path)


if __name__=='__main__':main()
