"""Find original city scene/compiler mappings in retained bounded sources."""
from pathlib import Path
import json,re,hashlib
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]

def main():
    tables=json.loads((CORE/'static/dungeons/resource_tables.json').read_text('utf8'));found=[]
    ids={202618,202587,202588,202589,202604,202605,521731,521732,521733,521734,521735,521736,521737,521738,521739,521740,521741,202621,260414,260415,202606,202607,202608,202609}
    mapids=set()
    for table in tables:
        if table['source']['table_class']!='PlaneTable':continue
        for row in table['rows']:
            a=row['attributes']
            if int(a.get('dwPlaneId','0'))in ids:
                found.append(dict(source=table['source'],attributes=a));mapids.add(int(a['dwMapId']))
    transfers=[]
    for table in tables:
        if table['source']['table_class']!='TransferTable':continue
        for row in table['rows']:
            a=row['attributes']
            if int(a.get('MapId','0'))in mapids or int(a.get('TransferId','0'))in(260101,260102):
                transfers.append(dict(source=table['source'],attributes=a))
    config=(CORE/'static/knack/support_data_org_dyn_2363687.bin').read_bytes();compilers=[]
    out=HERE/'city_compilers';out.mkdir(exist_ok=True)
    for m in re.finditer(rb'<mDataFileSetting\b[^>]*>',config):
        if b'ShiJing'not in m[0]:continue
        end=config.find(b'</mDataFileSetting>',m.end())
        if end<0:continue
        raw=config[m.start():end+19];name='compiler_'+str(m.start())+'.xml';(out/name).write_bytes(raw)
        compilers.append(dict(offset=m.start(),head=m[0].decode('utf8'),file=name,sha256=hashlib.sha256(raw).hexdigest()))
    doc=dict(planes=found,transfers=transfers,compilers=compilers,missing_plane_ids=sorted(ids-{int(r['attributes']['dwPlaneId'])for r in found}))
    (HERE/'city_scene_sources.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(doc,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
