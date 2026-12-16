"""仅查根清单声明的外部Buff表，寻找181538/161141的实际引用。"""
import hashlib
import json
import re
import struct

from compression import zstd
from static import story_xueyi_tutorial_buff_resolution as buff
from static.skill_semantics import audit_zhenwu_181538_external_skill_tables as archive

TARGETS = ('181538','161141')
KNOWN_LOGICAL = {'Data.Table.BuffLogical.MenPai.BuffLogicalZW',
                 'Data.Table.BuffLogical.MenPai.BuffLogicalHS','Data.Table.BuffLogical.BuffLogicalGEN'}
KNOWN_BEHAVIOR = {'Data.Table.BuffBehavior.MenPai.BuffBehaviorZW',
                  'Data.Table.BuffBehavior.MenPai.BuffBehaviorHS'}


def references(value,path=()):
    if isinstance(value,dict):
        return [r for k,v in value.items() for r in references(v,path+(k,))]
    if isinstance(value,list):
        return [r for i,v in enumerate(value) for r in references(v,path+(i,))]
    found=re.search(r'(?<!\d)(181538|161141)(?!\d)',str(value))
    return [dict(path=path,value=value)] if found else []


def logical_table(raw,fields,name):
    reader=buff.Reader(raw)
    assert reader.qname()==reader.qname()=='stBuffTable'
    assert reader.number('<H')==1
    count=reader.number('<I');hits=[]
    for ordinal in range(count):
        row=buff.buff_row(reader,fields)
        found=references(row['fields'])
        if found:hits.append(dict(ordinal=ordinal,row=row,references=found))
    assert reader.qname()=='QSSplitTableBase' and reader.number('<H')==1
    assert reader.number('<I')==0
    assert reader.qname()=='GameObj' and reader.number('<H')==2
    tail=dict(name=reader.field('qstring'),flags=reader.number('<I'))
    assert tail['name']==name and reader.pos==len(raw)
    return dict(row_count=count,fully_consumed=True,tail=tail,hits=hits)


def audit():
    fields=buff.schema();tables=[];manifests=[]
    with archive.ARCHIVE.open('rb') as stream:
        entries,index=archive.archive_index(stream)
        for family in ('BuffLogical','BuffBehavior'):
            base='Data.Table.'+family
            manifest,source=archive.member(stream,entries,base,False)
            names=sorted(set(n.decode('ascii') for n in re.findall(rb'RefObj\]?="([^"]+)"',manifest)))
            manifests.append(dict(source=source,names=names))
            for name in names:
                if name in KNOWN_LOGICAL|KNOWN_BEHAVIOR:continue
                path='Cache\\'+name.replace('.','\\')+'.bin'
                key=archive.path_hash(path)
                if key not in entries:
                    tables.append(dict(name=name,indexed=False));continue
                record=dict(name=name,indexed=True,archive_offset=entries[key])
                try:
                    if family=='BuffLogical':
                        stream.seek(entries[key]);size,=struct.unpack('<I',stream.read(4))
                        compressed=stream.read(size)
                        carrier=zstd.ZstdDecompressor().decompress(compressed)
                        raw,proof=buff.unwrap(carrier)
                        record.update(compressed_sha256=buff.sha(compressed),unwrap=proof)
                        record.update(logical_table(raw,fields,name))
                    else:
                        raw,source=archive.member(stream,entries,name,True)
                        record.update(source=source,raw_candidates={n:[m.start() for m in re.finditer(re.escape(struct.pack('<I',int(n))),raw)] for n in TARGETS},
                                      semantics_parsed=False)
                except (ValueError,AssertionError,IndexError,struct.error,UnicodeError) as error:
                    record['error']=f'{type(error).__name__}: {error}'
                tables.append(record)
    return dict(archive=str(archive.ARCHIVE),index_sha256=index,manifests=manifests,tables=tables,
                skipped_already_audited=sorted(KNOWN_LOGICAL|KNOWN_BEHAVIOR),
                logical_semantic_hits=[dict(table=r['name'],hits=r['hits'])for r in tables if r.get('hits')],
                behavior_raw_candidates=[dict(table=r['name'],candidates=r['raw_candidates'])for r in tables if any(r.get('raw_candidates',{}).values())],
                limitations=['仅覆盖原Buff根清单声明的外部表；未重扫已核对的ZW/HS/GEN。',
                             'BuffLogical完整顺序解码并核对尾部；BuffBehavior仅报告原始整数候选，不当作授予证据。',
                             '归档/历史客户端反射的自有解码；未观察当前客户端或原服务端运行。'],
                runtime_observed=False,grants_added=False)


if __name__=='__main__':
    print(json.dumps(audit(),ensure_ascii=False,indent=2))
