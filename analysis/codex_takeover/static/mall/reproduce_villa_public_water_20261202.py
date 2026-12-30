"""同一公摊水体请求对照旧私地处理器与当前世界/角色共同事务。"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_dig as current
from static.mall.test_housing_villa_public_water import VillaPublicWaterTests
import housing_villa_dig_protocol as wire


def observe(handler):
    f = VillaPublicWaterTests();f.setUp();root = f.store.path.parent
    try:
        packet = f.frame();before = f.snapshot()
        packets = handler(f.housing, packet)
        error, rows = wire.decode_reply(packets[0][12:])
        saved = f.world().get('shared_water', {}).get(str(f.public))
        result = dict(request_sha256=sha256(packet).hexdigest(), error=error,
            mids=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            reply_versions=[[r.land, r.version] for r in rows], world_saved=saved is not None,
            cells=None if saved is None else saved['water']['cells'],
            both_role_saves_unchanged=before[:2] == f.snapshot()[:2],
            world_changed=before[2] != f.snapshot()[2])
    finally:
        f.doCleanups()
    result['temporary_directory_removed'] = not root.exists()
    return result


if __name__ == '__main__':
    backup = Path(__file__).resolve().parents[2]/'backups/villa_public_water_20261202/housing_villa_dig.py'
    spec = importlib.util.spec_from_file_location('villa_public_water_before', backup)
    old = importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    before, after = observe(old.handle), observe(current.handle)
    if (before['error'], before['world_saved'], before['world_changed']) != (-1, False, False):
        raise ValueError(('unexpected old public-water behavior', before))
    if (after['error'], after['world_saved'], after['world_changed'], after['cells']) != (0, True, True, [[3, 0, 1]]):
        raise ValueError(('unexpected current public-water behavior', after))
    if before['request_sha256'] != after['request_sha256']:
        raise ValueError('before/current requests differ')
    if any(not r['temporary_directory_removed'] or not r['both_role_saves_unchanged'] for r in (before, after)):
        raise ValueError('temporary-only public-water isolation failed')
    report = dict(schema='villa-public-water-reproduction-v1', as_of='2026-12-02', before=before, current=after,
        scope='same original-format request in isolated stores; current scene fixture used for both handlers, not a historical UI reproduction',
        backup=str(backup), backup_sha256=sha256(backup.read_bytes()).hexdigest(),
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output = Path(__file__).with_name('villa_public_water_reproduction_20261202.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(output), before=before, current=after), ensure_ascii=False))
