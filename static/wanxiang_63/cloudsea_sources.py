"""27005原表、Common与精确SFC路径提取；只读原文件，不访问游戏进程。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from compression import zstd
from static.dungeons.build_all_map_asset_bindings import original_path_hash

TABLE = ROOT.parent/'server_build/out/tablebin_decomp.bin'
CACHE = ROOT.parents[1]/'Cache/otherbin.sfc'


def xml(text):
    return ET.fromstring(text.replace('[XlsProp]', 'XlsProp'))


def row(source, start):
    assert start >= 0, '原表目标行缺失'
    end = source.find(b'>', start)+1
    tag = source[start+1:end].split()[0]
    if source[end-2:end] != b'/>':
        end = source.find(b'</'+tag+b'>', end)+len(tag)+3
    raw = source[start:end]
    node = xml(raw.decode('utf8'))
    return dict(offset=start, length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                xml=raw.decode('utf8'), attributes=node.attrib,
                children=[dict(tag=c.tag, attributes=c.attrib) for c in node.iter() if c is not node])


def frame(archive, offset, path):
    archive.seek(offset)
    size, = struct.unpack('<I', archive.read(4))
    raw = zstd.decompress(archive.read(size))
    return dict(archive=archive.name, archive_offset=offset, frame=offset+4,
                compressed_length=size, length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                original_path=path, xml=raw.decode('utf8'))


def area(a):
    assert a['AreaType'] == 'AREA_SHAPE_CIRCLE'
    return dict(shape=a['AreaType'], x=int(a['PosX']), y=int(a['PosY']), z=int(a['PosZ']),
                radius=float(a['LRange']), layer=int(a['AlignedLayer']))


def main():
    resources, npcs, entities = {}, {}, {}
    with CACHE.open('rb') as archive:
        magic, version, count = struct.unpack('<III', archive.read(12))
        assert (magic, version) == (0x1a434653, 4)
        index = dict(struct.iter_unpack('<QI', archive.read(count*12)))
        for name in ('DesignerStats', 'MonsterPointConfig', 'AreaCfg', 'SeqPathPoint', 'EntityPointConfig'):
            path = chr(92).join(('Data', 'Server', 'level_007ZW', 'planes_260810', name+'.xml'))
            resources[name] = frame(archive, index[original_path_hash(path)], path)
            (HERE/('cloudsea_'+name+'.xml')).write_bytes(resources[name]['xml'].encode('utf8'))
        path = chr(92).join(('Data', 'Server', 'level_007ZW', '007ZW_001', 'AreaCfg.xml'))
        resources['public_AreaCfg'] = frame(archive, index[original_path_hash(path)], path)
    common_archive = ROOT.parents[1]/'SFC/Common.sfc'
    with common_archive.open('rb') as archive:
        resources['Common'] = frame(archive, 169722786, None)
    original_common = ROOT/'static/dungeons/event_chain/common_logic/Common_169722790.lua'
    assert original_common.read_bytes() == resources['Common']['xml'].encode('utf8')
    (HERE/'cloudsea_common_169722790.lua').write_bytes(original_common.read_bytes())
    points = [p.attrib for p in xml(resources['MonsterPointConfig']['xml']).iter('PointCfg') if p.get('TypeId')]
    public, = [a.attrib for a in xml(resources['public_AreaCfg']['xml']).iter() if a.get('InstanceID') == '300750']
    with TABLE.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as source:
        for name, needle, begin, end in (
            ('event', b'<m_Items EventID="27005"', 3942475, 4737356),
            ('plane', b'<m_Planes dwPlaneId="260810"', 778859364, 778927994),
            ('entercheck', b'<m_Items ID="24197"', 72999316, 73013115),
            ('transfer', b'<m_Items TransferId="260810"', 91935823, 92392499)):
            resources[name] = row(source, source.find(needle, begin, end))
        for p in points:
            tid = p['TypeId']
            npcs[tid] = row(source, source.find(f'<mNpcProperty dwNpcID="{tid}"'.encode(), 477880000, 478000000))
        for tid in (2450031, 2450032):
            # 已有EntityTable_16.xml提供原行；原表只做精确行定位并保存偏移。
            tree = xml((ROOT/'static/npc/original_tables/EntityTable_16.xml').read_text('utf8'))
            node, = [n for n in tree.iter() if n.get('m_nID') == str(tid)]
            needle = f'<m_vecEntity m_nID="{tid}"'.encode()
            entities[str(tid)] = row(source, source.find(needle))
            assert entities[str(tid)]['attributes'] == node.attrib
        menus = []
        for fid in (1015013100, 1015013101, 1015013102):
            needle = f'<m_NPCFunctionVector iId="{fid}"'.encode()
            hit = source.find(needle, 65000000, 69000000)
            if hit < 0:
                hit = source.find(needle)
            menus.append(row(source, hit))
        parent = json.loads((HERE/'parent_sources.json').read_text('utf8'))
        resources['parent_quest'] = next(r for r in parent['quests'] if r['quest'] == 41603)
        r = resources['parent_quest']
        assert hashlib.sha256(source[r['offset']:r['offset']+r['length']]).hexdigest() == r['sha256']
    scene_npcs = dict(npcs=[], definitions={})
    for p in points:
        tid, a = p['TypeId'], npcs[p['TypeId']]['attributes']
        scene_npcs['npcs'].append(dict(instance_id=int(p['InstanceID']), template_id=int(tid),
            position={k:int(p['Pos'+k.upper()]) for k in ('x', 'y', 'z')},
            layer=int(p['AlignedLayer']), direction=int(p['Direction']), fixed_height=True))
        scene_npcs['definitions'][tid] = dict(id=int(tid), name=a['szName'], level=int(a['nLevel']),
            avatar_id=int(a['iAvatarID']), type=1, selectable=1, nature=int(a['dwAttitude']))
    objects = []
    for p in xml(resources['EntityPointConfig']['xml']).iter('PointCfg'):
        if not p.get('TypeId'):
            continue
        a = entities[p.get('TypeId')]['attributes']
        objects.append(dict(instance=int(p.get('InstanceID')), template=int(p.get('TypeId')),
            name=a['m_szName'], position=[int(p.get('Pos'+k)) for k in ('X', 'Y', 'Z')],
            direction=int(p.get('Direction')), skill=int(a['m_nSkillsn']),
            duration_ms=int(a['m_nCollectTime']), radius=int(a['m_nMaxOpDistance']), layer=int(p.get('AlignedLayer'))))
    tracks = {}
    for p in xml(resources['SeqPathPoint']['xml']).iter('m_vecPoint'):
        if p.get('FlockID'):
            tracks.setdefault(p.get('FlockID'), []).append([int(p.get('PosX')), int(p.get('PosY')),
                int(p.get('PosZ')), int(p.get('AlignedLayer')), int(p.get('WalkSpeed')),
                float(p.get('StayTime')), p.get('MoveType') == 'PATHPOINT_JUMP'])
    stage = dict(name='攀援而下', chapter=900416, map_id=10007, children=[],
        targets=[dict(index=0, kind='QRT_COMPLETE_EVENT', target=27005, second=0, instance=300750)],
        scene_map=260810, scene_done=12, entry_region=area(public), scene_npcs=scene_npcs,
        areas={a.get('InstanceID'):area(a.attrib) for a in xml(resources['AreaCfg']['xml']).iter() if a.get('InstanceID')},
        objects=objects, tracks=tracks, battle_waves=[])
    result = dict(quest=64016, parent=41603, event=27005, map=260810,
        source=dict(table=TABLE.as_posix(), cache=CACHE.as_posix(), common='static/wanxiang_63/cloudsea_common_169722790.lua'),
        resources=resources, npcs=npcs, entities=entities, menus=menus, combat=[], stage=stage,
        scheduling=dict(authority='最小离线调度；原Common回调、对白秒数、原Designer/实体/区域/路线及菜单为事实；服务器时序未随客户端提供。',
            map_binding='原SFC精确路径哈希命中level_007ZW/planes_260810五项配置；不是当前运行时MapConfig快照。',
            checkpoints=['0抵达崖底300004','1原问候与90004岑鹤余行走','2实际疗伤实体40004',
                '3疗伤后对白；原300005点位的同私图转移','4抵达山海楼300005','5原山海之约对白',
                '6前往观云石台300006','7原观云相机与感叹','8凌无端原末级菜单确认授图',
                '9实际取物实体40005','10打开原网页320；玩家原菜单明确继续',
                '11原告别对白及相机/天气收尾','12完成27005并退出至原10007入口'],
            dialogue='原Common声明顺序按六段原任务面板分组，逐句使用AddNpcTalkTime/AddSelfTalkTime的第四参数秒数；不以一次大时间跳跃补发整段。',
            movement='原90004仅有两点；绑定岑鹤余slot7的846684对白是离线调度推断；坐标、高度、层、速度保留。',
            video=dict(url_id=320,callback=849451,original_event=27005,status='original_browser_callback_with_offline_resume',
                completion='网页回调实际发出后停止自动推进；玩家在slot14/10150131原末级菜单1015013102明确继续才进入告别。此确认是离线续接，不证明视频播放结束。'),
            reentry='entry_location(bits)：0..3原transfer260810；4..5原300005；6..11原300006。未完成对白从检查点重播，未完成采集重新激活。',
            completion='必须实际疗伤、两段场景对白、观云、原凌无端菜单、取物及告别对白，才置scene_done；64017与回开封由父级处理。',
            verification='隔离临时角色的协议回放；尚未观察真实客户端演出。',
            limitations=['旧runtime MapConfig快照不含260810；未冒称原MapConfig绑定已验证。',
                '服务器Designer时序及网页320结束协议未还原；不能以计时冒称视频看完。',
                '相机/对白/路线配对与山海楼场内转移属于有原资源依据的离线调度。']))
    result['return_to_kaifeng_audit'] = dict(
        scope=['27005全部52个原Common回调','1015013100→1015013101→1015013102原菜单链',
               '原41603两条request及所有finishEvent/q_finishEvent'],
        client_apis=sorted(set(re.findall('qs[.]([A-Za-z_0-9]+)',resources['Common']['xml']))),
        menu_leaf=dict(function=1015013102, type=50, event_group=11),
        finding='未发现客户端直接Transfer/Teleport调用；41603事件目标和WAIT1目标的finishEvent均空。',
        unknown='type50菜单交给原服务器事件组11，未提供的服务器调度是否包含返程仍未知；未推定任何开封传送ID。',
        implemented='仅离开260810私图，回到实例origin的10007；64017与后继由父级处理。')
    (HERE/'cloudsea_scene.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+chr(10), 'utf8')
    print(json.dumps(dict(resources={k:(v.get('offset',v.get('archive_offset')),v['length']) for k,v in resources.items()},
        npc_slots=[int(p['InstanceID']) for p in points], areas=stage['areas'], objects=objects,
        menus=[m['attributes']['iId'] for m in menus]), ensure_ascii=False))


if __name__ == '__main__':
    main()
