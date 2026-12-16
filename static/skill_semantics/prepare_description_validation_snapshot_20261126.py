"""从明确源码和固定材料清单制作实体副本，不读取角色持久化数据。"""
from pathlib import Path
import argparse,datetime,hashlib,json,sys
from description_validation_sources import source_file

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('label')
parser.add_argument('--extra-manifest',type=Path,action='append',default=[])
parser.add_argument('--base-snapshot',type=Path)
parser.add_argument('--overlay-source',action='append',default=[])
args=parser.parse_args()
assert Path(args.label).name==args.label
output=HERE/'description_validation_snapshots_20261126'/args.label
assert not output.exists(),'必须使用新标签保留旧快照'
base='static/skill_semantics/zhenwu_source_dependency_closure_20261126.json'
extra='static/skill_semantics/description_isolation_fixed_inputs_20261126.json'
binary='static/skill_semantics/description_isolation_binary_inputs_20261126.json'
base_root=None;base_files=set()
if args.base_snapshot:
 base_root=args.base_snapshot.resolve()
 assert args.base_snapshot.parent.resolve()==output.parent.resolve()
 base_manifest=json.loads((base_root/'validation_snapshot_manifest.json').read_bytes())
 assert base_manifest['source_copy_stable']
 base_files=set(base_manifest['files'])
 files=base_files.copy()
else:
 files=set(json.loads((ROOT/base).read_bytes())['files'])
 files.update(json.loads((ROOT/extra).read_bytes())['files'])
 files.update(json.loads((ROOT/binary).read_bytes())['files'])
files.update((base,extra,binary,Path(__file__).relative_to(ROOT).as_posix(),
 'static/skill_semantics/run_description_exact_serial.py',
 'static/skill_semantics/zhenwu_complete_revalidation_plan_20261125.json'))
excluded={'static/dungeons/all_entry_exit_bindings.json'}
for extra_manifest in args.extra_manifest:
 manifest_path=extra_manifest.resolve()
 assert manifest_path.parent==HERE and manifest_path.suffix.casefold()=='.json'
 manifest_name=manifest_path.relative_to(ROOT).as_posix()
 assert source_file(manifest_name)
 extra_data=json.loads(manifest_path.read_bytes())
 files.update(extra_data['source_paths'])
 excluded.update(row['path']for row in extra_data.get('excluded_generated_outputs',[]))
 files.add(manifest_name)
files.difference_update(excluded)
files=sorted(name for name in files if source_file(name))
overlays=set(args.overlay_source)
assert overlays.issubset(files)
for name in files:
 path=Path(name)
 assert not path.is_absolute()and '..'not in path.parts,name

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

sources={name:(base_root/name if name in base_files and name not in overlays else ROOT/name)for name in files}
before={name:digest(sources[name])for name in files}
if base_root:
 assert all(before[name]==base_manifest['copied_sha256'][name]for name in base_files.intersection(files)-overlays),'基底副本来源已变化'
output.mkdir(parents=True)
copied={}
for name in files:
 data=sources[name].read_bytes();copied[name]=hashlib.sha256(data).hexdigest()
 target=output/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
after={name:digest(sources[name])for name in files}
changed=[name for name in files if not before[name]==copied[name]==after[name]]
manifest=dict(schema='description-validation-source-snapshot-v1',
 created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
 source_root=str(ROOT),snapshot_root=str(output),files=files,
 preparer_source_path=str(Path(__file__).resolve()),preparer_source_sha256=digest(Path(__file__)),
 base_snapshot_root=str(base_root)if base_root else None,
 source_locations={name:str(path)for name,path in sources.items()},
 original_root_overlay_sources=sorted(name for name in files if sources[name]==ROOT/name),
 excluded_generated_outputs=sorted(excluded),
 source_sha256_before=before,copied_sha256=copied,source_sha256_after=after,
 changed_during_copy=changed,source_copy_stable=not changed,
 fixture_only=True,behavior_tests_executed=0,
 persistent_data_policy='No role persistent paths are copied or hashed; fixtures construct their own temporary Stores.')
(output/'validation_snapshot_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
print(json.dumps(dict(snapshot_root=str(output),file_count=len(files),changed_during_copy=changed),ensure_ascii=False))
sys.exit(1 if changed else 0)
