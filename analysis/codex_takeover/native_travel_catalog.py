"""Original map-button routes; preserve exact resource IDs and XY."""
import math,re
from pathlib import Path
from functools import lru_cache
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent/'static/dungeons'

def rows(name,key):
    text=(ROOT/name).read_text(encoding='utf-8-sig')
    text=re.sub(r'\s+\[XlsProp\]="[^"]*"','',text)
    out={}
    for item in ET.fromstring(text).iter():
        if key not in item.attrib:continue
        index=int(item.get(key))
        if index in out:raise ValueError('Ambiguous original route ID')
        out[index]=dict(item.attrib)
    return out

@lru_cache(maxsize=1)
def tables():
    from native_map_exploration import catalog
    points=rows('Data.Table.MapTeleportTable_633709620.xml','MapTeleportId')
    points.update({int(key):value for key,value in catalog()['extra_points'].items()})
    return points,rows('Data.Table.TransferTable_91935823.xml','TransferId')

def transfer_location(target):
    # Resource headings exceed2pi (e.g352), while actor native heading is
    # radians. The offline adapter converts original degrees explicitly.
    return dict(map_id=int(target['MapId']),x=int(target['PosX']),y=int(target['PosY']),z=int(target.get('PosZ',0)),
             layer=int(target.get('Layer',0)),direction=math.radians(float(target.get('Direction',0))))

def route(teleport_id):
    points,transfers=tables()
    if type(teleport_id) is not int or teleport_id not in points:raise ValueError('Unknown original map teleport point')
    point=points[teleport_id];target=transfers.get(int(point['TransferId']))
    if target is None:raise ValueError('Original teleport destination missing')
    return dict(teleport_id=teleport_id,transfer_id=int(point['TransferId']),cost=int(point.get('MoneyReq',0)),
                skip_cd_cost=int(point.get('SkipCDMoneyReq',0)),
                location=transfer_location(target),description=target.get('Description',''),source_has_z='PosZ' in target,
                statuses=point.get('szStatus','').split(';'))
