"""保留天波府挑战的原始位面、地图脚本和怪物属性。"""
import hashlib,json,mmap,re,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
ROOT=BASE.parents[1]
sys.path.insert(0,str(BASE/'static/dungeons'))
from extract_single_longshoushan import xml

def main():
    tables=json.loads((BASE/'static/dungeons/resource_tables.json').read_text('utf8'))
    planes=[r for table in tables if table['source']['name'].endswith('PlaneTable_TBF') for r in table['rows']]
    result=dict(planes=planes,scripts=[],npcs=[])
    with (ROOT/'analysis/server_build/out/tablebin_decomp.bin').open('rb') as h,mmap.mmap(h.fileno(),0,access=mmap.ACCESS_READ) as data:
        for mid in (750000,754000,758000):
            for m in re.finditer(f'<m_vecMapScripts m_dwMapId="{mid}"'.encode(),data):
                end=data.find(b'</m_vecMapScripts>',m.start(),m.start()+2000000)+len(b'</m_vecMapScripts>')
                raw=bytes(data[m.start():end])
                name=f'map_{mid}_{m.start()}.xml';(HERE/name).write_bytes(raw)
                parsed=xml(raw)
                result['scripts'].append(dict(map=mid,offset=m.start(),file=name,attributes=dict(parsed.attrib),
                    actions=[dict(attributes=dict(e.attrib),params=[dict(c.attrib)for p in e.findall('mParams')for c in p])for e in parsed.iter('mAction')if e.get('mName')]))
        for m in re.finditer(rb'<mNpcProperty (?:[^>"]|"[^"]*")*>',data):
            raw=m[0]
            if not any(k in raw.upper() for k in (b'TIANBO',b'TBF',b'TOWER')):continue
            attrs=dict(xml(raw if raw.endswith(b'/>') else raw[:-1]+b'/>').attrib)
            result['npcs'].append(dict(offset=m.start(),sha256=hashlib.sha256(raw).hexdigest(),attributes=attrs))
    (HERE/'resources.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('scripts',[(s['map'],s['attributes'],len(s['actions']))for s in result['scripts']])
    print('npcs',len(result['npcs']))
    print('sample',[(n['attributes']['dwNpcID'],n['attributes'].get('szName'),n['attributes'].get('nMAX_HP'),n['attributes'].get('szDescription'))for n in result['npcs'][:12]])

if __name__=='__main__':main()
