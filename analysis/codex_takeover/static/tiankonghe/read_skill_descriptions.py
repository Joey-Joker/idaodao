"""只读提取当前离线会话六个天地世相技能的原始说明。"""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as original
IDS=(20201707,20201834,20201910,20201963,20201970,20202064)


def capture(rd,base,proof,exe_hash,request):
    guards=original.validate_code_guards(rd,base,proof,exe_hash)
    reads={}
    def read(p,n):
        raw=rd(p,n);reads[p,n]=raw;return raw
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    world=q(base+0x6ae5058);manager=q(world+0x190)
    buckets=q(manager+0x98);count=struct.unpack('<I',read(manager+0xa0,4))[0]
    if not buckets or not 1<=count<=1000000:raise ValueError('Original SkillData hash bounds')
    def text(p):
        if not p:return dict(pointer='0x0',text='',hex='')
        raw=b''
        for off in range(0,32768,64):
            part=read(p+off,64)
            if b'\0'in part:
                raw+=part.split(b'\0',1)[0]
                return dict(pointer=hex(p),text=raw.decode('utf8'),hex=raw.hex())
            raw+=part
        raise ValueError('Original description exceeds 32768 bytes')
    rows=[]
    for sid in IDS:
        node=q(buckets+(sid%count)*8);seen=set()
        while node:
            if node in seen or len(seen)>=128:raise ValueError('Original skill bucket chain bounds')
            seen.add(node);key,pointer,nxt=struct.unpack('<I4xQQ',read(node,24))
            if key==sid:break
            node=nxt
        else:raise ValueError('Original weather skill absent: '+str(sid))
        raw=read(pointer,0x238)
        if struct.unpack_from('<I',raw)[0]!=sid:raise ValueError('Original skill key mismatch')
        fields={name:text(struct.unpack_from('<Q',raw,off)[0])for name,off in [('tips',0x1a8),('decorative',0x1b0),('name',0x1b8),('icon',0x1c0)]}
        rows.append(dict(id=sid,definition=hex(pointer),raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),fields=fields))
    for (p,n),raw in reads.items():
        if rd(p,n)!=raw:raise ValueError('Original immutable skill text changed during capture')
    original.validate_code_guards(rd,base,proof,exe_hash)
    return dict(conditions=dict(rows=rows,capture_complete=True,stable=True),native_lookup_code_guards=guards)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    request=dict(skill_ids=list(IDS))
    paths=[Path(__file__),CORE/'read_entry_buff_conditions.py',CORE/'read_tiger_tail_skill_conditions.py',original.PROOF]
    sources=lambda request:{str(p.relative_to(CORE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(original.run.__code__,dict(original.run.__globals__,load_request=lambda:request,source_hashes=sources,capture=capture))
    result=runner(args.session)
    output=HERE/(args.session+'_skill_descriptions.json')
    with output.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    raw=output.read_bytes()
    document=dict(schema='original-tiankonghe-skill-descriptions-v1',sources=[dict(path=str(output.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(raw).hexdigest())],
        rows=[dict(id=r['id'],**{k:v['text']for k,v in r['fields'].items()})for r in result['conditions']['rows']])
    with (HERE/'skill_descriptions.json').open('x',encoding='utf8')as stream:json.dump(document,stream,ensure_ascii=False,indent=2)
    print(output)


if __name__=='__main__':main()
