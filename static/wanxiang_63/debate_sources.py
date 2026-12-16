"""精确提取18772原表、指定SFC路径及已知Common帧；不访问玩家存档。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

from compression import zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TABLE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
CACHE = ROOT.parents[1] / 'Cache/otherbin.sfc'
COMMON = ROOT.parents[1] / 'SFC/Common.sfc'


def xml(raw):
    return ET.fromstring(raw.replace('[XlsProp]', 'XlsProp'))


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.upper().encode('ascii'):
        value = (value * 0x43 + byte) & ((1 << 64) - 1)
    return value


def row(source, pattern):
    match = re.search(pattern, source)
    if match is None:
        raise ValueError(f'原表缺少 {pattern!r}')
    start = match.start()
    end = source.find(b'>', start) + 1
    tag = re.match(rb'<(\w+)', source[start:end])[1]
    if source[end - 2:end] != b'/>':
        end = source.find(b'</' + tag + b'>', end) + len(tag) + 3
    raw = source[start:end]
    node = xml(raw.decode('utf8'))
    return dict(offset=start, length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                xml=raw.decode('utf8'), attributes=node.attrib,
                children=[dict(tag=c.tag, attributes=c.attrib) for c in node.iter() if c is not node])


def frame(archive, offset, path=None):
    archive.seek(offset)
    size, = struct.unpack('<I', archive.read(4))
    raw = zstd.decompress(archive.read(size))
    result = dict(archive_offset=offset, frame=offset + 4, compressed_length=size,
                  length=len(raw), sha256=hashlib.sha256(raw).hexdigest(), xml=raw.decode('utf8'))
    if path:
        result.update(original_path=path, path_hash=f'{path_hash(path):016x}')
    return result


def main():
    resources = {}
    with CACHE.open('rb') as archive:
        magic, version, count = struct.unpack('<III', archive.read(12))
        assert (magic, version) == (0x1a434653, 4)
        index = dict(struct.iter_unpack('<QI', archive.read(count * 12)))
        for name in ('DesignerStats', 'MonsterPointConfig', 'AreaCfg', 'SeqPathPoint'):
            path = chr(92).join(('Data', 'Server', 'level_012KF', 'planes_521743', name + '.xml'))
            resources[name] = frame(archive, index[path_hash(path)], path)
        path = chr(92).join(('Data', 'Server', 'level_012KF', '012KF_001', 'MonsterPointConfig.xml'))
        # 公共配置只保留5762一行，并保留容器摘要以便按帧重新验证。
        public = frame(archive, index[path_hash(path)], path)
        public_node = next(p for p in xml(public['xml']).iter('PointCfg') if p.get('InstanceID') == '5762')
        resources['public_placement'] = dict(archive_offset=public['archive_offset'], frame=public['frame'],
            sha256=public['sha256'], original_path=path, attributes=public_node.attrib,
            xml=ET.tostring(public_node, encoding='unicode'))
    with COMMON.open('rb') as archive:
        resources['common'] = frame(archive, 169762346)
    common_path = HERE / 'debate_common_169762350.lua'
    common_path.write_text(resources['common']['xml'], encoding='utf8', newline='')
    points = [p.attrib for p in xml(resources['MonsterPointConfig']['xml']).iter('PointCfg') if p.get('TypeId')]
    with TABLE.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as source:
        patterns = dict(plane=rb'<m_Planes dwPlaneId="521743"',
                        transfer=rb'<m_Items TransferId="521743"',
                        event=rb'<m_Items EventID="18772"',
                        enter_check=rb'<m_Items ID="19249" IDName="INSTANCE_19249"',
                        parent_quest=rb'<mQuests dwQuestID="9901"',
                        entry_event_group=rb'<m_NPCFunctionVector iId="515">')
        for name, pattern in patterns.items():
            resources[name] = row(source, pattern)
        npcs = {tid: row(source, f'<mNpcProperty dwNpcID="{tid}"'.encode())
                for tid in sorted({p['TypeId'] for p in points} | {'10140643'})}
        menu = row(source, rb'<m_NPCFunctionVector iId="1014064300" iEntryID="10140643"')
    areas = {}
    for p in xml(resources['AreaCfg']['xml']).iter('m_vecArea'):
        if p.get('InstanceID'):
            a = p.attrib
            areas[a['InstanceID']] = dict(shape=a['AreaType'], x=int(a['PosX']), y=int(a['PosY']),
                z=int(a['PosZ']), radius=int(a['LRange']), layer=int(a['AlignedLayer']))
    tracks = {}
    for p in xml(resources['SeqPathPoint']['xml']).iter('m_vecPoint'):
        if p.get('FlockID'):
            a = p.attrib
            tracks.setdefault(a['FlockID'], []).append([int(a['PosX']), int(a['PosY']), int(a['PosZ']),
                int(a['AlignedLayer']), int(a['WalkSpeed']), float(a['StayTime']), False])
    scene_npcs = dict(npcs=[dict(instance_id=int(p['InstanceID']), template_id=int(p['TypeId']),
        position={k: int(p['Pos' + k.upper()]) for k in ('x', 'y', 'z')},
        layer=int(p['AlignedLayer']), direction=int(p['Direction']), fixed_height=True) for p in points],
        definitions={tid: dict(id=int(tid), name=npcs[tid]['attributes']['szName'], type=1,
            level=int(npcs[tid]['attributes']['nLevel']), avatar_id=int(npcs[tid]['attributes']['iAvatarID']),
            selectable=1) for tid in {p['TypeId'] for p in points}})
    p = public_node.attrib
    attrs = npcs['10140643']['attributes']
    guide = dict(instance=5762, target=10140643, name=attrs['szName'], level=int(attrs['nLevel']),
        avatar=int(attrs['iAvatarID']), x=int(p['PosX']), y=int(p['PosY']), z=int(p['PosZ']),
        layer=int(p['AlignedLayer']), direction=int(p['Direction']))
    stage = dict(name='天下论道', chapter=900990, map_id=10012, children=[],
        targets=[dict(index=3, kind='QRT_COMPLETE_EVENT', target=18772, second=0, instance=5762)],
        scene_map=521743, scene_done=6, scene_npcs=scene_npcs, areas=areas, tracks=tracks,
        battle_waves=[], guide=guide)
    data = dict(quest=17258, parent=9901, event=18772, map=521743,
        source=dict(table=TABLE.as_posix(), cache=CACHE.as_posix(), common_archive=COMMON.as_posix(),
            common=common_path.relative_to(ROOT).as_posix()),
        resources=resources, npcs=npcs, menus=[menu], stage=stage, combat=[],
        entry=dict(function=1014064300, event_group=515, type=3, plane=521743,
            basis='原NpcFuncEventGroupTable iType=3携带位面ID，无TransferId；离线以公共5762原坐标进入并保留母图返回点。',
            transfer_conflict='原TransferId521743位于219812/238891/31478，与18772原场景布点不符，保留证据但不作为本入口落点。'),
        scheduling=dict(basis='原Common三段面板、逐句原时长与SeqPathPoint90004；各段内的相机/移动锚点为离线顺序还原。',
            checkpoints='0到二楼；1自言；2会客区域；3见礼；4落座区域；5最终论道；6完成。',
            reentry='演出未结束仅保留当前段，重进从该段首句重播；最终末句时长和相机清理发出后才到6。',
            layers='保留原5号皇帝第1层及90004路径1→2层，落座后换原26号第2层皇帝。',
            limitations=['未还原原服务器事件图的分支/精确相机锚点；实现使用原面板目标和离线串行顺序。',
                '公共入口iType3的原客户端内部位面落点算法未动态观测；本地使用原5762布点，未使用冲突TransferTable。']))
    (HERE / 'debate_scene.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(map=521743, quest=17258, event=18772, entry_function=1014064300,
                         npcs=len(points), areas=areas), ensure_ascii=False))


if __name__ == '__main__':
    main()
