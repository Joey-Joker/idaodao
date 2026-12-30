"""真实临时帮派存档的榜单、主体、周期及原生解码验证。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]
from emulate_empty_actor import CPU, OUTPUT
from native_items import NormalItem
from native_purchase_store import PurchaseStore, ItemPolicy
from native_role_store import save_roles
from native_social import NativeSocial
from role_appearance_store import store_path
from weekly_calendar_state import week_start
import native_gongli_ranking as ranking
import native_ranking_query_source as sources
import native_ranking_rewards as rewards
import native_ranking_snapshots as snapshots

WEEK = 7 * 86400
START = week_start(1795580000)


def request(mid, actor, body):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, actor, mid) + body


class FamilyRankingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.now = START + 100
        self.roles = [dict(actor_id=281475032260657 + i, name='排行角色' + str(i),
                           model=bytes(264).hex(), career=i, level=150,
                           map_id=10001, map_x=0, map_y=0, create_time=1) for i in range(4)]
        save_roles(self.root / 'offline_roles.json', self.roles)
        self.stores, self.services = [], []
        for i, role in enumerate(self.roles):
            store = PurchaseStore(store_path(self.root, role['actor_id']), role['actor_id'],
                {2002063: ItemPolicy('normal', 99, allowed_flags=(0, 1))},
                initial_items=[NormalItem(2002063, 1000 + i, 2, 0, flags=1)],
                initial_wallets={'bound_silver': 100000, 'silver': 200000},
                wall_clock=lambda: self.now)
            proposed = deepcopy(store.state)
            proposed.social['alliance_id'] = 6 if i == 2 else 5
            proposed.social['alliance_joined_at'] = self.now
            store._commit(proposed)
            service = NativeSocial(SimpleNamespace(store=store, actor=role['actor_id'], nonce='rank-family'),
                                   role, lambda *a, **kw: None)
            self.stores.append(store)
            self.services.append(service)
        self.families = []
        for i in range(3):
            result = self.services[i].create_family(self.roles[i]['actor_id'],
                dict(name='排行帮派' + str(i), word='', logo=1, npc=0), request_key=f'{i + 1:064x}')
            self.families.append(result['family']['id'])
            proposed = deepcopy(self.stores[i].state)
            proposed.social['owned_family']['exp'] = (500, 300, 900)[i]
            self.stores[i]._commit(proposed)
        proposed = deepcopy(self.stores[3].state)
        proposed.social.update(family_id=self.families[0], joined_at=self.now)
        self.stores[3]._commit(proposed)
        self.session = SimpleNamespace(role=self.roles[3], active=[None, None,
            SimpleNamespace(store=self.stores[3])], roles=SimpleNamespace(store=self.root / 'offline_roles.json'),
            social=self.services[3], ranking=snapshots.RankingSnapshots(self.root / 'ranking.json'))

    def query(self, mid, body):
        packet, = ranking.handle(mid, request(mid, self.session.role['actor_id'], body),
                                  self.session, None, None, snapshots=self.session.ranking)
        if mid in (ranking.DATA, ranking.SELF):
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x3a21840 if mid == ranking.DATA else 0x3a21fb0),
                             (0, len(packet) - 12))
            return packet, cpu
        return packet

    def advance(self):
        with patch.object(ranking, 'SUPPORTED_BOARDS', frozenset(ranking.FAMILY_BOARDS)):
            snapshots.advance_session(self.session, None, None)

    def test_world_deduplicates_members_filters_alliance_and_uses_family_subject(self):
        before = {path: path.read_bytes() for path in self.root.glob('*.json')}
        packet = self.query(ranking.COUNT, struct.pack('>Ii', 112, 1))
        self.assertEqual(struct.unpack('>iIiI', packet[12:]), (0, 112, 1, 2))
        _, cpu = self.query(ranking.DATA, struct.pack('>IiIIQ', 112, 1, 1, 20, 123))
        self.assertEqual((cpu.read(OUTPUT + 28, 8), cpu.read(OUTPUT + 28 + 0x35, 8)),
                         (self.families[0], 500))
        self.assertEqual(cpu.read(OUTPUT + 28 + 0x17a, 8), self.families[1])
        self.assertEqual(cpu.read(OUTPUT + 28 + 0x32, 1), 5)
        _, cpu = self.query(ranking.DATA, struct.pack('>IiIIQ', 113, 1, 1, 20, 0))
        self.assertEqual((cpu.read(OUTPUT + 28, 8), cpu.read(OUTPUT + 28 + 0x35, 8)),
                         (self.families[2], 900))
        packet, cpu = self.query(ranking.SELF, struct.pack('>Ii', 112, 1))
        self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 1)
        self.assertEqual(cpu.read(OUTPUT + 14, 8), self.families[0])
        packet, cpu = self.query(ranking.SELF, struct.pack('>Ii', 113, 1))
        self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 0)
        self.assertEqual(cpu.read(OUTPUT + 14, 8), 0)
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_week_snapshot_freezes_family_fields_and_never_builds_actor_effigies(self):
        self.advance()
        self.now = START + WEEK
        with patch('native_ranking_appearance.encode_role', side_effect=AssertionError('帮派不能编码角色雕像')):
            self.advance()
        build = self.session.ranking.settled(112, self.now)
        self.assertEqual(build['actors'], {})
        self.assertEqual(build['boards']['112'][0][:2], [self.families[0], 500])
        frozen = deepcopy(build)
        proposed = deepcopy(self.stores[0].state)
        proposed.social['owned_family'].update(name='周结算后改名', exp=1)
        self.stores[0]._commit(proposed)
        self.session.ranking = snapshots.RankingSnapshots(self.session.ranking.path)
        packet, cpu = self.query(ranking.SELF, struct.pack('>Ii', 112, 2))
        self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 1)
        self.assertEqual(cpu.read(OUTPUT + 14 + 0x35, 8), 500)
        self.assertEqual(cpu.bytes(OUTPUT + 14 + 8, 32).split(b'\0')[0].decode(), '排行帮派0')
        packet, cpu = self.query(ranking.SELF, struct.pack('>Ii', 112, 1))
        self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 2)
        self.assertEqual(cpu.read(OUTPUT + 14 + 0x33, 2), 1)
        adapter = sources.RankingQuerySource(self.session, None, None, self.session.ranking)
        self.assertEqual(adapter.self_rank(112, 2), 1)
        self.assertEqual(adapter.versions(112), ((self.now, self.now, 1),))
        self.assertEqual(adapter.period_actors(112, 1), ((), 0))
        self.assertEqual(adapter.period_actors(112, 2), ((), 0))
        self.assertEqual(self.session.ranking.settled(112, self.now), frozen)
        before = self.stores[3].path.read_bytes()
        packets = rewards.handle_local(rewards.GET, request(rewards.GET, self.roles[3]['actor_id'],
            struct.pack('>i', 112)), self.session, None, None, snapshots=self.session.ranking)
        self.assertEqual(packets[0][12:], struct.pack('>ii', 112, rewards.UNAVAILABLE))
        self.assertEqual(self.stores[3].path.read_bytes(), before)
        self.now += WEEK
        self.assertIsNone(self.session.ranking.settled(112, self.now))
        self.assertEqual(sources.RankingQuerySource(self.session, None, None,
            self.session.ranking).self_rank(112, 2), 0)

    def test_v1_actor_history_loads_read_only_then_saves_v2_family_rows(self):
        self.advance()
        path = self.session.ranking.path
        doc = json.loads(path.read_bytes())
        doc['version'] = 1
        actor = str(self.roles[0]['actor_id'])
        actor_build = dict(time=START, boards={'158': [[int(actor), 123, {}]]},
                           actors={actor: dict(level=150, career=0, instance='0001')})
        doc['tracking']['158'] = START
        doc['builds'] = [actor_build]
        path.write_text(json.dumps(doc), encoding='utf-8')
        raw = path.read_bytes()
        self.session.ranking = snapshots.RankingSnapshots(path)
        self.assertEqual(self.session.ranking.doc['version'], 1)
        self.assertEqual(path.read_bytes(), raw)
        self.now = START + WEEK
        self.advance()
        self.assertEqual(json.loads(path.read_bytes())['version'], 2)
        self.assertEqual(self.session.ranking.history(158), (actor_build,))
        doc = deepcopy(self.session.ranking.doc)
        doc['builds'][0]['boards']['112'][0][2]['family']['alliance'] = 6
        with self.assertRaisesRegex(ValueError, '帮派主体'):
            snapshots._validate(doc)
        doc = deepcopy(self.session.ranking.doc)
        doc['builds'][0]['boards']['112'][0][2]['family']['id'] = self.roles[0]['actor_id']
        with self.assertRaisesRegex(ValueError, '帮派主体'):
            snapshots._validate(doc)

    def test_membership_projection_accepts_approved_application_without_rewriting_member(self):
        proposed = deepcopy(self.stores[3].state)
        proposed.social.update(family_id=0, joined_at=0)
        self.stores[3]._commit(proposed)
        packet, _ = self.query(ranking.SELF, struct.pack('>Ii', 112, 1))
        self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 0)
        member = self.services[3]
        member.join_family(member.actor, self.families[0], '')
        self.services[0].join_list(self.services[0].actor, applicant_ids=[member.actor],
                                   agree=True, request_key='e' * 64)
        self.assertEqual(self.stores[3].state.social['family_id'], 0)
        before = self.stores[3].path.read_bytes()
        packet, cpu = self.query(ranking.SELF, struct.pack('>Ii', 112, 1))
        self.assertEqual(struct.unpack_from('>H', packet, 24)[0], 1)
        self.assertEqual(cpu.read(OUTPUT + 14, 8), self.families[0])
        self.assertEqual(self.stores[3].path.read_bytes(), before)

    def test_equal_scores_use_family_id_and_maximum_is_200(self):
        families = {i: dict(id=i, name='帮派', level=1, leader=i + 1, alliance=5, exp=500,
                            members=[]) for i in range(205, 0, -1)}
        rows = ranking._standings(self.session, (), 112, self.now, None, None, family_data=families)
        self.assertEqual(rows, [(i, 500) for i in range(1, 201)])


if __name__ == '__main__':
    unittest.main()
