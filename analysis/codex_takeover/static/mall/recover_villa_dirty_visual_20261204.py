"""回收已结束画面保留轮的隔离夹具，原实机失败报告保持不变。"""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))

from housing_furniture import HousingFurniture
from housing_placement_protocol import VILLA_RECYCLE
import housing_villa_auction as auction
import housing_villa_dig as dig
import housing_villa_dig_protocol as wire
import housing_villa_placement as placement
import housing_villa_scene as scene
import housing_villa_water_state as water_state
from native_purchase_store import PurchaseStore
from role_appearance_store import item_policies, store_path


def main():
    qa = HERE/'villa_dirty_acceptance_20261204/1796374745386635400'
    report = json.loads((qa/'report.json').read_bytes())
    session, = report['sessions']
    assert session['state'] == 'complete' and session['cleanup_errors'] == []
    assert session['token'] == 'd97f291bf33b41e8b636b1d991b1498b'
    actor, partner = report['inventory']['actor'], report['inventory']['partner']
    store = PurchaseStore(store_path(qa, actor), actor, item_policies())
    housing = HousingFurniture(SimpleNamespace(store=store, actor=actor), 'visual-qa-recovery',
                               lambda *args, **kwargs: None, is_sumeru=lambda: False)
    home = 0x7300000000000001
    owners = scene.area_access(store)
    assert set(owners) == {home, 0x7300000000000003, 0x7300000000000021}
    housing.villa.surfaces = dict.fromkeys(owners, 50117.375)
    housing.villa.owners = housing.villa.access = owners.copy()
    housing.villa.ready = (home, 0)
    backup = qa/'poststop_recovery_backup'
    backup.mkdir(exist_ok=True)
    paths = [store.path, store_path(qa, partner), qa/auction.WORLD_FILE, qa/'report.json']
    before = {}
    for path in paths:
        destination = backup/path.name
        if not destination.exists():
            shutil.copyfile(path, destination)
        before[path.name] = sha256(path.read_bytes()).hexdigest()

    def frame(mid, body):
        return struct.pack('>IIQQI', 28+len(body), mid, 1, actor, mid)+body

    recycled = list(placement.entities(store.state.villa_furniture))
    assert not recycled or recycled == [9079256848779968513]
    if recycled:
        body = (struct.pack('>ii', 910, len(recycled))
                +b''.join(struct.pack('>Q', rid) for rid in recycled)+bytes(4)
                +struct.pack('>BQi', 1, home, store.state.villa_furniture['version']))
        packets = placement.edit_land(housing, VILLA_RECYCLE, frame(VILLA_RECYCLE, body))
        assert struct.unpack_from('>ii', packets[0], 12) == (910, 0), packets[0].hex()
    _, layouts = water_state.load(store, auction.world_state(store), owners)
    cleared = []
    for land, layout in layouts.items():
        cells = layout.get('water', {}).get('cells', [])
        if not cells:
            continue
        assert len(cells) <= wire.MAX_CUBES
        body = (struct.pack('>iQiiiBi', 1, land, 0, 911, layout['version'], 0, len(cells))
                +b''.join(struct.pack('>4B', x, y, 0, 0) for x, y, _ in cells)
                +struct.pack('>Hi', 0, 0))
        packets = dig.handle(housing, frame(wire.REQUEST, body))
        assert wire.decode_reply(packets[0][12:])[0] == 0, packets[0].hex()
        cleared.append(dict(land=str(land), cells=len(cells)))
    current = []
    for identity, baseline in ((actor, 'before'), (partner, 'partner_before')):
        fresh = PurchaseStore(store_path(qa, identity), identity, item_policies())
        actual = {str(tid): count for tid, count in fresh.state.furniture.items() if count}
        expected = {tid: count for tid, count in report['inventory'][baseline].items() if count}
        assert actual == expected, (actual, expected)
        assert not placement.entities(fresh.state.villa_furniture)
        current.append(dict(actor=identity, furniture=actual))
    _, layouts = water_state.load(store, auction.world_state(store), owners)
    assert all(not row.get('water') and not row.get('voxels') for row in layouts.values())
    assert sha256((qa/'report.json').read_bytes()).hexdigest() == before['report.json']
    result = dict(schema='villa-dirty-visual-poststop-recovery-v1', qa=str(qa),
                  original_runtime_passed=report['passed'], runtime_result_unchanged=True,
                  recovery='headless production recycle and water edit after session complete',
                  recycled=[str(rid) for rid in recycled], cleared=cleared,
                  inventory_restored=True, actors=current, before=before,
                  after={p.name: sha256(p.read_bytes()).hexdigest() for p in paths})
    destination = qa/'poststop_recovery.json'
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
