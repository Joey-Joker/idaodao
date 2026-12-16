"""64018至41604的正式公共剧情协议回放；41605活动目标保持未完成。"""
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import unittest
import xml.etree.ElementTree as ET

from native_power4 import inventory_powers
from native_purchase_store import NormalItem, PurchaseStore
from native_travel_catalog import tables
from npc_protocol import build_npc_talk_response
import quest_protocol as q
from static import test_story_opening as opening
from static.test_career_session_integration import op
import story_opening as primary
import story_wanxiang_main as branch


SOURCE = json.loads((Path(__file__).parent/'wanxiang_63/next_public_sources.json').read_text('utf8'))


class Public41604SourceTests(unittest.TestCase):
    def test_original_targets_rewards_and_formal_registration(self):
        stages = SOURCE['stages']
        for qid,stage in stages.items():
            self.assertEqual(branch.TASKS[int(qid)],stage)
        start = branch.PATH.index(64018)
        self.assertEqual(list(branch.PATH[start:start+len(SOURCE['stage_order'])]),SOURCE['stage_order'])
        with open(SOURCE['source'],'rb') as table:
            for row in SOURCE['quests']:
                if row['quest'] not in (41604,41605):
                    continue
                table.seek(row['offset'])
                raw = table.read(row['length'])
                self.assertEqual(raw.decode('utf8'),row['xml'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                root = ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',row['xml']))
                stage = stages[str(row['quest'])]
                children = [int(n.get('nID')) for n in root.iter('vecQiaoduan') if n.get('nID')]
                self.assertEqual(stage['children'],children)
                requests = {int(n.get('requestIndex')):n for n in root.iter('request') if n.get('enumGoal')}
                for child in children or (row['quest'],):
                    for target in stages[str(child)]['targets']:
                        original = requests[target['index']]
                        self.assertEqual((target['kind'],target['target'],target['second']),
                            (original.get('enumGoal'),int(original.get('dwGoalParam1')),int(original.get('nGoalParam2'))))
                if row['quest']==41604:
                    goods = [dict(id=int(n.get('dwItemReward')),count=int(n.get('nItemRewardCount')),
                                  bound=n.get('bBinding')=='true')
                             for n in root.iter('regularItemReward') if int(n.get('dwItemReward','0'))]
                    self.assertEqual(stage['reward'],dict(silver=0,xiuwei=0,goods=goods))
        self.assertEqual(stages['64019']['targets'][0]['target'],8)
        self.assertEqual(stages['64022']['targets'][0]['target'],5)
        area, = stages['64021']['targets']
        self.assertEqual((area['target'],area['second'],area['instance']),(10012,80528,301392))
        self.assertEqual(area['region'],dict(x=263182,y=78901,z=3815,layer=0,shape='AREA_SHAPE_CIRCLE',radius=300))
        self.assertEqual(stages['41605']['targets'],[dict(index=0,kind='QRT_ACTIVITY_START',target=2854,second=0,instance=0)])
        self.assertNotIn('terminal_done',stages['41605'])
        self.assertEqual(len(stages['41604']['reward']['goods']),4)
        self.assertTrue(all(g['bound'] for g in stages['41604']['reward']['goods']))

    def test_public41701_original_targets_and_real_handoff(self):
        records = {row['quest']:row for row in SOURCE['quests']}
        expected_children = {41701:list(range(64031,64038)),41702:[64038]}
        for qid,children in expected_children.items():
            self.assertTrue(qid in branch.TASKS, f"missing original quest {qid}")
            row = records[qid]
            raw = row['xml'].encode('utf8')
            self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
            self.assertEqual(len(raw),row['length'])
            with open(SOURCE['source'],'rb') as stream:
                stream.seek(row['offset'])
                self.assertEqual(stream.read(row['length']),raw)
            root = ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',row['xml']))
            self.assertEqual([int(n.get('nID')) for n in root.iter('vecQiaoduan')
                              if n.get('nID')],children)
            parent = branch.TASKS[qid]
            self.assertEqual(parent['children'],children)
            self.assertEqual(parent['reward'],dict(silver=0,xiuwei=0,goods=[]))
            self.assertEqual((int(root.get('nExpReward')),int(root.get('nExpMaxLevel'))),(0,0))
            requests = {int(n.get('requestIndex')):n for n in root.iter('request')
                        if n.get('enumGoal')}
            for child in children:
                target, = branch.TASKS[child]['targets']
                original = requests[target['index']]
                self.assertEqual((target['kind'],target['target'],target['second']),
                    (original.get('enumGoal'),int(original.get('dwGoalParam1')),
                     int(original.get('nGoalParam2'))))
        self.assertEqual(branch.TASKS[64038]['targets'],[dict(
            index=0,kind='QRT_COMPLETE_EVENT',target=27011,second=0,instance=0)])
        self.assertNotIn('terminal_done',branch.TASKS[41702])
        start = branch.PATH.index(64031)
        self.assertEqual(branch.PATH[start:],(*range(64031,64038),41701,64038,41702))
        dialog = SOURCE['dialogs']['41701']
        self.assertEqual(hashlib.sha256(dialog['xml'].encode('utf8')).hexdigest(),dialog['sha256'])
        root = ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',dialog['xml']))
        requests = [n for n in root.iter('m_RequestChain') if n.get('m_nNPCID')]
        self.assertEqual([(int(n.get('m_nNPCID')),int(n.get('m_nArg')),
                           n.get('m_eChainType')) for n in requests],
                         [(10150138,3,'DCT_QUEST_DIALOG_REQUEST'),
                          (10150139,4,'DCT_QUEST_DIALOG_REQUEST'),
                          (10150140,5,'DCT_QUEST_DIALOG_REQUEST')])
        self.assertEqual(list(branch.PATH[start:]),SOURCE['next_stage_order'])
        area_asset,point_asset = SOURCE['next_public_spatial']['assets']
        for asset in (area_asset,point_asset):
            for row in asset['rows']:
                raw = row['xml'].encode('utf8')
                self.assertEqual((len(raw),hashlib.sha256(raw).hexdigest()),
                                 (row['length'],row['sha256']))
        area = ET.fromstring(area_asset['rows'][0]['xml'])
        target, = branch.TASKS[64031]['targets']
        self.assertEqual((target['second'],target['instance']),
                         (int(area.get('AreaID')),int(area.get('InstanceID'))))
        self.assertEqual(target['region'],dict(
            x=int(area.get('PosX')),y=int(area.get('PosY')),z=int(area.get('PosZ')),
            layer=int(area.get('AlignedLayer')),shape=area.get('AreaType'),
            radius=int(area.get('LRange'))))
        points = {int(n.get('TypeId')):n for n in
                  (ET.fromstring(row['xml']) for row in point_asset['rows'])}
        for child in (64034,64035,64036):
            target, = branch.TASKS[child]['targets']
            point = points[target['target']]
            self.assertEqual(tuple(target[k] for k in ('instance','x','y','z','layer','direction')),
                tuple(int(point.get(k)) for k in
                      ('InstanceID','PosX','PosY','PosZ','AlignedLayer','Direction')))
            row = SOURCE['npcs'][str(target['target'])]
            raw = row['xml'].encode('utf8')
            self.assertEqual((len(raw),hashlib.sha256(raw).hexdigest()),
                             (row['length'],row['sha256']))
            with open(row['source'],'rb') as stream:
                stream.seek(row['offset'])
                self.assertEqual(stream.read(row['length']),raw)
            npc = ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',row['xml']))
            self.assertEqual((target['name'],target['level'],target['avatar']),
                             (npc.get('szName'),int(npc.get('nLevel')),int(npc.get('iAvatarID'))))


def continue_public41604(case,h,world,dungeon,terrain,clock):
    # 续接当前角色的公共64018/0；独立检查点初始化仍只留在replay。
    case.assertEqual((h.store.state.story_opening['wanxiang']['quest'],
                      h.store.state.story_opening['wanxiang']['bits']),(64018,0))
    case.assertIs(world,h.session.npcs)
    case.assertIs(dungeon,h.session.dungeon)
    case.assertEqual(world.map_id,10012)
    case.assertIsNone(h.store.state.travel['pending'])
    case.assertIsNone(h.store.state.travel['instance'])
    actor,path,root = h.role['actor_id'],h.store.path,h.fixture.root
    story = h.session.calendar.force_quick.story
    story.quick.clock = clock
    before = copy.deepcopy(h.store.state)

    def saved():
        case.assertTrue(h.store.path.is_relative_to(h.fixture.root))
        persisted = PurchaseStore(h.store.path,h.store.actor,h.store.policies).state
        case.assertEqual(persisted,h.store.state)
        case.assertEqual((h.role['actor_id'],h.store.actor,h.store.path,h.fixture.root),
                         (actor,actor,path,root))
        case.assertEqual(persisted.powers,before.powers)
        case.assertEqual(inventory_powers(h.session.active[1].bag.effect_handler.powers),persisted.powers)
        case.assertEqual(persisted.wallets,h.store.state.wallets)
        case.assertEqual(persisted.items,h.store.state.items)
        case.assertEqual({k:v for k,v in persisted.story_opening.items() if k!='wanxiang'},
                         {k:v for k,v in before.story_opening.items() if k!='wanxiang'})
        case.assertEqual(dict(persisted.wallets,xiuwei=persisted.wallets.get('xiuwei',0)),
                         dict(before.wallets,xiuwei=before.wallets.get('xiuwei',0)))
        primary.validate(persisted.story_opening)
        return persisted

    def current(qid,bits):
        case.assertEqual((h.store.state.story_opening['wanxiang']['quest'],
                          h.store.state.story_opening['wanxiang']['bits']),(qid,bits))

    def poll():
        h.late_story_poll(world,dungeon)
        case.assertEqual(world.map_id,10012)
        case.assertIsNone(h.store.state.travel['instance'])
        return story.wanxiang.poll()

    def stand(target,layer_bias=0,x_bias=0):
        terrain.pos = target['x']+x_bias,target['y'],target['z'],target['layer']+layer_bias
        h.late_story_poll(world,dungeon)

    def reject(qid):
        old = copy.deepcopy(h.store.state)
        h.submit(qid,-1)
        case.assertEqual(h.store.state.story_opening,old.story_opening)
        case.assertEqual(h.store.state.items,old.items)
        case.assertEqual(h.store.state.wallets,old.wallets)

    def submit(qid):
        packets = h.submit(qid)
        current(branch.PATH[branch.PATH.index(qid)+1],0)
        reject(qid)
        if qid!=41604:
            case.assertEqual(h.store.state.items,before.items)
        saved()
        return packets

    def relog(qid,bits=0):
        nonlocal world,dungeon,story
        previous = saved()
        old_session,old_store = h.session,h.store
        old_session.close(release_connection=False)
        h.session = h.fixture.session = h.fixture.fresh()
        case.addCleanup(h.session.close,release_connection=False)
        h.fixture.login(h.session)
        packets = h.fixture.select(h.session,h.role)
        h.store,h.role = h.session.active[2].store,h.session.role
        case.assertIsNot(h.session,old_session)
        case.assertIsNot(h.store,old_store)
        world,dungeon = h.session.npcs,h.session.dungeon
        world.terrain = dungeon.terrain = terrain
        dungeon.clock = clock
        story = h.session.calendar.force_quick.story
        story.quick.clock = clock
        packets.extend(h.late_story_load(10012))
        case.assertIn(q.SNAPSHOT,map(op,packets))
        case.assertEqual(h.store.state,previous)
        current(qid,bits)
        saved()

    def talk(qid):
        target, = branch.TASKS[qid]['targets']
        current(qid,0)
        reject(qid)
        reject(41604)
        stand(target)
        actor = world.points[str(target['instance'])]['actor']
        body = struct.pack('>IQi',qid,actor,target['index'])
        case.assertNotIn(q.EVENT_NOTIFY,map(op,h.send(q.NPC_TALK_REQ,body)))
        current(qid,0)
        for layer_bias,x_bias in ((1,0),(0,300),(0,301)):
            stand(target,layer_bias,x_bias)
            packets = h.send(0xcdc,struct.pack('>Q',actor))
            packets.extend(world.poll_replies())
            case.assertIn(build_npc_talk_response(actor,error=-1),packets)
            case.assertNotIn(q.EVENT_NOTIFY,map(op,h.send(q.NPC_TALK_REQ,body)))
            current(qid,0)
            reject(qid)
        stand(target,x_bias=299)
        packets = h.send(0xcdc,struct.pack('>Q',actor))
        case.assertIn(0xce5,map(op,packets))
        case.assertEqual(world.talking,actor)
        wrong_index = struct.pack('>IQi',qid,actor,target['index']+1)
        case.assertNotIn(q.EVENT_NOTIFY,map(op,h.send(q.NPC_TALK_REQ,wrong_index)))
        current(qid,0)
        case.assertIn(q.EVENT_NOTIFY,map(op,h.send(q.NPC_TALK_REQ,body)))
        current(qid,1)
        packets = h.send(q.NPC_TALK_REQ,body)
        case.assertNotIn(q.EVENT_NOTIFY,map(op,packets))
        case.assertIn(q.SNAPSHOT,map(op,packets))
        current(qid,1)
        submit(qid)

    def wait(qid,duration):
        current(qid,0)
        since = h.store.state.story_opening['wanxiang']['since']
        clock.now = since+duration-.001
        case.assertNotIn(q.EVENT_NOTIFY,map(op,poll()))
        current(qid,0)
        reject(qid)
        reject(41604)
        relog(qid)
        case.assertNotIn(q.EVENT_NOTIFY,map(op,poll()))
        case.assertEqual(h.store.state.story_opening['wanxiang']['since'],since)
        clock.now = since+duration
        case.assertIn(q.EVENT_NOTIFY,map(op,poll()))
        current(qid,1)
        case.assertNotIn(q.EVENT_NOTIFY,map(op,poll()))
        submit(qid)

    def area():
        target, = branch.TASKS[64021]['targets']
        region = target['region']
        current(64021,0)
        for layer_bias,x_bias in ((1,0),(0,region['radius']),(0,region['radius']+1)):
            stand(region,layer_bias,x_bias)
            case.assertNotIn(q.EVENT_NOTIFY,map(op,poll()))
            current(64021,0)
            reject(64021)
            reject(41604)
        stand(region,x_bias=region['radius']-1)
        case.assertIn(q.EVENT_NOTIFY,map(op,poll()))
        current(64021,1)
        case.assertNotIn(q.EVENT_NOTIFY,map(op,poll()))
        submit(64021)

    def item_counts(state):
        counts = Counter()
        for item in state.items:
            if isinstance(item,NormalItem):
                counts[item.template_id,item.flags] += item.count
        return counts

    reject(41604)
    reject(41605)
    talk(64018)
    wait(64019,8)
    talk(64020)
    area()
    wait(64022,5)
    talk(64023)
    talk(64024)
    current(41604,0)
    relog(41604)
    expected = Counter({(g['id'],1):g['count'] for g in SOURCE['stages']['41604']['reward']['goods']})
    submit(41604)
    case.assertEqual(item_counts(h.store.state),item_counts(before)+expected)
    case.assertEqual([i for i in h.store.state.items if not isinstance(i,NormalItem)],
                     [i for i in before.items if not isinstance(i,NormalItem)])
    rewarded = copy.deepcopy(h.store.state.items)
    relog(41605)
    reject(41604)
    reject(64024)
    reject(41605)
    clock.now += 86400
    case.assertNotIn(q.EVENT_NOTIFY,map(op,poll()))
    current(41605,0)
    reject(41605)
    case.assertEqual(h.store.state.items,rewarded)
    case.assertEqual(item_counts(saved()),item_counts(before)+expected)


class Public41604ReplayTests(unittest.TestCase):
    def replay(self,career):
        h = opening.OpeningTests()
        self.addCleanup(h.doCleanups)
        h.setUp()
        first, = branch.TASKS[64018]['targets']
        transfer = min((row for row in tables()[1].values() if int(row['MapId'])==10012),
                       key=lambda row:(int(row['PosX'])-first['x'])**2+(int(row['PosY'])-first['y'])**2)
        world,dungeon,terrain,clock = h.late_story_fixture(17959,career,int(transfer['TransferId']))
        h.late_story_load(10012)
        story = h.session.calendar.force_quick.story
        clock.now = story.quick.clock()
        story.quick.clock = clock
        state = copy.deepcopy(h.store.state)
        # 合法已接取夹具仅初始化64018/bits0；后续进度全部由协议与原目标推进。
        state.story_opening['wanxiang'].update(quest=64018,since=int(clock.now)+1,bits=0)
        wanxiang = copy.deepcopy(state.story_opening['wanxiang'])
        story.modern.prepare(state)
        self.assertEqual(state.story_opening['wanxiang'],wanxiang)
        self.assertEqual(state.wallets,h.store.state.wallets)
        self.assertEqual(state.items,h.store.state.items)
        primary.validate(state.story_opening)
        h.store._commit(state)
        continue_public41604(self,h,world,dungeon,terrain,clock)

    def test_shaolin_public41604(self):
        self.replay(6)

    def test_conglong_public41604(self):
        self.replay(10)

    def test_changsheng_public41604(self):
        self.replay(12)


class Public41701ReplayTests(unittest.TestCase):
    def fixture(self,career,qid):
        h = opening.OpeningTests()
        self.addCleanup(h.doCleanups)
        h.setUp()
        mid = branch.TASKS[qid]['map_id']
        transfer = min(int(row['TransferId']) for row in tables()[1].values()
                       if int(row['MapId'])==mid)
        world,dungeon,terrain,clock = h.late_story_fixture(17959,career,transfer)
        h.late_story_load(mid)
        story = h.session.calendar.force_quick.story
        clock.now = story.quick.clock()
        story.quick.clock = clock
        draft = copy.deepcopy(h.store.state)
        # 独立章节起点；没有跨过41605的自然成功证据。
        draft.story_opening['wanxiang'].update(quest=qid,since=int(clock.now)+1,bits=0)
        h.store._commit(draft)
        return h,world,dungeon,terrain,clock

    def replay(self,career):
        from unittest.mock import patch
        h,world,dungeon,terrain,clock = self.fixture(career,64031)
        story = h.session.calendar.force_quick.story
        actor,path = h.role['actor_id'],h.store.path
        primary_before = copy.deepcopy(h.store.state.story_opening)
        primary_before.pop('wanxiang')
        assets = copy.deepcopy(h.store.state)
        roles_path = h.fixture.root/'offline_roles.json'
        role_bytes = roles_path.read_bytes()

        def current(qid,bits):
            row = h.store.state.story_opening['wanxiang']
            self.assertEqual((row['quest'],row['bits']),(qid,bits))
            self.assertEqual({k:v for k,v in h.store.state.story_opening.items()
                              if k!='wanxiang'},primary_before)

        def saved():
            cold = PurchaseStore(path,actor,h.store.policies,
                                 wall_clock=h.store.wall_clock,mono_clock=h.store.mono_clock)
            self.assertEqual(vars(cold.state),vars(h.store.state))
            self.assertEqual((h.store.actor,h.store.path,h.role['actor_id']),
                             (actor,path,actor))
            self.assertEqual(roles_path.read_bytes(),role_bytes)
            live = h.session.active[1].bag.effect_handler.powers
            self.assertEqual(inventory_powers(live),h.store.state.powers)
            self.assertEqual({i:live[i] for i in (0,1)},
                             {i:h.store.state.powers[i] for i in (0,1)})

        def unchanged(call):
            before,disk = copy.deepcopy(h.store.state),path.read_bytes()
            packets = call()
            self.assertEqual(vars(h.store.state),vars(before))
            self.assertEqual(path.read_bytes(),disk)
            saved()
            return packets

        def reject(qid):
            return unchanged(lambda:h.submit(qid,-1))

        def relog(qid,bits):
            nonlocal world,dungeon,story
            before = copy.deepcopy(h.store.state)
            old_session,old_store = h.session,h.store
            h.session.close(release_connection=False)
            h.session = h.fixture.session = h.fixture.fresh()
            self.addCleanup(h.session.close,release_connection=False)
            h.fixture.login(h.session)
            packets = h.fixture.select(h.session,h.role)
            h.store,h.role = h.session.active[2].store,h.session.role
            world,dungeon = h.session.npcs,h.session.dungeon
            world.terrain = dungeon.terrain = terrain
            dungeon.clock = clock
            story = h.session.calendar.force_quick.story
            story.quick.clock = clock
            packets.extend(h.late_story_load(10013))
            self.assertIsNot(h.session,old_session)
            self.assertIsNot(h.store,old_store)
            self.assertEqual(vars(h.store.state),vars(before))
            current(qid,bits)
            saved()

        def submit(qid):
            expected = branch.PATH[branch.PATH.index(qid)+1]
            packets = h.submit(qid)
            current(expected,0)
            reject(qid)
            saved()
            return packets

        def failed_save(call,*,propagates=False,forbidden=None):
            before,disk = copy.deepcopy(h.store.state),path.read_bytes()
            identity = h.store.state
            live = copy.deepcopy(h.session.active[1].bag.effect_handler.powers)
            talking = world.talking
            files = set(path.parent.iterdir())
            for _ in range(2):
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('41701 save failed')) as replace:
                    if propagates:
                        with self.assertRaisesRegex(OSError,'41701 save failed'):
                            call()
                    else:
                        packets = call()
                        self.assertNotIn(forbidden if forbidden is not None else
                                         q.build_result(q.COMMIT_RSP,41701,0),packets)
                replace.assert_called_once()
                self.assertIs(h.store.state,identity)
                self.assertEqual(vars(h.store.state),vars(before))
                self.assertEqual(path.read_bytes(),disk)
                self.assertEqual(set(path.parent.iterdir()),files)
                self.assertEqual(world.talking,talking)
                self.assertEqual(h.session.active[1].bag.effect_handler.powers,live)
                saved()

        def stand(point,dx=0,layer_bias=0):
            terrain.pos = point['x']+dx,point['y'],point['z'],point['layer']+layer_bias
            h.late_story_poll(world,dungeon)

        def wait(qid,duration):
            current(qid,0)
            since = h.store.state.story_opening['wanxiang']['since']
            event = q.build_events([(1,(qid,0,1,None))])
            clock.now = since+duration-.001
            self.assertNotIn(event,story.wanxiang.poll())
            reject(qid)
            relog(qid,0)
            self.assertEqual(h.store.state.story_opening['wanxiang']['since'],since)
            clock.now = since+duration
            if qid==64032:
                failed_save(story.wanxiang.poll,propagates=True)
            self.assertIn(event,story.wanxiang.poll())
            current(qid,1)
            self.assertNotIn(event,story.wanxiang.poll())
            submit(qid)

        def talk(qid):
            target, = branch.TASKS[qid]['targets']
            current(qid,0)
            reject(qid)
            stand(target)
            npc = world.points[str(target['instance'])]['actor']
            body = struct.pack('>IQi',qid,npc,target['index'])
            event = q.build_events([(1,(qid,0,1,None))])
            self.assertNotIn(event,h.send(q.NPC_TALK_REQ,body))
            current(qid,0)
            for dx,layer_bias in ((301,0),(0,1)):
                stand(target,dx,layer_bias)
                packets = h.send(0xcdc,struct.pack('>Q',npc))
                packets.extend(world.poll_replies())
                self.assertIn(build_npc_talk_response(npc,error=-1),
                              packets)
                self.assertNotIn(event,h.send(q.NPC_TALK_REQ,body))
                current(qid,0)
            stand(target)
            self.assertIn(0xce5,map(op,h.send(0xcdc,struct.pack('>Q',npc))))
            self.assertEqual(world.talking,npc)
            wrong = struct.pack('>IQi',qid,npc,target['index']+1)
            self.assertNotIn(event,unchanged(lambda:h.send(q.NPC_TALK_REQ,wrong)))
            if qid==64034:
                failed_save(lambda:h.send(q.NPC_TALK_REQ,body),forbidden=event)
            self.assertIn(event,h.send(q.NPC_TALK_REQ,body))
            current(qid,1)
            duplicate = unchanged(lambda:h.send(q.NPC_TALK_REQ,body))
            self.assertNotIn(event,duplicate)
            self.assertIn(q.SNAPSHOT,map(op,duplicate))
            submit(qid)

        current(64031,0)
        reject(41701)
        target, = branch.TASKS[64031]['targets']
        point = target['region']
        event = q.build_events([(1,(64031,0,1,None))])
        for dx,layer_bias in ((point['radius'],0),(point['radius']+1,0),(0,1)):
            stand(point,dx,layer_bias)
            self.assertNotIn(event,story.wanxiang.poll())
            current(64031,0)
            reject(64031)
        stand(point,point['radius']-1)
        self.assertIn(event,story.wanxiang.poll())
        current(64031,1)
        submit(64031)
        wait(64032,13)
        wait(64033,12)
        for qid in (64034,64035,64036):
            talk(qid)
        wait(64037,8)
        current(41701,0)
        relog(41701,0)
        failed_save(lambda:h.submit(41701,-1))
        packets = submit(41701)
        self.assertIn(q.build_result(q.ACCEPT_RSP,41702,0),packets)
        self.assertIn(q.build_result(q.ACCEPT_RSP,64038,0),packets)
        current(64038,0)
        held,_ = branch.snapshot(h.store.state.story_opening['wanxiang'],h.role['level'])
        self.assertEqual({row.quest_id for row in held},{41702,64038})
        expected = copy.deepcopy(assets)
        expected.story_opening = copy.deepcopy(h.store.state.story_opening)
        expected.wallets['bound_silver'] = expected.wallets.get('bound_silver',0)
        expected.wallets['xiuwei'] = expected.wallets.get('xiuwei',0)
        self.assertEqual(vars(h.store.state),vars(expected))
        relog(64038,0)
        for qid in (*range(64031,64038),41701,64038,41702):
            reject(qid)
        clock.now += 86400
        unchanged(story.wanxiang.poll)
        current(64038,0)
        saved()

    def test_shaolin_public41701_to_real41702_cold(self):
        self.replay(6)

    def test_conglong_public41701_to_real41702_cold(self):
        self.replay(10)

    def test_changsheng_public41701_to_real41702_cold(self):
        self.replay(12)

    def test_activity41605_bits_zero_and_one_remain_locked(self):
        for bits in (0,1):
            with self.subTest(bits=bits):
                h,world,dungeon,terrain,clock = self.fixture(6,41605)
                draft = copy.deepcopy(h.store.state)
                draft.story_opening['wanxiang']['bits'] = bits
                h.store._commit(draft)
                story = h.session.calendar.force_quick.story
                before,disk = copy.deepcopy(h.store.state),h.store.path.read_bytes()
                since = before.story_opening['wanxiang']['since']
                self.assertFalse(story.wanxiang.prepare(copy.deepcopy(before)))
                self.assertEqual(before.story_opening['wanxiang']['since'],since)
                story.wanxiang.poll()
                h.submit(41605,-1)
                self.assertEqual(vars(h.store.state),vars(before))
                self.assertEqual(h.store.path.read_bytes(),disk)
                cold = PurchaseStore(h.store.path,h.store.actor,h.store.policies).state
                self.assertEqual(vars(cold),vars(before))
                old = h.session
                old.close(release_connection=False)
                h.session = h.fixture.session = h.fixture.fresh()
                self.addCleanup(h.session.close,release_connection=False)
                h.fixture.login(h.session)
                h.fixture.select(h.session,h.role)
                h.store,h.role = h.session.active[2].store,h.session.role
                world,dungeon = h.session.npcs,h.session.dungeon
                world.terrain = dungeon.terrain = terrain
                dungeon.clock = clock
                story = h.session.calendar.force_quick.story
                story.quick.clock = clock
                h.late_story_load(10012)
                self.assertEqual(vars(h.store.state),vars(before))
                cold_disk = h.store.path.read_bytes()
                h.submit(41605,-1)
                self.assertEqual(vars(h.store.state),vars(before))
                self.assertEqual(h.store.path.read_bytes(),cold_disk)
                h.session.close()
