"""真实领地战 target.prepare 与 NativeSocial 出勤结算的可释放锁序回归。"""
from concurrent.futures import Future
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from threading import Event, Lock, Thread, get_ident
from types import SimpleNamespace as NS
from unittest.mock import patch
import json
import socket
import struct
import sys
import time
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'),
                str(CORE / 'static/mall'), str(CORE / 'static/identity')]

from actor_activity_state import DAY
import family_manor as manor
import family_manor_battle as battle
import family_manor_bids as bids
import family_manor_raid as raid
import native_purchase_store as purchases
from static.skill_semantics import test_player_combat_session as fixture
from weekly_calendar_state import week_start
from native_raid_team import RaidTeam, Registry


class _ReleasedInversion(TimeoutError):
    pass


class _ObservedGuard:
    """保留同一个真实 RLock；仅观察进入阻塞等待的线程。"""
    def __init__(self, lock, name, race):
        self.lock, self.name, self.race = lock, name, race

    def acquire(self, blocking=True, timeout=-1):
        if self.lock.acquire(False):
            return True
        if not blocking:
            return False
        self.race.waiting(self.name)
        return self.lock.acquire(True, timeout)

    def release(self):
        return self.lock.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()

    def _is_owned(self):
        return self.lock._is_owned()


class _Race:
    def __init__(self, test):
        self.test = test
        self.target = test.b.thread.ident
        self.social = test.a.thread.ident
        self.entered, self.scene, self.outer_wait = Event(), Event(), Event()
        self.target_wait, self.inversion, self.abort = Event(), Event(), Event()
        self.target_done, self.social_done = Event(), Event()
        self.trace, self.trace_lock = [], Lock()
        self.started = time.monotonic()
        self.armed = True
        self.querying_presence = False

    def record(self, event, **values):
        with self.trace_lock:
            self.trace.append(dict(event=event, thread=get_ident(),
                                   ms=round((time.monotonic() - self.started) * 1000, 3),
                                   **values))

    def waiting(self, name):
        thread = get_ident()
        if thread == self.social:
            self.record('social_waits_guard', guard=name)
            self.outer_wait.set()
        elif thread == self.target:
            self.record('target_waits_guard', guard=name)
            self.target_wait.set()

    def prepare(self, original, request):
        self.record('real_target_prepare_entered',
                    owns_registry=self.test.x.registry.lock._is_owned())
        self.entered.set()
        deadline = time.monotonic() + 6
        # 新锁序可能已在 prepare 之前持有保存锁；观察竞争后就让它继续。
        while not (self.scene.is_set() or self.outer_wait.is_set()):
            if self.abort.wait(.01) or time.monotonic() >= deadline:
                raise AssertionError('NativeSocial 未到达实际锁竞争/出勤查询边界')
        return original(request)

    def scene_actors(self, original, *args, **kwargs):
        if get_ident() != self.social or not self.armed:
            return original(*args, **kwargs)
        self.armed = False
        self.record('social_attendance_query_entered', args=list(args),
                    owns_save_guard=purchases.purchase_save_guard._is_owned(),
                    owns_social=self.test.a.c.social.lock._is_owned())
        self.querying_presence = True
        self.scene.set()
        try:
            result = original(*args, **kwargs)
            self.record('social_attendance_query_completed', actors=sorted(result))
            return result
        finally:
            self.querying_presence = False

    def release_inversion(self):
        frame = sys._current_frames().get(self.target)
        stack = []
        while frame is not None and len(stack) < 14:
            stack.append([Path(frame.f_code.co_filename).name,
                          frame.f_lineno, frame.f_code.co_name])
            frame = frame.f_back
        waiting = self.target_wait.is_set()
        if waiting:
            self.inversion.set()
        self.record('registry_wait_timed_out_releasing_social',
                    target_waits_guard=waiting, target_stack=stack)
        raise _ReleasedInversion('出勤线程等 Registry，target.prepare 等 social/save_guard')


class _ObservedRegistry(_ObservedGuard):
    def acquire(self, blocking=True, timeout=-1):
        # 仅为真实 scene_actors 自己发起的 REG 获取加超时；不替它获取 REG。
        if get_ident() == self.race.social and self.race.querying_presence and blocking:
            if self.lock.acquire(timeout=2):
                return True
            self.race.release_inversion()
        return self.lock.acquire(blocking, timeout)


class AchievementBattlefieldLocksTests(unittest.TestCase):
    def setUp(self):
        self.day = week_start(1800000000) + DAY
        self.wall = [self.day - 8 * DAY]
        self.x = x = fixture.PlayerCombatSessionTests()
        self.addCleanup(self.close_fixture)
        with patch('native_mall.PurchaseStore', side_effect=lambda *a, **kw:
                   purchases.PurchaseStore(*a, **dict(kw, wall_clock=lambda: self.wall[0]))):
            x.setUp(role_level=200, target_role_level=200, careers=(0, 0))
        self.a, self.b = x.a, x.b
        self.assertNotEqual(self.a.thread.ident, self.b.thread.ident)
        self.site, self.source_site = 15, 10
        self.instance = raid.instance_id(self.day, self.site)
        self.world_path = x.f.root / manor.DISTRIBUTION_FILE

        def prepare_family(owner, camp):
            guild = x.create_league_guild(owner, camp)
            draft = deepcopy(owner.store.state)
            draft.social['owned_family'].update(money=100_000_000, jade=2000)
            draft.social['family_free_war'].update(day=self.wall[0], power=2400)
            owner.store._commit(draft)
            return guild

        self.guilds = tuple(owner.call(lambda owner=owner, camp=camp:
                           prepare_family(owner, camp))
                           for owner, camp in ((self.a, 5), (self.b, 6)))
        self.world_path.write_bytes(manor.encode_world(manor.blank_world(
            self.wall[0], {self.source_site: self.guilds[0], self.site: self.guilds[1]})))
        self.wall[0] = self.day + raid.OPEN
        for owner in (self.a, self.b):
            result, _ = owner.call(lambda owner=owner: owner.c.social.edit_family_elites(
                [owner.e.actor], grant=True, request_key='b' * 64))
            self.assertEqual(result, [[owner.e.actor, 0]])
        reply = self.a.request(bids.BID_REQ, struct.pack(
            '>BBqi', raid.KIND, self.site, raid.BASE_PRICE // bids.PRICE_UNIT, 0), flow=27100)
        self.assertEqual(reply[0], bids.bid_reply(site=self.site))
        self.wall[0] = self.day + raid.FIGHT_START
        self.a.call(lambda: self.a.c.social.family_manor_info(manor.INFO_REQ, site=self.site))
        self.map_id = battle.routes()[self.site]['map']
        for side, owner in enumerate((self.a, self.b), 1):
            reply = owner.request(battle.ENTER_REQ, struct.pack('>iB', self.site, raid.KIND),
                                  flow=27101)
            self.assertEqual(reply[0], battle.enter_reply(self.site, raid.KIND))
            owner.request(0xd47, struct.pack('>III', self.map_id, 0, 0))
            self.assertEqual(owner.call(lambda: owner.c.instance_id), self.instance)
            owner.x, owner.y = 191000 + side * 100, 146000
            owner.call(owner.sample)

        def prepare_source():
            profile = deepcopy(self.a.c.profile)
            profile['fight'][37] = 100000
            packets = self.a.c.sync_shenbing_profile(profile)
            self.a.c.world_mobs.rng.seed(15)
            return packets

        def prepare_target():
            profile = deepcopy(self.b.c.profile)
            profile['fight'][0] = profile['powers'][0] = 1000000
            packets = self.b.c.sync_shenbing_profile(profile)
            draft = deepcopy(self.b.store.state)
            draft.powers[0] = (800000, 1000000)
            self.b.store._commit(draft)
            self.b.effect.powers[0] = draft.powers[0]
            return packets

        for owner, prepare in ((self.a, prepare_source), (self.b, prepare_target)):
            for packet in owner.call(prepare):
                owner.send(packet)
        x.flush(2)
        self.wall[0] += raid.ELITE_SECONDS + 1
        sides = tuple(owner.call(lambda owner=owner: battle.pvp_identity(owner.c.world_mobs))
                      for owner in (self.a, self.b))
        self.assertEqual(sides, tuple(battle.CombatSide(
            self.day, self.site, self.guilds, side, True) for side in (1, 2)))
        self.assertFalse(x.service.relations.duels)

    def close_fixture(self):
        self.x.doCleanups()
        alive = {label: owner.thread.is_alive() for label in ('a', 'b')
                 if (owner := self.x.__dict__.get(label)) is not None}
        print(json.dumps(dict(event='fixture_threads_after_cleanup', alive=alive)), flush=True)
        self.assertFalse(any(alive.values()), alive)

    def enqueue(self, owner, callback):
        future = Future()
        owner.inbox.put((callback, future))
        return future

    def test_target_prepare_and_manor_attendance_complete_without_inversion(self):
        x, a, b = self.x, self.a, self.b
        hp_before = b.call(lambda: b.store.state.powers[0][0])
        x.cast(flow=27102)
        for _ in range(4):
            pending = [job for job in x.service.transfers.jobs.values()
                       if job.request.key.startswith(f'player:{fixture.ROOT}:27102:')]
            if pending:
                break
            x.now += .4
            for owner in (a, b):
                owner.call(owner.sample)
            a.pump()
        self.assertEqual(len(pending), 1, a.events[-12:])
        job, = pending
        self.assertEqual(job.status, 'pending')
        self.assertIsNotNone(x.service.relations.grants[job.request.payload['relation']].battlefield)
        race = _Race(self)
        target_future = social_future = None
        errors = {}
        frames = ()
        social_result = None
        original_prepare = b.c.player_combat.tx.prepare_target
        original_scene = x.registry.scene_actors
        real_save_guard = purchases.purchase_save_guard
        real_social_guard = a.c.social.lock
        self.assertIs(b.c.social.lock, real_social_guard)
        save_guard = _ObservedGuard(real_save_guard, 'save_guard', race)
        social_guard = _ObservedGuard(real_social_guard, 'social', race)
        try:
            with ExitStack() as patches:
                patches.enter_context(patch.object(x.registry, 'lock',
                    _ObservedRegistry(x.registry.lock, 'registry', race)))
                # 只为同一真实锁加观测；包含模块已导入的同一个 guard 别名。
                for module in tuple(sys.modules.values()):
                    if module is not None and vars(module).get('purchase_save_guard') is real_save_guard:
                        patches.enter_context(patch.object(module, 'purchase_save_guard', save_guard))
                for owner in (a, b):
                    patches.enter_context(patch.object(owner.c.social, 'lock', social_guard))
                patches.enter_context(patch.object(
                    b.c.player_combat.tx, 'prepare_target',
                    side_effect=lambda request: race.prepare(original_prepare, request)))
                patches.enter_context(patch.object(
                    x.registry, 'scene_actors',
                    side_effect=lambda *args, **kwargs:
                    race.scene_actors(original_scene, *args, **kwargs)))

                def receive():
                    try:
                        return b.c.player_combat.tx.poll()
                    finally:
                        race.target_done.set()
                        race.record('target_poll_returned')

                def settle_attendance():
                    try:
                        return a.c.social.family_manor_info(manor.INFO_REQ, site=self.site)
                    finally:
                        race.social_done.set()
                        race.record('social_query_returned')

                try:
                    target_future = self.enqueue(b, receive)
                    self.assertTrue(race.entered.wait(8), '真实 Service target.prepare 未进入')
                    social_future = self.enqueue(a, settle_attendance)
                    for label, future in (('social', social_future), ('target', target_future)):
                        try:
                            value = future.result(timeout=12)
                            if label == 'target':
                                frames = value
                            else:
                                social_result = value
                        except Exception as error:
                            errors[label] = error
                finally:
                    race.abort.set()
                    for label, future in (('social', social_future), ('target', target_future)):
                        if future is not None and not future.done():
                            try:
                                future.result(timeout=10)
                            except Exception as error:
                                errors[label] = error
        finally:
            race.record('race_released', target_done=race.target_done.is_set(),
                        social_done=race.social_done.is_set())
            print(json.dumps(dict(
                event='battlefield_lock_race', inversion=race.inversion.is_set(),
                errors={key: repr(value) for key, value in errors.items()},
                sources={name: sha256((CORE / name).read_bytes()).hexdigest() for name in (
                    'native_player_combat_service.py', 'native_player_combat_transfer.py',
                    'native_social.py', 'native_raid_team.py')}, trace=race.trace), ensure_ascii=False), flush=True)

        self.assertTrue(race.target_done.is_set(), '受方线程没有释放')
        self.assertTrue(race.social_done.is_set(), '领地结算线程没有释放')
        self.assertNotIn('target', errors, errors)
        self.assertTrue(job.target_committed, job.status)
        self.assertTrue(job.ack.accepted, job.ack)
        self.assertGreater(job.ack.value['plan']['damage'], 0)
        for packet in frames:
            b.send(packet)
        for packet in a.call(lambda: a.c.player_combat.tx.poll()):
            a.send(packet)
        self.assertEqual(job.status, 'settled')
        hp_after = b.call(lambda: tuple(b.store.state.powers[0]))
        self.assertEqual(hp_after, tuple(job.ack.value['plan']['new_hp']))
        self.assertEqual(hp_before - hp_after[0], job.ack.value['plan']['damage'])
        saved = json.loads(b.store.path.read_bytes())
        self.assertEqual(tuple(saved['powers']['0']), hp_after)
        if isinstance(errors.get('social'), _ReleasedInversion):
            # before 的超时退出不算成功；释放后补跑原查询，只验证存档仍可推进。
            a.call(lambda: a.c.social.family_manor_info(manor.INFO_REQ, site=self.site))
        else:
            self.assertNotIn('social', errors, errors)
            self.assertTrue(social_result)
        world = manor.decode_world(self.world_path.read_bytes())
        match = world['raids'][str(self.instance)]
        self.assertEqual(match['pair'], list(self.guilds))
        self.assertEqual(match['closed'], 0)
        self.assertEqual(match['short_since'], [self.wall[0], self.wall[0]])
        present = x.registry.scene_actors(self.map_id, self.instance, self.day)
        progress = {owner.e.actor: owner.call(lambda owner=owner: deepcopy(owner.store.state.social))
                    for owner in (a, b)}
        self.assertEqual(raid.attendance(match, present, progress), [1, 1])
        print(json.dumps(dict(event='persistent_semantics_checked', hp_before=hp_before,
                              hp_after=list(hp_after), damage=job.ack.value['plan']['damage'],
                              attendance=[1, 1], short_since=match['short_since'],
                              target_thread=b.thread.ident, social_thread=a.thread.ident)), flush=True)
        self.assertFalse(race.inversion.is_set(),
                         '已实际形成 Registry→social/save_guard 与 social/save_guard→Registry 环；超时已释放双方')
        self.assertEqual(errors, {}, errors)



class AchievementPresenceProgressTests(unittest.TestCase):
    def test_scene_actors_reads_latest_members_while_registry_waits_for_save(self):
        registry = Registry()
        actors = (0x1000000000073, 0x1000000000074)
        leases, members, servers = [], [], []
        for actor in actors:
            server, client = socket.socketpair()
            self.addCleanup(server.close)
            self.addCleanup(client.close)
            servers.append(server)
            member = dict(actor=actor, name='实时成员', career=0, level=130,
                          map_id=10001, instance=17, instance_opened_at=100,
                          x=100, y=100, hp=100, max_hp=100, mp=100, max_mp=100,
                          gongli=1, zhanli=1)
            members.append(member)
            leases.append(registry.register(actor, str(actor), server, member,
                                            scene='old-presence', ready=True))
        self.assertEqual(registry.scene_actors(10001, 17, 100), set(actors))
        for index, lease in enumerate(leases):
            members[index] = dict(members[index], map_id=10002, instance=18,
                                  instance_opened_at=101)
            registry.publish(lease, members[index], scene='new-presence', ready=index == 0)
        self.assertEqual(registry.scene_actors(10001, 17, 100), set())
        expected = {actors[0]}
        held, query_done = Event(), Event()
        errors, result = [], []

        def registry_then_save():
            try:
                with registry.lock:
                    held.set()
                    with purchases.purchase_save_guard:
                        pass
            except BaseException as error:
                errors.append(repr(error))

        def query():
            try:
                result.append((registry.scene_actors(10002, 18, 101),
                               registry.scene_population(10002, 18)))
            except BaseException as error:
                errors.append(repr(error))
            finally:
                query_done.set()

        holder = Thread(target=registry_then_save, name='battlefield-registry-waits-save', daemon=True)
        reader = Thread(target=query, name='battlefield-live-presence-reader', daemon=True)
        completed_while_blocked = False
        try:
            with purchases.purchase_save_guard:
                holder.start()
                self.assertTrue(held.wait(3), 'Registry 持有线程未启动')
                reader.start()
                completed_while_blocked = query_done.wait(2)
        finally:
            # SAVE 所属线程正常退出 with，释放旧路径；不跨线程强制 unlock。
            for thread in (holder, reader):
                if thread.ident is not None:
                    thread.join(5)
        print(json.dumps(dict(event='presence_progress',
                              completed_while_registry_waits_save=completed_while_blocked,
                              actual=[dict(actors=sorted(row[0]), population=row[1]) for row in result],
                              expected=dict(actors=sorted(expected), population=2),
                              holder_alive=holder.is_alive(), reader_alive=reader.is_alive(),
                              errors=errors)), flush=True)
        self.assertFalse(holder.is_alive())
        self.assertFalse(reader.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(result, [(expected, 2)])
        registry.publish(leases[1], members[1], scene='new-presence', ready=True)
        self.assertEqual(registry.scene_actors(10002, 18, 101), set(actors))
        servers[0].close()
        self.assertEqual(registry.scene_actors(10002, 18, 101), {actors[1]})
        self.assertFalse(registry.scene_actors(10002, 18, 100))
        self.assertTrue(completed_while_blocked,
                        'scene_actors 等待正在阻塞 SAVE 的 Registry，未独立返回实时成员')

    def test_presence_lifecycle_preserves_population_and_actor_filters(self):
        registry = Registry()
        actors = (0x1000000000173, 0x1000000000174)
        coordinators, members, teams = [], [], []
        for index, actor in enumerate(actors):
            server, client = socket.socketpair()
            self.addCleanup(server.close)
            self.addCleanup(client.close)
            member = dict(actor=actor, name='生命周期', career=0, level=130,
                          map_id=10001, instance=17, instance_opened_at=100,
                          x=100, y=100, hp=100, max_hp=100, mp=100, max_mp=100,
                          gongli=1, zhanli=1)
            c = NS(role=dict(actor_id=actor), session_nonce=str(actor), connection=server,
                   team_member=lambda member=member: deepcopy(member),
                   npcs=NS(scene='presence-lifecycle'), scene_ready=index == 0)
            team = c.team = RaidTeam(registry, c, lambda *args, **kwargs: None)
            coordinators.append(c)
            members.append(member)
            teams.append(team)
            self.addCleanup(team.detach)

        def check(label, map_id, instance, opened_at, population, expected):
            actual_population = registry.scene_population(map_id, instance)
            actual_actors = registry.scene_actors(map_id, instance, opened_at)
            self.assertEqual(actual_population, population, label)
            self.assertEqual(actual_actors, set(expected), label)
            return dict(stage=label, population=actual_population, actors=sorted(actual_actors))

        trace = [check('register_unready_still_populated', 10001, 17, 100, 2, actors[:1])]
        coordinators[1].scene_ready = True
        members[1]['instance_opened_at'] = 101
        teams[1].refresh_effects()
        trace.append(check('publish_other_opened_at', 10001, 17, 100, 2, actors[:1]))
        trace.append(check('actors_match_opened_at', 10001, 17, 101, 2, actors[1:]))
        coordinators[0].scene_ready = False
        teams[0].refresh_effects()
        trace.append(check('publish_unready', 10001, 17, 100, 2, ()))
        teams[0].clear_effects(location=dict(map_id=10002, x=200, y=200), instance=18)
        trace.append(check('clear_moves_old_population', 10001, 17, 101, 1, actors[1:]))
        trace.append(check('clear_new_location_unready', 10002, 18, 100, 1, ()))
        teams[1].clear_effects()
        trace.append(check('clear_without_location', 10001, 17, 101, 1, ()))
        members[0].update(map_id=10002, instance=18, instance_opened_at=102)
        coordinators[0].scene_ready = True
        teams[0].refresh_effects()
        trace.append(check('republish_ready', 10002, 18, 102, 1, actors[:1]))
        teams[0].detach()
        trace.append(check('unregister_first', 10002, 18, 102, 0, ()))
        teams[1].refresh_effects()
        trace.append(check('other_still_live', 10001, 17, 101, 1, actors[1:]))
        teams[1].detach()
        trace.append(check('unregister_last', 10001, 17, 101, 0, ()))
        self.assertEqual(registry.peers, {})
        print(json.dumps(dict(event='presence_lifecycle', trace=trace)), flush=True)

if __name__ == '__main__':
    unittest.main(verbosity=2)
