"""Offline-only reproducible original single treasure table extraction."""
from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
FILES={
 'config':'Data.Table.TreasureTable.TreasureCfgTable_2275163914.xml',
 'regions':'Data.Table.TreasureTable.TreasureRegionCfgTable_177536640.xml',
 'spawns':'Data.Table.TreasureTable.TreasureSpawnCfgTable_1142515721.xml',
 'rewards':'Data.Table.TreasureRewardTable_1504799840.xml',
 'practice':'Data.Table.Practice.PracticePlayTable_1073531582.xml'}

def build():
    out={'schema':'original-single-treasure-catalog-v1','sources':{}}
    for key,name in FILES.items():
        p=HERE/'resource_tables'/name;b=p.read_bytes()
        root=ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"',b'',b))
        row_tag='mPracticePlayRes'if key=='practice'else'm_Items'
        rows=[dict(e.attrib)for e in root.iter()if e.tag==row_tag and len(e.attrib)>2]
        out[key]=rows
        out['sources'][key]={'file':str(p.relative_to(HERE)),'sha256':hashlib.sha256(b).hexdigest(),'rows':len(rows)}
    snap=HERE/'activity_resources_20261101_080013.json';b=snap.read_bytes();s=json.loads(b)['snapshot']
    out['runtime_source']={'file':snap.name,'sha256':hashlib.sha256(b).hexdigest()}
    out['runtime_drop_missing']=s['treasure']['drop_groups']['missing_ids']
    out['runtime_drop_total']=s['treasure']['drop_groups']['total_count']
    out['runtime_npcs']=s['treasure']['npc_templates']['rows']
    tools=HERE.parent/'mall/item_catalog.json';b=tools.read_bytes();items=json.loads(b)['items']
    out['tools']={k:items[k]for k in out['config'][0]['wabao_item_ids'].split(';')if k}
    out['sources']['tools']={'file':'../mall/item_catalog.json','sha256':hashlib.sha256(b).hexdigest()}
    out['policies']={'rewards':'Exact full original row/weights. Never renormalize missing branches.',
        'point_generation':'Original AreaCfg union; placement and navigation are a separate local policy.',
        'missing_drops':'No substituted item grants. Resolve original drop ID/symbol before commit.'}
    path=HERE/'treasure_catalog.json';path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print({k:len(out[k])for k in FILES})
    return out

if __name__=='__main__':build()
