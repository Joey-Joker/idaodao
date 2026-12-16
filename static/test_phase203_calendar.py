"""获批的北京时间周一日历：原字段、获得时间、有效投影及原动作调度。"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import json, struct, sys, unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/mall'), str(ROOT / 'static/learning')]
import title_item_catalog as original
import title_actor_protocol as actor_wire
import wardrobe_title as titles
from achievement_state import ensure
from native_item_lifetime import initial_fields
from native_items import NormalItem
from skill_protocol import response
from static import test_phase188_batch as prior
from static import test_phase194_batch as lifetime
from static.test_career_session_integration import partner_request
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
STAGE = OUT / 'phase203_title_consumers_batch_20261205'
BEIJING = timezone(timedelta(hours=8))
CALENDAR_SOURCES = ('2490927', '2490928', '2490929', '3000107', '3000108', '3000109',
                    '3000110', '40103035', '40103037', '40103039', '40103041')
read = lambda path: json.loads(Path(path).read_bytes())


def beijing_stamp(year, month, day, hour=0, minute=0, second=0):
    return int(datetime(year, month, day, hour, minute, second, tzinfo=BEIJING).timestamp())


class CalendarRules(unittest.TestCase):
    def test_all82_original_title_fields_arrays_and_approved_local_policy_are_preserved(self):
        data = original.resources()
        baseline = read(STAGE / 'baseline.json')
        investigation = read(OUT / 'phase193_title_lifetime_investigation_20261205.json')
        sources = {key: entry for key, entry in investigation['per_source'].items()
                   if entry['original_title_cfg']['nExpireDateArray']}
        self.assertEqual(len(sources), 82)
        self.assertEqual(set(data['title_calendars']), {str(e['title_id']) for e in sources.values()})
        self.assertEqual(set(baseline['calendar_sources']), set(CALENDAR_SOURCES))
        self.assertEqual(set(sources) & set(baseline['sources']), set(CALENDAR_SOURCES))
        self.assertEqual(set(sources) & set(data['items']), set(CALENDAR_SOURCES))
        policy = data['calendar_policy']
        self.assertEqual(policy['kind'], 'approved_local_calendar_policy')
        self.assertEqual(policy['approved_date'], '2026-12-05')
        self.assertEqual(policy['timezone'], 'Asia/Shanghai')
        self.assertEqual(policy['utc_offset_seconds'], 28800)
        self.assertEqual(policy['local_rule'], 'beijing_monday_0000_next_week')
        for key, entry in sources.items():
            with self.subTest(source=key):
                tk = str(entry['title_id'])
                definition = entry['original_title_cfg']
                self.assertEqual(len(definition), 21)
                self.assertEqual(data['actor_titles'][tk]['definition'], definition)
                self.assertEqual(baseline['calendar_definitions'][tk]['definition'], definition)
                self.assertEqual(data['title_calendars'][tk]['nExpireDateArray'], definition['nExpireDateArray'])
                self.assertEqual(definition['nExpireDateArray'], [0, 0, 0, 23, 7])
                self.assertEqual(data['title_calendars'][tk]['local_rule'], policy['local_rule'])
                self.assertNotIn(tk, data['title_lifetimes'])
                if key in CALENDAR_SOURCES:
                    self.assertEqual(data['items'][key]['item'], entry['original_item_projection'])
                    self.assertEqual(data['items'][key]['policy'], entry['original_policy'])
                    self.assertEqual(baseline['source_records'][key]['row'], entry['original_item233'])
                    self.assertFalse(definition['nSpell_id'])
                else:
                    self.assertTrue(definition['nSpell_id'])
        print('PHASE203_CALENDAR_ORIGINAL82_FULL_TITLE_FIELDS_LOCAL_POLICY_AND_SOURCE11')

    def test_all82_beijing_weekend_exact_monday_and_cross_year_projection_without_history_mutation(self):
        data = original.resources()
        ids = sorted(map(int, data['title_calendars']))
        slots = ids[:8]
        cases = (
            ((2026, 12, 4, 12), (2026, 12, 7)),
            ((2026, 12, 5), (2026, 12, 7)),
            ((2026, 12, 6), (2026, 12, 7)),
            ((2026, 12, 6, 23, 59, 59), (2026, 12, 7)),
            ((2026, 12, 7), (2026, 12, 14)),
            ((2026, 12, 7, 0, 0, 1), (2026, 12, 14)),
            ((2026, 12, 31, 23, 59, 59), (2027, 1, 4)),
            ((2027, 1, 3, 23, 59, 59), (2027, 1, 4)),
            ((2023, 12, 31, 23, 59, 59), (2024, 1, 1)),
            ((2024, 1, 1), (2024, 1, 8)),
        )
        self.assertEqual(datetime.fromtimestamp(beijing_stamp(2026, 12, 7), timezone.utc),
                         datetime(2026, 12, 6, 16, tzinfo=timezone.utc))
        for acquired_date, expiry_date in cases:
            stamp, deadline = beijing_stamp(*acquired_date), beijing_stamp(*expiry_date)
            state = SimpleNamespace(achievements=dict(titles={str(tid): stamp for tid in ids},
                                                      selected_titles=list(slots)),
                                    fashion_owned={}, wardrobe_title_slot=None)
            before = deepcopy(vars(state))
            with self.subTest(acquired=acquired_date, expiry=expiry_date):
                for now in (stamp, deadline - .001, deadline, deadline + .001):
                    active = now < deadline
                    self.assertEqual(titles.expired(state, now), set() if active else {(tid, stamp) for tid in ids})
                    self.assertEqual(titles.owned(state, now=now), set(ids) if active else set())
                    self.assertEqual(titles.selected(state, now=now), slots if active else [0] * 8)
                    packet, = titles.initial(state, now=now)
                    actual_slots, owned, stamps = lifetime.decode_initial(packet)
                    self.assertEqual(actual_slots, slots if active else [0] * 8)
                    self.assertEqual(owned, set(ids) if active else set())
                    self.assertEqual([stamps[tid] for tid in ids], [stamp if active else 0] * len(ids))
                    self.assertEqual(actor_wire.decode(titles.actor_wire(state, now=now))[1],
                                     tuple(slots if active else [0] * 8))
                    self.assertEqual(vars(state), before)
        print('PHASE203_CALENDAR82_BEIJING_WEEKEND_MONDAY_EXACT_CROSS_YEAR_HISTORY_PRESERVED')


class CalendarSessions(unittest.TestCase):
    fixture = prior.BatchSessions.fixture

    def test_all11_real_source_get_acquired_initial_eight_selection_slots_and_exact_calendar_expiry(self):
        baseline = read(STAGE / 'baseline.json')
        self.assertEqual(set(baseline['calendar_sources']), set(CALENDAR_SOURCES))
        f, session, mall = self.fixture()
        self.addCleanup(session.close)
        for index, key in enumerate(CALENDAR_SOURCES):
            entry = baseline['entries'][key]
            tid = entry['title_id']
            stamp = beijing_stamp(2026, 12, 6, 23, 59, 59) + index * 7 * 86400
            deadline = beijing_stamp(2026, 12, 7) + index * 7 * 86400
            self.assertLess(f.wall[0], stamp)
            f.wall[0] = stamp
            f.mono[0] += 1
            f.tick += 1
            draft = deepcopy(mall.store.state)
            progress = ensure(draft)
            progress['titles'] = {}
            progress['selected_titles'] = [0] * 8
            draft.wardrobe_title_slot = None
            expiry, duration = initial_fields(int(key), stamp)
            self.assertEqual((expiry, duration), (stamp + 604800, 0))
            draft.items = [NormalItem(int(key), 5, 1, 7, flags=index % 2,
                                      expire_time=expiry, expire_duration=duration)]
            mall.store._commit(draft)
            mall._restore()
            with self.subTest(source=key, title=tid):
                packets = session.handle_request(0x3e80, request(tick=f.tick, actor=f.actor, indices=(), amounts=()))
                self.assertEqual(result(packets), 0, (key, f.case.events[-3:]))
                self.assertFalse(mall.store.state.items)
                self.assertEqual(mall.store.state.achievements['titles'][str(tid)], stamp)
                self.assertIn(response(0xc1d, struct.pack('>HI', tid, stamp)), packets)
                initial = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0xc1f)
                selected, owned, stamps = lifetime.decode_initial(initial)
                self.assertEqual(selected, [0] * 8)
                self.assertIn(tid, owned)
                self.assertEqual(stamps[tid], stamp)
                self.assertNotEqual(stamps[tid], deadline)
                for slot in range(8):
                    slots = [0] * 8
                    slots[slot] = tid
                    raw = partner_request(0xc1e, f.actor, struct.pack('>8H', *slots))
                    selected_packets = session.handle_request(0xc1e, raw)
                    self.assertIn(response(0xc21, bytes(1) + struct.pack('>8H', *slots)), selected_packets)
                    self.assertEqual(titles.selected(mall.store.state, now=f.wall[0]), slots)
                f.wall[0] = deadline - .001
                self.assertEqual(session.fashion.expire(), [])
                self.assertIn(tid, titles.owned(mall.store.state, now=f.wall[0]))
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                f.wall[0] = deadline
                expired = session.fashion.expire()
                self.assertIn(response(0xc20, struct.pack('>H', tid)), expired)
                self.assertIn(response(0xc21, bytes(17)), expired)
                self.assertEqual(actor_wire.decode(next(p for p in expired
                    if int.from_bytes(p[4:8], 'big') == 0xda3 and p[22] == 19)[23:]), ('', (0,) * 8))
                initial = next(p for p in expired if int.from_bytes(p[4:8], 'big') == 0xc1f)
                selected, owned, stamps = lifetime.decode_initial(initial)
                self.assertEqual(selected, [0] * 8)
                self.assertNotIn(tid, owned)
                self.assertEqual(stamps[tid], 0)
                self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (before, saved))
                self.assertEqual(mall.store.state.achievements['titles'][str(tid)], stamp)
                self.assertEqual(session.fashion.expire(), [])
                self.assertEqual(session.handle_request(0xc1e, raw), [])
                self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (before, saved))
        print('PHASE203_CALENDAR_REAL11_GET_AND_ACQUIRED_INITIAL_EIGHT_SLOTS_EXACT_EXPIRY')


class CalendarActions(unittest.TestCase):
    clocked = lifetime.boundary.FashionExpiryBoundaryTests.clocked
    relayed = lifetime.boundary.FashionExpiryBoundaryTests.relayed

    def test_calendar_only_received_frame_schedules_original_expiry_action_without_wear_or_duration_titles(self):
        boundary = lifetime.boundary
        baseline = read(STAGE / 'baseline.json')
        entries = {key: baseline['entries'][key] for key in CALENDAR_SOURCES}
        now = datetime.now(BEIJING)
        monday = (now + timedelta(days=7 - now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        deadline = int(monday.timestamp())
        stamp = deadline - 4
        native_case = boundary.AzhuCase

        def calendar_input(*args, **kwargs):
            prepare = kwargs['prepare_before_mechanic']
            def initialize_input(x):
                commit = x.store._commit
                with patch.object(x.store, '_commit', side_effect=lambda draft:
                                  x.r.document_mechanics.initializing_request(commit, draft)):
                    prepare(x)
                    draft = deepcopy(x.store.state)
                    progress = ensure(draft)
                    progress['titles'] = {str(e['title_id']): stamp for e in entries.values()}
                    progress['selected_titles'] = [e['title_id'] for e in list(entries.values())[:8]]
                    draft.wardrobe_title_slot = None
                    draft.fashion_owned = {key: 0 for key in draft.fashion_owned}
                    x.r._commit(draft)
                    x.c.active[2]._restore()
                    x.title_stamps = {(e['title_id'], stamp) for e in entries.values()}
            return native_case(*args, **(kwargs | dict(prepare_before_mechanic=initialize_input)))

        with (patch.object(boundary, 'AzhuCase', side_effect=calendar_input),
              patch.object(boundary, 'time', SimpleNamespace(time=lambda: stamp))):
            x = boundary.FashionExpiryBoundaryTests.case(self, book=False)
        self.assertEqual(x.deadline, deadline)
        state = x.store.state
        self.assertFalse(any(state.fashion_owned.values()))
        self.assertFalse(state.head_print.get('timed'))
        self.assertFalse(any(item.expire_time for item in (*state.items, *state.equipped, *state.wenxin_collection)))
        self.assertFalse(set(state.achievements['titles']) & original.resources()['title_lifetimes'].keys())
        self.assertTrue(set(state.achievements['titles']) <= original.resources()['title_calendars'].keys())
        self.assertFalse(x.c.profile.get('_title_wear_buffs'))
        for entry in entries.values():
            self.assertEqual((entry['title']['nSpell_id'], entry['title']['nWear_buff_id']), (0, 0))
        self.assertFalse(titles.expired(state, x.wall()))
        x.advance_samples(x.deadline - x.wall() + .1)
        x.clock.advance(.1)
        with self.clocked(x):
            raw = x.request(0x48f, bytes(1))
            frame, received_boundary = x.replay.receive_frames(boundary.FrameReader(), boundary.wire(raw))[0]
            self.assertEqual(x.replay.respond_received(frame, received_boundary), [])
        rows = list(x.c._azhu_actions.pending)
        self.assertEqual([row.callback for row in rows], [x.c._action_fashion_expiry, x.c._complete_request])
        self.assertTrue(all(row.boundary is received_boundary for row in rows))
        x.advance_samples(.2)
        with self.relayed(x) as records:
            packets = x.c.poll_azhu_actions()
        self.assertEqual(len(records), 1)
        receipt, relay, following = records[0]
        self.assertEqual(receipt.prepared.titles, frozenset(x.title_stamps))
        self.assertFalse(receipt.committed)
        self.assertIsNone(receipt.effects.stage)
        self.assertIsNone(receipt.profile_install)
        self.assertIs(receipt.after, receipt.action.before.before_store)
        self.assertIs(following.read.before_store, receipt.after)
        self.assertEqual(receipt.after.achievements['titles'], {str(tid): stamp for tid, stamp in x.title_stamps})
        self.assertEqual(x.c.fashion.title_expiry_seen, x.title_stamps)
        self.assertEqual({struct.unpack_from('>H', p, 12)[0] for p in packets
                          if int.from_bytes(p[4:8], 'big') == 0xc20}, {tid for tid, _ in x.title_stamps})
        self.assertIn(response(0xc21, bytes(17)), packets)
        initial = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0xc1f)
        slots, owned, stamps = lifetime.decode_initial(initial)
        self.assertEqual(slots, [0] * 8)
        for tid, _ in x.title_stamps:
            self.assertNotIn(tid, owned)
            self.assertEqual(stamps[tid], 0)
        self.assertEqual(rows[0].completed[1].action.at, rows[1].completed[1].action.at)
        self.assertFalse(x.c._azhu_actions.pending)
        print('PHASE203_CALENDAR_ONLY_RECEIVED_ACTION11_ORIGINAL_BOUNDARY_NO_WEAR_NO_EXTRA_STORE')
