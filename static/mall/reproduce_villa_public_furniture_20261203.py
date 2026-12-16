"""用同一原协议公摊创建请求比较修复前后；只使用临时角色和世界账本。"""
from hashlib import sha256
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import struct
import sys

from static.mall.test_housing_villa_public_furniture_20261203 import VillaPublicFurnitureTests
import housing_villa_placement as placement

ROOT = Path(__file__).resolve().parents[2]
BEFORE = ROOT/'backups/villa_public_furniture_20261203/1796283326887485100/housing_villa_placement.py'
REPORT = Path(__file__).with_name('villa_public_furniture_reproduction_20261203.json')


def main():
    spec = importlib.util.spec_from_file_location('villa_placement_before_public_furniture', BEFORE)
    previous = importlib.util.module_from_spec(spec);spec.loader.exec_module(previous)
    case = VillaPublicFurnitureTests();case.setUp()
    temporary = case.store.path.parent
    try:
        draft = deepcopy(case.store.state);draft.travel['instance']['id'] = case.home;case.store._commit(draft)
        case.villa.loaded(None);case.villa.poll(case.travel);case.villa.poll(case.travel)
        command = case.frame();snapshot = case.base.snapshot()
        old = previous.edit_land(case.housing, placement.VILLA_CREATE, command)
        old_error, = struct.unpack_from('>i', old[0], 16)
        unchanged = case.base.snapshot() == snapshot
        row, packets = case.create(packet=command)
        error, = struct.unpack_from('>i', packets[0], 16)
        result = dict(schema='villa-public-furniture-reproduction-v1', as_of='2026-12-03',
            request_sha256=sha256(command).hexdigest(), request_bytes=len(command),
            before_source=dict(path=str(BEFORE), sha256=sha256(BEFORE.read_bytes()).hexdigest()),
            after_source=dict(path=placement.__file__, sha256=sha256(Path(placement.__file__).read_bytes()).hexdigest()),
            before=dict(error=old_error, role_and_world_bytes_unchanged=unchanged),
            after=dict(error=error, furniture_remaining=case.store.state.furniture[3021],
                       public_entity=str(row.rid), contributor=str(case.saved()['contributors'][str(row.rid)]),
                       world_version=case.saved()['version']),
            scope=dict(game_started=False, real_mouse_verified=False, gpu_verified=False))
        if not (old_error == placement.VERSION_MISMATCH and unchanged and error == 0
                and result['after']['furniture_remaining'] == 2):
            raise AssertionError(result)
    finally:
        case.doCleanups()
    result['temporary_directory_removed'] = not temporary.exists()
    REPORT.write_bytes((json.dumps(result, ensure_ascii=False, indent=2)+'\n').encode('utf8'))
    if json.loads(REPORT.read_bytes()) != result:
        raise ValueError('public furniture reproduction report readback mismatch')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
