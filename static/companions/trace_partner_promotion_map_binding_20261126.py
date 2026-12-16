"""核对晋升位面已有MapConfig覆盖及原加载器；不读取运行中客户端。"""
from pathlib import Path
import hashlib
import json
import mmap
import sys

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
ROOT = CORE.parents[1]
sys.path.insert(0, str(CORE / 'static'))
import current_listen_static as native

OUT = HERE / 'partner_promotion_event_sources_20261126'
TARGETS = set(range(517173, 517179))
NORMALS = {10007, 10091, 10031}


def main():
    OUT.mkdir(exist_ok=True)
    captures = []
    for relative in ('static/dungeons/map_config_runtime_20261031_090206.json',
                     'static/dungeons/drop_rules/runtime_20261101_004223_d80a8e/map_config.json'):
        path = CORE / relative
        raw = path.read_bytes()
        source = json.loads(raw)
        mapping = source.get('map_config', source)
        rows = mapping['rows']
        captures.append(dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
            reported_count=mapping['count'], captured_rows=len(rows),
            target_rows=[r for r in rows if r['map_id'] in TARGETS],
            normal_rows=[r for r in rows if r['map_id'] in NORMALS]))
    carrier = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    searches = []
    with carrier.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for term in (b'<MapConfigTable', b'<m_vecMapConfig', b'Data.Table.MapConfig',
                     b'm_strRootDir', b'm_strConfigSubDir', b'planes_517173', b'MapConfigTable'):
            positions = []
            at = 0
            while (at := data.find(term, at)) >= 0:
                positions.append(at)
                at += len(term)
            searches.append(dict(term=term.decode('ascii'), positions=positions))
            if term == b'MapConfigTable':
                for at in positions:
                    start = max(0, at - 64)
                    raw = data[start:at + 4096]
                    name = f'map_config_carrier_context_{at}.bin'
                    (OUT / name).write_bytes(raw)
                    searches[-1].setdefault('contexts', []).append(dict(file=name, offset=start,
                        bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        for mid in sorted(TARGETS | NORMALS):
            term = f'<m_vecMapScripts m_dwMapId="{mid}"'.encode()
            searches.append(dict(term=term.decode(), positions=[] if data.find(term) < 0 else [data.find(term)]))
    ranges = []
    for label, start, end in (('map_config_lookup', 0x256e2c0, 0x256e3d6),
                              ('plane_normal_fallback', 0x256e3e0, 0x256e4a7),
                              ('designer_path_lookup', 0x256ff60, 0x2570026)):
        raw = native.rd(start, end - start)
        if len(raw) != end - start:
            raise ValueError(f'Incomplete retained code span: {label}')
        filename = f'{label}_20261126.bin'
        (OUT / filename).write_bytes(raw)
        ranges.append(dict(label=label, start=hex(start), end=hex(end), bytes=len(raw),
                           sha256=hashlib.sha256(raw).hexdigest(), file=filename))
    if native.rd(0x55f0370, 35).split(b'\0')[0] != rb'Data\Server\%s\%s\DesignerStats.xml':
        raise ValueError('Original DesignerStats path literal differs')
    result = dict(method='原保留代码与历史选取快照；无进程读写、客户端启动或地图切换',
        captures=captures, carrier=dict(path=str(carrier), bytes=carrier.stat().st_size, searches=searches),
        native_ranges=ranges,
        findings=['原DesignerStats加载器0256ffcb按传入map_id直接查询MapConfig，0256ffd5/ffe9消费row+28/+18形成路径。',
                  '另一个0256e3e0消费PlaneTable normal map并允许覆盖；不能用该函数替代DesignerStats的直接MapConfig证据。',
                  '已选取的历史MapConfig行中不含六个晋升位面；reported_count不等于本文件捕获行数。',
                  '载体中的MapConfigTable字面名字只定位二进制上下文，不代表已恢复表定义，也不据此判定加密。'],
        limits=['包内六个DesignerStats精确路径命中继续保持候选状态。',
                '没有六位面的实际MapConfig行或原阶段/完成逻辑，不改生产地图加载、NPC生成或晋升完成条件。',
                '原生字节来自历史capture，PE元数据仅用于读取；不声称与当前运行进程等价。'])
    (OUT / 'map_binding_20261126.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(dict(captures=[dict(reported=r['reported_count'], captured=r['captured_rows'],
                         targets=len(r['target_rows']), normals=len(r['normal_rows'])) for r in captures],
                         carrier_name_positions=searches[6]['positions']), ensure_ascii=False))


if __name__ == '__main__':
    main()
