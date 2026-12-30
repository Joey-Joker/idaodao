"""同一临时共建地块加载流程，对照修复前后原客户端权限判定。"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_scene as current
from static.mall import test_housing_villa_scene as fixtures
from static.mall.inspect_villa_edit_access_20261202 import decode_rows, permission_probe


def observe(scene_type):
    f = fixtures.VillaSceneTests()
    f.setUp()
    root = f.root
    try:
        view = scene_type(f.housing)
        before = f.store.path.read_bytes(), f.owner_store.path.read_bytes()
        if view.poll(f.travel) != []:
            raise ValueError('terrain request should wait for result')
        packets = view.poll(f.travel)
        access = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x7304]
        allowed = []
        for p in access:
            status, consumed, rows = decode_rows(p[12:])
            if (status, consumed) != (0, len(p)-12):
                raise ValueError('access snapshot did not decode completely')
            allowed = [row[0] for row in rows]
        native = permission_probe(f.land, f.owner, f.actor, allowed)
        observed = dict(actor=f.actor, land=f.land, owner=f.owner,
            mids=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            permission_frames=len(access), allowed=allowed,
            original_native_gate_permitted=native['permitted'],
            both_role_saves_unchanged=before == (f.store.path.read_bytes(), f.owner_store.path.read_bytes()))
    finally:
        f.doCleanups()
    observed['temporary_directory_removed'] = not root.exists()
    return observed


if __name__ == '__main__':
    backup = Path(__file__).resolve().parents[2]/'backups/villa_edit_access_20261202/housing_villa_scene.py'
    spec = importlib.util.spec_from_file_location('villa_edit_access_before', backup)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    before, after = observe(old.VillaScene), observe(current.VillaScene)
    if before['permission_frames'] != 0 or before['original_native_gate_permitted']:
        raise ValueError(('unexpected old permission flow', before))
    if after['permission_frames'] != 1 or not after['original_native_gate_permitted']:
        raise ValueError(('unexpected repaired permission flow', after))
    if any(not r['both_role_saves_unchanged'] or not r['temporary_directory_removed'] for r in (before, after)):
        raise ValueError('temporary-only read flow changed role saves or cleanup failed')
    report = dict(schema='villa-edit-access-reproduction-v1', as_of='2026-12-02', before=before, current=after,
        scope='offline original-byte permission gate; no live UI rendering or game launched',
        backup=str(backup), backup_sha256=sha256(backup.read_bytes()).hexdigest(),
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output = Path(__file__).with_name('villa_edit_access_reproduction_20261202.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(output), before=before, current=after), ensure_ascii=False))
