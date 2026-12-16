"""从完整原坐骑、马具快照构建的移动属性，不按名称或品级猜值。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json,struct

ROOT=Path(__file__).resolve().parent
PHYSICAL_SHA256='bc505593173f2eaba9deb554628bdb5e658f0de4083de7c86056af1318d5a0f9'


@lru_cache(maxsize=1)
def resources():
    data=json.loads((ROOT/'static/movement/mount_equipment_catalog.json').read_bytes())
    source=ROOT/data['source']['path']
    if data['schema']!='original-mount-equipment-movement-v1'or hashlib.sha256(source.read_bytes()).hexdigest()!=data['source']['sha256']:
        raise ValueError('坐骑原装备资源身份不匹配')
    from serialized_mount_equipment import resources as physical_resources
    for key,row in physical_resources()['movement'].items():
        old=data['items'].get(key)
        if old is not None:
            if any(old[k]!=row[k] for k in ('id','name','positions','categories','conditions','attributes')):
                raise ValueError('原实体坐骑与衣柜移动属性冲突: '+key)
        else:data['items'][key]=row
    from additional_attributes import rows
    for row in data['items'].values():
        for attr in row['attributes']:
            raw=bytes.fromhex(rows()[attr['id']]['raw'])
            if hashlib.sha256(raw).hexdigest()!=attr['raw_sha256']or struct.unpack_from('<ifi',raw,168)!=(attr['speed'],attr['pct'],attr['transition']):
                raise ValueError('坐骑原附加移动属性不匹配')
            if attr['pct']!=0:raise ValueError('坐骑百分比速度来源尚未核验')
    return data
