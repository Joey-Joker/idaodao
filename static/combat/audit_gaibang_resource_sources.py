"""Static bounded archive/stream scan. Does not access a game process."""
from pathlib import Path
import hashlib,json,mmap,struct,sys,time
from compression import zstd
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];GAME=CORE.parents[1]
sys.path.insert(0,str(CORE))
from static.combat.gaibang_skill_condition_reader import SKILL_IDS


def main():
    folder=HERE/'gaibang_resource_sources';folder.mkdir(exist_ok=True)
    terms={str(i).encode() for i in SKILL_IDS}|{b'SKILLL_GB_Xp_Entrance_Lv1',b'NeedsStatusFunc',b'FullSkill',b'SkillData'}
    out=dict(schema='gaibang13400001-static-condition-source-audit',read_only=True,stream={},archives=[],
        boundaries=['Exact symbol/ID/raw-prefix hits are candidates; references and tooltips are not original cast predicates.',
            'No absence claim for unnamed/encrypted VFS payloads or unrecognized package formats.',
            'No live process operations, gameplay calls or production edits.'])
    stream=GAME/'analysis/server_build/out/tablebin_decomp.bin'
    with stream.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for term in sorted(terms):
            hits=[];pos=0
            while len(hits)<128:
                pos=mm.find(term,pos)
                if pos<0:break
                hits.append(pos);pos+=len(term)
            out['stream'][term.decode()]={'offsets':hits,'capped':len(hits)==128}
        binary=struct.pack('<I',SKILL_IDS[0]);hits=[];pos=0
        while(pos:=mm.find(binary,pos))>=0:
            hits.append({'offset':pos,'context_hex':bytes(mm[max(0,pos-16):pos+48]).hex()});pos+=4
            if len(hits)>=128:break
        out['stream']['binary_root']={'hits':hits,'capped':len(hits)==128}
        out['stream_meta']={'path':str(stream.relative_to(GAME)),'bytes':len(mm)}
    package=GAME/'Cache/otherbin.sfc';start=time.monotonic();decoded=0;budget=4*1024**3
    with package.open('rb')as f:
        magic,version,count=struct.unpack('<III',f.read(12))
        if magic!=0x1a434653 or version!=4:raise ValueError('original SFC index identity')
        index=f.read(count*12);keys={off:[] for key,off in struct.iter_unpack('<QI',index)}
        for key,off in struct.iter_unpack('<QI',index):keys[off].append(f'{key:016x}')
        archive={'path':str(package.relative_to(GAME)),'bytes':package.stat().st_size,'entries':count,
            'index_sha256':hashlib.sha256(index).hexdigest(),'decoded':0,'errors':0,'truncated':False,'hits':[]}
        for off in sorted(keys):
            if time.monotonic()-start>45 or decoded>budget:archive['truncated']=True;break
            f.seek(off);n=struct.unpack('<I',f.read(4))[0]
            if not 0<n<=16*1024*1024:archive['errors']+=1;continue
            try:raw=zstd.ZstdDecompressor().decompress(f.read(n),max_length=128*1024*1024)
            except Exception:archive['errors']+=1;continue
            archive['decoded']+=1;decoded+=len(raw)
            matched=[t.decode()for t in terms if t in raw]
            prefix=struct.pack('<III',SKILL_IDS[0],0,SKILL_IDS[0])
            if prefix in raw:matched.append('native_record_prefix_id0group')
            if not matched:continue
            name=f'otherbin_{off+4}.bin';(folder/name).write_bytes(raw)
            row={'frame':off+4,'keys':keys[off],'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                'file':name,'matched':matched,'head':raw[:180].decode('utf8','replace')}
            archive['hits'].append(row)
        archive.update(decoded_bytes=decoded,seconds=time.monotonic()-start)
    out['archives'].append(archive)
    common=CORE/'static/dungeons/event_chain/common_logic'
    lua=[]
    for p in sorted(common.glob('Common_*.lua')):
        raw=p.read_bytes();matched=[t.decode()for t in terms if t in raw]
        if matched:lua.append({'path':str(p.relative_to(CORE)).replace('\\','/'),'sha256':hashlib.sha256(raw).hexdigest(),'matched':matched})
    out['existing_common_lua']={'files':len(list(common.glob('Common_*.lua'))),'hits':lua}
    source=CORE/'static/careers/career_runtime_profiles.json';raw=source.read_bytes();profile=json.loads(raw)['profiles']['3']
    out['original_profile']={'path':str(source.relative_to(CORE)).replace('\\','/'),'sha256':hashlib.sha256(raw).hexdigest(),
        'rows':[r for r in profile['resources']['rows']if r['id']in SKILL_IDS]}
    (HERE/'gaibang_resource_source_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'archive':{k:v for k,v in archive.items()if k!='hits'},'archive_hits':archive['hits'],
        'common_lua_hits':lua},ensure_ascii=False))


if __name__=='__main__':main()
