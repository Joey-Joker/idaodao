"""同一临时场景分别调用修复前处理器和当前路由，记录公摊绘制差异。"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import housing_villa_grass as grass
import housing_villa_ground as ground
from static.mall.test_housing_villa_public_paint import VillaPublicPaintTests


def reproduce(codec, field):
    source = ROOT/'backups/villa_public_paint_20261202'/('housing_villa_'+field+'.py')
    spec = importlib.util.spec_from_file_location('before_public_'+field, source)
    old = importlib.util.module_from_spec(spec);sys.modules[spec.name] = old;spec.loader.exec_module(old)
    case = VillaPublicPaintTests();case.setUp()
    temporary = case.store.path.parent
    try:
        packet = case.frame(codec)
        before = case.base.snapshot()
        previous = old.handle(case.housing, packet)
        case.assertEqual(codec.decode_reply(previous[0][12:])[0], -1)
        case.assertEqual(case.base.snapshot(), before)
        current = case.submit(codec, packet)
        saved = case.base.saved()
        case.assertIn(field, saved)
        case.assertEqual(case.base.snapshot()[:2], before[:2])
        record = dict(field=field, request_sha256=sha256(packet).hexdigest(),
            before_source_sha256=sha256(source.read_bytes()).hexdigest(),
            before_error=-1, before_world_and_roles_unchanged=True,
            after_error=0, after_version=saved['version'], owner=0,
            after_mids=[hex(int.from_bytes(p[4:8], 'big')) for p in current],
            after_world_only=True, after_saved=saved[field], temporary_store=str(temporary))
    finally:
        case.doCleanups()
    record['temporary_directory_removed'] = not temporary.exists()
    if not record['temporary_directory_removed']:
        raise AssertionError('temporary public paint store was not removed')
    return record


if __name__ == '__main__':
    rows = [reproduce(codec, field) for codec, field in ((grass, 'grass'), (ground, 'ground'))]
    out = Path(__file__).with_name('villa_public_paint_reproduction_20261202.json')
    out.write_text(json.dumps(dict(offline_only=True, game_started=False,
        production_character_saves_modified=False, observations=rows,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(out), observations=len(rows),
                         both_previous_rejected_and_current_succeeded=True), ensure_ascii=False))
