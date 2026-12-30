"""只读采集原始镇派技能组、完整回调、增益与淬醒修饰。"""
from pathlib import Path
import argparse,hashlib,json,re,sys,types,xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as owned
from static.equipment.read_weapon_skill_resources import capture as capture_skills


def tables(name):
    raw=(HERE.parent/'equipment'/name).read_bytes()
    return ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw))


def capture(rd,base,proof,exe_hash,request):
    from static.identity.skill_effect_reader import read_identity_skills
    groups=sorted({int(v)for r in tables('ZhenPaiGroupTable.xml').iter()if r.get('nId')for v in r.get('nSkillGroups').split(';')})
    metadata=read_identity_skills(rd,base,groups,full_ids=())
    if metadata['missing']:raise ValueError('Missing original town groups')
    request=dict(skill_ids=sorted(r['id']for r in metadata['rows']),
        decorators=sorted({int(r.get('nCuixingSkillDeco'))for r in tables('ZhenPaiBaseTable.xml').iter()if r.get('nCuixingSkillDeco')and int(r.get('nCuixingSkillDeco'))}),
        cooldown_ids=metadata['literal_to_rows']['2500400'],source=dict(path='static/equipment/ZhenPaiGroupTable.xml',sha256=hashlib.sha256((HERE.parent/'equipment/ZhenPaiGroupTable.xml').read_bytes()).hexdigest()))
    result=capture_skills(rd,base,proof,exe_hash,request)
    result['conditions']['groups']=metadata['literal_to_rows']
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    files=[Path(__file__),HERE.parent/'equipment/read_weapon_skill_resources.py',*[HERE.parent/'equipment'/n for n in ('ZhenPaiBaseTable.xml','ZhenPaiGroupTable.xml')]]
    sources=lambda request:{str(p.relative_to(CORE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in files}
    bounds=dict(owned.BoundedRead.__call__.__globals__,MAX_BYTES=96*1024*1024,MAX_SECONDS=60)
    init=types.FunctionType(owned.BoundedRead.__init__.__code__,bounds);init.__kwdefaults__=owned.BoundedRead.__init__.__kwdefaults__
    bounded=type('ZhenpaiRead',(),{'__init__':init,'__call__':types.FunctionType(owned.BoundedRead.__call__.__code__,bounds)})
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:{},source_hashes=sources,capture=capture,BoundedRead=bounded,MAX_BYTES=96*1024*1024,MAX_SECONDS=60))
    dest=HERE/(args.session+'_resources.json')
    try:result=runner(args.session)
    except Exception as error:
        dest.with_suffix('.error.json').write_text(json.dumps({'error':repr(error)}),encoding='utf8');raise
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(dest)


if __name__=='__main__':main()
