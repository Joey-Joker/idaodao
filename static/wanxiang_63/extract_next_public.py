"""按 parent_sources 的原表切片和 SFC 路径哈希方法，提取41604/41605合并草案。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from compression import zstd
from static.world_mobs.probe_original_sources import path_hash

TABLE = ROOT.parent/'server_build/out/tablebin_decomp.bin'
CACHE = ROOT.parents[1]/'Cache/otherbin.sfc'
DEST = ROOT/'static/wanxiang_63/next_public_sources.json'
BACKUP = ROOT/'backups/story_continue63_20261125/next_public'
PARENTS = (41604, 41605)
SLOTS = ('5757', '5758', '5759', '5760', '301392')
EVENT_FIELDS = ('acceptEvent', 'q_acceptEvent', 'finishEvent', 'finishEventClient',
                'q_finishEvent', 'commitEvent', 'q_commitEvent', 'failedEvent', 'q_failedEvent')


def parse(raw):
    return ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', raw))


def table_row(data, start):
    assert start >= 0, '原表行未找到'
    end = data.find(b'>', start)+1
    tag = re.match(rb'<(\w+)', data[start:end])[1]
    if data[end-2:end] != b'/>':
        close = data.find(b'</'+tag+b'>', end)
        assert close >= end, (start, tag)
        end = close+len(tag)+3
    raw = data[start:end]
    node = parse(raw)
    return dict(offset=start, length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                xml=raw.decode('utf8'), attributes=node.attrib)


def rewards(node):
    return dict(silver=int(node.attrib['nMoneyReward']), xiuwei=int(node.attrib['nXiuweiReward']),
                goods=[dict(id=int(n.attrib['dwItemReward']), count=int(n.attrib['nItemRewardCount']),
                            bound=n.attrib['bBinding']=='true')
                       for n in node.findall('./regularItemReward/regularItemReward')
                       if n.attrib['dwItemReward']!='0'])


def audit_reward_catalog(output):
    from dataclasses import asdict
    from types import SimpleNamespace
    from native_mall_catalog import MallCatalog
    from native_purchase_store import Offer, PurchaseStore

    catalog = MallCatalog()
    node = parse(next(r['xml'].encode() for r in output['quests'] if r['quest']==41604))
    result = dict(sources={}, rows=[], scope='真实MallCatalog.policies与PurchaseStore._offer校验；未调用_deliver、未写存档，未验证礼盒消费功能。')
    for filename in ('static/mall/item_catalog.json', 'native_mall_catalog.py', 'native_purchase_store.py', 'native_mall.py'):
        raw = (ROOT/filename).read_bytes()
        result['sources'][filename] = dict(length=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    for reward in node.findall('./regularItemReward/regularItemReward'):
        attrs = reward.attrib
        if attrs['dwItemReward']=='0':
            continue
        tid, count = int(attrs['dwItemReward']), int(attrs['nItemRewardCount'])
        offer = Offer('story.41604', tid, count, 'points', 0, int(attrs['bBinding']=='true'))
        PurchaseStore._offer(SimpleNamespace(policies=catalog.policies), offer)
        result['rows'].append(dict(template_id=tid, original_reward=attrs, catalog_entry=catalog.items[str(tid)],
                                   policy=asdict(catalog.policies[tid]), offer=asdict(offer), offer_check='accepted'))
    return result


def build_stages(output):
    points = {r['InstanceID']: r for r in output['assets']['MonsterPointConfig.xml']['rows']}
    areas = {r['InstanceID']: r for r in output['assets']['AreaCfg.xml']['rows']}
    stages = {}
    for row in output['quests']:
        qid = row['quest']
        if qid not in PARENTS:
            continue
        node = parse(row['xml'].encode())
        children = node.findall('./vecQiaoduan/vecQiaoduan')
        requests = {int(r.attrib['requestIndex']): r.attrib for r in node.findall('./request/request')}
        stages[str(qid)] = dict(name=node.attrib['szStepName'], chapter=416, map_id=10012,
                                children=[int(c.attrib['nID']) for c in children], targets=[])
        reward = rewards(node)
        if reward['silver'] or reward['xiuwei'] or reward['goods']:
            stages[str(qid)]['reward'] = reward
        for child in children:
            cid = child.attrib['nID']
            stages[cid] = dict(name=child.attrib['szName'], chapter=900416, map_id=10012,
                               children=[], targets=[])
        groups = [(c.attrib['nID'], [int(i.attrib['v']) for i in c.findall('./vecRequestIndex/vecRequestIndex')])
                  for c in children] if children else [(str(qid), list(requests))]
        for sid, indices in groups:
            for index in indices:
                request = requests[index]
                target = dict(index=index, kind=request['enumGoal'], target=int(request['dwGoalParam1']),
                              second=int(request['nGoalParam2']), instance=0)
                if target['kind']=='QRT_NPC_TALK':
                    match = re.search(r'\[PathNpc,([^,]+),(\d+),(\d+)\]', request['szTraceText'])
                    assert match and int(match[2])==10012, request
                    point = points[match[3]]
                    assert int(point['TypeId'])==target['target']
                    npc = output['npcs'][str(target['target'])]['attributes']
                    target.update(instance=int(point['InstanceID']),
                                  x=int(point['PosX']), y=int(point['PosY']), z=int(point['PosZ']),
                                  layer=int(point['AlignedLayer']), direction=int(point['Direction']),
                                  name=npc['szName'].strip(), level=int(npc['nLevel']), avatar=int(npc['iAvatarID']))
                elif target['kind']=='QRT_ENTER_AREA':
                    match = re.search(r'\[PathArea,([^,]+),(\d+),(\d+)\]', request['szTraceText'])
                    assert match and int(match[2])==target['target']==10012, request
                    area = areas[match[3]]
                    assert int(area['AreaID'])==target['second']
                    target.update(instance=int(area['InstanceID']), layer=int(area['AlignedLayer']),
                                  region=dict(x=int(area['PosX']), y=int(area['PosY']), z=int(area['PosZ']),
                                              layer=int(area['AlignedLayer']), shape=area['AreaType'], radius=int(area['LRange'])))
                stages[sid]['targets'].append(target)
    return stages


def extract():
    prior = json.loads((ROOT/'static/wanxiang_63/parent_sources.json').read_text('utf8'))
    output = dict(schema='wanxiang-next-public-source-draft', version=1, source=str(TABLE),
                  table_bytes=TABLE.stat().st_size, quests=[], subquests={}, npcs={}, dialogs={},
                  activities=[], transfers=[], assets={}, voice_resources=[], event_context={},
                  reused_method='static/wanxiang_63/extract_parent_sources.py')
    with TABLE.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for qid in (41603, *PARENTS, 41701):
            row = table_row(data, data.find(f'<mQuests dwQuestID="{qid}" '.encode()))
            row['quest'] = qid
            row['role'] = 'target' if qid in PARENTS else 'chain_context_only'
            node = parse(row['xml'].encode())
            row['requests'] = [r.attrib for r in node.findall('./request/request')]
            row['predecessors'] = [int(r.attrib['v']) for r in node.findall('./dwForwardQuestsIdArray/dwForwardQuestsIdArray')]
            row['reward'] = rewards(node)
            output['quests'].append(row)
            if qid==41603:
                previous, = [r for r in prior['quests'] if r['quest']==qid]
                assert (row['offset'], row['length'], row['sha256'])==(previous['offset'], previous['length'], previous['sha256'])
                output['prior_parent_match'] = {k: previous[k] for k in ('quest', 'offset', 'length', 'sha256')}
            if qid in PARENTS:
                for child in node.findall('./vecQiaoduan/vecQiaoduan'):
                    cid = child.attrib['nID']
                    start = data.find(f'<vecQiaoduan nID="{cid}" '.encode(), row['offset'], row['offset']+row['length'])
                    sub = table_row(data, start)
                    sub.update(parent=qid, request_indices=[int(i.attrib['v']) for i in child.findall('./vecRequestIndex/vecRequestIndex')])
                    output['subquests'][cid] = sub
                output['dialogs'][str(qid)] = table_row(data, data.find(f'<m_vecQuestDialog m_nQuestID="{qid}"'.encode()))
        for tid in (10150125, 10150127, 10150128, 10150129, 10150130):
            output['npcs'][str(tid)] = table_row(data, data.find(f'<mNpcProperty dwNpcID="{tid}" '.encode()))
        for transfer in (260811, 260812):
            output['transfers'].append(table_row(data, data.find(f'<m_Items TransferId="{transfer}" '.encode())))
        for match in re.finditer(rb'<m_Items ID="2854" ', data):
            row = table_row(data, match.start())
            if row['attributes']['Type']=='E_ACTIVITY_TYPE_QUEST':
                output['activities'].append(row)
        pattern = rb'<mAudioReses[^>]*dwResIDName="voice_(?:QJZX_a_(?:62|63|64|65)|QJZXWJ_a_(?:23|24)[^"]*)"[^>]*/>'
        for match in re.finditer(pattern, data):
            output['voice_resources'].append(table_row(data, match.start()))
        output['event_context']['27005'] = table_row(data, data.find(b'<m_Items EventID="27005" '))
        output['event_context']['planes_260810'] = [table_row(data, m.start()) for m in
            re.finditer(rb'<m_Planes dwPlaneId="260810" ', data)]
        output['chain_links'] = []
        for match in re.finditer(rb'<dwForwardQuestsIdArray v="(?:41603|41604|41605)"/>', data):
            start = data.rfind(b'<mQuests dwQuestID=', 0, match.start())
            head = data[start:data.find(b'>', start)+1]
            successor = int(re.search(rb'dwQuestID="(\d+)"', head)[1])
            output['chain_links'].append(dict(predecessor=int(re.search(rb'v="(\d+)"', match[0])[1]),
                                              successor=successor, offset=match.start()))
    with CACHE.open('rb') as handle:
        magic, version, count = struct.unpack('<III', handle.read(12))
        assert (magic, version)==(0x1a434653, 4)
        index_raw = handle.read(count*12)
        index = dict(struct.iter_unpack('<QI', index_raw))
        output['archive'] = dict(path=str(CACHE), bytes=CACHE.stat().st_size, magic=magic, version=version,
                                 index_count=count, index_sha256=hashlib.sha256(index_raw).hexdigest())
        for filename in ('MonsterPointConfig.xml', 'AreaCfg.xml', 'DesignerStats.xml'):
            path = '\\'.join(('Data', 'Server', 'level_012KF', '012KF_001', filename))
            key = path_hash(path)
            offset = index[key]
            handle.seek(offset)
            size, = struct.unpack('<I', handle.read(4))
            raw = zstd.decompress(handle.read(size))
            tree = parse(raw)
            rows = [r.attrib for r in tree.iter() if r.get('InstanceID') in SLOTS]
            assert rows, filename
            output['assets'][filename] = dict(path=path, path_hash=f'{key:016x}', archive=str(CACHE),
                offset=offset, frame=offset+4, compressed_length=size, length=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(), rows=rows,
                speech_helper_10150129_rows=[r.attrib for r in tree.iter() if r.get('TypeId')=='10150129' or r.get('NPCID')=='10150129'],
                backup=(BACKUP/('kaifeng_'+filename)).relative_to(ROOT).as_posix())
            (BACKUP/('kaifeng_'+filename)).write_bytes(raw)
    output['stages'] = build_stages(output)
    output['reward_catalog'] = audit_reward_catalog(output)
    output['stage_order'] = [*range(64018, 64025), 41604, 41605]
    output['event_hooks'] = []
    for sid, row in output['subquests'].items():
        for field in EVENT_FIELDS:
            if row['attributes'].get(field):
                output['event_hooks'].append(dict(stage=int(sid), field=field, script=row['attributes'][field]))
    output['handoff'] = dict(
        register_draft=['64018–64024及41604均有原目标；41605保持QRT_ACTIVITY_START(2854)，须父级接入活动条件求值。',
                        'STAGE草案沿用现有name/chapter/map_id/children/targets/reward字段。仅41604父任务发四项绑定奖励。',
                        '64019等待8秒，64022等待5秒；发声脚本及音频时长均不作为额外完成条件。',
                        '41605的map_id=10012仅沿用41604的显示上下文；原表dwMapIdConditon=0，活动目标没有地点或楼层条件。',
                        '41701只保留后继证据，未生成STAGE；41605不得标为剧情终结或写入terminal_done。'],
        unknowns=[dict(topic='传送触发绑定', evidence='TransferTable有260812持图入京和260811寺畔啼声；41603/41604及64018–64024的原任务事件未给出调用。',
                       action='草案不写accept_transfer；父级补触发脚本或实测绑定后再接入。TransferTable没有楼层列，不从目的地猜楼层。'),
                  dict(topic='活动2854生效版本与运行时语义', evidence='同表存在2026-10-21与2026-09-30两份StartTime，EndTime原值均为2036;12;31;0;23;59。',
                       action='保留两份切片。确认实际加载版本、日期数组解释及时区；通过权威活动状态完成原目标，不用打开日历或任意等待代替。'),
                  dict(topic='发声NPC10150129布点', evidence='64019的finishEvent引用该NPC，原表人物存在；本次开封MonsterPointConfig/DesignerStats中未找到该模板。',
                       action='保留台词和人物来源；不添加臆造实例或坐标，也不将其改成对话完成目标。'),
                  dict(topic='事件与电影资源边界', evidence='41604/41605原目标无COMPLETE_EVENT或PLAY_MOVIE；三段非空子任务钩子仅AddNpcTalkTime/AddSelfTalkTime。入站41603引用27005，表内映射260810。',
                       action='27005只保留上游边界证据，本次未证明其电影完成回调；未查得独立电影不等于证明不存在。父级沿用上游事件查证结果，不能以坐标、台词或时长猜完成。'),
                  dict(topic='音频载荷及实际播放', evidence='这里只核验AudioRes表名、路径和fTime；未读取音频包或执行客户端播放。',
                       action='保留同名多路径及玩家性别后缀，不将fTime用作任务等待或电影时长。')],
        verification_scope='来源回读、哈希、原目标与STAGE映射、NPC/区域/楼层、奖励、传送表、活动多版本；额外实例化原MallCatalog并调用PurchaseStore._offer核验四项奖励，不写存档，不运行剧情大模块测试。')
    return output


def main():
    BACKUP.mkdir(parents=True, exist_ok=True)
    output = extract()
    serialized = json.dumps(output, ensure_ascii=False, indent=2)+'\n'
    DEST.write_text(serialized, encoding='utf8')
    (BACKUP/'STAGE_draft.json').write_text(json.dumps(output['stages'], ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    (BACKUP/'handoff.json').write_text(json.dumps(output['handoff'], ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    (BACKUP/'reward_catalog_audit.json').write_text(json.dumps(output['reward_catalog'], ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    for row in output['quests']:
        (BACKUP/f'table_quest_{row["quest"]}.xml').write_bytes(row['xml'].encode('utf8'))
    print(json.dumps(dict(output=str(DEST), stages=output['stage_order'], links=output['chain_links'],
        reward=output['stages']['41604']['reward'], activity_variants=len(output['activities']),
        voice_rows=len(output['voice_resources']), unknowns=[r['topic'] for r in output['handoff']['unknowns']]),
        ensure_ascii=False, indent=2))


if __name__=='__main__':
    main()
