"""同一临时地面请求对照修改前路由与当前路由，不接触正式存档。"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import housing_villa_ground as ground
from housing_furniture import HousingFurniture
from static.mall import test_housing_villa_water as fixtures
from static.mall.test_housing_placement_protocol import request


def observe(handler):
    f=fixtures.VillaWaterTests();f.setUp();root=f.base.root
    try:
        payload=struct.pack('>i',1)+ground.LAND.pack(7,f.land,1)+bytes((3,4,5,5,4,3,2,1))
        packet=request(ground.REQUEST,payload,actor=f.store.actor);before=f.snapshot()
        packets=handler(f.housing,ground.REQUEST,packet);layout=f.owner.state.villa_furniture
        observed=dict(request_sha256=sha256(packet).hexdigest(),route_result='None' if packets is None else 'packets',
            mids=[] if packets is None else [hex(int.from_bytes(p[4:8],'big')) for p in packets],
            error=None if packets is None else ground.decode_reply(packets[0][12:])[0],
            owner_version=layout['version'],ground_saved='ground' in layout,ground=layout.get('ground'),
            saves_unchanged=f.snapshot()==before)
    finally:
        f.doCleanups()
    observed['temporary_directory_removed']=not root.exists()
    return observed


if __name__=='__main__':
    backup=Path(__file__).resolve().parents[2]/'backups/villa_ground_20261201/housing_furniture.py'
    spec=importlib.util.spec_from_file_location('villa_ground_before',backup)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    before=observe(old.HousingFurniture.handle_request);current=observe(HousingFurniture.handle_request)
    if (before['route_result'],before['owner_version'],before['ground_saved'],before['saves_unchanged'])!=('None',7,False,True):
        raise ValueError(('unexpected backed-up ground route',before))
    if (current['error'],current['owner_version'],current['ground'],current['mids'])!=(0,8,[[3,4,5,4,3,2,1]],['0x71c1','0x71c2','0x7303']):
        raise ValueError(('unexpected current ground route',current))
    if before['request_sha256']!=current['request_sha256']:raise ValueError('before/current ground requests differ')
    path=Path(__file__).with_name('villa_ground_reproduction_20261201.json')
    report=dict(schema='villa-ground-reproduction-v1',as_of='2026-12-01',
        scope='same isolated original-format request; not a live-client visual reproduction',
        before=before,current=current,backup=str(backup),backup_sha256=sha256(backup.read_bytes()).hexdigest(),
        producer=dict(path=str(Path(__file__).resolve()),sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
    print(json.dumps(dict(output=str(path),before=before,current=current),ensure_ascii=False))
