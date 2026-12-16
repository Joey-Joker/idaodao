from pathlib import Path
import json,struct,decimal
P=Path(__file__).resolve().parent
tables=json.loads((P/'resource_tables.json').read_text(encoding='utf-8'))
channel=next(t for t in tables if t['source']['name'].endswith('AcupointChannelTable'))
xml={(int(r['attributes']['m_nChannelID']),int(r['attributes']['m_nPosID'])):r['attributes'] for r in channel['rows'] if 'm_nChannelID' in r['attributes']}
runtime=json.loads((P/'runtime_topology.json').read_text(encoding='utf-8'))
errors=[];deleted=[]
for row in runtime:
    key=row['channel'],row['position'];data=bytes.fromhex(row['raw']);original=xml[key]
    if original.get('m_bDeleted')=='true':deleted.append(list(key))
    for field,offset in (('m_nChannelID',0),('m_nPosID',4),('m_nAcupointGroup',8),('m_nMistID',12)):
        if int(original[field])!=struct.unpack_from('<i',data,offset)[0]:errors.append((key,field))
assert not errors
global_xml={key for key in xml if key[0]<=255}
assert global_xml=={(r['channel'],r['position']) for r in runtime}
gem=next(t for t in tables if t['source']['name'].endswith('AcupointGemTable'))
gx={int(r['attributes']['m_nAcupointID']):r['attributes'] for r in gem['rows'] if 'm_nAcupointID' in r['attributes']}
gr={r['id']:bytes.fromhex(r['raw']) for r in json.loads((P/'runtime_gems.json').read_text(encoding='utf-8'))}
assert len(gr)==4189 and set(gr)==set(gx)
offsets=json.loads((P/'runtime_crosscheck.json').read_text(encoding='utf-8'))['offsets'];checked={};ge=[]
for field,offset in offsets.items():
    count=0
    for rid,data in gr.items():
        if field not in gx[rid]:continue
        n=decimal.Decimal(gx[rid][field]);fmt='<f' if field.startswith('m_f') else '<i'
        expected=struct.pack(fmt,float(n) if fmt=='<f' else int(n))
        if data[offset:offset+4]!=expected:ge.append((rid,field,offset))
        count+=1
    checked[field]=dict(offset=offset,rows=count)
assert not ge,ge[:5]
out=dict(source='static/cultivation/runtime_20261030_233919/events.jsonl',
         topology=dict(rows=len(runtime),matching_fields=4,editor_deleted_present=deleted,mismatches=errors),
         gems=dict(rows=4189,stride=472,fields=checked,mismatches=ge))
(P/'live_topology_gem_crosscheck.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(dict(topology_rows=len(runtime),editor_deleted_present=len(deleted),gem_rows=len(gr),gem_fields=len(checked),mismatches=len(errors)+len(ge)))
