"""完整解析原缓存，并逐项核对767个已捕获运行时定义后导出类别。"""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]))
import parse_skill_logical_source as parser
from literal_skill_books import material


def frames(fs):
    return [[[(c['operation_name'],[(a['flag'],a['value'])for a in c['arguments']])for c in f[k]]
             for k in('conditions','operations')]for f in fs]


def main():
    raw=parser.SOURCE.read_bytes();assert hashlib.sha256(raw).hexdigest()==parser.SOURCE_SHA
    parsed=parser.parse(raw);source={r['fields']['m_nSkillID']:r for r in parsed['rows']}
    assert len(source)==1587
    captured=material()['rows'];out={}
    simple={'behaviorID':'m_nBehaviorID','costMP':'m_nCostMP','cdCheckType':'m_eCdCheckType','cdLength':'m_fCDLength','group_at8':'m_nLevelGroup'}
    selection={'cooperatorType':'m_eCooperatorType','refPoint':'m_eSelectRefPoint','method':'m_eSelectMethod','connectivity':'m_eSelectConnectivity','modelType':'m_eSelectModelType','range':'m_fSelectRange','identity':'m_eSelectIdentity','distanceMin':'m_nNeedsDistanceMin','distanceMax':'m_nNeedsDistanceMax'}
    for sid in sorted(source.keys()&captured.keys()):
        record=source[sid];f=record['fields'];r=captured[sid]
        for key,name in simple.items():assert r[key]==f[name],(sid,key)
        for key,name in selection.items():assert r['selection'][key]==f[name],(sid,key)
        for key,name in(('subSkills','m_kSubSkillsArray'),('gcdGroups','m_nGCDGroupIDArray'),('gcdLengths','m_fGCDLengthArray'),('gcdFactors','m_fGCDFactorArray')):
            assert r[key]['values']==f[name],(sid,key)
        fixed=[f['m_nCategory'+str(i)]for i in range(1,5)]
        assert fixed==r['words'][11:15],sid
        native=bytes.fromhex(r['raw_hex']);b,e,c=struct.unpack_from('<QQQ',native,0x10)
        assert e>=b and (e-b)%4==0 and (e-b)//4==len(f['m_nCategoryArray']),sid
        for name,fn in r['functions'].items():
            expected=f[name]
            assert frames(fn['frames'])==frames([]if expected is None else expected['frames']),(sid,name)
        a,z=record['spans']['m_nCategoryArray']
        out[str(sid)]=dict(fixed=fixed,additional=f['m_nCategoryArray'],raw_sha256=r['raw_sha256'],
            record_offset=record['offset'],record_bytes=record['length'],record_sha256=record['sha256'],
            category_offset=a,category_hex=raw[a:z].hex())
    assert len(out)==767
    files=['skill_binary_member_traversal_20261112.json','skill_enum_clone_codec_20261112.json','skill_logical_string_codec_native_20261112.json',parser.SCHEMA.name,parser.SOURCE.name,Path(__file__).name,'parse_skill_logical_source.py']
    result=dict(schema='original-fashion-source-categories-v1',parsed_rows=1587,matched_runtime_rows=767,
        consumed_bytes=parsed['bytes'],footer=parsed['footer'],
        proof='Original hash-sorted member traversal and vector codec writes runtime+10; all fields/functions above match retained runtime definitions, not count-only inference.',
        sources={n:hashlib.sha256((HERE/n).read_bytes()).hexdigest()for n in files},rows=out)
    p=HERE/'fashion_source_categories_20261118.json';p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),rows=len(out))))


if __name__=='__main__':main()
