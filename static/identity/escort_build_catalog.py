"""Join24 ordinary escort configs to original explicitly numbered path points."""
from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as E
HERE=Path(__file__).resolve().parent

def main():
    old=HERE/'contract_catalog.json';data=json.loads(old.read_text('utf8'))
    source=HERE/'escort_path_sources.json';sources=json.loads(source.read_text('utf8'))
    maps={};selected=[r for r in data['escort']['routes']if r['family']=='mMultiPath']
    for row in sources['rows']:
        b=(HERE/row['file']).read_bytes()
        if hashlib.sha256(b).hexdigest()!=row['sha256']:raise ValueError('Original escort path source changed')
        root=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',b));mp=maps.setdefault(row['map_id'],{})
        key='points'if root.tag=='SeqPathPointTable'else'flocks'
        tag='m_vecPoint'if key=='points'else'm_vecFlock';field='FlockID'if key=='points'else'ID'
        mp[key]=[dict(e.attrib)for e in root.iter(tag)if field in e.attrib]
    routes=[]
    for route in selected:
        mid,pid=route['map_id'],route['path_id'];mp=maps[mid]
        flocks=[r for r in mp['flocks']if int(r['ID'])==pid]
        if len(flocks)!=1:raise ValueError('Original escort path flock ambiguity')
        points=[r for r in mp['points']if int(r['FlockID'])==pid]
        points.sort(key=lambda r:int(r['Number']))
        indices=[int(p['Number'])for p in points]
        if indices!=list(range(1,len(points)+1))or any(int(p['PathIndex'])!=int(p['Number'])for p in points):
            raise ValueError('Original escort Number/PathIndex not an exact1..N agreement')
        if any(p['MoveType']!='PATHPOINT_WALK'or p['TemplateFlockID']!='0'or p['TemplateOffsetX']!='0'or p['TemplateOffsetY']!='0'for p in points):
            raise ValueError('Unresolved original escort path movement/template')
        r=dict(route,key=':'.join(str(route[k])for k in('map_id','npc_id','path_id','dart_id')),
            original_flock=flocks[0],points=points,
            order_evidence='Original Number and PathIndex agree, unique and complete1..N; XML and client drawing arrays are not order authorities.')
        routes.append(r)
    out=dict(schema='original-ordinary-escort-path-catalog-v1',sources={'contract_catalog':{'file':old.name,'sha256':hashlib.sha256(old.read_bytes()).hexdigest()},
        'path_sources':{'file':source.name,'sha256':hashlib.sha256(source.read_bytes()).hexdigest()},'original_path_files':sources['rows']},routes=routes,
        policies={'ordering':'Only explicit equal Number/PathIndex1..N; never nearest-neighbor or XML order.',
                  'speed':'Original ordinary pointsWalkSpeed0, so default actor speed must be separately restored or explicitly local;0 is not a speed to divide by.',
                  'rewards':'Original per-cargo/base/leader component composition not established here; raw resource fields retained, no automatic money grants.'})
    (HERE/'escort_catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print({'routes':len(routes),'paths':len({(r['map_id'],r['path_id'])for r in routes}),
        'unique_points':sum(len(next(v for v in routes if(v['map_id'],v['path_id'])==k)['points'])for k in{(r['map_id'],r['path_id'])for r in routes})})
if __name__=='__main__':main()
