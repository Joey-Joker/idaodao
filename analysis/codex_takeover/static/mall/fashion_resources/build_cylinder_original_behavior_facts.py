from pathlib import Path
from Crypto.Cipher import AES
import contextlib,hashlib,io,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as native
import parse_cylinder_serialized_behaviors as parser

def main():
    sources=json.loads((HERE/'cylinder_behavior_original_carriers_20261112.json').read_text())
    key=struct.pack('<4I',0xf12512ff,0x3692f177,0x72af66f2,0xbf55f3ab)
    decrypted=[]
    for carrier in sources['records']:
        if not carrier['file'].endswith('.bin'):continue
        raw=(HERE/carrier['file']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=carrier['sha256']:raise ValueError('Original carrier bytes changed')
        prefix=raw[:raw[0]+1];name=prefix[1:];body=raw[len(prefix):]
        iv=(b'0'+name).ljust(16,b'\0')[:16]
        plain=AES.new(key,AES.MODE_CBC,iv=iv).decrypt(body[384:]);padding=plain[-1]
        if not 1<=padding<=16 or plain[-padding:]!=bytes([padding])*padding:raise ValueError('Complete original PKCS7 padding required')
        plain=plain[:-padding]
        if not plain.startswith(prefix+prefix):raise ValueError('Exact duplicated native class names required')
        out=HERE/carrier['file'].replace('.original.bin','.decrypted.bin')
        with out.open('xb')as f:f.write(plain)
        decrypted.append(dict(source=carrier['file'],source_sha256=carrier['sha256'],class_name=name.decode(),signature_prefix_bytes=384,signature_sha256=hashlib.sha256(body[:384]).hexdigest(),iv_hex=iv.hex(),padding=padding,file=out.name,bytes=len(plain),sha256=hashlib.sha256(plain).hexdigest(),prefix_hex=plain[:len(prefix)*2].hex()))
    skill_source=next(r for r in decrypted if'SkillBehavior_Fashion'in r['source'])
    skill_raw=(HERE/skill_source['file']).read_bytes()
    rows=[]
    for bid in(20162021,20182871,20200709,20200714,20200717,20200718,20200861,20200915):
        marker=struct.pack('<I',bid);offset=skill_raw.find(marker)
        if offset<0 or skill_raw.find(marker,offset+4)>=0:raise ValueError('Unique fixed behavior ID required')
        reader=parser.Reader(skill_raw,offset-2);row=reader.record('skill')
        if skill_raw[reader.offset:reader.offset+2]!=b'\x15\0':raise ValueError('Exact next original skill row boundary required')
        if row['mID']!=bid or len(row['mBehaviorElements'])!=1 or row['mBehaviorElements'][0]['mElementUsage']!=1:raise ValueError('Fixed original DEFAULT-only resource required')
        event_rows=[]
        for el in row['mBehaviorElements']:
            for group in('mAttackerInfos','mDefenderInfos','mPuppetInfos','mAffectedInfos'):
                for strike in el[group]:
                    for case in strike['mBehaviorCases']:
                        atom=case['mBehaviorAtom'];events={field:values for field,values in atom.items()if isinstance(values,list)and values}
                        event_rows.append(dict(group=group,strike_time=strike['m_fTime'],strike_type=strike['m_eStrikeType'],sex=case['enSex'],size_flags=[case[k]for k in('bSizeSmall','bSizeMedian','bSizeLarge')],counts={field:len(values)for field,values in events.items()},animations=[{k:e[k]for k in('m_fLeftTime','m_fTime','m_eStateType','m_nBaseAnimation','m_nExtraAnimation')}for e in atom['m_vecAnimationBehaviorSet']],native_buff_events=[{k:e[k]for k in('m_nBuffID','m_fLeftTime','m_fTime','m_bCanInterrupt')}for e in atom['m_vecBuffBehaviorSet']]))
        rows.append(dict(id=bid,source=skill_source['file'],row=row,inventory=event_rows))
    buff_source=next(r for r in decrypted if'BuffBehaviorWaiZhuang'in r['source']);raw=(HERE/buff_source['file']).read_bytes();offset=raw.find(struct.pack('<I',400624))
    if offset<0 or raw.find(struct.pack('<I',400624),offset+4)>=0:raise ValueError('Unique fixed BuffBehavior ID required')
    reader=parser.Reader(raw,offset-2);buff=reader.record('buff_element')
    if raw[reader.offset:reader.offset+2]!=b'\x05\0':raise ValueError('Exact next original BuffBehavior row boundary required')
    if buff['mID']!=400624:raise ValueError('Original BuffBehavior ID mismatch')
    asm=io.StringIO();guards=[]
    ranges=((0x6ff2f5,0x45,'Binary mode and class name'),(0x6ff4b4,0x65,'IsCryptData ->6DF9C0'),(0x6df9c0,0x7b,'Crypt direction branch'),(0x6dfb47,0xfc,'Read remaining body,6DF480 then6DDFA0'),(0x6df555,0x3c,'Original DATA KEY PUBLIC loader'),(0x6df5d9,0x83,'Signature verifier'),(0x6de001,0xb9,'AES key and IV/key lengths'),(0x6de1c7,0x30,'CBC decrypt constructor'),(0x6ddeb0,0xad,'Original IV formatting and copy'))
    for va,size,label in ranges:
        raw=native.rd(va,size);guards.append(dict(va=hex(va),size=size,label=label,raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest()))
        with contextlib.redirect_stdout(asm):native.dis(va,size)
    asm_path=HERE/'cylinder_original_cbc_decode_20261112.asm.txt'
    with asm_path.open('x',encoding='utf8')as f:f.write(asm.getvalue())
    paths=[Path(__file__),HERE/'parse_cylinder_serialized_behaviors.py',HERE/'extract_cylinder_binary_schemas.py',HERE/'cylinder_binary_reflection_schemas_20261112.json',HERE/'cylinder_extra_reflection_schemas_20261112.json',HERE/'cylinder_behavior_original_carriers_20261112.json']
    identities=[dict(file=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in paths]
    result=dict(schema='original-static-nine-cylinder-behavior-facts-v1',method='Only saved original native code and exact original SFC bytes; offline AES using audited immediate key and original IV rule. No process access/native client execution/resource load/grant/restart/production changes.',original_exe_sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),original_dump_sha256=hashlib.sha256(native.DUMP).hexdigest(),sources=identities,decrypted_carriers=decrypted,native_guards=guards,native_listing=dict(file=asm_path.name,sha256=hashlib.sha256(asm_path.read_bytes()).hexdigest()),
        cipher=dict(algorithm='AES-128-CBC (original CryptoPP Rijndael CBC_Decryption RTTI at5357468)',key_hex=key.hex(),key_source='Original6DE001..6DE019 four immediate u32 little-endian stores;6DE062..078 copy first16 bytes. Original key is embedded, not read from a running process.',iv_rule='6DDEB0 zeros16 bytes, formats %llu%s from6DDC40(meta+8) and metadata name, then copies min(16,length). These three original table carriers use integer0 and their class name.',iv_evidence='IVs recovered from the authoritative outer class prefix and inner duplicated class prefix after the384-byte signature prefix. Both separate Skill tables agree exactly; full duplicated class prefixes, valid PKCS7 tails, correct root versions/counts and exact complete fixed record boundaries all validate the decoding.',signature='Original6DF480 uses DATA\\KEY\\PUBLIC with CryptoPP RSA/PSSRNoRandom/SHA256 verifier and separates the prefix.384-byte boundary is validated by all3 full plaintext class-prefix/padding contracts. Exact static PUBLIC resource was not present under that raw path in the two checked SFC indexes/loose path; RSA signature verification was not performed.',decompression='Original SFC zstd framing was already decompressed into the retained .original.bin. No additional compression is required to obtain these class-specific serialized tables after CBC.'),
        skill_behaviors=rows,buff_behavior400624=dict(source=buff_source['file'],row=buff),
        established=[
            'All eight fixed SkillBehavior records parse completely using original reflection field order/types, with exact next-row boundaries. Every one has one original usage1(DEFAULT) element and no START/CHANT element.',
            '20200714 has male sex1 DEFAULT,20200717 female sex2 DEFAULT,20200718 loli sex3 DEFAULT. Male has478 original Move3D events and animation48; Female/Loli each410 Move3D events and animation41. Original strike m_fTime40 is distinct from animation m_fTime48/41; do not truncate original presentation to strike_time.',
            '20162021揽月 has205 Move3D events per sex case and native presentation Buff20716 duration34.5. The original event is not a recovered server AddBuff operation.20182871独舞 has original native Buff1002 and sex animation durations23.2/26.4/26.1.',
            'BuffBehavior400624(外装隐藏姓名版) is sex0/all sizes; addSection and removeSection empty. persistSection contains exactly one HeaderInfo event: NameEnable1/NameVisible0/ForceName1, IndicatorEnable1/Visible0/Force1; no animation, effect, sound, dynamic skill or native Buff event exists in this record. Other enable controls, including selected effect and pickability, are0.',
            'The six authorized roots can retain their original DEFAULT behavior dispatch without additional parent stages. Their original native event timelines, Move3D, sound/mood, weapon and effects remain native resources; no server settlement clock is established by this inventory.'
        ],
        boundaries=['RSA authentication of these cached source carriers was not independently performed because the exact PUBLIC key resource has not been recovered in the bounded static sources. Original archive/frame/decrypted hashes, native key/IV code and full record shape/boundaries are retained independently.','Client presentation event inventory does not establish original server QS timing or justify granting skills, changing a parent behavior, projecting native Buff20716/1002 as server buffs, or inventing extra cleanup callbacks.'])
    out=HERE/'cylinder_original_behavior_facts_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with out.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('\n\n'.join(result['established']+result['boundaries'])+'\n\nJSON SHA256 '+hashlib.sha256(out.read_bytes()).hexdigest()+'\n')
    print(json.dumps(dict(file=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),skills=[dict(id=r['id'],serialized_bytes=r['row']['_serialized_bytes'],usage=[e['mElementUsage']for e in r['row']['mBehaviorElements']])for r in rows],buff_bytes=buff['_serialized_bytes'],decrypted=[dict(file=r['file'],sha256=r['sha256'],bytes=r['bytes'])for r in decrypted]),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
