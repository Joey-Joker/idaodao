"""燕云末两父任务的隔离 Store 恢复契约；不证明 fresh chain。"""
from contextlib import contextmanager
import copy
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_mainline_yanyun_terminal_round8_recovery_20261126'
MODE = os.environ.get('YYTERMINAL_MODE', 'candidate')
assert MODE in ('baseline', 'candidate', 'production')
RUNTIME_ROOT = ROOT if MODE == 'production' else WORK / MODE
sys.path[:0] = [str(ROOT)] if MODE == 'production' else [str(RUNTIME_ROOT), str(ROOT)]
import story_opening as main
import native_purchase_store as purchase
import native_world_npcs
import quest_protocol as quest
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore
from money_protocol import build_money_sync
from static.audit_story_career_modern_bridge import HEADER, REQUEST_HEADER, CHILD, attrs

RUNTIME_SOURCES = {name: str(Path(sys.modules[name].__file__).resolve()) for name in (
    'story_opening', 'native_purchase_store', 'native_world_npcs', 'quest_protocol')}
assert Path(RUNTIME_SOURCES['story_opening']) == RUNTIME_ROOT / 'story_opening.py'
assert Path(RUNTIME_SOURCES['native_world_npcs']) == RUNTIME_ROOT / 'native_world_npcs.py'
if MODE == 'production':
    assert all(Path(p).parent == ROOT for p in RUNTIME_SOURCES.values())
PREPARED = json.loads((WORK / 'prepared.json').read_bytes())
OBSERVED = []
ACTOR = 900000000000043
NPC = 900000000001555
NOW = 1700000000


def progress(qid, bits=0):
    path = main.SCHOOL_PATHS[3]
    return dict(quest=qid, bits=bits, since=NOW, route=3, receipt=[
        'a'*32 + '.' + format(q, '064x') for q in path[:path.index(qid)] if q in main.PAID])


def request(mid, body):
    return struct.pack('>IIQQI', 28+len(body), mid, 1, ACTOR, mid) + body


def op(packet):
    return int.from_bytes(packet[4:8], 'big')


def statuses(packets):
    return [struct.unpack_from('>Ii', p, 12) for p in packets if op(p) == quest.COMMIT_RSP]


@contextmanager
def checkpoint(qid, bits=0, *, level=120, map_id=10004):
    stores = WORK / 'stores'
    stores.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f'{MODE}_{qid}_', dir=stores) as folder:
        store = PurchaseStore(Path(folder) / 'isolated_actor.json', ACTOR,
            {100: ItemPolicy('normal', 10)}, initial_wallets={'bound_silver':73},
            initial_items=(NormalItem(100, 1, 3, 0),))
        state = copy.deepcopy(store.state)
        state.story_opening = progress(qid, bits)
        store._commit(state)
        point = dict(template_id=10102085, instance_id=1555)
        world = SimpleNamespace(map_id=map_id, ready=True, talking=NPC,
            interaction_point=lambda npc: point if npc == NPC else None)
        c = SimpleNamespace(npcs=world, scene_ready=True,
            travel=SimpleNamespace(location=dict(map_id=map_id)), experience=None)
        role = dict(actor_id=ACTOR, career=3, level=level)
        mall = SimpleNamespace(store=store, actor=ACTOR)
        mall.money = lambda: build_money_sync(ACTOR, [0, store.state.wallets['bound_silver'], *([0]*36)])
        quick = SimpleNamespace(c=c, role=role, mall=mall, clock=lambda: NOW, nonce='b'*32)
        def snapshot(state):
            accepted, finished = main.rows(state.story_opening, role['level'], NOW)
            return quest.build_snapshot(ACTOR, NOW, accepted=accepted, committed=finished)
        quick.snapshot = snapshot
        yield store, main.StoryOpening(quick)


def submit(story, qid):
    return story.handle(quest.COMMIT_REQ, request(quest.COMMIT_REQ, struct.pack('>IBI', qid, 0, 0)))


def talk(story, *, index=0, npc=NPC):
    return story.handle(quest.NPC_TALK_REQ,
        request(quest.NPC_TALK_REQ, struct.pack('>IQi', 2246, npc, index)))


class YanyunTerminalRecoveryTests(unittest.TestCase):
    def cold(self, store):
        return PurchaseStore(store.path, store.actor, store.policies)

    def unchanged(self, store, identity, before, raw):
        self.assertIs(store.state, identity)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assertEqual(self.cold(store).state, before)
        self.assertEqual(list(store.path.parent.glob('*.tmp')), [])

    def test_original_two_parent_bytes_bindings_rewards_and_terminal_path(self):
        self.assertEqual(PREPARED['qids'], [2246,2245,2241,2240])
        self.assertEqual(main.SCHOOL_PATHS[3][-4:], (2246,2245,2241,2240))
        for rec in PREPARED['records']:
            with self.subTest(parent=rec['parent']):
                raw = Path(rec['retained']).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), rec['sha256'])
                with Path(PREPARED['source']['table']).open('rb') as source:
                    source.seek(rec['offset'])
                    self.assertEqual(source.read(rec['end_offset']-rec['offset']), raw)
                header = attrs(HEADER.match(raw)[0])
                self.assertEqual((header['dwQuestID'],header['dwGroupID']), (str(rec['parent']),'64'))
                self.assertEqual(header,rec['original_header'])
                reward = main.REWARDS[rec['parent']]
                self.assertEqual(reward['silver'],int(header['nMoneyReward']))
                self.assertEqual(reward['experience'],int(header['nExpReward']))
                self.assertEqual((reward['silver'],reward['experience'],reward['goods']), (1800,0,[]))
                child, = list(CHILD.finditer(raw))
                indices = [int(v) for v in re.findall(rb'<vecRequestIndex v="([0-9]+)"/>',child[0])]
                self.assertEqual(indices,[0])
                qid = int(attrs(child[0])['nID'])
                target, = main.SCHOOL_TARGETS[qid]
                req, = [attrs(m[0]) for m in REQUEST_HEADER.finditer(raw)]
                self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                    (int(req['requestIndex']),req['enumGoal'],int(req['dwGoalParam1']),int(req['nGoalParam2'])))
                self.assertFalse(main.SCHOOL_TARGETS[rec['parent']])
                self.assertNotIn(rec['parent'],main.PAID)
        self.assertEqual(main.TALKS[2246],{0:(10102085,1555)})
        self.assertEqual(main.SCHOOL_TARGETS[2241][0]['target'],120)
        self.assertEqual(main.TERMINAL_STAGES[2240],1)
        OBSERVED.append(dict(case='original_two_parents',requests=2,byte_spans=21941,pass_=True))

    def test_identical_candidate_inputs_and_empty_patch(self):
        for name,digest in PREPARED['frozen_inputs'].items():
            relative = Path('static' if name.endswith('.json') else '') / name
            for mode in ('baseline','candidate'):
                raw = (WORK / mode / relative).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),digest)
        self.assertEqual((WORK / 'candidate.patch').read_bytes(),b'')

    def test_dialogue_invalid_npc_index_map_scene_and_pending_are_noops(self):
        cases = ('wrong_npc','wrong_index','not_talking','wrong_template','wrong_instance','wrong_map','scene_not_ready','pending')
        for case in cases:
            with self.subTest(case=case), checkpoint(2246) as (store,story):
                fields = {}
                if case == 'wrong_npc': fields['npc'] = NPC+1
                elif case == 'wrong_index': fields['index'] = 1
                elif case == 'not_talking': story.quick.c.npcs.talking = None
                elif case in ('wrong_template','wrong_instance'):
                    point = dict(template_id=10102086 if case=='wrong_template' else 10102085,
                        instance_id=1556 if case=='wrong_instance' else 1555)
                    story.quick.c.npcs.interaction_point = lambda npc: point
                elif case == 'wrong_map': story.quick.c.travel.location['map_id'] = 10001
                elif case == 'scene_not_ready': story.quick.c.scene_ready = False
                elif case == 'pending': store.state.travel['pending'] = dict(test_only=True)
                identity, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
                packets = talk(story,**fields)
                self.assertNotIn(quest.EVENT_NOTIFY,list(map(op,packets)))
                self.assertIs(store.state,identity)
                self.assertEqual(store.state,before)
                self.assertEqual(store.path.read_bytes(),raw)
                OBSERVED.append(dict(case=case,quest=2246,no_advance=True))

    def test_dialogue_atomic_replace_failure_retry_duplicate_and_cold_store(self):
        with checkpoint(2246) as (store,story):
            identity, before, raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
            with patch.object(purchase.legacy,'atomic_replace',side_effect=OSError('isolated dialogue replace fault')) as fail:
                packets = talk(story)
                fail.assert_called_once()
            self.assertNotIn(quest.EVENT_NOTIFY,list(map(op,packets)))
            self.unchanged(store,identity,before,raw)
            packets = talk(story)
            self.assertEqual(list(map(op,packets)).count(quest.EVENT_NOTIFY),1)
            expected = copy.deepcopy(before)
            expected.story_opening['bits'] = 1
            self.assertEqual(store.state,expected)
            self.assertEqual(self.cold(store).state,expected)
            saved = store.path.read_bytes()
            self.assertNotIn(quest.EVENT_NOTIFY,list(map(op,talk(story))))
            self.assertEqual(store.path.read_bytes(),saved)
            OBSERVED.append(dict(case='dialogue_replace_failure_retry',quest=2246,success_event_once=True,cold=True))

    def test_level_119_rejects_120_advances_once_across_map_then_cold_store(self):
        with checkpoint(2241,level=119,map_id=10001) as (store,story):
            identity, before, raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
            self.assertEqual(story.school_poll(store.state.story_opening),[])
            self.assertEqual(statuses(submit(story,2241)),[(2241,-1)])
            self.unchanged(store,identity,before,raw)
            story.quick.role['level'] = 120
            packets = story.school_poll(store.state.story_opening)
            self.assertEqual(list(map(op,packets)).count(quest.EVENT_NOTIFY),1)
            expected = copy.deepcopy(before)
            expected.story_opening['bits'] = 1
            self.assertEqual(store.state,expected)
            self.assertEqual(self.cold(store).state,expected)
            self.assertEqual(story.school_poll(store.state.story_opening),[])
            OBSERVED.append(dict(case='level119_120_cross_map',quest=2241,cold=True,success_event_once=True))

    def test_level_poll_atomic_replace_failure_retry_and_cold_store(self):
        with checkpoint(2241) as (store,story):
            identity, before, raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
            with patch.object(purchase.legacy,'atomic_replace',side_effect=OSError('isolated level replace fault')) as fail:
                with self.assertRaisesRegex(OSError,'isolated level replace fault'):
                    story.school_poll(store.state.story_opening)
                fail.assert_called_once()
            self.unchanged(store,identity,before,raw)
            packets = story.school_poll(store.state.story_opening)
            self.assertEqual(list(map(op,packets)).count(quest.EVENT_NOTIFY),1)
            self.assertEqual(self.cold(store).state,store.state)
            self.assertEqual(store.state.story_opening['bits'],1)
            self.assertEqual(story.school_poll(store.state.story_opening),[])
            OBSERVED.append(dict(case='level_poll_replace_failure_retry',quest=2241,cold=True))

    def test_four_submissions_atomic_failure_retry_rewards_duplicate_and_cold_store(self):
        for qid,bits,following,done,silver in ((2246,1,2245,0,0),(2245,0,2241,0,1800),
                (2241,1,2240,0,0),(2240,0,2240,1,1800)):
            with self.subTest(quest=qid),checkpoint(qid,bits) as (store,story):
                identity, before, raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
                with patch.object(purchase.legacy,'atomic_replace',side_effect=OSError('isolated commit replace fault')) as fail:
                    failed = submit(story,qid)
                    fail.assert_called_once()
                self.assertEqual(statuses(failed),[(qid,-1)])
                self.assertNotIn(quest.EVENT_NOTIFY,list(map(op,failed)))
                self.unchanged(store,identity,before,raw)
                success = submit(story,qid)
                self.assertEqual(statuses(success),[(qid,0)])
                self.assertEqual((store.state.story_opening['quest'],store.state.story_opening['bits']),(following,done))
                self.assertEqual(store.state.wallets,dict(before.wallets,bound_silver=73+silver))
                for field in ('items','actor_experience','gm_history','receipts'):
                    self.assertEqual(getattr(store.state,field),getattr(before,field))
                self.assertEqual(store.state.story_opening['receipt'],before.story_opening['receipt'])
                self.assertEqual(self.cold(store).state,store.state)
                identity, completed, saved = store.state,copy.deepcopy(store.state),store.path.read_bytes()
                self.assertEqual(statuses(submit(story,qid)),[(qid,-1)])
                self.unchanged(store,identity,completed,saved)
                held,finished = main.rows(store.state.story_opening,120,NOW)
                self.assertIn(qid,finished)
                if qid == 2240:
                    self.assertEqual(held,[])
                    self.assertEqual(story.poll(),[])
                OBSERVED.append(dict(case='submission_replace_failure_retry',quest=qid,following=following,
                    reward_silver=silver,cold=True,duplicate_rejected=True,assets_and_receipts_exact=True))


if __name__ == '__main__':
    started = time.perf_counter()
    program = unittest.main(exit=False,verbosity=2)
    result = program.result
    (WORK / f'{MODE}_core_result.json').write_text(json.dumps(dict(mode=MODE,
        runtime_sources=RUNTIME_SOURCES,tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),
        seconds=round(time.perf_counter()-started,3),success=result.wasSuccessful(),observations=OBSERVED,
        failed_methods=[t.id() for t,_ in result.failures],error_methods=[t.id() for t,_ in result.errors]),
        ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    raise SystemExit(not result.wasSuccessful())
