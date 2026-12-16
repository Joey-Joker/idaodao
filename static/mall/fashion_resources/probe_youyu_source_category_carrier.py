from pathlib import Path
from compression import zstd
from Crypto.Cipher import AES
import hashlib,json,re,struct,sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
CODE=HERE.parents[2]
sys.path.insert(0,str(HERE.parents[1]/'world_mobs'))
from probe_original_sources import path_hash

def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,raw):
    path=HERE/name
    if path.exists():assert path.read_bytes()==raw
    else:
        with path.open('xb')as out:out.write(raw)
    return dict(path=str(path.resolve()),bytes=len(raw),sha256=sha(raw))

def main():
    records=[];archive=ROOT/'SFC/TableBin.sfc'
    with archive.open('rb')as f:
        header=f.read(12);assert struct.unpack('<III',header)==(0x1a434653,4,11011)
        index_raw=f.read(11011*12);index_sha=sha(index_raw)
        assert index_sha=='73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
        index=dict(struct.iter_unpack('<QI',index_raw))
        def fetch(path,name):
            key=path_hash(path);offset=index.get(key)
            item=dict(original_path=path,path_hash=hex(key),offset=offset)
            records.append(item)
            if offset is None:return None
            f.seek(offset);n=struct.unpack('<I',f.read(4))[0];assert 0<n<=8*1024*1024
            frame=f.read(n);assert len(frame)==n
            raw=zstd.ZstdDecompressor().decompress(frame,max_length=8*1024*1024)
            item.update(frame_offset=offset+4,compressed_bytes=n,compressed_sha256=sha(frame),extracted=save(name,raw))
            return raw
        root=fetch('Data\\Table\\SkillLogical.xml','youyu_source_Data_Table_SkillLogical.original.xml')
        obj='Data.Table.SkillLogical.SkillLogical_Fashion'
        assert obj.encode()in re.findall(rb'\[RefObj\]="([^"]+)"',root)
        fetch(obj.replace('.','\\')+'.xml','youyu_source_Data_Table_SkillLogical_SkillLogical_Fashion.original.xml')
        raw=fetch('Cache\\'+obj.replace('.','\\')+'.bin','youyu_source_Data_Table_SkillLogical_SkillLogical_Fashion.original.bin')
    assert sha(raw)=='12a057eb6a2a1169f4f76b16a9d2b40c827c313907b10e01305e0e478f45b1bf'
    prefix=raw[:raw[0]+1];body=raw[len(prefix):]
    key=struct.pack('<4I',0xf12512ff,0x3692f177,0x72af66f2,0xbf55f3ab)
    iv=(b'0'+prefix[1:]).ljust(16,b'\0')[:16]
    plain=AES.new(key,AES.MODE_CBC,iv=iv).decrypt(body[384:]);padding=plain[-1]
    assert 1<=padding<=16 and plain[-padding:]==bytes([padding])*padding
    plain=plain[:-padding];assert plain.startswith(prefix+prefix)
    assert sha(plain)=='33f19886b9f416269e69661447a586b55b68fbd13cbadaae2299a9aa6aa69fed'
    plain_ref=save('youyu_source_Data_Table_SkillLogical_SkillLogical_Fashion.decrypted.bin',plain)
    original_path=HERE/'youyu_duet_follow_native_facts_20261112.json'
    original=json.loads(original_path.read_bytes());observations=[]
    for sid in(20201198,20201199,20201200,20201204):
        needle=struct.pack('<I',sid);hits=[];pos=-1
        while(pos:=plain.find(needle,pos+1))>=0:hits.append(pos)
        assert len(hits)==3
        candidate=hits[1];offset=candidate
        rid,zero=struct.unpack_from('<II',plain,offset);offset+=8
        assert rid==sid and zero==0 and plain[offset]==0xc0;offset+=1
        unknown_u32=struct.unpack_from('<I',plain,offset)[0];offset+=4
        unknown_u16=struct.unpack_from('<H',plain,offset)[0];offset+=2
        count=struct.unpack_from('<I',plain,offset)[0];count_offset=offset;offset+=4
        assert count==(1 if sid in(20201200,20201204)else 0)
        values=list(struct.unpack_from('<'+'i'*count,plain,offset));offset+=count*4
        assert plain[offset:offset+5]==b'\xc4None'
        runtime=bytes.fromhex(original['raw_skills'][str(sid)]['raw_hex'])
        b,e,c=struct.unpack_from('<QQQ',runtime,0x10)
        assert (e-b)//4==count and (e-b)%4==0
        lo=candidate-32;hi=offset+5
        observations.append(dict(id=sid,id_occurrences=hits,candidate_segment_offset=candidate,
            context_offset=lo,context_bytes=hi-lo,context_hex=plain[lo:hi].hex(),context_sha256=sha(plain[lo:hi]),
            unclassified_fields=dict(id=rid,u32_zero=zero,empty_short_string=True,u32=unknown_u32,u16=unknown_u16),
            candidate_count_offset=count_offset,candidate_count=count,candidate_i32_values=values,
            following_bytes=plain[offset:offset+5].hex(),runtime_vector_10=dict(begin=hex(b),end=hex(e),capacity=hex(c),count=(e-b)//4),
            original_runtime_raw_sha256=original['raw_skills'][str(sid)]['raw_sha256'],
            classification='candidate only: no completed source-BIN field-order/compile-merge mapping to runtime m_nCategoryArray'))
    reflection=CODE/'static/protocol/skill_resource_reflection_full.txt'
    source=reflection.read_text(encoding='utf8');lines=source.splitlines();parts=[]
    for start,end in((0x49e9875,0x49e9fb7),(0x49ee612,0x49ee66f)):
        chosen=[]
        for line in lines:
            try:at=int(line.split(' ',1)[0],16)
            except ValueError:continue
            if start<=at<end:chosen.append(line)
        text='\n'.join(chosen)+'\n';parts.append(dict(start=hex(start),end_exclusive=hex(end),sha256=sha(text.encode()),text=text))
    facts=dict(schema='original-youyu-extra-category-carrier-probe-v1',
        method='Static exact original EXE object-name to declared SkillLogical_Fashion RefObj and fixed SFC index lookup; passive zstd and previously proved native AES/CBC math. Fixed four-ID observations only. No RPM/native/runtime/client/Store/production change.',
        metadata_report=dict(path=str((HERE/'youyu_source_cast_original_contract_20261112.json').resolve()),sha256=sha((HERE/'youyu_source_cast_original_contract_20261112.json').read_bytes())),
        archive=str(archive.resolve()),archive_bytes=archive.stat().st_size,index_bytes=len(index_raw),index_sha256=index_sha,records=records,
        cipher=dict(class_name=prefix[1:].decode(),key_source='Original6DE001..6DE019; reused complete cylinder original CBC proof',key_hex=key.hex(),iv_hex=iv.hex(),signature_bytes=384,signature_sha256=sha(body[:384]),padding=padding,decrypted=plain_ref),
        observations=observations,
        original_reflection=dict(path=str(reflection.resolve()),sha256=sha(reflection.read_bytes()),spans=parts),
        established=[
            'Original client EXE object name Data.Table.SkillLogical at54EFC18 leads to original root XML offset120348260. That XML explicitly declares Data.Table.SkillLogical.SkillLogical_Fashion.',
            'Exact source XML leaf path is absent from this TableBin.sfc index; exact Cache BIN leaf exists at246901367. This is a bounded exact index result, not a global missing-resource claim.',
            'Complete original AES/CBC padding and duplicated class prefixes validate the extracted BIN mathematical decode. Full carrier and plaintext are preserved separately with SHA.',
            'Runtime m_nCategoryArray is registered at offset10 by49E9E93..49E9EE7. Offset138 is registered m_nGCDGroupIDArray at49EE5EB..49EE644, so raw+140 is the latter vector end pointer, not a category-vector start.',
            'Original runtime198/199 category vectors at10 are empty. Original200/204 runtime vectors each contain one i32 but their payload was not captured in those raw FullSkill rows.',
            'Fixed source-ID observations have matching count0/0/1/1, and the candidate nonempty value is49 for200/204. These are exact byte observations, pending source serialized-field mapping; they are not yet sufficient to claim the runtime broad Category value.',
        ],
        unknown=[
            'The source SkillLogical cache has row-leading tag114 and initial EmbeddedObj/QSCompiledExpression data. The retained native stSkillElement registration has109 unique row members after removing root/vector-inner duplicates; it is not a directly matched source serialization/compile-merge field-order schema. The original behavior parser cannot be applied to this source table without an explicit mapping.',
            'Needed minimum next proof: original source SkillLogical BIN member-order/schema or its static compile/merge mapping that identifies the anchored candidate vector as m_nCategoryArray. Failing that, an actual retained prior category payload read for200 is needed. No new runtime read was attempted.',
            'Until this mapping is proved, broad Category4/69 BlockEvent on200 remains unresolved. The desired ability to leave is not used to infer its category or absence of blocking.'
        ])
    out=HERE/'youyu_source_category_static_addendum_20261112.json'
    payload=(json.dumps(facts,ensure_ascii=False,indent=2)+'\n').encode()
    print(json.dumps(save(out.name,payload),ensure_ascii=False))

if __name__=='__main__':main()
