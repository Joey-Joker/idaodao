"""在一次性副本中记录缺失静态材料；结果不作为冻结来源验收。"""
import argparse,datetime,hashlib,json,os,sys,unittest
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('test_id')
parser.add_argument('output',type=Path)
args=parser.parse_args()
root=Path.cwd().resolve()
manifest=json.loads((root/'validation_snapshot_manifest.json').read_bytes())
assert root==Path(manifest['snapshot_root'])
assert 'material_discovery'in root.name
original=Path(manifest['source_root']).resolve()
assert args.output.resolve().is_relative_to(root)and not args.output.exists()
extensions={'.json','.xml','.bin','.dat','.jsonl','.tsv','.csv','.txt','.md','.lua','.proto'}
copied={};active=False


def observe(event,arguments):
    global active
    if active or event!='open':return
    path,mode,flags=arguments
    if not isinstance(path,(str,bytes)):return
    if isinstance(mode,str)and any(letter in mode for letter in 'wax+'):return
    if flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):return
    target=Path(path.decode()if isinstance(path,bytes)else path).resolve()
    if not target.is_relative_to(root/'static')or target.suffix.casefold()not in extensions or target.exists():return
    relative=target.relative_to(root)
    assert 'description_validation_snapshots_'not in relative.as_posix()
    if relative.as_posix()=='static/dungeons/all_entry_exit_bindings.json':return
    source=original/relative
    active=True
    try:
        raw=source.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        assert hashlib.sha256(source.read_bytes()).hexdigest()==digest
        copied[relative.as_posix()]=digest
        print('DISCOVERED STATIC INPUT '+relative.as_posix(),flush=True)
    finally:active=False


sys.addaudithook(observe)
sys.path[:0]=[str(root),str(root/'static')]
loader=unittest.TestLoader();suite=loader.loadTestsFromName(args.test_id)
assert not loader.errors,loader.errors
assert suite.countTestCases()==1
result=unittest.TextTestRunner(verbosity=2).run(suite)
data=dict(schema='description-fixture-runtime-material-discovery-v1',
    created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    source_paths=sorted(copied),copied_sha256=copied,source_root=str(original),
    disposable_root=str(root),test_id=args.test_id,testsRun=result.testsRun,
    discovery_test_successful=result.wasSuccessful(),
    failures=[dict(test=t.id(),traceback=message)for t,message in result.failures],
    errors=[dict(test=t.id(),traceback=message)for t,message in result.errors],
    frozen_source_validation=False,goal_complete=False,
    policy='Only missing static/ fixed materials were copied from the explicit source root. No production Python or root persistence files are overlaid. This disposable run is not stable-source acceptance.')
args.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
raise SystemExit(0 if result.wasSuccessful()else 1)
