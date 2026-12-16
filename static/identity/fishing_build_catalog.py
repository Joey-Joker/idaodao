"""Retain original fishing rows and original DesignerStats area centers.

No area radius, catch probability formula, rod or missing XML defaults are made up.
An area center alone does not qualify a player as inside the original region.
"""
from pathlib import Path
import hashlib,json,os,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent

def parse(path):
    raw=path.read_bytes()
    return ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"',b'',raw)),hashlib.sha256(raw).hexdigest()

def node(e):
    return dict(attributes=dict(e.attrib),children=[dict(tag=c.tag,**node(c)) for c in e])

def main():
    tables={};sources=[]
    for path in sorted((HERE/'resource_tables').glob('*Fish*xml')):
        root,sha=parse(path);name=root.get('ObjName')
        if not name:continue
        tables[name]=node(root)
        sources.append(dict(file=str(path.relative_to(HERE)),sha256=sha,object=name))
    inventory_path=HERE.parent/'world_mobs/source_inventory.json'
    inv=json.loads(inventory_path.read_text(encoding='utf-8'));areas={};area_sources=[]
    for row in inv['rows']:
        if row['name']!='DesignerStats.xml':continue
        path=HERE.parent/'world_mobs'/row['file'];root,sha=parse(path)
        if sha!=row['sha256']:raise ValueError('DesignerStats source changed')
        mids=areas.setdefault(str(row['map_id']),{})
        for e in root.iter():
            if e.get('ObjectType')!='Area':continue
            aid=e.get('ObjectID');entry=dict(e.attrib)
            # Preserve duplicate placements as rows; never silently last-wins.
            mids.setdefault(aid,[]).append(entry)
        area_sources.append(dict(map_id=row['map_id'],file=str(path.relative_to(HERE.parent)),sha256=sha,original_path=row['original_path']))
    lua_source=HERE.parent/'dungeons/event_chain/common_logic/Common_20445633.lua'
    lua_index=HERE.parent/'dungeons/event_chain/common_logic/index.json'
    lua_row=next(r for r in json.loads(lua_index.read_text(encoding='utf-8'))['lua_sources'] if r['file']==lua_source.name)
    lua_raw=lua_source.read_bytes()
    if hashlib.sha256(lua_raw).hexdigest()!=lua_row['sha256']:raise ValueError('Original fishing Lua hash')
    # Parse constant assignments only. Do not execute Lua or infer script defaults.
    lua_text=lua_raw.decode('utf-8');section=lua_text.split('FishingResIdData =',1)[1].split('}',1)[0]
    config={}
    for k,v in re.findall(r'^\s*(\w+)\s*=\s*([^,\r\n]+),?',section,re.M):
        v=v.strip()
        if re.fullmatch(r'-?\d+',v):config[k]=int(v)
        elif re.fullmatch(r'-?\d+\.\d+',v):config[k]=float(v)
        elif v.startswith('"')and v.endswith('"'):config[k]=v[1:-1]
    floats=[dict(item_id=int(a),npc_id=int(b))for a,b in re.findall(r'ItemId\s*=\s*(\d+),\s*NpcId\s*=\s*(\d+)',lua_text)]
    report=dict(schema='original-fishing-resource-catalog',version=1,tables=tables,sources=sources,area_centers=areas,area_sources=area_sources,
                client_config=config,float_npc_by_item=floats,client_config_source=dict(lua_row,path=str(lua_source.relative_to(HERE.parent))),
                inventory_sha256=hashlib.sha256(inventory_path.read_bytes()).hexdigest(),
                limitations=['Centers are original DesignerStats Area placements, not region containment geometry.',
                    'Omitted XML fields remain omitted; no schema default is inferred.',
                    'FishTable and FishBasicTable expose conflicting vitality costs; precedence is not proven.',
                    'Force probability decay, bait consumption and equipped rod requirement need original server consumers.',
                    'FishRace and fish atlas are retained but are separate gameplay scopes.'])
    target=HERE/'fishing_catalog.json';tmp=target.with_suffix('.json.tmp');tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,target)
    print(json.dumps(dict(tables=len(tables),area_maps=len(areas),areas=sum(len(v) for v in areas.values())),ensure_ascii=False))

if __name__=='__main__':main()
