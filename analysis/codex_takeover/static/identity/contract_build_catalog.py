"""Pure original escort/arrest/PVE contract source extraction; no runtime IO."""
from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as E
HERE=Path(__file__).resolve().parent;TABLES=HERE/'resource_tables'

def parse(path):
    b=path.read_bytes();text=b.replace(b'<[NewObj]',b'<NewObj').replace(b'</[NewObj]>',b'</NewObj>')
    return E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',text)),{'file':str(path.relative_to(HERE)),'sha256':hashlib.sha256(b).hexdigest()}

def build():
    out={'schema':'original-escort-arrest-contract-resources-v1','sources':{},'arrest':{}}
    for path in sorted(TABLES.glob('*Arrest*.xml')):
        root,src=parse(path);name=next(e.tag for e in root if e.tag!='GameObj')
        rows=[dict(e.attrib)for e in root.iter()if e.tag in('m_Items','mItems')and any(k in e.attrib for k in('nId','iId','enArrestCfgType'))]
        out['arrest'][name]=rows;out['sources'][name]=src
    path=TABLES/'Data.Table.DartDeliveryConfig_1315218678.xml';root,src=parse(path);out['sources']['DartDeliveryConfig']=src
    out['escort']={'routes':[]}
    for mp in root.iter('mDeliveryMap'):
        if 'mMapId'not in mp.attrib:continue
        for npc in mp.iter('mDeliveryNpc'):
            if 'mNpcId'not in npc.attrib:continue
            for family in('mManorPath','mRaidPath','mMonsterPath','mMultiPath'):
                for path in npc.iter(family):
                    if 'mPathId'not in path.attrib:continue
                    for dart in path.iter('mDartInfo'):
                        if 'mDartId'in dart.attrib:
                            out['escort']['routes'].append({'map_id':int(mp.get('mMapId')),'npc_id':int(npc.get('mNpcId')),
                                'family':family,'path_id':int(path.get('mPathId')),'path_name':path.get('mPathName'),
                                'dart_id':int(dart.get('mDartId')),'original':dict(dart.attrib)})
    path=TABLES/'Data.ClientTable.DartCarPathNodeTable_602535994.xml';root,src=parse(path);out['sources']['DartCarPathNodeTable']=src
    out['escort']['client_path_nodes']=[dict(map_id=int(e.get('mMapID')),path_id=int(e.get('mPathFlockID')),
        positions=[dict(n.attrib)for n in e.iter('mPathPosArray')if'x'in n.attrib])for e in root.iter('mPathFlockArray')if'mPathFlockID'in e.attrib]
    path=TABLES/'Anonymous.DartDeliveryPublishTable_2368253029.xml';root,src=parse(path);out['sources']['DartDeliveryPublishTable']=src
    out['escort']['publish']=[dict(e.attrib)for e in root.iter('Publish')if'ID'in e.attrib]
    path=TABLES/'Anonymous.PveAssassinationTable_2315666301.xml';root,src=parse(path);out['sources']['PveAssassinationTable']=src
    out['assassination']=[dict(original=dict(e.attrib),targets=[dict(t.attrib)for t in e.iter('NpcInfos')if'Instance_id'in t.attrib],
        levels=[dict(n.attrib)for n in e.iter('LevelSegs')if'Min_level'in n.attrib])for e in root.iter('Tasks')if'ID'in e.attrib]
    path=TABLES/'Data.Table.Practice.PracticePlayTable_1073531582.xml';root,src=parse(path);out['sources']['PracticePlayTable']=src
    out['practice']=[dict(e.attrib)for e in root.iter('mPracticePlayRes')if'enumPlayType'in e.attrib]
    (HERE/'contract_catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    path_ids={r['path_id']for r in out['escort']['client_path_nodes']}
    print({'escort_routes':len(out['escort']['routes']),'multi_routes':sum(r['family']=='mMultiPath'for r in out['escort']['routes']),
        'client_path_node_matches':sum(r['path_id']in path_ids for r in out['escort']['routes']),
        'arrest_tables':{k:len(v)for k,v in out['arrest'].items()},'assassination':len(out['assassination'])})
    return out

if __name__=='__main__':build()
