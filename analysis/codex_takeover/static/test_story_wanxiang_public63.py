"""第63回后真武两父任务的原地点、等待、传送与真实重登。"""
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import unittest
import xml.etree.ElementTree as ET

from native_power4 import inventory_powers
from native_purchase_store import PurchaseStore
from native_travel_catalog import tables
import quest_protocol as q
from static import test_story_opening as opening
from static.test_career_session_integration import op
import story_opening as primary
import story_wanxiang_main as branch


SOURCE = json.loads((Path(__file__).parent/'wanxiang_63/parent_sources.json').read_text('utf8'))


class Public63SourceTests(unittest.TestCase):
    def test_original_parent_targets_and_child_order(self):
        with open(SOURCE['source'],'rb') as handle:
            for row in SOURCE['quests']:
                handle.seek(row['offset'])
                raw = handle.read(row['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                self.assertEqual(raw.decode(),row['xml'])
                root = ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',row['xml']))
                parent = branch.TASKS[row['quest']]
                children = [c for c in root.iter('vecQiaoduan') if c.get('nID')]
                self.assertEqual(parent['children'],[int(c.get('nID')) for c in children])
                self.assertNotIn('reward',parent)
                requests = {int(r.get('requestIndex')):r for r in root.iter('request') if r.get('enumGoal')}
                for child in children:
                    cid = int(child.get('nID'))
                    if row['quest']==9901:
                        continue  # 三个事件的资源由各自专项核对。
                    targets = branch.TASKS[cid]['targets']
                    indices = [int(r.get('v')) for r in child.iter('vecRequestIndex') if r.get('v') is not None]
                    self.assertEqual([t['index'] for t in targets],indices)
                    for target in targets:
                        original = requests[target['index']]
                        self.assertEqual((target['kind'],target['target'],target['second']),
                            (original.get('enumGoal'),int(original.get('dwGoalParam1')),int(original.get('nGoalParam2'))))
        self.assertEqual(branch.TASKS[64002]['targets'][0]['layer'],1)
        self.assertEqual(branch.TASKS[64003]['targets'][0]['layer'],0)
        self.assertEqual(branch.TASKS[64008]['targets'][0]['layer'],1)
        self.assertEqual(branch.TASKS[64008]['accept_transfer'],dict(id=260808,layer=1))


def continue_public63(case,h,world,dungeon,terrain,clock):
    from build_scene_probe import decode_scene

    # 只续接同一角色当前64001/0；独立检查点初始化仍只留在replay。
    case.assertIs(world,h.session.npcs)
    case.assertIs(dungeon,h.session.dungeon)
    case.assertIs(h.store,h.session.active[2].store)
    case.assertEqual((h.store.state.story_opening['wanxiang']['quest'],
                      h.store.state.story_opening['wanxiang']['bits']),(64001,0))
    case.assertEqual(world.map_id,10007)
    case.assertIsNone(h.store.state.travel['pending'])
    case.assertIsNone(h.store.state.travel['instance'])
    actor,path,root = h.role['actor_id'],h.store.path,h.fixture.root
    story = h.session.calendar.force_quick.story
    story.quick.clock = clock
    before = copy.deepcopy(h.store.state)

    def saved():
        persisted = PurchaseStore(h.store.path,h.store.actor,h.store.policies).state
        case.assertEqual(persisted,h.store.state)
        case.assertEqual((h.role['actor_id'],h.store.actor,h.store.path,h.fixture.root),
                         (actor,actor,path,root))
        case.assertTrue(h.store.path.is_relative_to(root))
        case.assertEqual(persisted.wallets,before.wallets)
        case.assertEqual(persisted.items,before.items)
        case.assertEqual(persisted.powers,before.powers)
        case.assertEqual(inventory_powers(h.session.active[1].bag.effect_handler.powers),persisted.powers)
        case.assertEqual({k:v for k,v in persisted.story_opening.items() if k!='wanxiang'},
                         {k:v for k,v in before.story_opening.items() if k!='wanxiang'})
        primary.validate(persisted.story_opening)
        return persisted

    def reject(qid):
        previous = copy.deepcopy(h.store.state)
        h.submit(qid,-1)
        case.assertEqual(h.store.state.story_opening,previous.story_opening)
        case.assertEqual(h.store.state.wallets,previous.wallets)
        case.assertEqual(h.store.state.items,previous.items)
        saved()

    saved()

    def poll():
        h.late_story_poll(world,dungeon)
        return story.wanxiang.poll()

    def stand(target,bias=0):
        terrain.pos = target['x'],target['y'],target['z'],target['layer']+bias
        h.late_story_poll(world,dungeon)

    def submit(qid):
        packets = h.submit(qid)
        case.assertEqual((h.store.state.story_opening['wanxiang']['quest'],
                          h.store.state.story_opening['wanxiang']['bits']),
                         (branch.PATH[branch.PATH.index(qid)+1],0))
        reject(qid)
        saved()
        return packets

    def wait(qid,duration):
        since = h.store.state.story_opening['wanxiang']['since']
        clock.now = since+duration-.001
        case.assertNotIn(q.EVENT_NOTIFY,map(op,poll()))
        reject(qid)
        clock.now = since+duration
        case.assertIn(q.EVENT_NOTIFY,map(op,poll()))
        submit(qid)

    def talk(qid):
        target, = branch.TASKS[qid]['targets']
        stand(target,1)
        actor = world.points[str(target['instance'])]['actor']
        raw = struct.pack('>IQi',qid,actor,target['index'])
        case.assertNotIn(q.EVENT_NOTIFY,map(op,h.send(q.NPC_TALK_REQ,raw)))
        reject(qid)
        stand(target)
        case.assertIn(0xce5,map(op,h.send(0xcdc,struct.pack('>Q',actor))))
        case.assertIn(q.EVENT_NOTIFY,map(op,h.send(q.NPC_TALK_REQ,raw)))
        submit(qid)

    def area(qid):
        target, = branch.TASKS[qid]['targets']
        stand(target['region'],1)
        case.assertNotIn(q.EVENT_NOTIFY,map(op,poll()))
        reject(qid)
        stand(target['region'])
        case.assertIn(q.EVENT_NOTIFY,map(op,poll()))
        submit(qid)

    def relog(qid):
        nonlocal story,world,dungeon
        previous = saved()
        old_session,old_store = h.session,h.store
        old_session.close(release_connection=False)
        h.session = h.fixture.session = h.fixture.fresh()
        case.addCleanup(h.session.close,release_connection=False)
        h.fixture.login(h.session)
        packets = h.fixture.select(h.session,h.role)
        scene = decode_scene(next(packet for packet in packets if op(packet)==0x3fd))
        case.assertEqual((scene['actor'],scene['map_id']),(actor,10007))
        h.store,h.role = h.session.active[2].store,h.session.role
        case.assertIsNot(h.session,old_session)
        case.assertIsNot(h.store,old_store)
        world,dungeon = h.session.npcs,h.session.dungeon
        world.terrain = dungeon.terrain = terrain
        terrain.pos = tuple(scene[key] for key in ('x','y','z','layer'))
        dungeon.clock = clock
        skills = h.session.active[0]
        skills.clock = skills.entry_skills.clock = clock
        story = h.session.calendar.force_quick.story
        story.quick.clock = clock
        packets.extend(h.late_story_load(scene['map_id']))
        case.assertEqual(h.store.state,previous)
        case.assertEqual((h.store.state.story_opening['wanxiang']['quest'],
                          h.store.state.story_opening['wanxiang']['bits']),(qid,0))
        case.assertIn(q.SNAPSHOT,map(op,packets))
        saved()

    reject(41601)
    wait(64001,13)
    talk(64002)
    area(64003)
    talk(64004)
    relog(64005)
    wait(64005,10)
    talk(64006)
    wait(64007,12)
    submit(41601)
    case.assertIn(0x3fd,map(op,poll()))
    pending = h.store.state.travel['pending']
    case.assertEqual((pending['teleport_id'],pending['target']['layer']),(260808,1))
    terrain.pos = tuple(pending['target'][k] for k in ('x','y','z','layer'))
    h.late_story_load(10007)
    case.assertIsNone(h.store.state.travel['pending'])
    case.assertNotIn(0x3fd,map(op,poll()))
    relog(64008)
    case.assertNotIn(0x3fd,map(op,poll()))
    area(64008)
    talk(64009)
    talk(64010)
    wait(64011,3)
    relog(64012)
    wait(64012,26)
    wait(64013,16)
    talk(64014)
    wait(64015,9)
    submit(41602)
    case.assertEqual(h.store.state.story_opening['wanxiang']['quest'],64016)
    reject(64016)
    reject(41603)
    case.assertEqual(h.store.state.wallets,before.wallets)
    case.assertEqual(h.store.state.items,before.items)
    case.assertEqual({k:v for k,v in h.store.state.story_opening.items() if k!='wanxiang'},
                     {k:v for k,v in before.story_opening.items() if k!='wanxiang'})
    primary.validate(h.store.state.story_opening)
    saved()


class Public63ReplayTests(unittest.TestCase):
    def replay(self,career):
        h = opening.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        transfer = min((r for r in tables()[1].values() if int(r['MapId'])==10007),
                       key=lambda r:(int(r['PosX'])-250317)**2+(int(r['PosY'])-310184)**2)
        world,dungeon,terrain,clock = h.late_story_fixture(17959,career,int(transfer['TransferId']))
        self.addCleanup(h.session.close,release_connection=False)
        h.late_story_load(10007)
        story = h.session.calendar.force_quick.story
        clock.now = story.quick.clock()
        story.quick.clock = clock
        state = copy.deepcopy(h.store.state)
        state.story_opening['wanxiang'].update(quest=64001,since=int(clock.now)+1,bits=0)
        h.store._commit(state)
        continue_public63(self,h,world,dungeon,terrain,clock)

    def test_shaolin_public63(self):
        self.replay(6)

    def test_conglong_public63(self):
        self.replay(10)

    def test_changsheng_public63(self):
        self.replay(12)
