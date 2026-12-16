"""同一临时草皮请求对照修改前路由与当前路由，不接触正式存档。"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_grass as grass
from housing_furniture import HousingFurniture
from static.mall import test_housing_villa_water as fixtures
from static.mall.test_housing_placement_protocol import request


def observe(handler):
    f = fixtures.VillaWaterTests(); f.setUp()
    root = f.base.root
    try:
        payload = struct.pack('>i', 1)+grass.LAND.pack(7, f.land, 1, 1, 1)+bytes((3, 4, 5))
        packet = request(grass.REQUEST, payload, actor=f.store.actor)
        before = f.snapshot()
        packets = handler(f.housing, grass.REQUEST, packet)
        layout = f.owner.state.villa_furniture
        observed = dict(request_sha256=sha256(packet).hexdigest(),
            route_result='None' if packets is None else 'packets',
            mids=[] if packets is None else [hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            error=None if packets is None else grass.decode_reply(packets[0][12:])[0],
            owner_version=layout['version'], grass_saved='grass' in layout,
            density=None if 'grass' not in layout else grass.density(bytes.fromhex(layout['grass']['1']), 4*94+3),
            saves_unchanged=f.snapshot() == before)
    finally:
        f.doCleanups()
    observed['temporary_directory_removed'] = not root.exists()
    return observed


if __name__ == '__main__':
    backup = Path(__file__).resolve().parents[2]/'backups/villa_grass_20261201/housing_furniture.py'
    spec = importlib.util.spec_from_file_location('villa_grass_before', backup)
    old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    before = observe(old.HousingFurniture.handle_request)
    current = observe(HousingFurniture.handle_request)
    if (before['route_result'], before['owner_version'], before['grass_saved'], before['saves_unchanged']) != ('None', 7, False, True):
        raise ValueError(('unexpected backed-up grass route', before))
    if (current['error'], current['owner_version'], current['density'], current['mids']) != (0, 8, 5, ['0x71bd', '0x71be', '0x7303']):
        raise ValueError(('unexpected current grass route', current))
    if before['request_sha256'] != current['request_sha256']:
        raise ValueError('before and current grass requests differ')
    path = Path(__file__).with_name('villa_grass_reproduction_20261201.json')
    report = dict(schema='villa-grass-reproduction-v1', as_of='2026-12-01',
        scope='same isolated original-format request; not a live-client visual reproduction',
        before=before, current=current, backup=str(backup), backup_sha256=sha256(backup.read_bytes()).hexdigest(),
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(path), before=before, current=current), ensure_ascii=False))
