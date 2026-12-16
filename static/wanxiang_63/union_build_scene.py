"""将18773定点提取结果整理为独立场景契约。"""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent


def xml(text):
    return ET.fromstring(text.replace('[XlsProp]', 'XlsProp'))


def area(node):
    a = node.attrib
    return dict(shape=a['AreaType'], x=int(a['PosX']), y=int(a['PosY']),
                z=int(a['PosZ']), radius=float(a['LRange']), layer=int(a['AlignedLayer']))


def main():
    data = json.loads((HERE/'union_sources.json').read_text('utf8'))
    resources = data['resources']
    points = [n.attrib for n in xml(resources['MonsterPointConfig']['xml']).iter('PointCfg') if n.get('TypeId')]
    public, = [n for n in xml(resources['public_AreaCfg']['xml']).iter() if n.get('InstanceID')=='300047']
    npcs = dict(npcs=[dict(instance_id=int(p['InstanceID']), template_id=int(p['TypeId']),
                          position={k:int(p['Pos'+k.upper()]) for k in ('x','y','z')},
                          fixed_height=True, layer=int(p['AlignedLayer']), direction=int(p['Direction'])) for p in points],
                definitions={tid:dict(id=int(tid), name=n['attributes']['szName'], type=1, selectable=1,
                                     avatar_id=int(n['attributes']['iAvatarID']), level=int(n['attributes']['nLevel']))
                             for tid,n in data['npcs'].items()})
    tracks = {}
    for p in xml(resources['SeqPathPoint']['xml']).iter('m_vecPoint'):
        if p.get('FlockID'):
            a=p.attrib
            tracks.setdefault(a['FlockID'],[]).append([int(a['PosX']),int(a['PosY']),int(a['PosZ']),
                int(a['AlignedLayer']),int(a['WalkSpeed']),float(a['StayTime']),a['MoveType']=='PATHPOINT_JUMP'])
    stage = dict(name='万象归一', chapter=900000+int(resources['parent_quest']['attributes']['dwGroupID']),
                 map_id=10097, children=[], targets=[dict(index=4, kind='QRT_COMPLETE_EVENT', target=18773, second=0, instance=300047)],
                 scene_map=521744, scene_done=5, entry_region=area(public), scene_npcs=npcs, tracks=tracks, battle_waves=[],
                 areas={n.get('InstanceID'):area(n) for n in xml(resources['AreaCfg']['xml']).iter() if n.get('InstanceID')})
    data.update(stage=stage, combat=[],
                cinematic=dict(status='offline_wait_window', timeline_verified=False, duration=60,
                               body_callbacks={'0':[847127,847145,847159], '1':[847131,847149,847163], '2':[847135,847153,847167]},
                               basis='原Common仅提供准备、播放、结束回调；60秒为离线等待策略，不是原电影长度。',
                               unresolved=['ScriptCustom底层时间轴和电影长度','原服务器电影结束确认','三体型原分支条件']),
                scheduling=dict(checkpoints='0云中君菜单；1跟随90004并实际进入300004；2授图演出；3原七句朝堂对白；4赵恒原菜单；5事件完成。',
                                movement='90004由云中君末级菜单启动；对白回调按Common声明顺序排列，90005/90006锚点为离线重建。',
                                completion='scene_done=5仅完成18773；9901父任务与后继由父级接入。',
                                replay='中途离开不推进检查点；跟随、演出和朝堂对白各从所在检查点重播。',
                                verification='仅隔离临时角色生产协议回放；不代表已观察客户端画面。'))
    (HERE/'union_scene.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf8')
    print(json.dumps(dict(map=521744,quest=17259,event=18773,scene_done=5,npcs=len(points),entry_region=stage['entry_region']),ensure_ascii=False))


if __name__ == '__main__':
    main()
