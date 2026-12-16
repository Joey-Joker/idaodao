"""Compare guarded live coefficient rows to original XML before enabling scores."""
from pathlib import Path
import hashlib,json,math,struct,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from native_ratings import field_source

def f32(value):return struct.unpack('<f',struct.pack('<f',float(value)))[0]

def build(snapshot,evidence):
    if snapshot.get('read_only') is not True:raise ValueError('Not a pure rating snapshot')
    original={}
    for kind,table_name in (('zhanli','stUnitAttrZhanliTransTable'),('jianxin','stUnitAttrJianxinTransTable')):
        matches=[t for t in evidence['tables'] if t['name']==table_name and len(t['rows'])==14]
        if len(matches)!=1:raise ValueError('Ambiguous current rating XML')
        original[kind]=matches[0]
    modes={};sources={}
    for kind,mode in (('zhanli','gongli'),('jianxin','zhanli')):
        live=snapshot['tables'][kind];source=original[kind]
        if live['count']!=14 or live['mismatches'] or live['selected_xml_sha256']!=source['sha256']:
            raise ValueError('Current rating rows differ from selected XML')
        rows={str(r['career']):r for r in live['rows']}
        if len(rows)!=14 or set(rows)!=set(map(str,range(14))):raise ValueError('Missing or duplicate rating careers')
        modes[mode]={}
        for xml in source['rows']:
            key=xml['m_nCareer'];row=rows[key];values=row['values'];result={}
            if len(row['raw_words'])!=67:raise ValueError('Rating row size')
            if row['raw_words'][0]!=int(key):raise ValueError('Raw career differs')
            for field,literal in xml.items():
                if not field.endswith('TransRatio'):continue
                value=values.get(field)
                if type(value) not in (int,float) or not math.isfinite(value) or value!=f32(literal):
                    raise ValueError('Rating coefficient differs: '+field)
                field_source(field);result[field]=literal
            if kind=='jianxin':
                value=values.get('m_fGongliTransRatio')
                if type(value) not in (int,float) or not math.isfinite(value) or value<0:
                    raise ValueError('Missing native default Gongli coefficient')
                result['m_fGongliTransRatio']=str(value)
            else:
                # The native inverse mapper reads its +20 slot for key99,
                # but this XML omits the named coefficient. Enable only the
                # observed zero case; never invent a nonzero cross-score rule.
                extra=struct.unpack('<f',struct.pack('<I',row['raw_words'][8]))[0]
                if extra!=0:raise ValueError('Unresolved nonzero ZhanliTrans+20 coefficient')
                result['m_fPrimeJianxinTransRatio']='0'
            modes[mode][key]=result
        sources[mode]={k:source[k] for k in ('name','offset','sha256','file')}
    return dict(schema='tianya-verified-rating-coefficients',version=1,modes=modes,sources=sources,
        policy='offline-source-aware-linear-v1; original weights, local aggregation and truncation; not official total formula')

def main():
    if len(sys.argv)!=2:raise SystemExit('Pass one saved guarded observer events.jsonl')
    path=Path(sys.argv[1]);events=[json.loads(s).get('payload',{}) for s in path.read_text(encoding='utf-8').splitlines()]
    snapshots=[e['snapshot'] for e in events if e.get('kind')=='rating_tables_snapshot']
    if len(snapshots)!=1:raise ValueError('Expected exactly one successful rating table snapshot')
    evidence=json.loads((ROOT/'static/ratings/rating_resources.json').read_text(encoding='utf-8'))
    doc=build(snapshots[0],evidence)
    doc.update(runtime_source=str(path.resolve()),runtime_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    target=ROOT/'static/ratings/verified_coefficients.json'
    target.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'file':str(target),'modes':list(doc['modes']),'careers':14}))

if __name__=='__main__':main()
