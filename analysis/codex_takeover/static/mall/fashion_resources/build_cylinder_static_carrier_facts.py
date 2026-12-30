from pathlib import Path
from collections import Counter
import contextlib,hashlib,io,json,math,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as original

def main():
    native_hash=hashlib.sha256(original.EXE_PATH.read_bytes()).hexdigest()
    if native_hash!='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063':raise ValueError('Exact original executable required')
    guards=[];listing=io.StringIO()
    for va,size,label in((0x1ca3340,0x162,'Try object_Retail then original object'),(0x1ca3f35,0x1a,'SkillBehavior table construction'),(0x1ca4fac,0x22,'BuffBehavior table construction')):
        raw=original.rd(va,size);guards.append(dict(va=hex(va),size=size,label=label,raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest()))
        with contextlib.redirect_stdout(listing):original.dis(va,size)
    asm=HERE/'cylinder_static_carrier_loader_20261112_v2.asm.txt'
    with asm.open('x',encoding='utf8')as f:f.write(listing.getvalue())
    source_paths=[HERE/'cylinder_behavior_original_carriers_20261112.json',HERE/'cylinder_behavior_static_carrier_probe_20261112.json',HERE/'cylinder_behavior_cache_names_20261112.json',ROOT/'analysis/server_build/out/table_catalog_full.json',HERE.parents[1]/'dungeons/event_chain/all_vfs_names.jsonl',ROOT/'analysis/vfs/out/manifest.jsonl']
    sources=[]
    for p in source_paths:
        raw=p.read_bytes();sources.append(dict(path=str(p.relative_to(ROOT)),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    carriers=json.loads(source_paths[0].read_text())
    cache_names=json.loads(source_paths[2].read_text())
    observations=[]
    for row in carriers['records']:
        if not row['file'].endswith('.bin'):continue
        raw=(HERE/row['file']).read_bytes();name_length=raw[0]
        name=raw[1:1+name_length].decode('ascii')
        body=raw[1+name_length:];counts=Counter(body)
        entropy=-sum((n/len(body))*math.log2(n/len(body))for n in counts.values())
        observations.append(dict(file=row['file'],bytes=len(raw),class_name=name,class_name_prefix_bytes=1+name_length,following_bytes_sha256=hashlib.sha256(body).hexdigest(),following_byte_entropy=entropy,requested_u32_occurrences=row['fixed_id_byte_occurrences']))
    manifests=[]
    for path in source_paths[-2:]:
        total=0;matches=[]
        for line in path.read_text(encoding='utf8').splitlines():
            if not line.strip():continue
            total+=1
            if'SkillBehavior'in line or'BuffBehavior'in line:matches.append(json.loads(line))
        manifests.append(dict(path=str(path.relative_to(ROOT)),rows=total,class_name_hits=matches,boundary='Existing recognized plaintext VFS name-index entries only; not the complete original GFS namespace.'))
    result=dict(schema='original-cylinder-behavior-static-carrier-facts-v1',method='Static original EXE/dump code and exact fixed SFC path hash indexes. No RPM, indirect process read, native invocation, game resource load, grant, restart or production modification.',sources=sources,native_exe_sha256=native_hash,native_asm=dict(file=asm.name,sha256=hashlib.sha256(asm.read_bytes()).hexdigest()),native_guards=guards,carriers=carriers,serialized_observations=observations,vfs_manifest_checks=manifests,
        retail_index_hits=[x for x in cache_names if'_Retail'in x['object']and x['offset']is not None],
        requested_skill_behavior_ids=[20162021,20182871,20200709,20200714,20200717,20200718,20200861,20200915],requested_buff_behavior_ids=[400624],
        established=[
            'Original EXE object roots are Data.Table.SkillBehavior at54EFBC0 and Data.Table.BuffBehavior at543C0F8. Exact original SFC4 index contains corresponding source XML roots.',
            'Source roots are QSSplitTableBase declarations. They explicitly reference SkillBehavior_Fashion, SkillBehavior_GuaJian and BuffBehaviorWaiZhuang split objects. Exact Cache\\Data\\Table\\... .bin path-hash entries recover the original serialized family carriers.',
            'Native1CA3340 constructs object name plus _Retail, calls6FE7A0, and falls back to original name only if the resulting pointer is null. Its SkillBehavior caller is1CA3F35..1CA3F48; BuffBehavior caller is1CA4FAC..1CA4FC9. Original index contains both flattened _Retail BINs; these large broader tables were not decompressed for this fixed request.',
            'Three bounded original serialized split carriers and both original declaration XMLs are preserved unmodified, with archive offset, compressed length/SHA, decompressed length/SHA and exact path hashes. No2.5GB TableBin full scan occurred.'
        ],
        unknown=[
            'The recovered split carriers start with an explicit one-byte-length class name (stSkillBehaviorTable or BuffBehavior). The following data require an unsupported original serialized-cache decoding step. High measured byte entropy is an observation; encryption algorithm and semantics are not inferred from it.',
            'Fixed original requested IDs do not occur as direct little-endian u32 bytes in these carriers. This is not evidence that the requested definitions are absent: encoded fields have not been parsed.',
            'Per-ID table membership, exact row boundaries and DEFAULT/START/CHANT/Buff event inventories remain unproved. The files are exact original family carriers, not claimed decoded definitions of the nine requested resources.',
            'Existing table_catalog_full contains the XML declaration classes only (stSkillBehaviorTable1,BuffBehavior1) and does not supply a usable per-ID binary resource offset index. Existing plaintext VFS manifests also provide no matching class-name path; their coverage does not establish global resource absence.'
        ],next_static_source='Recover the original serialized-cache reader used after6FE7A0 and its class-specific stSkillBehaviorTable/BuffBehavior deserialization schema, then parse only these retained family BINs. No new game session or resource-loading call is needed to investigate this code statically.')
    out=HERE/'cylinder_static_carrier_facts_20261112_v2.json'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with out.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('\n\n'.join(result['established']+result['unknown'])+'\n\n'+result['next_static_source']+'\n')
    print(json.dumps(dict(file=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),observations=observations),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
