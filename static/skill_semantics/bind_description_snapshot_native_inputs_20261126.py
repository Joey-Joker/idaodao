"""将离线解码器原始字节及其ROOT绑定到明确的冻结副本。"""
import argparse
import ast
import datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
GAME = CORE.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('snapshot', type=Path)
args = parser.parse_args()
snapshot = args.snapshot.resolve(strict=True)
assert snapshot.parent == HERE / 'description_validation_snapshots_20261126'
manifest_path = snapshot / 'validation_snapshot_manifest.json'
manifest = json.loads(manifest_path.read_bytes())
assert Path(manifest['snapshot_root']) == snapshot
assert manifest['source_copy_stable'] and manifest['fixture_only']

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

for name, expected in manifest['copied_sha256'].items():
    assert digest((snapshot / name).read_bytes()) == expected, name
helper = 'static/current_listen_static.py'
helper_path = snapshot / helper
original = helper_path.read_bytes()
old = b'ROOT = Path(__file__).resolve().parents[3]'
new = b"ROOT = Path(__file__).resolve().parents[1] / 'native_fixture_inputs'"
assert original.count(old) == 1 and not manifest.get('source_transformations')
materials = []
for relative in ('analysis/protect/out/client_text_nr2.bin',
                 'analysis/protect/out/client_text_nr2.map.json',
                 'XVersion/WuXia_Client_dx12.exe'):
    source = GAME / relative
    raw = source.read_bytes()
    expected = digest(raw)
    name = 'native_fixture_inputs/' + relative
    target = snapshot / name
    assert not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    assert digest(source.read_bytes()) == digest(target.read_bytes()) == expected
    manifest['files'].append(name)
    for field in ('copied_sha256', 'source_sha256_before', 'source_sha256_after'):
        manifest[field][name] = expected
    manifest['source_locations'][name] = str(source)
    materials.append(dict(path=name, source=str(source), sha256=expected, bytes=len(raw)))
rebound = original.replace(old, new)
ast.parse(rebound)
helper_path.write_bytes(rebound)
manifest['copied_sha256'][helper] = digest(rebound)
manifest['files'].sort()
manifest['source_transformations'] = [dict(
    path=helper, kind='frozen_fixture_native_input_root_relocation',
    base_copied_sha256=digest(original), copied_sha256=digest(rebound),
    old=old.decode(), new=new.decode(),
    reason='Only the read-only decoder ROOT assignment changes; combat implementations are unchanged.')]
manifest['native_decoder_input_materials'] = materials
manifest['fixture_root_relocation_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
manifest['native_input_binder'] = dict(path=str(Path(__file__).resolve()),
                                     sha256=digest(Path(__file__).read_bytes()))
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
print(json.dumps(dict(snapshot=str(snapshot), file_count=len(manifest['files']),
                      source_copy_stable=True, helper=helper), ensure_ascii=False))
