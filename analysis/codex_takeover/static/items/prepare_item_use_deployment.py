"""Preserve current sources and actual saves before a coordinated normal restart."""
from pathlib import Path
import datetime,hashlib,json,shutil,uuid

ROOT=Path(__file__).resolve().parents[2]
stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
DEST=ROOT/'deployment_backups'/('item_use_and_bags_'+stamp+'_'+uuid.uuid4().hex[:8])
DEST.mkdir(parents=True,exist_ok=False)
files=set(ROOT.glob('*.py'))|set(ROOT.glob('*.js'))|set(ROOT.glob('*.txt'))
files|=set(ROOT.glob('role_inventory_*.json'))|set(ROOT.glob('role_inventory_*.mall.json'))
files|=set(ROOT.glob('offline_inventory*.json'))|set(ROOT.glob('offline_roles.json'))
files|=set(ROOT.glob('role_skillbar_*.json'))
for name in ('static/gifts/fixed_gift_catalog.json','static/gifts/offline_equal_catalog.json',
 'static/gifts/select_gift_catalog.json','static/gifts/guaranteed_gift_catalog.json',
 'static/items/bag_expansion_catalog.json','static/items/bag_expansion_regression_final.json'):
    files.add(ROOT/name)
manifest=[]
for source in sorted(files):
    if not source.is_file():continue
    rel=source.relative_to(ROOT);destination=DEST/rel;destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(source,destination)
    raw=destination.read_bytes()
    manifest.append(dict(path=str(rel),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
(DEST/'manifest.json').write_text(json.dumps(dict(created=stamp,source=str(ROOT),files=manifest,
    purpose='Pre-restart current source and save snapshot; not pre-edit versions. No original files altered.'),
    ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(dict(path=str(DEST),files=len(manifest)),ensure_ascii=False))
