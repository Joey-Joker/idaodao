"""相同底层type2请求对照旧拒绝处理器与当前真实路由，只使用临时存档。"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from housing_furniture import HousingFurniture
import housing_villa_dig_protocol as wire
import housing_villa_voxel_protocol as voxels
from static.mall.test_housing_villa_public_water import VillaPublicWaterTests


def reproduce(before):
    fixture = VillaPublicWaterTests(); fixture.setUp()
    directory = fixture.store.path.parent
    try:
        command = fixture.frame([(fixture.public, ((46, 0, 0, 0),), 2, 0)])
        original = fixture.snapshot()
        if before:
            path = ROOT/'backups/villa_base_voxel_20261202/housing_villa_dig.py'
            spec = importlib.util.spec_from_file_location('villa_previous_dig', path)
            previous = importlib.util.module_from_spec(spec); spec.loader.exec_module(previous)
            packets = previous.handle(fixture.housing, command)
        else:
            packets = HousingFurniture.handle_request(fixture.housing, wire.REQUEST, command)
        error, rows = wire.decode_reply(packets[0][12:])
        saved = fixture.world().get('shared_water', {}).get(str(fixture.public), {})
        cubes = [row for p in packets if int.from_bytes(p[4:8], 'big') == voxels.SYNC
                 for row in voxels.decode_sync(p[12:])[0]]
        observation = dict(before=before, request_sha256=sha256(command).hexdigest(), error=error,
            mids=[hex(int.from_bytes(p[4:8], 'big')) for p in packets], cubes=cubes,
            saved_voxels=saved.get('voxels'), private_role_saves_unchanged=fixture.snapshot()[:2] == original[:2],
            all_state_unchanged=fixture.snapshot() == original, temporary_store=str(directory))
        assert error == (-1 if before else 0)
        assert observation['private_role_saves_unchanged']
        assert (observation['all_state_unchanged'] if before else saved['voxels'] == [[46, 0, 0]])
    finally:
        fixture.doCleanups()
    observation['temporary_directory_removed'] = not directory.exists()
    assert observation['temporary_directory_removed']
    return observation


if __name__ == '__main__':
    observations = [reproduce(True), reproduce(False)]
    assert observations[0]['request_sha256'] == observations[1]['request_sha256']
    output = Path(__file__).with_name('villa_base_voxel_reproduction_20261202.json')
    report = dict(schema='villa-base-voxel-reproduction-v1', observations=observations,
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        scope=dict(offline_only=True, game_started=False, production_saves_modified=False))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
