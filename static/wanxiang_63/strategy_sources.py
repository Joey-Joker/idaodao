"""按原表范围和原 SFC 路径提取月下定策，不访问运行中角色。"""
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
TABLE = ROOT.parent/'server_build/out/tablebin_decomp.bin'
CACHE = ROOT.parents[1]/'Cache/otherbin.sfc'
COMMON = ROOT/'static/dungeons/event_chain/common_logic/Common_169719428.lua'


def parse(text):
    return ET.fromstring(text.replace('[XlsProp]', 'XlsProp'))


def row(source, start):
    assert start >= 0, '原表目标行缺失'
    end = source.find(b'>', start)+1
    tag = re.match(rb'<(\w+)', source[start:end])[1]
    if source[end-2:end] != b'/>':
        end = source.find(b'</'+tag+b'>', end)+len(tag)+3
    raw = source[start:end]
    node = parse(raw.decode('utf8'))
    return dict(offset=start, length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                xml=raw.decode('utf8'), attributes=node.attrib,
                children=[dict(tag=c.tag, attributes=c.attrib) for c in node.iter() if c is not node])


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.upper().encode('ascii'):
        value = (value*0x43+byte) & ((1 << 64)-1)
    return value


def frame(archive, offset, path=None):
    archive.seek(offset)
    size, = struct.unpack('<I', archive.read(4))
    raw = zstd.decompress(archive.read(size))
    return dict(archive_offset=offset, frame=offset+4, compressed_length=size, length=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(), xml=raw.decode('utf8'), original_path=path)


def area(a):
    assert a['AreaType'] == 'AREA_SHAPE_CIRCLE'
    return dict(shape=a['AreaType'], x=int(a['PosX']), y=int(a['PosY']), z=int(a['PosZ']),
                radius=float(a['LRange']), layer=int(a['AlignedLayer']))


def main():
    resources = {}
    with CACHE.open('rb') as archive:
        magic, version, count = struct.unpack('<III', archive.read(12))
        assert (magic, version) == (0x1a434653, 4)
        index = dict(struct.iter_unpack('<QI', archive.read(count*12)))
        for name in ('DesignerStats', 'MonsterPointConfig', 'AreaCfg', 'SeqPathPoint'):
            original = chr(92).join(('Data', 'Server', 'level_026wx', 'planes_521742', name+'.xml'))
            resources[name] = frame(archive, index[path_hash(original)], original)
        resources['public_AreaCfg'] = frame(archive, 300502786)
    # 保留既有导出的身份，并逐字核对原 Common 包的同一帧。
    with (ROOT.parents[1]/'SFC/Common.sfc').open('rb') as archive:
        resources['Common'] = frame(archive, 169719424)
    assert resources['Common']['xml'].encode() == COMMON.read_bytes()
    (HERE/'strategy_common_169719428.lua').write_bytes(COMMON.read_bytes())
    points = [p.attrib for p in parse(resources['MonsterPointConfig']['xml']).iter('PointCfg') if p.get('TypeId')]
    public, = [a.attrib for a in parse(resources['public_AreaCfg']['xml']).iter() if a.get('InstanceID') == '300046']
    npcs, menus = {}, []
    with TABLE.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as source:
        for name, needle, bounds in (
            ('event', b'<m_Items EventID="18771"', (4000000, 6000000)),
            ('plane', b'<m_Planes dwPlaneId="521742"', (1090000000, 1110000000)),
            ('transfer', b'<m_Items TransferId="521742"', (90000000, 95000000))):
            resources[name] = row(source, source.find(needle, *bounds))
        needed = {p['TypeId'] for p in points}
        npc_pattern = re.compile(rb'<mNpcProperty dwNpcID="(101406(?:33|34|35|36|37|38|40))"')
        # 同ID早期表块缺少10140640且唐青枫外观不同；使用七人齐全的同一后期表块。
        for match in npc_pattern.finditer(source, 1338310000, 1338340000):
            tid = match[1].decode()
            assert tid not in npcs, f'重复原NPC定义 {tid}'
            npcs[tid] = row(source, match.start())
            if npcs.keys() == needed:
                break
        assert npcs.keys() == needed, f'原表缺少NPC {needed-npcs.keys()}'
        pattern = re.compile(rb'<m_NPCFunctionVector iId="101406(?:33|34|35|36|37|38|40)[0-9]*"')
        for start, end in ((65000000, 69000000), (1885400000, 1885600000)):
            menus.extend(row(source, match.start()) for match in pattern.finditer(source, start, end))
    audit = json.loads((ROOT/'static/story_terminal_source_audit.json').read_text('utf8'))
    # 父任务已经有完整原表证据；不为已导出的9901重新扫描整表。
    resources['quest_audit'] = dict(path='static/story_terminal_source_audit.json',
                                   section='minimum_next', child=17256, parent=9901, request_index=1)
    assert audit['minimum_next']['original_requests'][1]['dwGoalParam1'] == '18771'
    assert resources['plane']['attributes']['dwRegionId'] == public['AreaID'] == '80041'
    scene_npcs = dict(npcs=[], definitions={})
    for p in points:
        tid = p['TypeId']
        a = npcs[tid]['attributes']
        scene_npcs['npcs'].append(dict(instance_id=int(p['InstanceID']), template_id=int(tid),
            position={k:int(p['Pos'+k.upper()]) for k in ('x', 'y', 'z')},
            layer=int(p['AlignedLayer']), direction=int(p['Direction']), fixed_height=True))
        scene_npcs['definitions'][tid] = dict(id=int(tid), name=a['szName'], level=int(a['nLevel']),
            avatar_id=int(a['iAvatarID']), type=1, selectable=1, nature=int(a['dwAttitude']))
    areas = {a.get('InstanceID'):area(a.attrib) for a in parse(resources['AreaCfg']['xml']).iter() if a.get('InstanceID')}
    tracks = {}
    for p in parse(resources['SeqPathPoint']['xml']).iter('m_vecPoint'):
        if not p.get('FlockID'):
            continue
        tracks.setdefault(p.get('FlockID'), []).append([int(p.get('PosX')), int(p.get('PosY')),
            int(p.get('PosZ')), int(p.get('AlignedLayer')), int(p.get('WalkSpeed')),
            float(p.get('StayTime')), p.get('MoveType') == 'PATHPOINT_JUMP'])
    stage = dict(name='月下定策', chapter=900990, map_id=10097, children=[],
        targets=[dict(index=1, kind='QRT_COMPLETE_EVENT', target=18771, second=0, instance=300046)],
        scene_map=521742, scene_done=13, entry_region=area(public),
        scene_npcs=scene_npcs, areas=areas, tracks=tracks, battle_waves=[])
    result = dict(quest=17256, parent=9901, event=18771, map=521742, source=dict(table=TABLE.as_posix(),
        cache=CACHE.as_posix(), common='static/wanxiang_63/strategy_common_169719428.lua'),
        resources=resources, npcs=npcs, menus=menus, combat=[], stage=stage,
        scheduling=dict(authority='原Common回调声明顺序、原对白秒数及原菜单事件组；服务器Designer调度未导出。',
            checkpoints='本地0..13检查点；双盟谈话完成位保存在6..9（唐1、沈2），允许任意顺序。',
            video=dict(url_id=325, callback=799702, original_event=18771, status='original_browser_callback',
                completion='原视频结束请求尚未定位；以玩家在原孔清瑟末级菜单的明确继续确认进入后续，不计时伪造观看完成。'),
            limitations=['没有原服务器Designer字节码，状态机为离线还原。',
                '90004轨迹与799762回调的绑定为离线调度推断；原路径坐标、层和速度保留。',
                '原表NPC存在重复块；统一采用1338310000..1338340000内七人齐全的后期块。',
                '网页325的可播放性和原视频结束协议未验证。',
                'REA 6.7.0 binary_session确认当前无打开目标，Ghidra未配置；复用原Common导出并直接核验SFC帧。']))
    (HERE/'strategy_scene.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', 'utf8')
    print(json.dumps(dict(scene_map=521742, entry=stage['entry_region'], guide=None,
        transfer=resources['transfer']['attributes'], menus=[m['attributes'] for m in menus if m['attributes'].get('iFunc_type') == '50']), ensure_ascii=False))


if __name__ == '__main__':
    main()
