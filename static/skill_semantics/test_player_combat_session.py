"""真实双 Coordinator、各自 socket 线程、原切磋与和光 DEFAULT 的完整路径。"""
from pathlib import Path
import concurrent.futures,copy,queue,random,select,shutil,socket,struct,sys,threading,time,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
from static import test_career_session_integration as fixture
from career_session import create_career_handlers
from fashion_youyu_cast import Casts
from fashion_youyu_peers import Peers
from native_raid_team import Registry
from native_local_server import ReplaySession,LocalServer
from native_facing_fact import POLICY as FACING
from native_role_store import save_roles
from npc_terrain import TerrainBridge
from static.world_mobs.test_world_mob_runtime import request as skill_request

ROOT=18108001


def prepare_xiaoye(test, participants, *, moon_maps=(402001,)):
    from actor_activity_state import DAY
    import family_xiaoye as xiaoye
    from native_purchase_store import Offer
    from weekly_calendar_state import week_start

    week = week_start(1800000000)
    preparation = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][0]
    wall = [preparation]
    unrecorded = set(moon_maps)
    prior_maps = xiaoye.routes()[0]
    for owner, alliance, boss_index in participants:
        actor = owner.role['actor_id']

        def prepare_guild():
            social, store = owner.c.social, owner.store
            store.wall_clock = lambda: preparation - 8 * DAY
            social.join_alliance(actor, alliance)
            draft = copy.deepcopy(store.state)
            store._deliver(draft, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
            draft.wallets['bound_silver'] = 150000
            store._commit(draft)
            guild = social.create_family(actor, dict(name=f'决战{actor % 1000}', word=chr(0x4e00+actor%1000), logo=1, npc=0),
                                         request_key='a' * 64)['family']['id']
            store.wall_clock = lambda: wall[0]
            test.assertEqual(social.edit_family_elites([actor], grant=True, request_key='b' * 64)[0], [[actor, 0]])
            areas = [area for row in prior_maps.values() if row['alliance'] == alliance for area in row['areas']]
            area = str(areas[boss_index])
            draft = copy.deepcopy(store.state)
            damage = {area: [100, 0]}
            draft.social['xiaoye_damage'][str(week)] = {f'{guild:016x}': damage}
            for mid in sorted(unrecorded):
                if prior_maps[mid]['alliance'] == alliance:
                    trigger = prior_maps[mid]['areas'][0]
                    health = xiaoye.damage_limits()[str(trigger)][0]
                    damage[str(trigger)] = [(health * 30 + 99) // 100, 0]
                    stamp = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.PRIOR][1]
                    draft.social['xiaoye_moon'].setdefault(str(week), {})[str(mid)] = [trigger, stamp]
                    unrecorded.remove(mid)
            store._commit(draft)

        owner.call(prepare_guild)
    test.assertFalse(unrecorded)
    return week, wall


def load_xiaoye(test, owner, week, offset, *, final_map=402002):
    import family_xiaoye as xiaoye

    entered = owner.request(xiaoye.ENTER_REQ, struct.pack('>iii', xiaoye.FINAL, 1, final_map))
    result = next(p for p in entered if p[4:8] == struct.pack('>I', xiaoye.ENTER_RSP))
    notices = [p[36:].split(b'\0', 1)[0].decode('utf8') for p in entered
               if p[4:8] == struct.pack('>I', 0x1343)]
    test.assertEqual(struct.unpack_from('>ii', result, 12), (0, xiaoye.FINAL), notices)
    owner.x, owner.y = next(route[1:] for route in xiaoye.routes(xiaoye.FINAL)[1].values() if route[0] == final_map)
    owner.x += offset
    owner.request(0xd47, struct.pack('>III', final_map, 0, 0))
    owner.call(owner.sample)
    test.assertEqual(owner.call(lambda: owner.c.instance_id), xiaoye.instance_id(final_map, week))


def start_xiaoye(test):
    from actor_activity_state import DAY
    import family_xiaoye as xiaoye

    week, wall = prepare_xiaoye(test, ((test.a, 5, 0), (test.b, 6, 0)))
    load_xiaoye(test, test.a, week, 0)
    load_xiaoye(test, test.b, week, 100)
    wall[0] = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][1]
    test.flush(3)


class ConnectionOwner:
    """每个实际 Coordinator 从构造到 close 均留在自己的 socket owner 线程。"""
    def __init__(self,test,role,x,power9=None,*,wall_clock=None):
        self.wall_clock=wall_clock
        self.test=test;self.role=role;self.x=x;self.y=20000;self.inbox=queue.Queue();self.sequence=0;self.events=[]
        self.power9=power9
        self.server,self.client=socket.socketpair();self.client.settimeout(3)
        self.thread=threading.Thread(target=self._run,name='duel-test-'+str(role['actor_id']))
        self.thread.start();self.closed=False
        try:self.call(self._create)
        except BaseException:
            if 'c'in self.__dict__:self.call(self.c.close)
            self.closed=True;self.inbox.put(None);self.thread.join(timeout=10)
            self.server.close();self.client.close()
            raise

    def _run(self):
        while (task:=self.inbox.get())is not None:
            function,future=task
            try:future.set_result(function())
            except BaseException as error:future.set_exception(error)

    def call(self,function):
        future=concurrent.futures.Future();self.inbox.put((function,future))
        return future.result(timeout=60)

    def _create(self):
        t=self.test;self.terrain=TerrainBridge(clock=lambda:t.now);self.terrain.bind(lambda command:None)
        c=self.c=create_career_handlers(fixture.CANDIDATE,lambda event,**data:self.events.append((event,data)),
            terrain=self.terrain,team_registry=t.registry,youyu_casts=t.casts,player_combat=t.service)[0]
        self.replay=ReplaySession(fixture.CANDIDATE,[c],connection=self.server)
        t.f.login(c);t.f.select(c,self.role)
        for obj in(c.active[0],c.active[0].entry_skills,c.active[1].bag.effect_handler,c.world_mobs,c.skill_facts,c.mana_restore,c.fashion_summons):
            obj.clock=lambda:t.now
        shield=c.active[0].entry_skills.bianfu_controller
        if shield is not None:shield.clock=lambda:t.now
        c.active[1].power4.clock=lambda:t.now
        c.world_mobs.rng=random.Random(0)
        if self.wall_clock is not None:c.active[2].store.wall_clock=self.wall_clock
        # 战场测试推进同一存档时钟；共用日历状态的读写方必须保持同一周期。
        for calendar in (c.calendar.daily,c.calendar.weekly,c.calendar.force,c.calendar.activity,c.calendar.force_quick):
            calendar.clock=lambda:c.active[2].store.wall_clock()
        c.handle_request(0xd47,self.raw(0xd47,struct.pack('>III',c.travel.location['map_id'],0,0)))
        self.sample()
        self.e=c.active[0].entry_skills;self.store=c.active[2].store;self.effect=c.active[1].bag.effect_handler
        for index in (3,9):
            maximum=c.profile['powers'][index]
            self.effect.powers[index]=(min(20,maximum),maximum)
        if self.power9 is not None:
            maximum=c.profile['powers'][9]
            if type(self.power9)is not int or not 0<=self.power9<=maximum:raise ValueError('initial power9 outside profile maximum')
            self.effect.powers[9]=(self.power9,maximum)

    def raw(self,mid,body=b'',flow=10):
        return struct.pack('>IIQQI',28+len(body),mid,flow,self.role['actor_id'],mid)+body

    def sample(self,*,height=0,air=None,battle_state=0):
        c=self.c;self.sequence+=1
        payload=dict(kind='npc_player_sample',scene=c.npcs.scene,actor=str(self.role['actor_id']),map_id=c.npcs.map_id,
            position=[self.x,self.y,1500+height//2,0],physical_position=[self.x,self.y,3000+height],z_factor=2,
            placement_sequence=self.sequence,native_status=dict(
                water=dict(known=True,value=False,status_enum=24,reason='fixture',nodes=0,bytes=10),
                battle=dict(known=True,value=battle_state==2,actor_state=battle_state,reason='fixture',bytes=298)),
            native_facing=dict(policy=FACING,known=True,getter=0x1a91640,component_getter=0x182d6f0,
                direction_mode=0,vector=[0.,1.],physical_vector=[1.,0.],unit=[0.,1.]))
        if air is not None:
            from native_air_fact import POLICY
            payload['native_air']=dict(policy=POLICY,known=True,value=air,flags=0x40000 if air else 0,forced=0,extra=0)
        if not self.terrain.receive(payload):raise AssertionError('actual terrain sample refused')

    def receive(self):
        def take(size):
            data=b''
            while len(data)<size:
                part=self.client.recv(size-len(data))
                if not part:raise AssertionError('socket closed before complete response')
                data+=part
            return data
        return take(struct.unpack('<I',take(4))[0])

    def send(self,packet):
        self.call(lambda:LocalServer._send_response(None,self.server,packet,self.replay))
        if not select.select([self.client],[],[],.005)[0]:return None
        raw=self.receive()
        if raw!=bytes(packet):raise AssertionError('socket bytes disagree with actual response')
        return raw

    def request(self,mid,body=b'',flow=10):return self.dispatch(self.raw(mid,body,flow))

    def dispatch(self,raw):
        replies=self.call(lambda:self.replay.respond(raw));out=[]
        for packet in replies or():
            sent=self.send(packet)
            if sent is not None:out.append(sent)
        return out

    def pump(self):
        iterator=self.call(lambda:iter(self.c.iter_replies()));done=object();out=[]
        while True:
            packet=self.call(lambda:next(iterator,done))
            if packet is done:return out
            sent=self.send(packet)
            if sent is not None:out.append(sent)

    def state(self):
        return self.call(lambda:dict(hp=tuple(self.store.state.powers[0]),powers=copy.deepcopy(self.effect.powers),
            file=self.store.path.read_bytes(),entry=copy.deepcopy(self.e.state),mobs=copy.deepcopy(self.c.world_mobs.state),
            cooldowns=dict(self.c.world_mobs.cooldowns),level=self.c.profile['level']))

    def close(self):
        if self.closed:return
        try:self.call(self.c.close)
        finally:
            self.closed=True;self.inbox.put(None);self.thread.join(timeout=10)
            self.server.close();self.client.close()
            if self.thread.is_alive():raise AssertionError('temporary Coordinator owner did not stop')


class PlayerCombatSessionTests(unittest.TestCase):
    def setUp(self,*,role_level=130,target_role_level=None,careers=(0,0),resource9=None):
        from native_player_combat_service import Service
        self.f=fixture.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        shutil.copyfile(CORE/'offline_world_mob_rules.json',self.f.root/'offline_world_mob_rules.json')
        base=self.f.session.roles.roles[0]
        roles=[dict(base,actor_id=base['actor_id']+700+i,career=career,
                    level=role_level if i==0 or target_role_level is None else target_role_level,
                    name='真实切磋'+str(i))
               for i,career in enumerate(careers)]
        save_roles(self.f.root/'offline_roles.json',roles)
        self.now=time.monotonic();self.registry=Registry(clock=lambda:self.now)
        self.peers=Peers(self.registry);self.casts=Casts(self.peers);self.service=Service(self.casts)
        self.a=ConnectionOwner(self,roles[0],10000,power9=None if resource9 is None else resource9[0]);self.addCleanup(self.a.close)
        self.b=ConnectionOwner(self,roles[1],10100,power9=None if resource9 is None else resource9[1]);self.addCleanup(self.b.close)
        self.assertNotEqual(self.a.thread.ident,self.b.thread.ident)
        self.sent={self.a.role['actor_id']:[],self.b.role['actor_id']:[]}
        self.flush(2)

    def flush(self,rounds=1,*,extra=()):
        for _ in range(rounds):
            for owner in(self.a,self.b,*extra):self.sent.setdefault(owner.role['actor_id'],[]).extend(owner.pump())

    def advance(self,seconds,*,extra=()):
        until=self.now+seconds
        while self.now<until:
            self.now=min(until,self.now+.4)
            for owner in(self.a,self.b,*extra):owner.call(owner.sample)
            self.flush(extra=extra)

    def duel(self):
        a=self.a.role['actor_id'];b=self.b.role['actor_id']
        self.assertTrue(any(int.from_bytes(raw[4:8],'big')==0x579 for raw in self.sent[a]))
        self.assertTrue(any(int.from_bytes(raw[4:8],'big')==0x579 for raw in self.sent[b]))
        self.a.request(0x4650,struct.pack('>BQ',0,b));self.flush()
        self.b.request(0x4650,struct.pack('>BQ',2,a));self.advance(5.01);self.flush()
        for actor,other in((a,b),(b,a)):
            self.assertTrue(any(raw[4:8]==bytes.fromhex('00004652')and raw[12:]==struct.pack('>BQ',2,other)
                                for raw in self.sent[actor]))

    def cast(self,flow=71):
        raw=skill_request(ROOT,flow,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.)
        return raw,self.a.dispatch(raw)

    def test_previous_weeks_moon_does_not_open_current_final(self):
        from actor_activity_state import DAY
        import family_xiaoye as xiaoye

        week, _ = prepare_xiaoye(self, ((self.a, 5, 0), (self.b, 6, 0)), moon_maps=())
        previous = week - 7 * DAY
        prior_map = min(xiaoye.moon_candidates(previous))
        area = xiaoye.routes()[0][prior_map]['areas'][0]
        timestamp = previous + 2 * DAY + xiaoye.WINDOWS[xiaoye.PRIOR][1]

        def record_previous_round():
            draft = copy.deepcopy(self.a.store.state)
            draft.social['xiaoye_moon'][str(previous)] = {str(prior_map): [area, timestamp]}
            self.a.store._commit(draft)

        self.a.call(record_previous_round)
        previous_map = xiaoye._route_data()['moon']['final_maps'][str(prior_map)]
        for owner in (self.a, self.b):
            query = owner.request(xiaoye.QUERY_REQ, struct.pack('>i', xiaoye.FINAL))
            packet = next(p for p in query if p[4:8] == struct.pack('>I', xiaoye.QUERY_RSP))
            self.assertEqual(struct.unpack_from('>Bii', packet, 28), (0, 0, 0))
            before = owner.state()['file']
            entered = owner.request(xiaoye.ENTER_REQ, struct.pack('>iii', xiaoye.FINAL, 1, previous_map))
            result = next(p for p in entered if p[4:8] == struct.pack('>I', xiaoye.ENTER_RSP))
            self.assertEqual(struct.unpack_from('>ii', result, 12), (-1, xiaoye.FINAL))
            self.assertIsNone(owner.call(lambda: owner.c.instances.context))
            self.assertEqual(owner.state()['file'], before)

        # Book through the former permissive admission, then load with the current rules.
        with patch('family_xiaoye.battle_moon_maps', return_value={previous_map: timestamp}):
            entered = self.a.request(xiaoye.ENTER_REQ, struct.pack('>iii', xiaoye.FINAL, 1, previous_map), flow=11)
        result = next(p for p in entered if p[4:8] == struct.pack('>I', xiaoye.ENTER_RSP))
        self.assertEqual(struct.unpack_from('>ii', result, 12), (0, xiaoye.FINAL))
        self.assertEqual(self.a.call(lambda: self.a.c.instances.context['phase']), 'loading')
        returned = self.a.request(0xd47, struct.pack('>III', previous_map, 0, 0))
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0x3fd) for p in returned))
        self.assertIsNone(self.a.call(lambda: self.a.c.instances.context))
        self.assertIsNone(self.a.call(lambda: self.a.store.state.travel['pending']))

    def test_xiaoye_final_syncs_participants_and_commits_enemy_damage(self):
        from actor_activity_state import DAY
        import family_protocol as family
        import family_xiaoye as xiaoye
        from native_family import HOME_MAP
        from native_family_npc_combat import REVIVE_SECONDS
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        final_map = 402002
        owners = (self.a, self.b)
        ally_role = dict(self.b.role, actor_id=self.b.role['actor_id'] + 1, name='同盟第三人')
        save_roles(self.f.root / 'offline_roles.json', [self.a.role, self.b.role, ally_role])
        ally = ConnectionOwner(self, ally_role, 10200)
        self.addCleanup(ally.close)
        week, wall = prepare_xiaoye(self, ((self.a, 5, 0), (self.b, 6, 0), (ally, 5, 1)))
        instance = xiaoye.instance_id(final_map, week)

        self.sent = {owner.role['actor_id']: [] for owner in owners}
        for owner in owners:
            owner.request(family.ENTER_HOME_REQ, b'\0')
            owner.request(0xd47, struct.pack('>III', HOME_MAP, 0, 0))
            owner.x, owner.y = owner.call(lambda: (owner.c.travel.location['x'], owner.c.travel.location['y']))
            owner.call(owner.sample)
        self.flush(2)
        home_ids = {self.peers.views[owner.c.team.lease.token][0].scope[3] for owner in owners}
        self.assertEqual(len(home_ids), 2)
        self.assertNotIn(0, home_ids)
        self.assertFalse(any(p[4:8] == struct.pack('>I', 0x579)
                             for packets in self.sent.values() for p in packets))

        self.sent = {owner.role['actor_id']: [] for owner in owners}
        load_xiaoye(self, self.a, week, 0)
        self.flush(2)
        self.assertFalse(any(p[4:8] == struct.pack('>I', 0x579) for p in self.sent[self.a.role['actor_id']]))
        load_xiaoye(self, self.b, week, 100)
        self.flush(3)
        for owner, other in (owners, owners[::-1]):
            packets = [p for p in self.sent[owner.role['actor_id']] if struct.unpack_from('>I', p, 4)[0] == 0x579]
            packet, = packets
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x3ac6c70), (0, len(packet) - 12))
            self.assertEqual(cpu.read(OUTPUT + 0x126, 8), other.role['actor_id'])
            own_view = self.peers.views[owner.c.team.lease.token][0]
            self.assertEqual((own_view.scope[1], own_view.scope[3]), (final_map, instance))

        hp_before = self.b.state()['hp'][0]
        self.cast(71)
        self.flush(2)
        self.assertEqual(self.b.state()['hp'][0], hp_before)
        load_xiaoye(self, ally, week, 180)
        wall[0] = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][1]
        self.flush(2)
        ally.pump()
        self.flush(2)
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0xda3)
                            and p[12:20] == struct.pack('>Q', self.b.role['actor_id'])
                            and p[20:24] == bytes((1, 0, 6, 6))
                            for p in self.sent[self.a.role['actor_id']]))
        before_ally, before_source = ally.state()['file'], self.a.state()['powers'][1]
        self.a.dispatch(skill_request(ROOT, 72, ally.role['actor_id'], actor=self.a.role['actor_id'], direction=0.))
        ally.pump()
        self.flush(2)
        self.assertEqual(ally.state()['file'], before_ally)
        self.assertEqual(self.a.state()['powers'][1], before_source)
        self.assertTrue(any(event == 'player_combat_preflight_rejected' and '敌对盟会' in data['reason']
                            for event, data in self.a.events))
        saved = self.b.state()['file']
        raw, _ = self.cast(73)
        self.a.pump()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.b.pump()
        self.assertTrue(any(event == 'player_combat_store_retry' for event, _ in self.b.events))
        self.assertEqual(self.b.state()['file'], saved)
        self.assertEqual(self.a.call(lambda: self.a.c.social.xiaoye_final_rank().factions[0].total), 0)
        self.advance(.26)
        self.flush(4)
        hp_after = self.b.state()['hp'][0]
        self.assertLess(hp_after, hp_before, (self.a.events[-12:], self.b.events[-12:]))
        damage = hp_before - hp_after
        self.assertEqual(self.a.call(lambda: self.a.c.social.xiaoye_final_rank().factions[0].total), damage)
        saved = self.b.state()['file']
        self.a.dispatch(raw)
        self.flush(2)
        self.assertEqual(self.b.state()['file'], saved)
        self.sent[self.a.role['actor_id']].clear()
        self.b.x += 120
        self.b.call(self.b.sample)
        self.flush(2)
        self.assertTrue(any(p[4:8] == struct.pack('>I', 7) and
                            struct.unpack_from('>Q', p, 12)[0] == self.b.role['actor_id']
                            for p in self.sent[self.a.role['actor_id']]))

        def set_one_hp():
            draft = copy.deepcopy(self.b.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            self.b.store._commit(draft)

        self.b.call(set_one_hp)
        self.now += 15.
        for owner in owners:
            owner.call(owner.sample)
        self.flush(2)
        self.cast(74)
        self.flush(4)
        self.assertEqual(self.b.state()['hp'][0], 0)
        self.assertEqual(self.a.call(lambda: self.a.c.social.xiaoye_final_rank().factions[0].total), damage + 1)
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0x533)
                            and struct.unpack_from('>Q', p, 16)[0] == self.b.role['actor_id']
                            for p in self.sent[self.a.role['actor_id']]))
        wall[0] += REVIVE_SECONDS - 1
        self.flush(2)
        self.assertEqual(self.b.state()['hp'][0], 0)
        wall[0] += 1
        self.flush(3)
        self.assertEqual(self.b.state()['hp'][0], hp_before)
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0x53d) for p in self.sent[self.b.role['actor_id']]))

        close = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][2] - 60
        wall[0] = close - 1
        self.now += 15.
        for owner in owners:
            owner.call(owner.sample)
        self.flush(2)
        self.cast(75)
        self.a.pump()
        self.assertIsNotNone(self.a.call(lambda: self.a.c.player_combat.tx.active), self.a.events[-10:])
        wall[0] = close
        self.flush(4)
        self.assertEqual(self.b.state()['hp'][0], hp_before)
        self.assertEqual(self.a.call(lambda: self.a.c.social.xiaoye_final_rank().factions[0].total), damage + 1)
        self.b.request(xiaoye.LEAVE_REQ, struct.pack('>i', xiaoye.FINAL))
        self.sent[self.a.role['actor_id']].clear()
        self.flush(2)
        self.assertIn((0x583, self.b.role['actor_id']),
                      [(struct.unpack_from('>I', p, 4)[0], struct.unpack_from('>Q', p, 12)[0])
                       for p in self.sent[self.a.role['actor_id']] if len(p) >= 20])

    def create_league_guild(self, owner, camp=5):
        from native_purchase_store import Offer

        actor = owner.role['actor_id']
        store, social = owner.store, owner.c.social
        social.join_alliance(actor, camp)
        draft = copy.deepcopy(store.state)
        store._deliver(draft, Offer('test.league', 2002063, 1, 'points', 0, 1), 1)
        draft.wallets['bound_silver'] = 250_000
        store._commit(draft)
        guild = social.create_family(actor, dict(name=f'联赛{actor % 1000}', word=chr(0x4e00+actor%1000), logo=1, npc=0),
                                     request_key='a' * 64)['family']['id']
        draft = copy.deepcopy(store.state)
        draft.social['owned_family'].update(level=6, health=8000)
        store._commit(draft)
        return guild

    def prepare_league(self, *, third_is_opponent=False):
        from actor_activity_state import DAY
        import family_league as league
        from weekly_calendar_state import week_start

        # 后段常规赛周晚于当前初始化时钟，避免排行先写入十一月再回退至十月。
        week = week_start(league.SEASONS['8'].regular_ends) - 7 * DAY
        wall = [week - 8 * DAY]
        a, b = self.a.role['actor_id'], self.b.role['actor_id']
        third_role = dict(self.a.role, actor_id=b + 1, name='联赛第三人')
        save_roles(self.f.root / 'offline_roles.json', [self.a.role, self.b.role, third_role])
        third = ConnectionOwner(self, third_role, 10200)
        self.addCleanup(third.close)
        owners = self.a, self.b, third

        for owner in owners:
            owner.call(lambda: setattr(owner.store, 'wall_clock', lambda: wall[0]))
        guild = self.a.call(lambda: self.create_league_guild(self.a))
        opponent_guild = self.b.call(lambda: self.create_league_guild(self.b))
        rid = third.role['actor_id']
        captain = self.b if third_is_opponent else self.a
        family = opponent_guild if third_is_opponent else guild
        third.call(lambda: third.c.social.join_alliance(rid, 5))
        third.call(lambda: third.c.social.join_family(rid, family, ''))
        captain.call(lambda: captain.c.social.join_list(captain.e.actor, applicant_ids=[rid], agree=True, request_key='b' * 64))
        third.call(third.c.social.receive_reviews)
        wall[0] = week + DAY
        for owner in owners[:2]:
            self.assertIn(struct.pack('>I', league.APPLY_RSP),
                          [p[4:8] for p in owner.request(league.APPLY_REQ, b'\0') if p[12:] == bytes(4)])

        wall[0] = week + league.NORMAL_ENTRY
        self.sent.clear()
        for index, owner in enumerate(owners):
            packets = owner.request(league.ENTER_REQ, b'\0')
            self.assertIn(struct.pack('>I', 0x3fd), [p[4:8] for p in packets])
            owner.request(0xd47, struct.pack('>III', league.MAP, 0, 0))
            owner.x, owner.y = 100000 + index * 100, 100000
            owner.call(owner.sample)
        self.flush(3, extra=(third,))
        instance = self.a.call(lambda: self.a.c.instance_id)
        for owner in owners:
            self.assertEqual(owner.call(lambda: owner.c.instance_id), instance)
            self.assertTrue(any(p[4:8] == struct.pack('>I', 0x579) for p in self.sent[owner.role['actor_id']]))
        return third, week, wall, instance, guild, opponent_guild

    def league_minimap(self, owner, guild):
        import family_league as league
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        replies = owner.request(league.MINIMAP_REQ, struct.pack('>Q', guild))
        body, = (p[12:] for p in replies if p[4:8] == struct.pack('>I', league.MINIMAP_RSP))
        codec = CPU(body)
        self.assertEqual(codec.run(0x39ee780), (0, len(body)))
        return tuple(
            [struct.unpack('<Q32siiQ', codec.bytes(OUTPUT + offset + 4 + i * 0x38, 0x38))
             for i in range(codec.read(OUTPUT + offset, 4))]
            for offset in (0, 0x20d4)
        )

    def test_league_bye_admits_members_and_settles_each_confirmed_round(self):
        import family_drunk_mail_protocol as mail
        import family_league as league
        import family_league_rewards as rewards
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU

        a, b = self.a, self.b
        week = league.SEASONS['8'].starts
        wall = [week - 8 * league.DAY]
        for owner in (a, b):
            owner.call(lambda: setattr(owner.store, 'wall_clock', lambda: wall[0]))
        guild = a.call(lambda: self.create_league_guild(a))
        b.call(lambda: b.c.social.join_alliance(b.e.actor, 5))
        b.call(lambda: b.c.social.join_family(b.e.actor, guild, ''))
        a.call(lambda: a.c.social.join_list(a.e.actor, applicant_ids=[b.e.actor], agree=True, request_key='b'*64))
        b.call(b.c.social.receive_reviews)
        wall[0] = week + league.DAY
        self.assertEqual(a.request(league.APPLY_REQ, b'\0')[0][12:], bytes(4))

        def receipts(owner):
            return owner.call(lambda: copy.deepcopy(owner.store.state.social['league_rewards']))

        def enter(owner):
            packets = owner.request(league.ENTER_REQ, b'\0')
            expected = league.build_transport(0, stage=0, zone=1)
            self.assertIn(expected, packets)
            decoder = CPU(expected[12:])
            self.assertEqual(decoder.run(0x39E98F0), (0, len(expected)-12))
            self.assertTrue(any(p[4:8] == struct.pack('>I', 0x3fd) for p in packets))

        arrive = struct.pack('>III', league.MAP, 0, 0)
        pair = (guild, 0)
        for index, (_, opens, start, end, close) in enumerate(league.ROUND_WINDOWS, 1):
            wall[0] = week + opens
            enter(a)
            a.request(0xd47, arrive)
            instance = league.round_id(week, pair, index)
            key = str(instance)
            self.assertEqual(a.call(lambda: a.c.instance_id), instance)
            entry = a.call(lambda: a.store.state.social['league_hits'][key])
            self.assertEqual((entry['pair'], entry['side'], entry['sources']), ([guild, 0], 1, {}))
            if index == 1:
                enter(b)
            wall[0] = week + start - 1
            self.assertFalse(a.call(lambda: a.c.social.settle_league_mail(wall[0])))
            self.assertNotIn(key, receipts(a))
            wall[0] += 1
            if index == 1:
                b.request(0xd47, arrive)
                self.assertEqual(b.call(lambda: b.store.state.social['league_hits']), {})
                self.assertEqual(receipts(b), {})
                raw = a.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('bye reward write')):
                    with self.assertRaisesRegex(OSError, 'bye reward write'):
                        a.call(lambda: a.c.social.settle_league_mail(wall[0]))
                self.assertEqual(a.store.path.read_bytes(), raw)
            self.sent[a.e.actor].clear()
            self.flush(3)
            panels = [p for p in self.sent[a.e.actor] if p[4:8] == struct.pack('>I', 0x138b)
                      and p[16:20] == struct.pack('>I', league.EVENT)]
            panel = panels[-1]
            slots = struct.unpack_from('>32i', panel, 24)
            self.assertEqual((slots[2], slots[10]), (3, 1))
            self.assertEqual(struct.unpack_from('>Q40i', panel, 8612)[8], league.BYE_HONOR)
            callbacks = [struct.unpack_from('>i', p, 20)[0] for p in self.sent[a.e.actor]
                         if p[4:8] == struct.pack('>I', 0x138d) and p[16:20] == struct.pack('>I', league.EVENT)]
            self.assertEqual(callbacks.count(league.BYE_NOTICE), 1)
            self.assertFalse(a.call(lambda: a.c.world_mobs.league_combat))
            for _ in range(2):
                a.request(mail.LIST_REQ, bytes(20))
                self.assertEqual(len(receipts(a)), index)
            self.assertEqual((receipts(a)[key]['sent'], receipts(a)[key]['code']), (wall[0], 4))
            wall[0] += close - end
            self.flush(3)
            a.request(0xd47, struct.pack('>III', a.role['map_id'], 0, 0))
            self.assertEqual(a.call(lambda: a.c.instance_id), 0)

        cold = PurchaseStore(a.store.path, a.e.actor, a.store.policies)
        self.assertEqual(cold.state.social['league_rewards'], receipts(a))
        incoming = rewards.incoming(cold.state.social['league_rewards'], cold.state.social['league_hits'], a.e.actor, wall[0])
        self.assertEqual(len({row['id'] for row in incoming}), 2)
        self.assertTrue(all(1001588 in dict(row['attachments']) for row in incoming))
        first = incoming[0]
        before = a.call(lambda: a.store.state.wallets.get('bound_silver', 0))
        claim = struct.pack('>iQQi', 2, 0, first['id'], 2)
        for _ in range(2):
            reply, = (p for p in a.request(mail.CLAIM_REQ, claim) if p[4:8] == struct.pack('>I', mail.CLAIM_RSP))
            self.assertEqual(struct.unpack('>Qi', reply[12:]), (first['id'], 0))
            self.assertEqual(a.call(lambda: a.store.state.wallets['bound_silver']), before + first['bound_silver'])
        self.assertEqual(sum(row['claimed'] for row in receipts(a).values()), 1)

    def test_league_reward_mail_settles_early_and_claims_once_after_relogin(self):
        import family_drunk_mail_protocol as mail
        import family_league as league
        import family_league_rewards as rewards
        from family_league_towers import TARGETS
        from native_buff_protocol import build_buff_add
        from native_purchase_store import Offer, PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM

        self.b.close()
        rival = dict(self.b.role, level=119)
        save_roles(self.f.root / 'offline_roles.json', [self.a.role, rival])
        self.b = ConnectionOwner(self, rival, 10100)
        self.addCleanup(self.b.close)
        third, week, wall, instance, _, _ = self.prepare_league()
        for owner in (self.a, self.b, third):
            owner.call(lambda: setattr(owner.store, 'mono_clock', lambda: self.now))
            owner.call(lambda: setattr(owner.c.family_drunk.mailbox, 'next_gift_poll', self.now))
        key = str(instance)
        wall[0] = week + league.FIRST_START + 60

        def record_destruction(owner, kinds, count):
            draft = copy.deepcopy(owner.store.state)
            side = draft.social['league_hits'][key]['side']
            targets = [p for p in TARGETS.values() if p.kind in kinds and p.side != side][:count]
            draft.social['league_towers'].setdefault(key, {}).update(
                (target.point, [target.hp, 0, wall[0]]) for target in targets)
            owner.store._commit(draft)

        for owner in (self.a, self.b):
            owner.call(lambda: record_destruction(owner, {'outer'}, 2))
        self.advance(.5, extra=(third,))
        self.assertEqual([owner.call(lambda: owner.c.world_mobs.league_tower_layers)
                          for owner in (self.a, self.b, third)], [2, 2, 2])
        for buff in (20918, 20919):
            added = build_buff_add(third.e.actor, buff, third.e.actor, buff, 0, layers=2, run_forever=True)
            self.assertEqual(self.sent[third.e.actor].count(added), 1)

        def listing(owner):
            packet, = [p for p in owner.request(mail.LIST_REQ, bytes(20))
                       if int.from_bytes(p[4:8], 'big') == mail.LIST_RSP]
            body = packet[4:8] + packet[12:]
            codec = CPU(body)
            codec.reg.update(rdx=STREAM)
            self.assertEqual(codec.run(0x3be7a00), (0, len(body)))
            return codec

        self.assertEqual(listing(self.a).read(OUTPUT + 12, 4), 0)
        self.a.call(lambda: record_destruction(self.a, {'base'}, 1))
        expected = (
            (self.a, 5_000_000, {1002694: 1, 1001823: 1, 1801740: 200, 3333099: 4, 1001588: 1}),
            (self.b, 2_000_000, {1002694: 1, 1001823: 1, 1801740: 200}),
        )
        for owner, silver, attachments in expected:
            codec = listing(owner)
            self.assertEqual(codec.read(OUTPUT + 12, 4), 1)
            social = owner.call(lambda: owner.store.state.social)
            row, = rewards.incoming(social['league_rewards'], social['league_hits'], owner.e.actor, wall[0])
            self.assertEqual(row['sent'], wall[0])
            self.assertEqual(row['id'], codec.read(OUTPUT + 16, 8))
            self.assertEqual(row['bound_silver'], silver)
            self.assertEqual(dict(row['attachments']), attachments)
        self.assertEqual(listing(third).read(OUTPUT + 12, 4), 0)
        wall[0] += 1
        self.advance(6.2, extra=(third,))
        for owner, music in ((self.a, 675458), (self.b, 675473), (third, 675458)):
            callbacks = [struct.unpack_from('>i', packet, 20)[0] for packet in self.sent[owner.e.actor]
                         if packet[4:8] == struct.pack('>I', 0x138d)]
            self.assertEqual(callbacks.count(music), 1)
            self.assertEqual(callbacks.count(697350), 0 if owner is third else 1)
            self.assertEqual({675468, 675487, 675483} & set(callbacks), {675468} if owner is third else set())

        message = listing(self.a).read(OUTPUT + 16, 8)
        claim = struct.pack('>iQQi', 2, 0, message, 2)

        def claim_result(owner):
            response, = (p for p in owner.request(mail.CLAIM_REQ, claim)
                         if int.from_bytes(p[4:8], 'big') == mail.CLAIM_RSP)
            return struct.unpack('>Qi', response[12:])

        def inventory(owner):
            return owner.call(lambda: (
                owner.store.state.wallets.get('bound_silver', 0),
                {tid: sum(item.count for item in owner.store.state.items
                          if item.template_id == tid and item.flags == 1) for tid in expected[0][2]}))

        base_silver, base_goods = inventory(self.a)
        before = self.a.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(claim_result(self.a), (message, -1))
        self.assertEqual(self.a.store.path.read_bytes(), before)
        self.assertEqual(claim_result(self.a), (message, 0))
        paid_silver, paid_goods = inventory(self.a)
        self.assertEqual(paid_silver - base_silver, expected[0][1])
        self.assertEqual({tid: count - base_goods[tid] for tid, count in paid_goods.items()}, expected[0][2])
        lifetimes = self.a.call(lambda: {item.template_id: item.expire_time for item in self.a.store.state.items
                                         if item.template_id in (1002694, 1001823)})
        self.assertEqual(lifetimes, dict.fromkeys((1002694, 1001823), wall[0]+2*league.DAY))
        saved = self.a.store.path.read_bytes()
        self.assertEqual(claim_result(self.a), (message, 0))
        self.assertEqual(self.a.store.path.read_bytes(), saved)
        self.a.close()
        with patch('native_mall.PurchaseStore', side_effect=lambda *args, **kw:
                   PurchaseStore(*args, **dict(kw, wall_clock=lambda: wall[0]))):
            relogged = ConnectionOwner(self, self.a.role, 10000)
        self.addCleanup(relogged.close)
        self.assertEqual(claim_result(relogged), (message, 0))
        self.assertEqual(inventory(relogged), (paid_silver, paid_goods))

        from static.test_native_gifts import request as gift_request, error as gift_error
        from static.test_native_select_gifts import request as choose_reward

        def open_reward(tid, tick, *, batch=0):
            slot = relogged.call(lambda: next(item.position for item in relogged.store.state.items
                                              if item.template_id == tid))
            return relogged.dispatch(gift_request(tick=tick, slot=slot, actor=relogged.e.actor, batch=batch))

        relogged.call(lambda: setattr(relogged.c.gifts, 'randbelow', lambda _: 0))
        relogged.call(lambda: setattr(relogged.c.gifts, 'clock', lambda: self.now))
        self.assertEqual(gift_error(open_reward(rewards.VICTORY_GIFT, 100)), 0)
        relogged.call(lambda: self.assertTrue(any(item.template_id == 1080601
                                                 for item in relogged.store.state.items)))

        def another_box_with_completed_chapter():
            store = relogged.store
            draft = copy.deepcopy(store.state)
            draft.shenbing['rows'][6] = dict(level=16, zhuhun=0, zhiliao={601: dict(level=16, timestamp=wall[0])})
            store._deliver(draft, Offer('test.league.victory', rewards.VICTORY_GIFT, 1, 'points', 0, 1), 1)
            store._commit(draft)
            relogged.c.active[2]._restore()
            return draft.wallets.get('shenbing_soul', 0)

        before_soul = relogged.call(another_box_with_completed_chapter)
        self.now += 1
        self.assertEqual(gift_error(open_reward(rewards.VICTORY_GIFT, 101)), 0)
        self.assertEqual(relogged.call(lambda: relogged.store.state.wallets['shenbing_soul']), before_soul + 25)

        slot = relogged.call(lambda: next(item.position for item in relogged.store.state.items
                                          if item.template_id == rewards.SPIRIT_CHOICE))
        chosen = relogged.dispatch(choose_reward(tick=102, slot=slot, actor=relogged.e.actor, indices=(1,)))
        self.assertEqual(gift_error(chosen), 0)
        spirit = relogged.call(lambda: next(item for item in relogged.store.state.items if item.template_id == 3333074))
        self.assertEqual((spirit.count, spirit.flags, spirit.expire_time), (1, 1, wall[0]+7*league.DAY))

        souls = relogged.call(lambda: relogged.store.state.wallets['shenbing_soul'])
        self.assertEqual(gift_error(open_reward(rewards.COURAGE_GIFT, 103)), 0)
        self.assertEqual(relogged.call(lambda: relogged.store.state.wallets['shenbing_soul']), souls+50)
        self.assertEqual(gift_error(open_reward(20251034, 104, batch=160)), 0)
        self.assertEqual(relogged.call(lambda: relogged.store.state.wallets['shenbing_soul']), souls+210)
        self.assertEqual(gift_error(open_reward(2460146, 105)), 0)
        self.assertTrue(relogged.call(lambda: any(item.template_id == 581001 and item.flags == 1
                                                 for item in relogged.store.state.items)))

    def test_league_cannon_supply_and_pickup_use_shared_round_stock(self):
        import family_league as league
        from family_league_cannons import DROP, FIRE, FORM, PICKUP, POINTS, UNFORM, supply
        from family_league_towers import TARGETS
        from native_dungeon_packets import npc_damage_feedback
        from skill_support import build_cast_failure
        from static.mall.emulate_empty_actor import CPU

        third, week, wall, _, _, _ = self.prepare_league()
        side = self.a.call(lambda: self.a.c.world_mobs.league_side)
        point = next(point for point in POINTS.values() if point.side == side)
        tower = next(target for target in TARGETS.values() if target.side != side and target.kind == 'outer')

        def confirm_height(owner):
            for _, payload in owner.terrain.waiting.values():
                resolved = []
                for row in payload['points']:
                    key = row['key']
                    ground = (POINTS.get(int(key)) if key.isdecimal() else None) or TARGETS.get(key) or tower
                    resolved.append(dict(row, ok=True, physical_z=ground.z, wire_z=ground.z//2, z_factor=2))
                self.assertTrue(owner.terrain.receive(dict(payload, kind='npc_height_result', points=resolved)))

        for owner in (self.a, self.b, third):
            owner.call(lambda: confirm_height(owner))
        self.flush(extra=(third,))
        self.now += 2.1
        wall[0] = week + league.FIRST_START
        for owner in (self.a, self.b, third):
            owner.x, owner.y = point.x, point.y
            owner.call(lambda: owner.sample(height=point.z-3000))
        self.flush(extra=(third,))
        for owner in (self.a, self.b, third):
            owner.call(lambda: confirm_height(owner))
        self.flush(extra=(third,))
        panel = next(p for p in reversed(self.sent[self.a.e.actor]) if p[4:8] == b'\0\0\x13\x8b')
        self.assertEqual(CPU(panel[12:]).run(0x3a2bdb0), (0, len(panel)-12))
        self.assertEqual(struct.unpack_from('>3i', panel, 408+(point.slot-1)*40), (point.x, point.y, 1))

        def visible(owner):
            return owner.call(lambda: {p.id: actor for actor, (p, _) in owner.c.world_mobs.league_cannons.visible.items()})

        first = visible(self.a)[point.id]
        self.assertEqual(visible(self.b)[point.id], first)
        self.assertEqual(visible(third)[point.id], first)
        self.assertEqual(self.b.dispatch(skill_request(PICKUP, 11, first, self.b.e.actor)),
                         [build_cast_failure(PICKUP, 11)])
        for flow, owner in ((12, self.a), (13, third)):
            started = owner.dispatch(skill_request(PICKUP, flow, first, owner.e.actor))
            self.assertTrue(any(p[4:8] == b'\0\0\x01\x5f' for p in started))
        self.assertEqual(self.a.dispatch(skill_request(PICKUP, 12, first, self.a.e.actor)), [])

        self.now += 3.05
        for owner in (self.a, self.b, third):
            owner.call(lambda: owner.sample(height=point.z-3000))
        self.flush(extra=(third,))
        self.assertNotIn(point.id, visible(self.a))
        self.assertNotIn(point.id, visible(third))
        winner = self.a.call(lambda: self.a.c.world_mobs.league_cannons.carried)
        self.assertEqual(winner[1], point)
        self.assertIsNone(third.call(lambda: third.c.world_mobs.league_cannons.carried))
        self.assertIn(build_cast_failure(PICKUP, 13), self.sent[third.e.actor])

        for owner in (self.a, self.b):
            owner.x, owner.y = tower.x + 500, tower.y
            owner.call(lambda: owner.sample(height=tower.z-3000))
        self.flush(extra=(third,))

        for owner in (self.a, self.b):
            owner.call(lambda: confirm_height(owner))
        self.flush(extra=(third,))
        self.now += 2.1
        for owner in (self.a, self.b):
            owner.call(lambda: owner.sample(height=tower.z-3000))
        self.flush(extra=(third,))
        for owner in (self.a, self.b):
            owner.call(lambda: confirm_height(owner))
        self.flush(extra=(third,))
        target = self.a.call(lambda: self.a.c.world_mobs.entries[tower.point]['actor'])
        self.assertIn(target, self.a.state()['mobs']['mobs'])
        shot = struct.pack('>4i', 0, tower.x, tower.y, tower.z//2)
        self.assertEqual(self.a.dispatch(skill_request(FIRE, 15, 0, self.a.e.actor, target_type=2, target_raw=shot)),
                         [build_cast_failure(FIRE, 15)])
        formed = self.a.dispatch(skill_request(FORM, 16, 0, self.a.e.actor))
        self.assertTrue(any(p[4:8] == b'\0\0\x01\x61' for p in formed))
        damage_numbers = []
        self.a.call(lambda: self.a.terrain.bind(damage_numbers.append))
        self.a.call(lambda: self.a.sample(height=tower.z-3000))
        self.a.dispatch(skill_request(FIRE, 17, 0, self.a.e.actor, target_type=2, target_raw=shot))
        self.a.call(lambda: confirm_height(self.a))
        self.flush(extra=(third,))
        hp = self.a.call(lambda: self.a.c.world_mobs.state['mobs'][target]['hp'][0])
        self.assertLess(hp, tower.hp)
        self.now += 0.5
        self.flush(extra=(third,))
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.entries[tower.point]['hp'][0]), hp)
        self.assertEqual(self.a.dispatch(skill_request(FIRE, 18, 0, self.a.e.actor, target_type=2, target_raw=shot)),
                         [build_cast_failure(FIRE, 18)])
        self.assertEqual(self.a.dispatch(skill_request(FIRE, 17, 0, self.a.e.actor, target_type=2, target_raw=shot)), [])
        expected = [hit for packet in self.sent[self.a.e.actor] if int.from_bytes(packet[12:16],'big')==FIRE
                    for hit in npc_damage_feedback(packet, self.a.e.actor) if int(hit['target']) == target]
        self.assertEqual(len(expected), 1)
        observed = [(message['payload'].get('when_native_record_missing'), hit)
                    for message in damage_numbers if message['type'] == 'npc_damage_numbers'
                    for hit in message['payload']['hits'] if int(hit['target']) == target]
        self.assertEqual(observed, [(True, expected[0])])

        self.a.dispatch(skill_request(UNFORM, 19, 0, self.a.e.actor))
        self.now += 3.05
        for owner in (self.a, self.b):
            owner.call(lambda: owner.sample(height=tower.z-3000))
        self.flush(extra=(third,))
        self.assertFalse(self.a.call(lambda: self.a.c.world_mobs.league_cannons.formed))

        drop = self.a.dispatch(skill_request(DROP, 14, 0, self.a.e.actor))
        self.assertTrue(any(p[4:8] == b'\0\0\x01\x62' for p in drop))
        third.call(lambda: third.sample(height=point.z-3000))
        self.flush(extra=(third,))
        self.assertNotEqual(visible(third)[point.id], first)
        self.assertEqual(self.a.dispatch(skill_request(DROP, 14, 0, self.a.e.actor)), [])

        def phase_stock():
            return self.a.call(lambda: frozenset(supply(
                self.a.c.social, self.a.store.state.travel['instance'], wall[0]).placed))

        self.assertEqual(len(phase_stock()), 10)
        wall[0] += 300
        self.assertEqual(phase_stock(), frozenset(POINTS))
        neutral = next(p for p in POINTS.values() if p.side == 0)
        self.a.x, self.a.y = neutral.x, neutral.y
        self.a.call(lambda: self.a.sample(height=neutral.z-3000))
        self.flush(extra=(third,))
        self.a.call(lambda: confirm_height(self.a))
        self.flush(extra=(third,))
        self.now += 2.1
        self.a.call(lambda: self.a.sample(height=neutral.z-3000))
        self.flush(extra=(third,))
        self.a.call(lambda: confirm_height(self.a))
        self.flush(extra=(third,))
        cannon = visible(self.a)[neutral.id]
        self.a.dispatch(skill_request(PICKUP, 20, cannon, self.a.e.actor))
        self.now += 3.05
        self.a.call(lambda: self.a.sample(height=neutral.z-3000))
        self.flush(extra=(third,))
        self.assertEqual(len(phase_stock()), 17)
        self.a.dispatch(skill_request(DROP, 21, 0, self.a.e.actor))
        self.assertNotIn(neutral.id, phase_stock())

        second = POINTS[neutral.id + 1]
        self.now += 5.1
        self.a.x, self.a.y = second.x, second.y
        self.a.call(lambda: self.a.sample(height=second.z-3000))
        self.flush(extra=(third,))
        self.a.dispatch(skill_request(PICKUP, 22, visible(self.a)[second.id], self.a.e.actor))
        self.now += 3.05
        self.a.call(lambda: self.a.sample(height=second.z-3000))
        self.flush(extra=(third,))
        self.assertNotIn(second.id, phase_stock())

        def wound():
            draft = copy.deepcopy(self.a.store.state)
            draft.powers[0] = (0, draft.powers[0][1])
            draft.social['league_revive_at'] = wall[0] + league.REVIVE_SECONDS
            self.a.store._commit(draft)

        self.a.call(wound)
        wall[0] += league.REVIVE_SECONDS
        recovered = self.a.pump()
        self.assertTrue(any(p[4:8] == b'\0\0\x01\x62' for p in recovered))
        self.assertIsNone(self.a.call(lambda: self.a.c.world_mobs.league_cannons.carried))
        self.assertGreater(self.a.state()['hp'][0], 0)
        self.assertNotIn(second.id, phase_stock())

    def prepare_league_tower(self, *, covered=False, player_in_range=True):
        import family_league as league
        import family_league_towers as towers

        ally, week, wall, instance, _, _ = self.prepare_league()
        enemy_side = 3 - self.a.call(lambda: self.a.c.world_mobs.league_side)
        target = (towers.TARGETS[towers.BASES[enemy_side - 1]] if covered else
                  next(t for t in towers.TARGETS.values() if t.side == enemy_side and t.kind == 'outer'))
        owners = (self.a, self.b, ally)

        def respond(owner):
            pending = owner.c.world_mobs.pending
            if pending is not None:
                query = owner.terrain.waiting[pending][1]
                self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                    dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in query['points']])))

        for owner in owners:
            owner.call(lambda: respond(owner))
        self.flush(2, extra=(ally,))
        wall[0] = week + league.FIRST_START
        for owner, dx, dy in ((self.a, 0, -200), (self.b, 100, 0 if player_in_range else -900), (ally, -100, 0)):
            owner.x, owner.y = target.x + dx, target.y + dy
        self.advance(2.1, extra=(ally,))
        for owner in owners:
            owner.call(lambda: respond(owner))
        self.flush(3, extra=(ally,))
        actor = self.a.call(lambda: self.a.c.world_mobs.entries[target.point]['actor'])
        self.assertIn(actor, self.a.state()['mobs']['mobs'])
        return ally, instance, target, actor

    def prepare_league_guard(self):
        from family_league_towers import TARGETS

        ally, week, wall, instance, _, _ = self.prepare_league()
        side = self.a.call(lambda: self.a.c.world_mobs.league_side)
        guard = next(target for target in TARGETS.values() if target.side != side and target.kind == 'guard')
        owners = self.a, self.b, ally

        def ground(owner):
            world = owner.c.world_mobs
            if world.pending is not None:
                query = owner.terrain.waiting[world.pending][1]
                self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                    dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in query['points']])))

        for owner in owners:
            owner.call(lambda: ground(owner))
        self.flush(2, extra=(ally,))
        for owner, distance in zip(owners, (95, 130, 8500)):
            owner.x, owner.y = guard.x + distance, guard.y
            owner.call(owner.sample)
        self.advance(2.5, extra=(ally,))
        for owner in owners:
            owner.call(lambda: ground(owner))
        self.flush(2, extra=(ally,))
        rng = random.Random(0)
        self.a.call(lambda: setattr(self.a.c.world_mobs.league_archers, 'rng', rng))
        rid = self.a.call(lambda: self.a.c.world_mobs.entries[guard.point]['actor'])
        return ally, week, wall, instance, guard, rid

    def test_league_guard_uses_original_casts_and_records_only_actual_defeats(self):
        import family_league as league
        from family_league_archers import BASIC, IMPACT
        from native_career_public_combat import NS, SECONDS

        ally, week, wall, instance, guard, rid = self.prepare_league_guard()

        def move(owner, distance):
            owner.x, owner.y = guard.x+distance, guard.y
            owner.call(owner.sample)

        hp = self.a.state()['hp']
        other = self.b.state()['hp']
        ready = lambda: self.a.call(lambda: self.a.c.world_mobs.league_archers.pending)
        self.assertIsNone(ready())
        self.assertEqual(self.a.state()['hp'], hp)

        wall[0] = week+league.FIRST_START
        self.flush(2, extra=(ally,))
        pulse = ready()
        self.assertEqual(pulse.actor, rid)
        self.assertAlmostEqual(pulse.due-self.now, 3.2)
        self.now = pulse.due
        move(self.a, 725)
        self.a.pump()
        self.assertEqual(self.a.state()['hp'], hp)
        self.assertTrue(any(event == 'family_league_guard_missed' and row['spell'] == IMPACT
                            for event, row in self.a.events))
        self.assertEqual(self.a.state()['entry']['status'][NS]['until'], 0)
        self.a.pump()
        self.assertLess(self.a.state()['hp'][0], hp[0])
        self.assertEqual(self.a.state()['entry']['status'][NS]['until'], self.now + SECONDS)
        self.assertEqual(self.b.state()['entry']['status'][NS]['until'], 0)
        self.assertTrue(any(event == 'family_league_counterattack' and row['spell'] == BASIC and row['damage'] > 0
                            for event, row in self.a.events))
        self.assertEqual(self.b.state()['hp'], other)

        def low_health():
            draft = copy.deepcopy(self.a.store.state)
            draft.powers[0] = 1, hp[1]
            self.a.store._commit(draft)

        self.now += 31
        move(self.a, 95)
        self.a.pump()
        pulse = ready()
        self.a.call(low_health)
        self.now = pulse.due
        move(self.a, 95)
        packets = self.a.pump()
        self.assertEqual(self.a.state()['hp'][0], 0)
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0x138d) and struct.unpack_from('>i', p, 20)[0] == league.REVIVE_NOTICE
                            for p in packets))
        def stats():
            return self.a.c.social.league_pvp_stats(instance)

        kills, actors = self.a.call(stats)
        self.assertEqual(kills, (0, 0))
        self.assertEqual(actors[self.a.e.actor][2], 1)
        self.assertEqual(actors[self.b.e.actor][7], 0)
        ledger = self.a.call(lambda: self.a.store.state.social['league_hits'][str(instance)]['sources'])
        self.assertEqual(ledger[f'{rid:016x}'][1], 1)

        move(self.a, 8100)
        wall[0] += league.REVIVE_SECONDS-1
        self.a.pump()
        self.assertEqual(self.a.state()['hp'][0], 0)
        wall[0] += 1
        self.a.pump()
        self.assertEqual(self.a.state()['hp'], hp)

        self.now += 31
        move(self.a, 95)
        self.a.pump()
        self.now = ready().due
        move(self.a, 95)
        wall[0] = week+league.FIRST_END
        packets = self.a.pump()
        self.assertIsNone(ready())
        self.assertEqual(self.a.state()['hp'], hp)
        result = next(p for p in packets if p[4:8] == struct.pack('>I', 0x138b))
        self.assertEqual(struct.unpack_from('>i', result, 24+10*4)[0], guard.side)

    def test_league_towers_share_damage_guard_protection_and_destruction_honor(self):
        import family_league as league
        import family_league_towers as towers
        from native_buff_protocol import build_buff_add, build_buff_remove
        from static.mall.emulate_empty_actor import CPU

        ally, week, wall, instance, _, _ = self.prepare_league()
        owners = self.a, self.b, ally
        side = self.a.call(lambda: self.a.c.world_mobs.league_side)
        enemy = 3 - side
        outer = next(target for target in towers.TARGETS.values() if target.side == enemy and target.kind == 'outer')
        own = next(target for target in towers.TARGETS.values() if target.side == side and target.kind == 'outer')
        base = towers.TARGETS[towers.BASES[enemy-1]]
        guard = next(target for target in towers.TARGETS.values() if target.side == enemy and target.kind == 'guard')
        key = str(instance)

        def settle_terrain(owner):
            world = owner.c.world_mobs
            if world.pending is None:
                return
            query = owner.terrain.waiting[world.pending][1]
            self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in query['points']])))

        def near(target):
            for owner in owners:
                owner.call(lambda: settle_terrain(owner))
            self.flush(2, extra=(ally,))
            self.now += 15
            for index, owner in enumerate(owners):
                owner.x, owner.y = target.x - 95 - index * 20, target.y
                owner.call(owner.sample)
            self.advance(2.1, extra=(ally,))
            for owner in owners:
                owner.call(lambda: settle_terrain(owner))
            self.flush(2, extra=(ally,))
            actors = [owner.call(lambda: owner.c.world_mobs.entries[target.point]['actor']) for owner in owners]
            self.assertEqual(len(set(actors)), 1)
            for owner in owners:
                self.assertIn(actors[0], owner.call(lambda: owner.c.world_mobs.visible))
            return actors[0]

        def pool(owner, target):
            return owner.call(lambda: owner.c.world_mobs.entries[target.point]['hp'][0])

        def combat_stats(owner):
            world = owner.c.world_mobs
            return owner.call(lambda: world._caster(world._sample()).stats)

        def hit(owner, actor, flow):
            raw = skill_request(ROOT, flow, actor, actor=owner.e.actor, direction=0.)
            owner.dispatch(raw)
            self.advance(1.5, extra=(ally,))
            self.flush(2, extra=(ally,))
            return raw

        actor = near(outer)
        mp = self.a.state()['powers'][1]
        hit(self.a, actor, 800)
        self.assertEqual(pool(self.a, outer), outer.hp)
        self.assertEqual(self.a.state()['powers'][1], mp)
        wall[0] = week + league.FIRST_START
        actor = near(own)
        hit(self.a, actor, 801)
        self.assertEqual(pool(self.a, own), own.hp)
        self.assertEqual(self.a.state()['powers'][1], mp)

        actor = near(outer)
        hit(self.a, actor, 802)
        damaged = pool(self.a, outer)
        self.assertLess(damaged, outer.hp, self.a.events[-15:])
        for owner in owners:
            self.assertEqual(pool(owner, outer), damaged)

        def seed_prior_damage(target, remaining):
            draft = copy.deepcopy(self.a.store.state)
            rows = draft.social['league_towers'][key]
            rows[target.point] = [target.hp-remaining, rows.get(target.point, (0, 0, 0))[1], 0]
            self.a.store._commit(draft)

        self.a.call(lambda: seed_prior_damage(outer, 1))
        actor = near(outer)
        before = {owner: combat_stats(owner) for owner in owners}
        raw = hit(ally, actor, 803)
        self.assertTrue(all(pool(owner, outer) == 0 for owner in owners))
        for owner in owners:
            self.assertEqual(owner.call(lambda: owner.c.world_mobs.league_tower_layers), int(owner is not self.b))
            stats, original = combat_stats(owner), before[owner]
            factor = 1. if owner is self.b else 1.03
            self.assertEqual(stats.external_attack, tuple(value * factor for value in original.external_attack))
            self.assertEqual(stats.external_defense, original.external_defense * factor)
            self.assertEqual(stats.internal_attack, original.internal_attack)
            self.assertEqual(stats.internal_defense, original.internal_defense)
        earned = ally.call(lambda: copy.deepcopy(ally.store.state.social['league_towers'][key]))
        self.assertEqual(earned[outer.point][0], 1)
        ally.dispatch(raw)
        self.flush(2, extra=(ally,))
        self.assertEqual(ally.call(lambda: ally.store.state.social['league_towers'][key]), earned)
        for buff in towers.TEAM_STAT_BUFFS:
            added = build_buff_add(self.a.e.actor, buff, self.a.e.actor, buff, 0, run_forever=True)
            self.assertEqual(self.sent[self.a.e.actor].count(added), 1)

        actor = near(base)
        hit(self.a, actor, 804)
        self.assertEqual(pool(self.a, base), base.hp)
        self.a.call(lambda: seed_prior_damage(guard, 1))
        actor = near(guard)
        windup = self.a.call(lambda: self.a.c.world_mobs.league_archers.pending)
        self.assertEqual(windup.actor, actor)
        hit(self.a, actor, 805)
        self.assertTrue(all(pool(owner, guard) == 0 for owner in owners))
        self.assertIsNone(self.a.call(lambda: self.a.c.world_mobs.league_archers.pending))
        actor = near(base)
        hit(self.a, actor, 806)
        self.assertLess(pool(self.a, base), base.hp)

        wall[0] += 1
        self.flush(3, extra=(ally,))
        body = [p[12:] for p in self.sent[ally.e.actor] if p[4:8] == struct.pack('>I', 0x138b)][-1]
        self.assertEqual(CPU(body).run(0x3a2bdb0), (0, len(body)))
        public = struct.unpack_from('>32i', body, 12)
        self.assertEqual(public[enemy-1], pool(ally, base))
        self.assertEqual(public[24+enemy], 1)
        custom = 12 + 32 * 4 + 32 * 8
        self.assertEqual(struct.unpack_from('>3i', body, custom+(outer.panel_slot-1)*40),
                         (outer.panel_slot, 0, outer.hp))
        actors = custom + 205 * 40
        rows = dict((rid, slots) for rid, *slots in struct.iter_unpack('>Q40i', body[actors+4:actors+4+3*168]))
        self.assertEqual((rows[ally.e.actor][3], rows[ally.e.actor][7]), (1, 10))
        self.assertEqual((rows[self.a.e.actor][3], rows[self.a.e.actor][4], rows[self.a.e.actor][7]), (0, 1, 10))

        self.a.call(lambda: seed_prior_damage(base, 1))
        actor = near(base)
        hit(ally, actor, 807)
        self.assertEqual(pool(self.b, base), 0)
        self.assertTrue(self.a.call(lambda: self.a.c.social.league_base_destroyed(instance)))
        wall[0] += 1
        self.flush(2, extra=(ally,))
        result = [p[12:] for p in self.sent[self.b.e.actor] if p[4:8] == struct.pack('>I', 0x138b)][-1]
        slots = struct.unpack_from('>32i', result, 12)
        self.assertEqual((slots[2], slots[10], slots[22]), (3, side, league.FIRST_CLOSE - league.FIRST_END - 1))
        def settlement_notices(owner):
            return [struct.unpack_from('>i', packet, 20)[0] for packet in self.sent[owner.e.actor]
                    if packet[4:8] == struct.pack('>I', 0x138d) and
                    struct.unpack_from('>i', packet, 20)[0] in (league.RETURN_NOTICE, 675458, 675468, 675473, 675487)]

        self.assertEqual(settlement_notices(self.a), [league.RETURN_NOTICE, 675458])
        self.assertEqual(settlement_notices(self.b), [league.RETURN_NOTICE, 675473, 675487])
        self.assertEqual(self.a.call(lambda: self.a.c.world_mobs.league_tower_layers), 0)
        for buff in towers.TEAM_STAT_BUFFS:
            removed = build_buff_remove(self.a.e.actor, buff, buff)
            self.assertEqual(self.sent[self.a.e.actor].count(removed), 1)
        wall[0] += 1
        self.flush(2, extra=(ally,))
        self.assertEqual(settlement_notices(self.a), [league.RETURN_NOTICE, 675458])
        self.assertEqual(settlement_notices(self.b), [league.RETURN_NOTICE, 675473, 675487])
        hp = self.a.state()['hp']
        hit(self.b, self.a.e.actor, 808)
        self.assertEqual(self.a.state()['hp'], hp)
        self.sent[self.b.e.actor].clear()
        wall[0] += league.FIRST_CLOSE - league.FIRST_END - 2
        self.flush(2, extra=(ally,))
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0x3fd) for p in self.sent[self.b.e.actor]))
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0x1392) for p in self.sent[self.b.e.actor]))

    def test_league_tower_formation_counts_only_live_defenders_and_reduces_damage(self):
        import family_league as league
        import family_league_towers as towers
        from world_mob_combat import _mob

        third, week, wall, _, _, guild = self.prepare_league(third_is_opponent=True)
        new_roles = [dict(self.b.role, actor_id=self.b.e.actor + 2 + i, name=f'联赛守塔{i}') for i in range(3)]
        save_roles(self.f.root / 'offline_roles.json', [self.a.role, self.b.role, third.role, *new_roles])
        reserves = []
        for i, role in enumerate(new_roles):
            reserve = ConnectionOwner(self, role, 10300 + i)
            self.addCleanup(reserve.close)
            reserves.append(reserve)
            def apply():
                reserve.store.wall_clock = lambda: week - 8 * league.DAY
                reserve.c.social.join_alliance(reserve.e.actor, 5)
                reserve.c.social.join_family(reserve.e.actor, guild, '')
            reserve.call(apply)
        ids = [owner.e.actor for owner in reserves]
        def approve():
            self.b.store.wall_clock = lambda: week - 8 * league.DAY
            self.b.c.social.join_list(self.b.e.actor, applicant_ids=ids, agree=True, request_key='c' * 64)
            self.b.store.wall_clock = lambda: wall[0]
        self.b.call(approve)
        for reserve in reserves:
            reserve.call(reserve.c.social.receive_reviews)
            reserve.call(lambda: setattr(reserve.store, 'wall_clock', lambda: wall[0]))
            self.assertIn(struct.pack('>I', 0x3fd), [p[4:8] for p in reserve.request(league.ENTER_REQ, b'\0')])
            reserve.request(0xd47, struct.pack('>III', league.MAP, 0, 0))
        extras = third, *reserves
        defenders = self.b, *extras
        side = self.b.call(lambda: self.b.c.world_mobs.league_side)
        tower = next(t for t in towers.TARGETS.values() if t.side == side and t.kind == 'inner')
        self.a.x, self.a.y = tower.x - 85, tower.y
        for index, defender in enumerate(defenders):
            defender.x, defender.y = tower.x, tower.y + index * 40
        fifth = defenders[-1]
        fifth.x += 4001
        wall[0] = week + league.FIRST_START

        def settle_terrain(owner):
            world = owner.c.world_mobs
            if world.pending is not None:
                query = owner.terrain.waiting[world.pending][1]
                self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                    dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in query['points']])))

        world = self.a.c.world_mobs
        for _ in range(3):
            self.advance(1.8, extra=extras)
            for owner in (self.a, *defenders):
                owner.call(lambda: settle_terrain(owner))
            self.flush(2, extra=extras)
            actor = self.a.call(lambda: world.entries[tower.point]['actor'])
            if self.a.call(lambda: actor in world.visible):
                break
        self.assertIn(actor, self.a.call(lambda: world.visible), self.a.events[-10:])
        buff = towers.DEFENSE_BUFFS[tower.kind]

        def projected():
            row = world.state['mobs'][actor]
            npc = _mob(row, world.state, generation=row['generation'], service_actor_ids=world.c.npcs.by_actor)
            return row['league_defense_buff'], npc.hp_damage_multiplier

        def strike(flow):
            start = self.a.call(lambda: world.entries[tower.point]['hp'][0])
            self.a.call(lambda: world.rng.seed(0))
            self.a.dispatch(skill_request(ROOT, flow, actor, actor=self.a.e.actor, direction=0.))
            self.advance(1.5, extra=extras)
            return start - self.a.call(lambda: world.entries[tower.point]['hp'][0])

        self.assertEqual(self.a.call(projected), (0, 1.))
        plain = strike(860)
        self.assertGreater(plain, 10)
        fifth.x, fifth.y = tower.x + 4000, tower.y
        self.now += 15
        self.advance(1.0, extra=extras)
        self.assertEqual(self.a.call(projected), (buff, 0.7))
        self.assertEqual(strike(861), int(plain * 0.7), self.a.events[-14:])
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.entries[tower.point]['hp'][0]),
                         self.a.call(lambda: world.entries[tower.point]['hp'][0]))

        def fall():
            draft = copy.deepcopy(fifth.store.state)
            draft.powers[0] = (0, draft.powers[0][1])
            fifth.store._commit(draft)
            fifth.c.active[2]._restore()

        fifth.call(fall)
        self.advance(1.0, extra=extras)
        self.assertEqual(self.a.call(projected), (0, 1.))
        packets = self.sent[self.a.e.actor]
        self.assertEqual(sum(p[4:8] == bytes.fromhex('00000161') and
                             struct.unpack_from('>Q', p, 12)[0] == actor and
                             struct.unpack_from('>I', p, 24)[0] == buff for p in packets), 1)
        self.assertEqual(sum(p[4:8] == bytes.fromhex('00000162') and
                             struct.unpack_from('>Q', p, 12)[0] == actor and
                             struct.unpack_from('>I', p, 28)[0] == buff for p in packets), 1)

    def test_league_tower_formation_uses_original_circle_overrides_and_base_threshold(self):
        import family_league as league
        import family_league_towers as towers
        from world_mob_combat import _mob

        blue_base, red_east = (towers.TARGETS[point] for point in ('153', '151'))
        positions = ((blue_base.x, 83331 - 4000, blue_base.z, 0),) * 20
        outsider = (blue_base.x, 83331 - 4000, blue_base.z, 1)
        red = ((red_east.x + 1000, red_east.y, red_east.z, 0),) * 5
        red_outside = (red_east.x + 1001, red_east.y, red_east.z, 0)
        self.assertIn('153', towers.defended_towers((positions, ())))
        self.assertNotIn('153', towers.defended_towers(((*positions[:19], outsider), positions)))
        self.assertIn('151', towers.defended_towers(((), red)))
        self.assertNotIn('151', towers.defended_towers((red, (*red[:4], red_outside))))

        d = towers.scene()['definitions'][str(blue_base.template)]
        state = dict(map_id=league.MAP, scene='league-base')
        row = dict(state, actor=(2 << 48) + 1, generation=1, service=False, enemy=True, visible=True, alive=True,
                   template_id=blue_base.template, original_definition=d['original_definition'],
                   physical_position=(blue_base.x, blue_base.y, blue_base.z, 0), hp=(blue_base.hp, blue_base.hp),
                   dingli=(towers.MAX_DINGLI, towers.MAX_DINGLI), league_defense_buff=towers.DEFENSE_BUFFS['base'])
        for guards in range(4):
            npc = _mob(dict(row, league_base_guards=guards), state, generation=1, service_actor_ids=())
            self.assertAlmostEqual(npc.hp_damage_multiplier, (3 - guards) * 0.7 / 3)
            self.assertEqual(npc.dingli_locked, guards == 3)

    def test_league_shades_share_damage_award_the_faction_and_withdraw(self):
        import family_league as league
        import family_league_shades as shades
        from family_league_towers import TARGETS
        from native_buff_protocol import build_buff_add, build_buff_remove
        from npc_protocol import build_npc_leave

        ally, week, wall, instance, _, _ = self.prepare_league()
        owners = self.a, self.b, ally
        first, second = TARGETS['336'], TARGETS['335']

        def place(target):
            for index, owner in enumerate(owners):
                owner.x, owner.y = target.x - (1300 if owner is ally else 280), target.y + index * 30
                owner.call(owner.sample)

        def terrain(owner):
            world = owner.c.world_mobs
            if world.pending is not None:
                query = owner.terrain.waiting[world.pending][1]
                self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                    dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in query['points']])))

        def appear(target):
            for _ in range(4):
                self.advance(1.3, extra=(ally,))
                for owner in owners:
                    owner.call(lambda: terrain(owner))
                self.flush(2, extra=(ally,))
                actor = self.a.call(lambda: self.a.c.world_mobs.entries[target.point]['actor'])
                if all(owner.call(lambda: actor in owner.c.world_mobs.visible) for owner in owners):
                    return actor
            self.fail(f'原无双之影{target.point}未在三方场景内刷出')

        def stats(owner):
            world = owner.c.world_mobs
            return owner.call(lambda: world._caster(world._sample()).stats)

        def hp(owner, target):
            return owner.call(lambda: owner.c.world_mobs.entries[target.point]['hp'][0])

        def panel(target):
            body = next(p[12:] for p in reversed(self.sent[self.a.e.actor]) if p[4:8] == struct.pack('>I', 0x138b))
            offset = 12 + 32 * 4 + 32 * 8 + (target.panel_slot - 1) * 40
            return struct.unpack_from('>3i', body, offset)

        def hit(owner, actor, flow):
            raw = skill_request(ROOT, flow, actor, actor=owner.e.actor, direction=0.)
            owner.dispatch(raw)
            self.advance(1.4, extra=(ally,))
            self.flush(2, extra=(ally,))
            return raw

        place(first)
        wall[0] = shades.opened_at(week, 1, first.point) - 1
        self.advance(.5, extra=(ally,))
        self.assertFalse(self.a.call(lambda: self.a.c.world_mobs.league_shade_points))
        before = stats(ally)
        before_defender = stats(self.b)
        self.b.call(lambda: self.b.c.world_mobs.league_shade_attacks.rng.seed(1))
        wall[0] += 1
        actor = appear(first)
        self.assertEqual(panel(first), (first.panel_slot, first.hp, first.hp))
        a_packets = self.sent[self.a.e.actor]
        notices = [struct.unpack_from('>i', p, 20)[0] for p in a_packets if p[4:8] == struct.pack('>I', 0x138d)]
        self.assertEqual(notices.count(shades.SPAWN_NOTICE), 1)
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0x161) and struct.unpack_from('>Q', p, 12)[0] == actor
                            and struct.unpack_from('>I', p, 24)[0] == shades.WITHDRAWAL_BUFF for p in a_packets))
        self.advance(1.0, extra=(ally,))
        self.assertTrue(any(name == 'family_league_shade_counterattack' and row['npc'] == actor
                            and row['spell'] in (shades.SWEEP, shades.STRIKE) and row['damage'] > 0
                            for name, row in self.b.events), self.b.events[-14:])
        layers = self.b.call(lambda: self.b.c.world_mobs.league_shade_attacks.layers)
        self.assertGreater(layers, 0)
        self.assertEqual(stats(self.b).external_defense, before_defender.external_defense - layers * 500)
        self.assertEqual(stats(self.b).internal_defense, before_defender.internal_defense - layers * 500)
        hit(self.b, actor, 864)
        remaining = hp(self.b, first)
        self.assertLess(remaining, first.hp, self.b.events[-12:])
        self.assertTrue(all(hp(owner, first) == remaining for owner in owners))

        self.a.x = first.x - 1300
        ai = self.b.c.world_mobs.league_shade_attacks

        def next_attack_beat():
            due = self.b.call(lambda: ai.pending.due if ai.pending is not None else ai.ready)
            self.now = max(self.now + .01, due)
            for owner in owners:
                owner.call(owner.sample)
            self.flush(2, extra=(ally,))

        for _ in range(5):
            pending = self.b.call(lambda: ai.pending)
            if pending is not None and pending.stage == 'cast':
                break
            next_attack_beat()
        pending = self.b.call(lambda: ai.pending)
        self.assertEqual(pending.stage, 'cast')
        self.assertAlmostEqual(pending.due-self.now, 3.1)
        self.b.x = first.x + 280
        standing = self.b.state()['hp']
        next_attack_beat()
        self.assertTrue(any(name == 'family_league_shade_missed' and row['spell'] == shades.STORM
                            for name, row in self.b.events))
        self.assertEqual(self.b.state()['hp'], standing)
        self.b.x = first.x + 1300
        self.now += 10.1
        self.advance(.2, extra=(ally,))
        self.assertEqual(self.b.call(lambda: ai.layers), 0)
        self.a.x = first.x - 280

        def seed_lethal():
            draft = copy.deepcopy(self.b.store.state)
            row = draft.social['league_towers'][str(instance)][first.point]
            row[0] = first.hp - 1
            self.b.store._commit(draft)

        self.b.call(seed_lethal)
        self.advance(.5, extra=(ally,))
        finisher = hit(self.a, actor, 865)
        self.assertTrue(all(hp(owner, first) == 0 for owner in owners))
        side = self.a.call(lambda: self.a.c.world_mobs.league_side)
        self.assertEqual(self.b.call(lambda: self.b.c.social.league_combat_state(instance)[1]), {first.point: side})
        self.assertEqual([owner.call(lambda: owner.c.world_mobs.league_unmatched) for owner in owners], [True, False, True])
        after = stats(ally)
        self.assertEqual(after.external_attack, tuple(v * 1.2 for v in before.external_attack))
        self.assertEqual(after.internal_attack, tuple(v * 1.2 for v in before.internal_attack))
        self.assertEqual(after.external_defense, before.external_defense * 1.2)
        self.assertEqual(after.internal_defense, before.internal_defense * 1.2)
        self.a.dispatch(finisher)
        self.flush(3, extra=(ally,))
        buff = shades.VICTORY_BUFF
        self.assertEqual(self.sent[ally.e.actor].count(build_buff_add(ally.e.actor, buff, ally.e.actor, buff, 0,
                                                                    run_forever=True)), 1)

        place(second)
        wall[0] = shades.opened_at(week, 1, second.point)
        later = appear(second)
        self.assertNotEqual(actor, later)
        self.assertEqual(panel(first), (0, 0, 0))
        self.assertEqual(panel(second), (second.panel_slot, second.hp, second.hp))
        self.assertTrue(all(hp(owner, second) == second.hp for owner in owners))
        wall[0] += shades.LIFETIME
        self.advance(.5, extra=(ally,))
        self.assertIn(build_npc_leave(later), self.sent[self.b.e.actor])
        self.assertEqual(panel(second), (0, 0, 0))
        self.assertFalse(self.b.call(lambda: later in self.b.c.world_mobs.visible))
        self.assertEqual(self.a.call(lambda: self.a.c.social.league_combat_state(instance)[1]), {first.point: side})
        wall[0] = week + league.FIRST_END
        self.advance(.5, extra=(ally,))
        self.assertIn(build_buff_remove(ally.e.actor, buff, buff), self.sent[ally.e.actor])

    def test_league_siege_route_commands_follow_commander_and_faction(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        import family_protocol as family
        from family_league import EVENT, FIRST_START
        import family_league_routes as routes
        import family_league_siege as siege
        from family_league_towers import TARGETS
        from fashion_skill_protocol import build_skill_change
        from intro_protocol import build_generic_event
        from skill_support import build_cast_failure

        ally, week, wall, instance, guild, _ = self.prepare_league()
        owners = self.a, self.b, ally
        side = self.a.call(lambda: self.a.c.world_mobs.league_side)
        other = 3-side
        path = self.f.root / f'offline_league_routes_{instance}.json'

        def command(owner, skill, flow):
            return owner.dispatch(skill_request(skill, flow, 0, actor=owner.e.actor, direction=0.))

        def notice(skill, faction):
            return build_generic_event(1, EVENT, routes.NOTICES[skill][faction-1])

        def appoint(owner, actor_id, flow):
            body = struct.pack('>iQ', 1, actor_id) if actor_id else bytes(4)
            return owner.request(family.SET_CHANCELLORS_REQ, body, flow=flow)

        wall[0] = week + FIRST_START - 1
        self.assertIn(family.build_chancellors(()), ally.request(family.CHANCELLOR_REQ, struct.pack('>Q', guild)))
        self.assertIn(family.build_set_chancellors_result(), appoint(self.a, ally.e.actor, 100))
        self.assertIn(family.build_set_chancellors_result(), appoint(self.b, self.b.e.actor, 101))
        self.assertIn(build_cast_failure(routes.UPPER, 1001), command(ally, routes.UPPER, 1001))
        wall[0] += 1
        ally.call(lambda: setattr(ally.c.family, 'next_review_poll', 0))
        self.advance(.5, extra=(ally,))
        learning = [build_skill_change(skill, forget=False, source_type=1) for skill in routes.COMMANDS]
        self.assertTrue(all(packet in self.sent[ally.e.actor] and packet in self.sent[self.b.e.actor] for packet in learning))
        self.assertTrue(all(packet not in self.sent[self.a.e.actor] for packet in learning))
        self.assertIn(build_cast_failure(routes.LOWER, 1002), command(self.a, routes.LOWER, 1002))
        member_updates = [p for p in self.sent[ally.e.actor] if struct.unpack_from('>I', p, 4)[0]
                          in (family.CHANCELLOR_RSP, family.CHANCELLOR_NFY)]
        self.assertIn(family.build_chancellors((ally.e.actor,)), member_updates)
        self.assertIn(family.build_chancellor_notice(guild, self.a.role['name'], True), member_updates)
        with patch('family_league_routes._write', side_effect=OSError('disk full')):
            self.assertIn(build_cast_failure(routes.UPPER, 1003), command(ally, routes.UPPER, 1003))
            self.assertFalse(path.exists())
        replies = command(ally, routes.UPPER, 1003)
        self.assertIn(notice(routes.UPPER, side), replies)
        self.assertTrue(any(decode_cooldown(p)[1] == [CooldownRow(1, routes.UPPER, 30000, 30000)]
                            for p in replies if p[4:8] == struct.pack('>I', 0x4269)))
        self.assertNotIn(notice(routes.UPPER, side), command(ally, routes.UPPER, 1003))
        self.assertIn(notice(routes.LOWER, other), command(self.b, routes.LOWER, 1004))
        self.advance(.5, extra=(ally,))
        self.assertEqual(self.sent[self.a.e.actor].count(notice(routes.UPPER, side)), 1)
        self.assertNotIn(notice(routes.UPPER, side), self.sent[self.b.e.actor])
        self.assertNotIn(notice(routes.LOWER, other), self.sent[ally.e.actor])
        self.assertIn(notice(routes.MIDDLE, side), command(ally, routes.MIDDLE, 1005))
        wall[0] += 29
        self.assertIn(build_cast_failure(routes.UPPER, 1006), command(ally, routes.UPPER, 1006))
        wall[0] += 1
        self.assertIn(notice(routes.UPPER, side), command(ally, routes.UPPER, 1006))
        self.assertEqual({key: row['skill'] for key, row in routes.load(path, week, 1).items()},
                         {str(side): routes.UPPER, str(other): routes.LOWER})

        self.assertIn(family.build_set_chancellors_result(), appoint(self.a, 0, 102))
        self.assertIn(build_cast_failure(routes.LOWER, 1007), command(ally, routes.LOWER, 1007))
        self.advance(.5, extra=(ally,))
        for skill in routes.COMMANDS:
            self.assertIn(build_skill_change(skill, forget=True, source_type=1), self.sent[ally.e.actor])

        wall[0] = siege.opened_at(week, 1)
        captured = wall[0]
        neutral = TARGETS[siege.NEUTRAL]

        def capture():
            draft = copy.deepcopy(self.a.store.state)
            draft.social['league_towers'][str(instance)] = {neutral.point: [neutral.hp, 0, captured]}
            self.a.store._commit(draft)

        self.a.call(capture)
        self.advance(.5, extra=(ally,))
        for skill in routes.COMMANDS:
            self.assertIn(build_skill_change(skill, forget=True, source_type=1), self.sent[self.b.e.actor])
        self.assertIn(build_cast_failure(routes.LOWER, 1008), command(self.b, routes.LOWER, 1008))
        wall[0] += 6
        self.advance(.5, extra=(ally,))
        march = siege.ESCORTS[side]
        expected = siege.position(march, captured, wall[0], lane=routes.UPPER)
        self.assertNotEqual(expected, siege.position(march, captured, wall[0]))
        self.assertEqual([owner.call(lambda: owner.c.world_mobs._league_escort_pose()) for owner in owners],
                         [expected]*3)

        for elapsed in range(7, 100):
            now_ms = (captured+elapsed)*1000
            assault = siege.attack(side, captured, now_ms, {}, set(), None, lane=routes.UPPER)
            if assault:
                break
        self.assertEqual(assault.last.point, '149' if side == 1 else '160')
        wall[0] = now_ms//1000
        self.advance(.5, extra=(ally,))
        self.assertEqual(siege.load(self.f.root, instance), assault)

    def test_league_siege_shade_capture_march_and_aura_are_shared(self):
        import family_league as league
        import family_league_siege as siege
        from family_league_towers import TARGETS
        from native_buff_protocol import build_buff_add, build_buff_remove

        ally, week, wall, instance, _, _ = self.prepare_league()
        owners = self.a, self.b, ally
        neutral = TARGETS[siege.NEUTRAL]
        side = self.a.call(lambda: self.a.c.world_mobs.league_side)
        escort = TARGETS[siege.ESCORTS[side]]

        def place(owner, x, y):
            owner.x, owner.y = x, y
            owner.call(owner.sample)

        def stats(owner):
            world = owner.c.world_mobs
            return owner.call(lambda: world._caster(world._sample()).stats)

        def terrain(owner):
            world = owner.c.world_mobs
            if world.pending is not None:
                query = owner.terrain.waiting[world.pending][1]
                self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                    dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in query['points']])))

        def hp(owner, target):
            return owner.call(lambda: owner.c.world_mobs.entries[target.point]['hp'][0])

        for owner in (self.a, self.b):
            place(owner, neutral.x - 100, neutral.y)
        place(ally, escort.x + 75, escort.y)
        wall[0] = siege.opened_at(week, 1) - 1
        self.advance(.5, extra=(ally,))
        self.assertIsNone(self.a.call(lambda: self.a.c.world_mobs.league_siege_point))
        baseline = stats(ally)
        wall[0] += 1
        for _ in range(4):
            self.advance(1.4, extra=(ally,))
            for owner in owners:
                owner.call(lambda: terrain(owner))
            self.flush(2, extra=(ally,))
            rid = self.a.call(lambda: self.a.c.world_mobs.entries[neutral.point]['actor'])
            if all(owner.call(lambda: rid in owner.c.world_mobs.visible) for owner in (self.a, self.b)):
                break
        self.assertIn(rid, self.b.call(lambda: self.b.c.world_mobs.visible))
        self.assertTrue(any(packet[4:8] == struct.pack('>I', 0x138d)
                            and struct.unpack_from('>i', packet, 20)[0] == siege.ARRIVAL_NOTICE
                            for packet in self.sent[self.a.e.actor]))

        self.b.dispatch(skill_request(ROOT, 866, rid, actor=self.b.e.actor, direction=0.))
        self.advance(1.4, extra=(ally,))
        self.assertLess(hp(self.a, neutral), neutral.hp)
        self.assertEqual(hp(self.a, neutral), hp(self.b, neutral))

        def seed_lethal():
            draft = copy.deepcopy(self.b.store.state)
            draft.social['league_towers'][str(instance)][neutral.point][0] = neutral.hp - 1
            self.b.store._commit(draft)

        self.b.call(seed_lethal)
        self.advance(.5, extra=(ally,))
        kill = skill_request(ROOT, 867, rid, actor=self.a.e.actor, direction=0.)
        self.a.dispatch(kill)
        self.advance(1.4, extra=(ally,))
        battle, winners = self.b.call(lambda: self.b.c.social.league_combat_state(instance))
        self.assertEqual(winners, {neutral.point: side})
        self.assertEqual(battle[0][1][self.a.e.actor][7], 10)
        self.assertEqual(battle[0][1][self.b.e.actor][7], 0)
        self.a.dispatch(kill)
        for owner in (self.a, self.b):
            place(owner, escort.x + 75, escort.y)
        self.flush(3, extra=(ally,))
        self.assertTrue(all(owner.call(lambda: owner.c.world_mobs.league_siege_point) == escort.point for owner in owners))
        self.assertFalse(self.a.call(lambda: self.a.c.world_mobs.league_unmatched))
        self.assertNotIn(rid, self.b.call(lambda: self.b.c.world_mobs.visible))
        march = self.a.call(lambda: self.a.c.world_mobs.entries[escort.point]['actor'])
        self.assertTrue(self.b.call(lambda: self.b.c.world_mobs.state['mobs'][march]['enemy']))
        self.assertFalse(self.a.call(lambda: self.a.c.world_mobs.state['mobs'][march]['enemy']))
        boosted = stats(ally)
        self.assertEqual(boosted.external_attack, tuple(value * 1.1 for value in baseline.external_attack))
        self.assertEqual(boosted.internal_defense, baseline.internal_defense * 1.1)
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.league_siege_aura), 0)
        packet = build_buff_add(ally.e.actor, siege.AURA_BUFF, march, siege.AURA_BUFF, 0, run_forever=True)
        self.assertEqual(self.sent[ally.e.actor].count(packet), 1)
        self.assertTrue(any(p[4:8] == struct.pack('>I', 7) for p in self.sent[ally.e.actor]))
        wall[0] += 4
        self.advance(.5, extra=(ally,))
        positions = [owner.call(lambda: owner.c.world_mobs.state['mobs'][march]['physical_position']) for owner in owners]
        self.assertEqual(len(set(positions)), 1)
        self.assertNotEqual(positions[0][:2], (escort.x, escort.y))
        linger = build_buff_add(ally.e.actor, siege.AURA_BUFF, march, siege.AURA_BUFF, 10000)
        self.assertEqual(self.sent[ally.e.actor].count(linger), 1)
        self.assertEqual(stats(ally), boosted)
        self.assertTrue(ally.call(lambda: ally.c.world_mobs.league_has_siege_aura((ally.x, ally.y, escort.z, 0))))
        until = ally.call(lambda: ally.c.world_mobs.league_siege_aura_until)
        self.assertTrue(self.now + 9.5 <= until <= self.now + 10)
        self.now = until - .001
        ally.call(ally.sample)
        self.flush(2, extra=(ally,))
        self.assertEqual(stats(ally), boosted)
        self.now = until
        ally.call(ally.sample)
        self.flush(2, extra=(ally,))
        self.assertEqual(self.sent[ally.e.actor].count(build_buff_remove(ally.e.actor, siege.AURA_BUFF, siege.AURA_BUFF)), 2)
        self.assertEqual(stats(ally), baseline)
        x, y, z, _ = positions[0]
        self.b.x, self.b.y = x - 90, y
        self.now += 15
        self.b.call(lambda: self.b.sample(height=z - 3000))
        self.flush(2, extra=(ally,))
        self.b.dispatch(skill_request(ROOT, 868, march, actor=self.b.e.actor, direction=0.))
        for _ in range(4):
            self.now += .4
            self.b.call(lambda: self.b.sample(height=z - 3000))
            self.flush(2, extra=(ally,))
        self.assertLess(hp(self.b, escort), escort.hp, self.b.events[-12:])
        self.assertTrue(all(hp(owner, escort) == hp(self.b, escort) for owner in owners))

        captured = battle[1][neutral.point][2]
        wall[0] = captured + 19
        expected = siege.attack(side, captured, wall[0]*1000, battle[1], set(), None)
        tower = TARGETS[expected.last.point]
        self.assertEqual(tower.kind, 'outer')
        with patch('family_league_siege.save', side_effect=OSError('disk full')):
            for owner in owners:
                place(owner, tower.x - 90, tower.y)
            self.advance(.5, extra=(ally,))
            self.assertIsNone(siege.load(self.f.root, instance))
            self.assertTrue(all(hp(owner, tower) == tower.hp for owner in owners))
        for _ in range(4):
            self.advance(1.2, extra=(ally,))
            for owner in owners:
                owner.call(lambda: terrain(owner))
            self.flush(2, extra=(ally,))
            tower_actor = self.a.call(lambda: self.a.c.world_mobs.entries[tower.point]['actor'])
            if all(owner.call(lambda: tower_actor in owner.c.world_mobs.visible) for owner in owners):
                break
        actual = siege.load(self.f.root, instance)
        self.assertEqual(actual, expected)
        self.assertTrue(all(hp(owner, tower) == tower.hp - siege.ATTACK_DAMAGE for owner in owners))
        self.assertTrue(all(owner.call(lambda: owner.c.world_mobs._league_escort_pose().speed) == siege.PATROL_SPEED
                            for owner in owners))
        for owner in owners:
            attack_packets = [p for p in self.sent[owner.e.actor]
                              if p[4:8] == struct.pack('>I', 0x15f) and
                              p[12:24] == struct.pack('>IQ', siege.ATTACK, march)]
            self.assertEqual(len(attack_packets), 1)
        wall[0] += 2.199
        self.advance(.5, extra=(ally,))
        self.assertEqual(siege.load(self.f.root, instance), expected)

        def seed_tower_last_hp():
            draft = copy.deepcopy(self.a.store.state)
            rows = draft.social['league_towers'][str(instance)]
            rows[tower.point] = [tower.hp - siege.ATTACK_DAMAGE - 1, 0, 0]
            self.a.store._commit(draft)

        self.a.call(seed_tower_last_hp)
        wall[0] = captured + 21.2
        self.advance(.5, extra=(ally,))
        battle, _, assault = self.a.call(lambda: self.a.c.social.league_snapshot(instance))
        self.assertEqual(assault.last.hp, 1)
        self.assertEqual(assault.damage[tower.point][2], int(wall[0]))
        self.assertTrue(all(hp(owner, tower) == 0 for owner in owners))
        self.assertEqual(battle[0][1][self.a.e.actor][3:5], [0, 1])
        self.assertEqual([owner.call(lambda: owner.c.world_mobs.league_tower_layers)
                          for owner in owners], [1, 0, 1])

        base = next(t for t in TARGETS.values() if t.kind == 'base' and t.side != side)
        guards = [t for t in TARGETS.values() if t.kind == 'guard' and t.side == base.side]
        wall[0] = captured + 100
        for owner in owners:
            place(owner, base.x - 90, base.y)
        self.advance(.5, extra=(ally,))
        blocked = siege.load(self.f.root, instance)
        self.assertEqual((blocked.last.point, blocked.last.hp), (base.point, 0))
        self.assertTrue(all(hp(owner, base) == base.hp for owner in owners))

        def expose_base():
            draft = copy.deepcopy(self.a.store.state)
            rows = draft.social['league_towers'][str(instance)]
            for guard in guards:
                rows[guard.point] = [guard.hp, 0, int(wall[0])]
            rows[base.point] = [base.hp - 1, 0, 0]
            self.a.store._commit(draft)

        self.a.call(expose_base)
        wall[0] += 2.2
        self.advance(.5, extra=(ally,))
        battle = self.b.call(lambda: self.b.c.social.league_battle(instance))
        self.assertEqual(league.battle_clock(week, int(wall[0]), battle[1])[:2], (3, int(wall[0])))
        self.assertTrue(self.b.call(lambda: self.b.c.social.league_base_destroyed(instance)))
        self.assertTrue(all(hp(owner, base) == 0 for owner in owners))
        self.assertEqual(self.a.call(lambda: self.a.store.state.social['league_towers'][str(instance)][base.point][2]), 0)
        self.a.call(lambda: self.a.c.social.settle_league_mail(int(wall[0])))
        reward = self.a.call(lambda: self.a.store.state.social['league_rewards'][str(instance)])
        self.assertEqual(reward['sent'], int(wall[0]))

    def test_league_tower_team_buffs_apply_to_both_players_in_real_damage_quote(self):
        import family_league as league
        from family_league_towers import TARGETS
        from native_player_combat_damage import quote

        ally, week, wall, instance, _, _ = self.prepare_league()

        wall[0] = week + league.FIRST_START
        self.advance(.5, extra=(ally,))

        def quote_hit(flow):
            before = self.b.state()['hp'][0]
            with patch('native_player_combat_receiver.damage.quote', wraps=quote) as received:
                self.cast(flow)
                self.flush(5, extra=(ally,))
            received.assert_called_once()
            self.assertLess(self.b.state()['hp'][0], before)
            _, _, _, caster, defender = received.call_args.args
            return caster.stats, defender.stats

        baseline_source, baseline_target = quote_hit(862)

        def record_towers(owner, count):
            draft = copy.deepcopy(owner.store.state)
            side = draft.social['league_hits'][str(instance)]['side']
            targets = [t for t in TARGETS.values() if t.kind == 'outer' and t.side != side][:count]
            draft.social['league_towers'][str(instance)] = {t.point: [t.hp, 0, wall[0]] for t in targets}
            owner.store._commit(draft)

        self.a.call(lambda: record_towers(self.a, 2))
        self.b.call(lambda: record_towers(self.b, 1))
        self.now += 15
        self.advance(.5, extra=(ally,))
        source, target = quote_hit(863)
        for after, before in zip(source.external_attack, baseline_source.external_attack, strict=True):
            self.assertAlmostEqual(after, before * 1.06)
        self.assertAlmostEqual(target.external_defense, baseline_target.external_defense * 1.03)

    def test_league_guixuan_qisha_commits_enemy_damage_and_grounded_gather(self):
        import family_league as league
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack

        ally, week, wall, instance, _, _ = self.prepare_league()
        select_knack(self, 44103, 18112200)
        wall[0] = week + league.FIRST_START
        self.flush(3, extra=(ally,))
        before = self.b.state()['hp'][0]
        ally_hp = ally.state()['hp']
        self.a.dispatch(skill_request(18112101, 201, 0, actor=self.a.e.actor, direction=0.))
        self.advance(1.9, extra=(ally,))
        self.flush(3, extra=(ally,))

        jobs = [job for job in self.service.transfers.jobs.values() if job.request.key.startswith('guixuan:201:')]
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertTrue(job.target_committed and job.ack.accepted, job.error)
        self.assertTrue(job.ack.value['hit'])
        self.assertGreater(before - self.b.state()['hp'][0], 0)
        self.assertEqual(ally.state()['hp'], ally_hp)
        self.assertEqual(job.ack.value['plan']['receiver_policy'], 'family league')
        row = self.b.call(lambda: self.b.store.state.social['league_hits'][str(instance)])
        self.assertEqual(row['sources'][f'{self.a.e.actor:016x}'], [before - self.b.state()['hp'][0], 0])

        def confirm_ground():
            gather = self.b.c.player_combat.zhenwu_gather
            self.assertIsNotNone(gather)
            query = self.b.terrain.waiting[gather.ticket][1]
            return self.b.terrain.receive(dict(query, kind='npc_height_result', points=[
                dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in query['points']]))

        self.assertTrue(self.b.call(confirm_ground))
        self.flush(3, extra=(ally,))
        pulls = [row for event, row in self.b.events if event == 'player_guixuan_gather_issued']
        self.assertEqual(len(pulls), 1)
        self.assertEqual(pulls[0]['source_event'], job.request.token)

    def test_league_combat_scores_only_confirmed_hits_between_opposing_guilds(self):
        import family_league as league
        from native_social import _read
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        ally, week, wall, instance, guild, opponent_guild = self.prepare_league()
        a, b, rid = self.a.e.actor, self.b.e.actor, ally.e.actor
        owners = self.a, self.b, ally

        allies, enemies = self.league_minimap(self.a, guild)
        self.assertEqual([(actor, x, y, gid) for actor, _, x, y, gid in allies],
                         [(rid, ally.x, ally.y, guild)])
        self.assertEqual([(actor, name.rstrip(b'\0').decode('utf-8'), x, y, gid) for actor, name, x, y, gid in enemies],
                         [(b, self.b.role['name'], self.b.x, self.b.y, opponent_guild)])
        self.assertEqual(self.a.request(league.MINIMAP_REQ, struct.pack('>Q', opponent_guild)), [])
        self.assertEqual(self.a.request(league.MINIMAP_REQ, b'\0'), [])
        previous_x = ally.x
        ally.x += 6000
        ally.call(ally.sample)
        self.flush(2, extra=(ally,))
        self.assertEqual(self.league_minimap(self.a, guild)[0][0][2], ally.x)
        ally.x = previous_x
        ally.call(ally.sample)
        self.flush(2, extra=(ally,))

        before_source, before_ally = self.a.state()['file'], ally.state()['file']
        before_target = self.b.state()
        self.cast(71)
        self.flush(2, extra=(ally,))
        self.assertEqual(self.a.state()['file'], before_source)
        self.assertEqual(self.b.state()['file'], before_target['file'])
        self.assertTrue(any(event == 'player_combat_preflight_rejected' and '交战时段' in data['reason']
                            for event, data in self.a.events))

        wall[0] = week + league.FIRST_START
        self.flush(3, extra=(ally,))
        notifications = [p for p in self.sent[a] if p[4:8] == struct.pack('>I', 0xda3)]
        for owner, actor, family in ((self.b, b, opponent_guild), (ally, rid, guild)):
            social = owner.call(lambda: owner.c.family.social_view)
            self.assertEqual(struct.unpack_from('>Q', social.family)[0], family)
            self.assertIn(social.update(actor), notifications)
            self.assertTrue(any(p[12:24] == struct.pack('>QBBBB', actor, 1, 0, 6, 4) for p in notifications))
        result, = (p for p in self.a.request(0xc78, struct.pack('>i', 3)) if p[4:8] == struct.pack('>I', 0xc77))
        self.assertEqual(struct.unpack('>ii', result[12:]), (-120008, 4))
        self.a.dispatch(skill_request(ROOT, 72, rid, actor=a, direction=0.))
        self.flush(2, extra=(ally,))
        self.assertEqual(ally.state()['file'], before_ally)
        self.assertEqual(self.a.state()['file'], before_source)
        self.assertTrue(any(event == 'player_combat_preflight_rejected' and '另一阵营' in data['reason']
                            for event, data in self.a.events))

        raw, _ = self.cast(73)
        self.a.pump()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.b.pump()
        self.assertTrue(any(event == 'player_combat_store_retry' for event, _ in self.b.events),
                        (self.a.events[-12:], self.b.events[-12:]))
        self.assertEqual(self.b.state()['file'], before_target['file'])
        self.advance(.26, extra=(ally,))
        self.flush(4, extra=(ally,))
        damage = before_target['hp'][0] - self.b.state()['hp'][0]
        self.assertGreater(damage, 0, (self.a.events[-12:], self.b.events[-12:]))
        progress = _read(self.f.root, b)
        self.assertEqual(progress['league_hits'][str(instance)]['sources'], {f'{a:016x}': [damage, 0]})
        self.assertEqual(progress['xiaoye_pvp'], {})
        hp_after = self.b.state()['hp']
        self.a.dispatch(raw)
        self.flush(2, extra=(ally,))
        self.assertEqual(self.b.state()['hp'], hp_after)
        self.assertEqual(_read(self.f.root, b)['league_hits'], progress['league_hits'])

        def set_one_hp():
            draft = copy.deepcopy(self.b.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            self.b.store._commit(draft)

        self.b.call(set_one_hp)
        self.now += 15
        wall[0] += 1
        for owner in owners:
            owner.call(owner.sample)
        self.flush(2, extra=(ally,))
        self.cast(74)
        self.flush(4, extra=(ally,))
        self.assertEqual(self.b.state()['hp'][0], 0)
        self.assertEqual(self.league_minimap(self.a, guild)[1], [])
        self.assertTrue(any(p[4:8] == struct.pack('>I', 0x533) for p in self.sent[a]))
        for actor, notice in ((a, league.KILL_NOTICE), (b, league.REVIVE_NOTICE)):
            self.assertTrue(any(p[4:8] == struct.pack('>I', 0x138d) and
                                struct.unpack_from('>i', p, 20)[0] == notice for p in self.sent[actor]))
        side = self.a.call(lambda: self.a.c.instances.context['league_match']['side'])
        team_kills = (1, 0) if side == 1 else (0, 1)
        stats = self.a.call(lambda: self.a.c.social.league_pvp_stats(instance))
        self.assertEqual(self.b.call(lambda: self.b.c.social.league_pvp_stats(instance)), stats)
        self.assertEqual(stats[0], team_kills)
        self.assertEqual(_read(self.f.root, b)['league_hits'][str(instance)]['sources'], {f'{a:016x}': [damage + 1, 1]})

        wall[0] += league.REVIVE_SECONDS - 1
        self.now += 2
        for owner in (self.a, ally):
            owner.call(owner.sample)
        self.assertIsNone(self.b.call(lambda: self.b.terrain.player_sample(self.b.c.npcs.scene, b, league.MAP)))
        self.flush(2, extra=(ally,))
        self.assertEqual(self.b.state()['hp'][0], 0)
        body = [p[12:] for p in self.sent[a] if p[4:8] == struct.pack('>I', 0x138b)][-1]
        self.assertEqual(CPU(body).run(0x3a2bdb0), (0, len(body)))
        self.assertEqual(struct.unpack_from('>2i', body, 12 + 3 * 4), team_kills)
        table = 12 + 32 * 4 + 32 * 8 + 205 * 40
        self.assertEqual(struct.unpack_from('>I', body, table), (3,))
        rows = {actor: (slots[0], slots[2], slots[7], slots[14]) for actor, *slots in
                struct.iter_unpack('>Q40i', body[table + 4:table + 4 + 3 * 168])}
        self.assertEqual(rows, {a: (1, 0, 3, side), b: (0, 1, 0, 3 - side), rid: (0, 0, 0, side)})
        self.sent[a].clear()
        wall[0] += 1
        self.flush(3, extra=(ally,))
        self.assertEqual(self.b.state()['hp'], before_target['hp'])
        self.b.call(self.b.sample)
        self.flush(3, extra=(ally,))
        self.assertEqual([row[0] for row in self.league_minimap(self.a, guild)[1]], [b])
        alive, = (p for p in self.sent[b] if p[4:8] == struct.pack('>I', 0x53d))
        self.assertEqual(struct.unpack_from('>iiiB', alive, 28), (self.b.x, self.b.y, 3000, 0))
        respawn, = (p for p in self.sent[a] if p[4:8] == struct.pack('>I', 0x579))
        decoded = CPU(respawn[12:])
        self.assertEqual(decoded.run(0x3ac6c70), (0, len(respawn) - 12))
        self.assertEqual(decoded.read(OUTPUT + 0x126, 8), b)

        wall[0] = week + league.FIRST_END - 1
        self.now += 15
        for owner in owners:
            owner.call(owner.sample)
        self.flush(2, extra=(ally,))
        self.cast(75)
        self.a.pump()
        self.assertIsNotNone(self.a.call(lambda: self.a.c.player_combat.tx.active))
        before_close = _read(self.f.root, b)['league_hits']
        wall[0] += 1
        self.flush(4, extra=(ally,))
        self.assertIsNone(self.a.call(lambda: self.a.c.player_combat.tx.active))
        self.assertEqual(self.b.state()['hp'], before_target['hp'])
        self.assertEqual(_read(self.f.root, b)['league_hits'], before_close)
        self.cast(76)
        self.flush(2, extra=(ally,))
        self.assertEqual(self.b.state()['hp'], before_target['hp'])
        self.assertEqual(_read(self.f.root, b)['league_hits'], before_close)

    def test_league_same_daofa_input_settles_independently_in_both_rounds(self):
        from actor_activity_state import DAY
        import family_league as league
        from native_player_combat_skills import DAFA, HEGUANG, LEAVES
        from native_social import _read

        a = self.a
        roles = [dict(self.b.role, actor_id=self.b.e.actor + i, name=f'联赛{i + 2}号')
                 for i in (1, 2)]
        save_roles(self.f.root / 'offline_roles.json', [a.role, self.b.role, *roles])
        extra = tuple(ConnectionOwner(self, role, 10200 + i * 100) for i, role in enumerate(roles))
        for owner in extra:
            self.addCleanup(owner.close)
        owners = (a, self.b, *extra)
        week = league.SEASONS['8'].starts
        wall = [week - 8 * DAY]
        origins = {}
        for owner in owners:
            owner.call(lambda: setattr(owner.store, 'wall_clock', lambda: wall[0]))
            origins[owner] = owner.call(lambda: owner.c.travel.location['map_id'])
            owner.call(lambda: self.create_league_guild(owner))
        wall[0] = week + DAY
        for owner in owners:
            self.assertTrue(any(p[4:8] == struct.pack('>I', league.APPLY_RSP) and p[12:] == bytes(4)
                                for p in owner.request(league.APPLY_REQ, b'\0')))

        raw = skill_request(DAFA, 2290, 0, actor=a.e.actor, direction=0.)
        source = f'{a.e.actor:016x}'
        previous_opponent = first_instance = first_score = None
        for round_no, (_, opens, starts, ends, closes) in enumerate(league.ROUND_WINDOWS, 1):
            wall[0] = week + opens
            for i, owner in enumerate(owners):
                self.assertTrue(any(p[4:8] == struct.pack('>I', 0x3fd) for p in owner.request(league.ENTER_REQ, b'\0')),
                                owner.events[-8:])
                owner.request(0xd47, struct.pack('>III', league.MAP, 0, 0))
                owner.x, owner.y = 100000 + i * 100, 100000
                owner.call(owner.sample)
            self.flush(3, extra=extra)
            wall[0] = week + starts
            self.advance(.05, extra=extra)
            sides = {owner: owner.call(lambda: league.pvp_identity(owner.c.world_mobs)) for owner in owners}
            self.assertTrue(all(side is not None and side.round_no == round_no for side in sides.values()))
            instance = sides[a].instance
            opponent, = [owner for owner in owners[1:] if sides[owner].instance == instance and sides[owner].side != sides[a].side]
            allied_marks, enemy_marks = self.league_minimap(a, sides[a].guild)
            self.assertEqual(allied_marks, [])
            self.assertEqual([row[0] for row in enemy_marks], [opponent.e.actor])
            before = {owner: owner.state()['hp'][0] for owner in owners[1:]}
            before_yin = a.state()['powers'][9][0]
            if round_no == 2:
                self.assertNotEqual(instance, first_instance)
                self.assertIsNot(opponent, previous_opponent)
                jobs_before = set(self.service.transfers.jobs)
                a.dispatch(skill_request(DAFA, 2291, previous_opponent.e.actor, actor=a.e.actor, direction=0.))
                self.flush(2, extra=extra)
                self.assertEqual(set(self.service.transfers.jobs), jobs_before)
                self.assertEqual(a.state()['powers'][9][0], before_yin)

            a.call(lambda: a.c.world_mobs.rng.seed(42))
            a.dispatch(raw)
            self.advance(.81, extra=extra)
            self.flush(4, extra=extra)
            job, = [job for job in self.service.transfers.jobs.values()
                    if job.request.key.startswith('daofa-area:2290:') and job.request.target.actor == opponent.e.actor]
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
            plan = job.ack.value['plan']
            self.assertEqual(plan['skill_id'], LEAVES[DAFA][0])
            self.assertEqual(plan['receiver_policy'], 'family league')
            self.assertEqual(a.state()['powers'][9][0], before_yin + 10)
            for owner, hp in before.items():
                self.assertEqual(owner.state()['hp'][0], hp - (plan['damage'] if owner is opponent else 0))
            ledger = _read(self.f.root, opponent.e.actor)['league_hits'][str(instance)]
            self.assertEqual(ledger.get('round', 1), round_no)
            self.assertEqual(ledger['sources'], {source: [plan['damage'], 0]})
            a.dispatch(raw)
            self.flush(2, extra=extra)
            self.assertEqual(_read(self.f.root, opponent.e.actor)['league_hits'][str(instance)], ledger)
            self.assertEqual(a.state()['powers'][9][0], before_yin + 10)
            if round_no == 2:
                self.assertEqual(_read(self.f.root, previous_opponent.e.actor)['league_hits'][str(first_instance)], first_score)
                break

            previous_opponent, first_instance, first_score = opponent, instance, ledger
            wall[0] = week + ends - 1
            a.dispatch(skill_request(HEGUANG, 2292, opponent.e.actor, actor=a.e.actor, direction=0.))
            a.pump()
            queued, = [job for job in self.service.transfers.jobs.values() if job.request.key.startswith(f'player:{HEGUANG}:2292:')]
            self.assertFalse(queued.target_committed)
            wall[0] += 1
            self.flush(4, extra=extra)
            self.assertFalse(queued.target_committed)
            self.assertEqual(_read(self.f.root, opponent.e.actor)['league_hits'][str(instance)], ledger)
            wall[0] = week + closes
            self.flush(3, extra=extra)
            for owner in owners:
                owner.request(0xd47, struct.pack('>III', origins[owner], 0, 0))
                self.assertIsNone(owner.call(lambda: owner.c.instances.context), owner.events[-8:])
            self.advance(8., extra=extra)

    def test_original_duel_real_default_commits_receiver_hp_and_source_yin_dingli_once(self):
        self.duel();before_a=self.a.state();before_b=self.b.state();raw,_=self.cast()
        self.flush(4)
        after_a=self.a.state();after_b=self.b.state()
        self.assertLess(after_b['hp'][0],before_b['hp'][0])
        self.assertEqual(after_a['powers'][9],(30,before_a['powers'][9][1]))
        self.assertEqual(after_a['powers'][3],(25,before_a['powers'][3][1]))
        self.assertEqual(after_a['mobs'],before_a['mobs']);self.assertEqual(after_b['mobs'],before_b['mobs'])
        self.assertTrue(self.a.call(lambda:self.e_last_accepted(self.a)))
        self.a.dispatch(raw);self.flush(2)
        self.assertEqual(self.a.state()['powers'],after_a['powers']);self.assertEqual(self.b.state()['file'],after_b['file'])

    def test_nonlethal_duel_hit_does_not_record_results(self):
        self.duel();self.cast();self.flush(4)
        for owner in(self.a,self.b):
            counters=owner.store.state.achievements.get('counters',{})
            self.assertFalse({'8','253','5','6','254'}&counters.keys())

    def test_direct_player_preflight_reuses_only_just_published_source_signature(self):
        import fashion_youyu_effects as effects
        from skill_protocol import decode_cast_request
        self.duel()
        request=decode_cast_request(skill_request(ROOT,7201,self.b.role['actor_id'],
            actor=self.a.role['actor_id'],direction=0.))
        owner=self.a.c.player_combat
        original=effects._snapshot_hash
        checked=[]
        def count(snapshot):
            checked.append(snapshot.lease.token)
            return original(snapshot)
        with patch.object(effects,'_snapshot_hash',side_effect=count):
            self.a.call(lambda:owner.preflight(request))
        self.assertEqual(checked.count(self.a.c.team.lease.token),1,checked)
        self.assertEqual(checked.count(self.b.c.team.lease.token),3,checked)
        self.assertEqual(self.a.e._row_projection_scopes,[])

    def test_direct_player_preflight_defers_source_and_target_tamper_rejection_until_context(self):
        import native_player_combat_service as player_combat
        from skill_protocol import decode_cast_request
        original=player_combat.Owner.context
        self.duel()
        request=decode_cast_request(skill_request(ROOT,7300,self.b.role['actor_id'],
            actor=self.a.role['actor_id'],direction=0.))
        owner=self.a.c.player_combat
        for index,side in enumerate(('source_snapshot','target_snapshot')):
            with self.subTest(side=side):
                before_a=self.a.state();before_b=self.b.state();changed=[];calls=[]
                def tamper(owner,root,flow,target):
                    calls.append((root,flow,target,owner.entry is self.a.e))
                    if owner.entry is self.a.e and not changed:
                        relation=owner.relation_for(target)
                        snapshot=getattr(relation,side)
                        snapshot.state['version']+=1
                        changed.append(True)
                    return original(owner,root,flow,target)
                with patch.object(player_combat.Owner,'context',tamper):
                    with self.assertRaises(player_combat.Rejected):
                        self.a.call(lambda:owner.preflight(dict(request,request_flow=7300+index)))
                self.assertEqual(self.a.e._row_projection_scopes,[])
                self.assertTrue(changed,calls)
                after_a=self.a.state();after_b=self.b.state()
                self.assertEqual((after_a['file'],after_a['hp'],after_a['powers'],after_a['cooldowns']),
                    (before_a['file'],before_a['hp'],before_a['powers'],before_a['cooldowns']))
                self.assertEqual((after_b['file'],after_b['hp'],after_b['powers']),
                    (before_b['file'],before_b['hp'],before_b['powers']))

    def test_shenwei_tiger_commits_five_layer_armor_to_real_player_target(self):
        from native_shenwei_player_armor import tag
        from native_player_combat_skills import SHENWEI_TIGER
        self.setUp(careers=(2,2));self.duel()
        target=self.b.role['actor_id']
        initial=self.b.state()
        raw=skill_request(SHENWEI_TIGER,73,target,actor=self.a.role['actor_id'],direction=0.)
        self.a.dispatch(raw)
        with patch.object(self.b.store,'_commit',side_effect=OSError('temporary armor write failure')) as save:
            self.advance(.81);self.flush(4)
            save.assert_called()
        failed=self.b.state()
        self.assertEqual((failed['file'],failed['hp']),(initial['file'],initial['hp']))
        self.assertNotIn(tag(target),failed['entry']['status'].get('career_effect_leases',{}))
        self.advance(.26);self.flush(4)
        committed=self.b.state()
        self.assertLess(committed['hp'][0],initial['hp'][0])
        lease=committed['entry']['status']['career_effect_leases'][tag(target)]
        self.assertEqual((lease['stacks'],lease['modifiers'],lease['scope'][0]),
            (5,{'external_defense_multiplier':.9},target))
        now=self.b.call(self.b.e.clock)
        self.assertGreater(lease['until'],now)
        self.assertLessEqual(lease['until'],now+30)
        def defenses():
            from native_dungeon_damage import player_from_profile
            powers=dict(self.b.effect.powers);powers.update(self.b.store.state.powers)
            combatant=player_from_profile(self.b.e.profile,self.b.e.actor,hp=powers[0],dingli=powers[3],
                position=(0,0,0,0))
            modified=self.b.e.modify_combatant(combatant)
            return combatant.stats.external_defense,modified.stats.external_defense
        before,after=self.b.call(defenses)
        self.assertGreater(before,after)
        self.advance(.1);self.a.dispatch(raw);self.flush(2)
        replayed=self.b.state()
        self.assertEqual(replayed['file'],committed['file'])
        self.assertEqual(replayed['entry']['status']['career_effect_leases'][tag(target)],lease)
        self.now=lease['until']
        _,restored=self.b.call(defenses)
        self.assertEqual(restored,before)

    def test_shenwei_liefeng_cross_gun_uses_signed_backwater_wuqu_and_retries_once(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_player_combat_skills import SHENWEI_DRAGON,SHENWEI_LIEFENG

        self.setUp(careers=(2,2));self.duel()
        target=self.b.role['actor_id'];attacker=self.a.role['actor_id']
        select_knack(self,39002,15311001,owner=self.b)
        self.b.dispatch(skill_request(15311001,71,0,actor=target,direction=0.))
        self.flush(2)
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-8:])
        backwater=self.b.state()['entry']['career_semantics']['2']['statuses']['backwater']
        self.assertEqual(backwater['variant'],15311001)
        self.assertGreater(backwater['until'],self.now)

        first_packets=self.a.dispatch(skill_request(SHENWEI_LIEFENG,72,target,actor=attacker,direction=0.))
        self.advance(.81);self.flush(4)
        first_jobs=[job for job in self.service.transfers.jobs.values()
            if job.request.key.startswith(f'player:{SHENWEI_LIEFENG}:72:')]
        self.assertTrue(first_jobs,(first_packets,self.a.events[-10:],self.b.events[-10:]))
        def expire_backwater_during_followup():
            status=self.b.e.state['career_semantics']['2']['statuses']['backwater']
            status['until']=self.now+.6
            self.b.c.fashion_youyu.publish_current()
            return status['until']
        backwater_until=self.b.call(expire_backwater_during_followup)

        def fill_source_rage():
            maximum=self.a.effect.powers[9][1]
            self.a.effect.powers[9]=(maximum,maximum)
            return maximum

        maximum_rage=self.a.call(fill_source_rage)
        source_before=self.a.state()['powers'][9][0]
        target_before=self.b.state()['hp'][0]
        raw=skill_request(SHENWEI_DRAGON,73,target,actor=attacker,direction=0.)
        self.a.dispatch(raw)
        with patch.object(self.b.store,'_commit',side_effect=OSError('temporary cross-gun Store failure')) as save:
            self.advance(.81);self.flush(4)
            save.assert_called()
        self.assertEqual(self.b.state()['hp'][0],target_before)
        self.assertGreater(self.now,backwater_until)

        self.advance(.26);self.flush(4)
        committed=self.b.state();after_source=self.a.state()
        dragon_jobs=[job for job in self.service.transfers.jobs.values()
              if job.request.key.startswith(f'player:{SHENWEI_DRAGON}:73:')]
        self.assertEqual(len(dragon_jobs),1,(self.a.events[-12:],self.b.events[-12:],self.a.state()['entry']))
        job=dragon_jobs[0]
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertFalse(job.ack.value['target_facts']['target_backwater_wuqu'])
        self.assertTrue(job.request.payload['source']['facts']['target_backwater_wuqu'])
        self.assertTrue(after_source['entry']['career_semantics']['2']['statuses'][
            f'cast:{SHENWEI_DRAGON}:73']['cross_double'])
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],6.)
        self.assertEqual(committed['hp'][0],target_before-job.ack.value['plan']['damage'])
        self.assertEqual(source_before-after_source['powers'][9][0],2*((maximum_rage*20+99)//100))
        self.a.dispatch(raw);self.flush(2)
        self.assertEqual(self.b.state()['hp'],committed['hp'])
        self.assertEqual(self.a.state()['powers'][9],after_source['powers'][9])

    def test_shenwei_backwater_wuqu_absorbs_real_player_damage_and_retries_once(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        SHENWEI_BACKWATER=15311001

        self.setUp(careers=(0,2));self.duel()
        target=self.b.role['actor_id'];attacker=self.a.role['actor_id']
        select_knack(self,39002,SHENWEI_BACKWATER,owner=self.b)
        self.b.dispatch(skill_request(SHENWEI_BACKWATER,71,0,actor=target,direction=0.))
        self.flush(4)
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-8:])
        before=self.b.state()
        backwater=before['entry']['career_semantics']['2']['statuses']['backwater']
        self.assertEqual(backwater['variant'],SHENWEI_BACKWATER)
        self.assertGreater(backwater['until'],self.now)
        self.assertEqual(before['powers'][9][0],before['powers'][9][1])

        raw=skill_request(ROOT,72,target,actor=attacker,direction=0.)
        self.a.dispatch(raw)
        self.a.pump()
        source_paid=self.a.state()
        def poll_receiver():
            for packet in self.b.call(lambda:self.b.c.player_combat.poll()):self.b.send(packet)
        with patch.object(self.b.store,'_commit',side_effect=OSError('temporary backwater defense Store failure')) as save:
            poll_receiver()
            save.assert_called()
        failed=self.b.state()
        self.assertEqual((failed['file'],failed['hp'],failed['powers']),
            (before['file'],before['hp'],before['powers']))
        self.assertEqual(self.a.state()['powers'],source_paid['powers'])

        self.now+=.26
        for owner in(self.a,self.b):owner.call(owner.sample)
        with patch.object(self.b.store,'_commit',wraps=self.b.store._commit) as writer:
            poll_receiver()
            self.assertEqual(writer.call_count,1)
        self.flush(4)
        committed=self.b.state();after_source=self.a.state()
        jobs=[job for job in self.service.transfers.jobs.values()
            if job.request.key.startswith(f'player:{ROOT}:72:')]
        self.assertEqual(len(jobs),1,(self.a.events[-12:],self.b.events[-12:]))
        job=jobs[0]
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit'],plan)
        damage=plan['incoming_damage'];hpmax=before['hp'][1]
        self.assertGreater(damage,0,plan)
        self.assertLessEqual(damage,hpmax,plan)
        self.assertEqual(before['hp'][0]-committed['hp'][0],plan['damage'])
        absorbed=damage-plan['damage']
        self.assertGreater(absorbed,0,plan)
        rage_before,rage_max=before['powers'][9]
        rage_after=committed['powers'][9][0]
        self.assertEqual(rage_before-rage_after,(absorbed*rage_max+hpmax-1)//hpmax)
        self.a.dispatch(raw);self.flush(2)
        replayed=self.b.state()
        self.assertEqual((replayed['file'],replayed['hp'],replayed['powers']),
            (committed['file'],committed['hp'],committed['powers']))
        self.assertEqual(self.a.state()['powers'],after_source['powers'])

    def test_shenwei_backwater_qisha_outgoing_tiger_commits_twenty_percent_bonus(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_player_combat_skills import SHENWEI_TIGER
        self.setUp(careers=(2,2));self.duel()
        actor=self.a.role['actor_id'];target=self.b.role['actor_id']
        select_knack(self,39003,15311101,owner=self.a)
        self.a.dispatch(skill_request(15311001,75,0,actor=actor,direction=0.));self.flush(3)
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']),self.a.events[-8:])
        before=self.b.state()['hp'][0]
        raw=skill_request(SHENWEI_TIGER,76,target,actor=actor,direction=0.)
        self.a.dispatch(raw);self.advance(.81);self.flush(4)
        job,=[j for j in self.service.transfers.jobs.values() if j.request.key.startswith(f'player:{SHENWEI_TIGER}:76:')]
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        plan=job.ack.value['plan']
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],1.2)
        committed=self.b.state()['hp'][0]
        self.assertGreater(before,committed);self.assertEqual(before-committed,plan['damage'])
        self.a.dispatch(raw);self.flush(2);self.assertEqual(self.b.state()['hp'][0],committed)

    def test_shenwei_backwater_qisha_reduces_real_player_incoming_damage(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        SHENWEI_BACKWATER_QISHA=15311101

        self.setUp(careers=(0,2));self.duel()
        target=self.b.role['actor_id'];attacker=self.a.role['actor_id']
        select_knack(self,39003,SHENWEI_BACKWATER_QISHA,owner=self.b)
        self.b.dispatch(skill_request(15311001,75,0,actor=target,direction=0.))
        self.flush(3)
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-8:])
        before=self.b.state()
        self.assertEqual(before['entry']['career_semantics']['2']['statuses']['backwater']['variant'],
            SHENWEI_BACKWATER_QISHA)

        raw=skill_request(ROOT,76,target,actor=attacker,direction=0.)
        self.a.dispatch(raw);self.a.pump()
        def poll_receiver():
            for packet in self.b.call(lambda:self.b.c.player_combat.poll()):self.b.send(packet)
        poll_receiver();self.flush(4)

        committed=self.b.state()
        jobs=[job for job in self.service.transfers.jobs.values()
            if job.request.key.startswith(f'player:{ROOT}:76:')]
        self.assertEqual(len(jobs),1,(self.a.events[-12:],self.b.events[-12:]))
        job=jobs[0]
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit'],plan)
        self.assertGreater(plan['incoming_damage'],0,plan)
        self.assertEqual(plan['damage'],plan['incoming_damage']*9//10,plan)
        self.assertEqual(before['hp'][0]-committed['hp'][0],plan['damage'])

        self.a.dispatch(raw);self.flush(2)
        self.assertEqual(self.b.state()['hp'],committed['hp'])

    def test_shenwei_arrow_ordinary_and_wuqu_duel_edges(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_player_combat_skills import SHENWEI_ARROW
        for wuqu,half_width in ((False,225),(True,275)):
            with self.subTest(wuqu=wuqu):
                self.setUp(careers=(2,2));self.duel()
                if wuqu:select_knack(self,38102,15308100)
                a,b=self.a,self.b
                def aim(lateral):
                    b.x,b.y=a.x+2300,a.y+lateral
                    b.call(b.sample);self.flush(2)
                def arrow(flow):
                    return skill_request(SHENWEI_ARROW,flow,b.role['actor_id'],actor=a.role['actor_id'],direction=0.)
                aim(half_width+1);hp=b.state()['hp']
                a.dispatch(arrow(73));self.advance(.2)
                self.assertEqual(b.state()['hp'],hp)
                self.assertFalse(any(j.request.key.startswith(f'player:{SHENWEI_ARROW}:73:')
                                     for j in self.service.transfers.jobs.values()))
                aim(half_width);raw=arrow(74);a.dispatch(raw);self.advance(.81);self.flush(4)
                jobs=[j for j in self.service.transfers.jobs.values() if j.request.key.startswith(f'player:{SHENWEI_ARROW}:74:')]
                self.assertEqual(len(jobs),1,(a.events[-6:],b.events[-4:]))
                job,=jobs;self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],job.ack)
                self.assertEqual(hp[0]-b.state()['hp'][0],job.ack.value['plan']['damage'])
                counters=a.state()['entry']['career_semantics']['2']['counters']
                self.assertEqual(bool(counters.get('arrow_instant_sky')),wuqu)
                after=b.state()['hp'];a.dispatch(raw);self.flush(2);self.assertEqual(b.state()['hp'],after)

    def test_shenwei_arrow_qisha_duel_recast(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_player_combat_skills import SHENWEI_ARROW
        self.setUp(careers=(2,2));self.duel();select_knack(self,38103,15308200)
        for flow,factor in ((73,1.),(74,2.)):
            hp=self.b.state()['hp'][0]
            raw=skill_request(SHENWEI_ARROW,flow,self.b.role['actor_id'],actor=self.a.role['actor_id'],direction=0.)
            self.a.dispatch(raw);self.advance(.81);self.flush(4)
            jobs=[j for j in self.service.transfers.jobs.values() if j.request.key.startswith(f'player:{SHENWEI_ARROW}:{flow}:')]
            self.assertEqual(len(jobs),1,self.a.events[-6:])
            job,=jobs;self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],job.ack)
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],factor)
            self.assertEqual(hp-self.b.state()['hp'][0],job.ack.value['plan']['damage'])

    def test_shenwei_pojun_arrow_triples_hit_consumes_armor_and_retries_store(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_shenwei_player_armor import tag
        from native_player_combat_skills import SHENWEI_ARROW,SHENWEI_TIGER
        import native_player_combat_control as control

        self.setUp(careers=(2,2));self.duel()
        select_knack(self,38104,15308300)
        target=self.b.role['actor_id']
        self.a.dispatch(skill_request(SHENWEI_TIGER,73,target,actor=self.a.role['actor_id'],direction=0.))
        self.advance(.81);self.flush(4)
        armored=self.b.state();lease=armored['entry']['status']['career_effect_leases'][tag(target)]
        self.assertEqual(lease['stacks'],5)
        before_hp=armored['hp'][0]
        cooldown_before=self.a.call(lambda:self.a.c.world_mobs.cooldowns[SHENWEI_TIGER])
        raw=skill_request(SHENWEI_ARROW,74,target,actor=self.a.role['actor_id'],direction=0.)
        self.a.dispatch(raw)
        with patch.object(self.b.store,'_commit',side_effect=OSError('temporary Pojun write failure')) as save:
            self.advance(.81);self.flush(4)
            save.assert_called()
        failed=self.b.state()
        self.assertEqual(failed['hp'][0],before_hp)
        self.assertEqual(failed['entry']['status']['career_effect_leases'][tag(target)],lease)
        self.assertNotIn('1004',failed['entry'].get('buffs',{}).get(str(target),{}))

        self.advance(.26);self.flush(4)
        committed=self.b.state()
        job,=[job for job in self.service.transfers.jobs.values()
              if job.request.key.startswith(f'player:{SHENWEI_ARROW}:74:')]
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertGreater(plan['damage'],0)
        self.assertEqual(committed['hp'][0],before_hp-plan['damage'])
        self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'],
            job.request.payload['source']['career']['damage_factor']*3)
        self.assertEqual(job.request.payload['source']['career']['damage_factor'],1.)
        self.assertNotIn(tag(target),committed['entry']['status'].get('career_effect_leases',{}))
        self.assertIn('1004',committed['entry'].get('buffs',{}).get(str(target),{}))
        cooldown_after=self.a.call(lambda:self.a.c.world_mobs.cooldowns[SHENWEI_TIGER])
        self.assertAlmostEqual(cooldown_after,cooldown_before-3.)
        self.assertTrue(self.b.call(lambda:control.controlled(self.b.e,state=self.b.e.state,
            scope=self.b.e.scope,now=self.now)))
        self.a.dispatch(raw);self.flush(2)
        self.assertEqual(self.b.state()['hp'],committed['hp'])
        self.assertNotIn(tag(target),self.b.state()['entry']['status'].get('career_effect_leases',{}))
        self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.cooldowns[SHENWEI_TIGER]),cooldown_after)

    def test_shenwei_pojun_arrow_requires_front_and_five_armor_layers(self):
        from math import pi
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_shenwei_player_armor import tag
        from native_player_combat_skills import SHENWEI_ARROW,SHENWEI_TIGER

        self.setUp(careers=(2,2));self.duel()
        select_knack(self,38104,15308300)
        target=self.b.role['actor_id'];actor=self.a.role['actor_id']
        self.a.dispatch(skill_request(SHENWEI_TIGER,73,target,actor=actor,direction=0.))
        self.advance(.81);self.flush(4)
        def four_layers():
            armor=self.b.e.state['status']['career_effect_leases'][tag(target)]
            self.assertEqual(armor['stacks'],5)
            armor['stacks']=4
            self.b.c.fashion_youyu.publish_current()
        self.b.call(four_layers)

        before=self.b.state()
        self.a.dispatch(skill_request(SHENWEI_ARROW,74,target,actor=actor,direction=pi))
        self.flush(2)
        self.assertFalse(any(job.request.key.startswith(f'player:{SHENWEI_ARROW}:74:')
            for job in self.service.transfers.jobs.values()))
        self.assertEqual(self.b.state()['hp'],before['hp'])

        self.a.dispatch(skill_request(SHENWEI_ARROW,75,target,actor=actor,direction=0.))
        self.advance(.81);self.flush(4)
        job,=[job for job in self.service.transfers.jobs.values()
              if job.request.key.startswith(f'player:{SHENWEI_ARROW}:75:')]
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],job.ack)
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],1.)
        after=self.b.state()
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(after['entry']['status']['career_effect_leases'][tag(target)]['stacks'],4)
        self.assertNotIn('1004',after['entry'].get('buffs',{}).get(str(target),{}))

    @staticmethod
    def e_last_accepted(owner):return owner.e.last_result['accepted']

    def test_tangmen_xingyu_three_inputs_commit_and_only_first_applies_injury(self):
        from native_career_internal_injury import POLICY,current
        from native_dungeon_damage import player_from_profile
        from native_player_combat_skills import TANGMEN_XINGYU,TANGMEN_XINGYU_FIRST
        self.setUp(careers=(4,0));self.duel()
        a,b=self.a,self.b
        a.dispatch(skill_request(14109001,73,0,actor=a.e.actor))
        self.advance(a.call(lambda:a.c.fashion_summons.cooldowns[(a.e.actor,0)])-self.now)
        self.assertTrue(a.call(lambda:a.e.last_result['accepted']),a.events[-8:])
        before=b.state()
        raw=skill_request(TANGMEN_XINGYU,74,b.e.actor,actor=a.e.actor)
        a.dispatch(raw)
        self.assertTrue(a.call(lambda:a.e.last_result['accepted']),a.events[-8:])

        def injuries():
            return b.call(lambda:current(b.e,b.e.state,dict(scope=b.e.scope,now=self.now)))

        def poll_receiver():
            for packet in b.call(lambda:b.c.player_combat.poll()):b.send(packet)

        with patch.object(b.store,'_commit',side_effect=OSError('temporary receiver write failure'))as writer:
            for _ in range(15):
                if a.call(lambda:a.c.player_combat.tx.active is not None):break
                self.now+=.05
                for owner in(a,b):owner.call(owner.sample)
                a.pump()
            token=a.call(lambda:a.c.player_combat.tx.active)
            self.assertIsNotNone(token,a.events[-8:])
            job=self.service.transfers.jobs[token]
            self.assertEqual(job.request.payload['source']['facts']['phase'],TANGMEN_XINGYU_FIRST)
            self.assertIsNotNone(job.request.payload['source']['facts']['xingyu_coattack'])
            poll_receiver()
            self.assertEqual(writer.call_count,1)
            a.dispatch(skill_request(TANGMEN_XINGYU,79,b.e.actor,actor=a.e.actor))
            self.assertFalse(a.call(lambda:(TANGMEN_XINGYU,79)in a.c.world_mobs.casts))
        self.assertEqual(b.state()['file'],before['file'])
        self.assertEqual(b.state()['hp'],before['hp'])
        self.assertEqual(injuries(),{})
        self.now+=.26
        for owner in(a,b):owner.call(owner.sample)
        with patch.object(b.store,'_commit',wraps=b.store._commit)as writer:
            poll_receiver()
            self.assertEqual(writer.call_count,1)
        self.flush(4)
        after=b.state();leases=injuries();lease,=leases.values()
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual((lease['layers'],lease['modifiers'],lease['policy'],lease['source_actor']),
            (1,{'internal_attack_multiplier':.95},POLICY,a.e.actor))
        def attack():
            defender=player_from_profile(b.e.profile,b.e.actor)
            return defender.stats.internal_attack,b.e.modify_combatant(defender).stats.internal_attack
        clean,injured=b.call(attack)
        self.assertGreater(sum(clean),0)
        self.assertEqual(injured,tuple(value*.95 for value in clean))
        for segment,skill in enumerate((14101201,14101301),2):
            a.dispatch(raw)
            a.dispatch(skill_request(skill,80+segment,b.e.actor,actor=a.e.actor))
            self.flush(3)
            self.assertEqual(b.state()['file'],after['file'])
            self.assertEqual(injuries(),leases)
            self.advance(.65)
            flow=90+segment
            raw=skill_request(TANGMEN_XINGYU,flow,b.e.actor,actor=a.e.actor)
            a.dispatch(raw)
            result=a.call(lambda:a.e.last_result)
            self.assertEqual((result['accepted'],result['spell'],result['flow']),
                (True,TANGMEN_XINGYU,flow),a.events[-8:])
            self.advance(.95)
            self.flush(4)
            job,=(job for job in self.service.transfers.jobs.values()
                  if job.request.payload['source']['facts']['flow']==flow)
            facts=job.request.payload['source']['facts']
            self.assertEqual((facts['phase'],facts['input_segment'],facts['xingyu_coattack']),
                (skill,segment,None))
            self.assertEqual(job.status,'settled',job.ack)
            self.assertTrue(job.ack.accepted and job.ack.value['hit'],job.ack)
            before,after=after,b.state()
            self.assertLess(after['hp'][0],before['hp'][0])
            self.assertEqual(injuries(),leases)
        a.dispatch(raw)
        self.flush(3)
        self.assertEqual(b.state()['file'],after['file'])

    def test_tangmen_xingyu_requires_both_same_cast_coattack_and_hit(self):
        from native_career_internal_injury import current
        from native_player_combat_skills import TANGMEN_XINGYU
        def cast(a,b,flow):
            a.dispatch(skill_request(TANGMEN_XINGYU,flow,b.e.actor,actor=a.e.actor))
            result=a.call(lambda:a.e.last_result)
            self.assertEqual((result['accepted'],result['spell'],result['flow']),
                (True,TANGMEN_XINGYU,flow),a.events[-8:])
            self.advance(.65)
            self.flush(3)
            job,=(job for job in self.service.transfers.jobs.values()
                  if job.request.payload['source']['facts']['flow']==flow)
            self.assertTrue(job.ack.accepted,job.ack)
            self.assertEqual(b.call(lambda:current(b.e,b.e.state,dict(scope=b.e.scope,now=self.now))),{})
            return job

        self.setUp(careers=(4,0));self.duel()
        a,b=self.a,self.b
        before=b.state()['hp']
        regular=cast(a,b,76)
        self.assertTrue(regular.ack.value['hit'])
        self.assertIsNone(regular.request.payload['source']['facts']['xingyu_coattack'])
        self.assertLess(b.state()['hp'][0],before[0])

        self.setUp(role_level=73,target_role_level=130,careers=(4,0));self.duel()
        a,b=self.a,self.b
        before=b.state()['hp']
        a.dispatch(skill_request(14109001,77,0,actor=a.e.actor))
        self.advance(a.call(lambda:a.c.fashion_summons.cooldowns[(a.e.actor,0)])-self.now)
        self.assertTrue(a.call(lambda:a.e.last_result['accepted']),a.events[-8:])
        seed=next(seed for seed in range(1000)if random.Random(seed).random()>.99)
        a.call(lambda:a.c.world_mobs.rng.seed(seed))
        missed=cast(a,b,78)
        self.assertIsNotNone(missed.request.payload['source']['facts']['xingyu_coattack'])
        self.assertFalse(missed.ack.value['hit'])
        self.assertEqual(b.state()['hp'],before)

    def test_free_mode_without_actual_duel_cannot_charge_or_damage(self):
        self.a.request(0xc78,struct.pack('>i',3));self.flush()
        before_a=self.a.state();before_b=self.b.state();self.cast();self.flush(2)
        self.assertEqual(self.a.state()['file'],before_a['file']);self.assertEqual(self.a.state()['powers'],before_a['powers'])
        self.assertEqual(self.b.state()['file'],before_b['file'])

    def test_family_union_creation_and_membership_run_through_selected_coordinators(self):
        from actor_activity_state import DAY
        from build_create_role_probe import cs
        import family_manor as manor
        import family_protocol as family_wire
        import family_union as union
        from native_world_npcs import npc_actor_id
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.test_world_npcs import request as npc_request

        a, b = self.a, self.b
        clock = [1800000000]
        guilds = []
        for owner in (a, b):
            def prepare():
                owner.store.wall_clock = lambda: clock[0]
                owner.c.family.clock = lambda: self.now
                owner.c.family.next_review_poll = 0
                guild = self.create_league_guild(owner)
                draft = copy.deepcopy(owner.store.state)
                draft.social['owned_family'].update(money=3_000_000, exp=300 if owner is a else 150)
                draft.wallets['bound_silver'] = 1_000_000
                owner.store._commit(draft)
                owner.c.travel.story_transfer(9541, dict(map_id=union.CITY, x=214587, y=135526,
                                                          z=1500, layer=0, direction=0.0))
                return guild
            guilds.append(owner.call(prepare))
            owner.x, owner.y = 214587, 135526
            owner.request(0xd47, struct.pack('>III', union.CITY, 0, 0))
            owner.call(owner.sample)
        self.flush(3)
        npc = npc_actor_id(union.CITY, union.OFFICIAL_POINT)
        self.assertEqual(a.c.npcs.by_actor[npc]['template_id'], union.OFFICIAL_TEMPLATE)
        self.assertIn(union.OFFICIAL_ROOT,
                      a.c.npcs.functions['npcs'][str(union.OFFICIAL_TEMPLATE)]['unconditional_roots'])

        def resolve_ground():
            _, query = a.terrain.waiting[a.c.npcs.pending]
            result = dict(query, kind='npc_height_result',
                          points=[dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                                  for point in query['points']])
            self.assertTrue(a.terrain.receive(result))

        a.call(resolve_ground)
        self.flush(2)
        talk = a.dispatch(npc_request(0xcdc, npc, a.role['actor_id']))
        self.assertIn(0xce5, {int.from_bytes(p[4:8], 'big') for p in talk})
        self.assertTrue(any(event == 'npc_talk' and union.OFFICIAL_ROOT in fields['functions']
                            for event, fields in a.events))
        create = cs('杭州义盟'.encode()) + cs('义'.encode())
        denied = a.request(union.CREATE_REQ, create)
        self.assertEqual(denied[0][4:8], struct.pack('>I', union.CREATE_RSP))
        self.assertNotEqual(denied[0][12:], bytes(4))
        a.request(0x23bd, b'\x01')
        team_id = a.call(lambda: a.c.team.team_id)
        self.assertTrue(team_id)
        a.request(0x232f, struct.pack('>Q', b.role['actor_id']) + cs(b.role['name'].encode()))
        b.request(0x2332, struct.pack('>iQQi', 0, a.role['actor_id'], team_id, 0))
        self.assertEqual(b.call(lambda: b.c.team.team_id), team_id)
        requested = a.request(union.CREATE_REQ, create, flow=12)
        own_invite, = (p for p in requested if int.from_bytes(p[4:8], 'big') == union.CREATE_INVITE)
        self.advance(2)
        partner_invite, = (p for p in self.sent[b.role['actor_id']]
                           if int.from_bytes(p[4:8], 'big') == union.CREATE_INVITE)
        self.assertEqual(own_invite, partner_invite)
        decoder = CPU(partner_invite[8:])
        self.assertEqual(decoder.run(0x3a42d60), (0, len(partner_invite)-8))
        session = decoder.read(OUTPUT+4, 8)
        self.assertEqual(decoder.read(OUTPUT+0x7c, 4), 2)
        self.assertEqual(decoder.read(OUTPUT+0x80, 8), guilds[0])
        confirmation = struct.pack('>QB', session, 1)
        replies = b.request(union.CREATE_ANSWER, confirmation, flow=13)
        self.assertEqual(replies[0], union.build_result(union.CREATE_ANSWER))
        self.assertIn(0x6cd, {int.from_bytes(p[4:8], 'big') for p in replies})
        self.advance(2)
        incoming = self.sent[a.role['actor_id']]
        self.assertIn(union.build_result(union.CREATE_REQ), incoming)
        created, = (p for p in incoming if int.from_bytes(p[4:8], 'big') == union.INFO_NFY and p[12] == 0)
        self.assertEqual(struct.unpack_from('>Q', created, 13)[0], session)
        self.assertEqual(b.request(union.CREATE_ANSWER, confirmation, flow=13)[0],
                         union.build_result(union.CREATE_ANSWER))
        for owner in (a, b):
            self.assertEqual(owner.call(lambda: owner.store.state.wallets['bound_silver']), 500_000)
            current = owner.request(union.QUERY_REQ, b'\0')[0]
            self.assertEqual(struct.unpack_from('>Q', current, 13)[0], session)
            family = owner.call(lambda: owner.c.social.family_for(owner.role['actor_id']))
            self.assertEqual((family['union_id'], family['money']), (session, 2_000_000))
        listed = b.request(union.LIST_REQ, struct.pack('>Bii', 0, 1, 15))[0]
        cpu = CPU(listed[8:])
        self.assertEqual(cpu.run(0x3a42d60), (0, len(listed)-8))
        self.assertEqual((cpu.read(OUTPUT+17, 4), cpu.read(OUTPUT+21, 8)), (1, session))

        directory, = a.request(manor.LIST_REQ, bytes(4))
        self.assertEqual(directory[4:8], struct.pack('>I', manor.LIST_RSP))
        cpu = CPU(directory[8:])
        self.assertEqual(cpu.run(0x3a598b0), (0, len(directory)-8))
        self.assertEqual(cpu.read(OUTPUT+8, 4), 24)
        for territory, guild in ((10, guilds[0]), (1, guilds[1])):
            at = OUTPUT+12+(territory-1)*0x1b42
            self.assertEqual((cpu.read(at+4, 8), cpu.read(at+0x5a1, 8), cpu.read(at+0x1b41, 1)),
                             (session, guild, 1))
        detail, = b.request(manor.INFO_REQ, bytes((15,)))
        self.assertEqual(detail[4:8], struct.pack('>I', manor.INFO_RSP))
        cpu = CPU(detail[8:])
        self.assertEqual(cpu.run(0x3a598b0), (0, len(detail)-8))
        self.assertEqual(cpu.bytes(OUTPUT+8, 4), bytes((15, 1, 0, 6)))
        self.assertEqual(cpu.read(OUTPUT+12, 8), 0)
        claimed = a.request(manor.INFO_REQ, bytes((10,)))[0]
        current = CPU(claimed[8:])
        self.assertEqual(current.run(0x3a598b0), (0, len(claimed)-8))
        at = OUTPUT+8
        self.assertEqual((current.read(at+0x5c9, 8), current.read(at+0x5d1, 4)), (1000, clock[0]))
        self.assertEqual((current.read(at+0x1b42, 1), current.read(at+0x1b43, 4),
                          current.read(at+0x1b67, 4), current.read(at+0x1b6b, 4)), (1, 600, 1500, 1500))
        self.assertEqual(b.request(manor.BUILDINGS_REQ, bytes((15,)))[0][4:8], struct.pack('>I', manor.BUILDINGS_RSP))
        self.assertEqual(b.request(manor.QUEST_REQ, bytes(4))[0][4:8], struct.pack('>I', manor.QUEST_SYNC))

        mask = union.duty_rules()[union.VICE][1] & ~(1 << union.AUTH_BITS['bInvite'])
        edited = a.request(union.AUTH_REQ, struct.pack('>BI', union.VICE, mask))
        self.assertEqual(edited[0], union.build_result(union.AUTH_REQ))
        member_list = b.request(union.ACTORS_REQ, struct.pack('>Q', session))[0]
        native = CPU(member_list[8:])
        self.assertEqual(native.run(0x3a42d60), (0, len(member_list)-8))
        self.assertEqual((native.read(OUTPUT+8, 8), native.read(OUTPUT+16, 4)), (session, 2))
        actor = b.role['actor_id']
        appointment = struct.pack('>iQ', 1, actor)
        self.assertEqual(a.request(union.SET_DKP_ADMINS_REQ, appointment)[0], union.build_result(union.SET_DKP_ADMINS_REQ))
        self.advance(2)
        granted = union.build_member_role_notice(union.DKP_ADMIN_NFY, actor, a.role['name'], True)
        self.assertIn(granted, self.sent[actor])
        self.assertEqual(b.request(union.DKP_ADMINS_REQ, struct.pack('>Q', session)), [union.build_dkp_admins((actor,))])
        team_dkp = struct.pack('>Bq', 1, 11) + cs('联赛队伍'.encode()) + struct.pack('>Q', team_id)
        self.assertEqual(b.request(family_wire.DKP_TEAM_REQ, team_dkp)[0],
                         family_wire.build_dkp_adjust_result(family_wire.DKP_TEAM_REQ, actor))
        self.assertEqual(a.request(family_wire.DKP_CURRENT_REQ, struct.pack('>Q', a.role['actor_id']))[0],
                         family_wire.build_dkp_current(a.role['actor_id'], 0, 11))
        self.assertEqual(a.request(union.DEL_DKP_ADMINS_REQ, appointment)[0], union.build_result(union.DEL_DKP_ADMINS_REQ))
        self.advance(2)
        revoked = union.build_member_role_notice(union.DKP_ADMIN_NFY, actor, a.role['name'], False)
        self.assertIn(revoked, self.sent[actor])
        self.assertEqual(b.request(family_wire.DKP_TEAM_REQ, team_dkp, flow=11)[0],
                         family_wire.build_dkp_adjust_result(family_wire.DKP_TEAM_REQ, actor, family_wire.LOCAL_REJECT))
        transferred = a.request(union.TRANSFER_REQ, struct.pack('>Q', b.role['actor_id']))
        self.assertEqual(transferred[0], union.build_result(union.TRANSFER_REQ))
        self.advance(2)
        changes = [p for p in self.sent[b.role['actor_id']] if p[4:8] == struct.pack('>I', union.INFO_NFY)]
        update = changes[-1]
        native = CPU(update[8:])
        self.assertEqual(native.run(0x3a42d60), (0, len(update)-8))
        self.assertEqual(native.read(OUTPUT+5+0x28, 8), b.role['actor_id'])
        self.assertEqual(native.read(OUTPUT+5+0x6fc, 4), mask)
        after_transfer = b.request(manor.INFO_REQ, bytes((10,)))[0]
        claim = CPU(after_transfer[8:])
        self.assertEqual(claim.run(0x3a598b0), (0, len(after_transfer)-8))
        self.assertEqual((claim.read(at+0x2c, 8), claim.read(at+0x34, 8), claim.read(at+0x5a1, 8)),
                         (b.role['actor_id'], guilds[1], guilds[0]))
        self.assertEqual(b.request(union.TRANSFER_REQ, struct.pack('>Q', a.role['actor_id']))[0],
                         union.build_result(union.TRANSFER_REQ))

        role = dict(a.role, actor_id=b.role['actor_id']+1, name='申请联盟')
        save_roles(self.f.root/'offline_roles.json', [a.role, b.role, role])
        c = ConnectionOwner(self, role, 10200)
        self.addCleanup(c.close)

        def prepare_candidate():
            c.store.wall_clock = lambda: clock[0]
            c.c.family.clock = lambda: self.now
            c.c.family.next_review_poll = 0
            return self.create_league_guild(c)

        candidate = c.call(prepare_candidate)
        name = f"联赛{role['actor_id'] % 1000}"
        lookup = struct.pack('>Q', session)

        def packets(owner, mid):
            return [p for p in self.sent[owner.role['actor_id']] if int.from_bytes(p[4:8], 'big') == mid]

        self.assertEqual(c.request(union.APPLY_REQ, lookup)[0], union.build_result(union.APPLY_REQ))
        self.advance(2, extra=(c,))
        self.assertEqual(packets(a, union.APPLY_NFY), [union.build_application(candidate, name)])
        refused = a.request(union.APPLY_ANSWER, struct.pack('>QB', candidate, 0))
        self.assertEqual(refused[0], union.build_result(union.APPLY_ANSWER))
        self.advance(2, extra=(c,))
        self.assertEqual(packets(c, union.MEMBER_RESULT), [union.build_member_result(union.APPLICATION, False, name)])

        target = bytes(8)+cs(name.encode())+bytes(16)+cs(b'')+bytes(44)+cs(b'')+bytes(5)
        self.assertEqual(a.request(union.INVITE_REQ, target)[0], union.build_result(union.INVITE_REQ))
        self.advance(2, extra=(c,))
        invitation, = packets(c, union.INVITE_NFY)
        cpu = CPU(invitation[8:])
        self.assertEqual(cpu.run(0x3a42d60), (0, len(invitation)-8))
        self.assertEqual(cpu.read(OUTPUT+4, 8), session)
        accepted = c.request(union.INVITE_ANSWER, lookup+b'\1')
        self.assertEqual(accepted[0], union.build_result(union.INVITE_ANSWER))
        self.assertTrue(any(p[4:8] == struct.pack('>I', union.INFO_NFY) and struct.unpack_from('>Q', p, 13)[0] == session
                            for p in accepted))
        self.advance(2, extra=(c,))
        self.assertEqual(packets(a, union.MEMBER_RESULT), [union.build_member_result(union.INVITATION, True, name)])

        candidate_admin = struct.pack('>iQ', 1, role['actor_id'])
        self.assertEqual(a.request(union.SET_DKP_ADMINS_REQ, candidate_admin)[0], union.build_result(union.SET_DKP_ADMINS_REQ))
        self.advance(2, extra=(c,))
        self.assertEqual(packets(c, union.DKP_ADMINS_RSP)[-1], union.build_dkp_admins((role['actor_id'],)))
        expelled = a.request(union.KICK_REQ, target)
        self.assertEqual(expelled[0], union.build_result(union.KICK_REQ))
        self.advance(2, extra=(c,))
        self.assertEqual(packets(c, union.INFO_NFY)[-1], union.build_info(None))
        self.assertEqual(packets(c, union.DKP_ADMINS_RSP)[-1], union.build_dkp_admins(()))
        self.assertEqual(a.request(union.DKP_ADMINS_REQ, lookup), [union.build_dkp_admins(())])
        result = c.request(union.APPLY_REQ, lookup, flow=15)[0]
        self.assertNotEqual(result, union.build_result(union.APPLY_REQ))

        leaving = c.request(family_wire.LEAVE_REQ, bytes(4))
        self.assertEqual(struct.unpack_from('>i', leaving[0], 12)[0], 0)
        invited = b.request(family_wire.INVITE_REQ, struct.pack('>iQ', 1, role['actor_id']))
        self.assertEqual(invited[0], family_wire.build_invite_reply(family_wire.INVITE_REQ))
        joined = c.request(family_wire.ANSWER_INVITE_REQ, struct.pack('>BQQ', 1, b.role['actor_id'], guilds[1]))
        self.assertEqual(joined[0], family_wire.build_invite_reply(family_wire.ANSWER_INVITE_REQ))
        clock[0] += 7*DAY
        c_actor = role['actor_id']
        b.call(lambda: b.c.social.edit_family_elites([c_actor], grant=True, request_key='d'*64))
        elite = struct.pack('>iQ', 1, c_actor)
        self.assertEqual(a.request(union.GRANT_ELITES_REQ, elite)[0], union.build_result(union.GRANT_ELITES_REQ))
        self.assertEqual(a.request(union.DUTY_REQ, bytes((union.ELDER,))+elite)[0], union.build_result(union.DUTY_REQ))
        self.advance(2, extra=(c,))
        self.assertEqual(packets(c, union.ELITE_NFY), [union.build_elite_notice(c_actor, a.role['name'], True)])
        roster = c.request(union.ELITES_REQ, bytes(4))[0]
        self.assertEqual(roster, union.build_elites((c_actor,)))
        now_own = c.request(union.QUERY_REQ, b'\0')[0]
        native = CPU(now_own[8:])
        self.assertEqual(native.run(0x3a42d60), (0, len(now_own)-8))
        self.assertEqual(native.read(OUTPUT+5+0x714+2*0x54+4, 8), c_actor)
        self.assertEqual(a.request(union.REMOVE_ELITES_REQ, elite)[0], union.build_result(union.REMOVE_ELITES_REQ))
        self.advance(2, extra=(c,))
        self.assertEqual(packets(c, union.ELITE_NFY)[-1], union.build_elite_notice(c_actor, a.role['name'], False))
        left = b.request(union.EXIT_REQ, b'\0')
        self.assertEqual(left[:2], [union.build_result(union.EXIT_REQ), union.build_info(None)])
        self.advance(2, extra=(c,))
        self.assertEqual(packets(a, union.INFO_NFY)[-1], union.build_info(None))
        self.assertEqual(a.request(union.QUERY_REQ, b'\0')[0], union.build_info(None))

    def test_family_union_economy_updates_two_selected_coordinators(self):
        from actor_activity_state import DAY
        from build_create_role_probe import cs
        import family_protocol as family
        import family_union as union
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        a, b = self.a, self.b
        actors = tuple(owner.role['actor_id'] for owner in (a, b))
        wall = [1800000000]

        def prepare(owner):
            owner.store.wall_clock = lambda: wall[0]
            owner.c.family.clock = lambda: self.now
            owner.c.family.next_review_poll = 0
            self.create_league_guild(owner)
            draft = copy.deepcopy(owner.store.state)
            draft.social['owned_family']['money'] = 40_000_000
            draft.wallets['bound_silver'] = 600_000
            owner.store._commit(draft)

        for owner in (a, b):
            owner.call(lambda: prepare(owner))
        room = dict(team_id=312, leader=actors[0], members=actors,
                    member_readiness=dict.fromkeys(actors, True),
                    scopes=[(actor, union.CITY, str(actor), 0) for actor in actors])
        a.call(lambda: a.c.social.manage_family_union_creation(
            union.CREATE_REQ, dict(name='江湖协力', word='义'), '1'*64, room))
        union_id = b.call(lambda: b.c.social.family_union_view(notifications=True)[2][0][0])
        b.call(lambda: b.c.social.manage_family_union_creation(
            union.CREATE_ANSWER, dict(session=union_id, agree=True), '2'*64, room))
        self.advance(2)
        self.sent[actors[0]].clear()

        def decode(packet):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a42d60), (0, len(packet)-8))
            return cpu

        def summary(cpu):
            base = OUTPUT+5
            return (cpu.read(base, 8), cpu.read(base+0x864, 8), cpu.read(base+0x89c, 8),
                    cpu.read(base+0x8ed, 4))

        amount = struct.pack('>i', 31_000_000)
        replies = b.request(union.PAYUP_REQ, amount, flow=14)
        self.assertEqual(replies[0], union.build_result(union.PAYUP_REQ))
        simple = next(p for p in replies if p[4:8] == struct.pack('>I', family.SIMPLE_RSP))
        balance = CPU(simple[12:])
        self.assertEqual(balance.run(0x39d3750), (0, len(simple)-12))
        self.assertEqual(balance.read(OUTPUT+8+0x45, 8), 8_000_000)
        self.assertEqual(b.request(union.PAYUP_REQ, amount, flow=14)[0], replies[0])
        self.advance(2)
        updated, = (p for p in self.sent[actors[0]] if p[4:8] == struct.pack('>I', union.INFO_NFY))
        self.assertEqual(summary(decode(updated)), (union_id, 31_000_000, 600, 0))

        title = '江湖新盟'
        body = cs(title.encode())
        self.assertNotEqual(b.request(union.RENAME_REQ, body, flow=15)[0], union.build_result(union.RENAME_REQ, name=title))
        self.assertEqual(a.request(union.CHECK_NAME_REQ, body)[0], union.build_result(union.CHECK_NAME_REQ, name=title))
        self.assertEqual(a.request(union.RENAME_REQ, body, flow=15)[0], union.build_result(union.RENAME_REQ, name=title))
        self.assertEqual(b.request(union.BUY_POWER_REQ, b'\0', flow=16)[0], union.build_result(union.BUY_POWER_REQ))
        for owner in (a, b):
            current = decode(owner.request(union.QUERY_REQ, b'\0')[0])
            self.assertEqual(summary(current), (union_id, 11_000_000, 700, 1))
            self.assertEqual(current.bytes(OUTPUT+5+0x50, len(title.encode())+1), title.encode()+b'\0')
        wall[0] += DAY
        fresh = decode(a.request(union.QUERY_REQ, b'\0')[0])
        self.assertEqual(summary(fresh), (union_id, 11_000_000, 900, 0))

        emblem = '星河'
        body = cs(emblem.encode())
        self.assertEqual(a.request(union.CHECK_BADGE_REQ, body, flow=20)[0],
                         union.build_result(union.CHECK_BADGE_REQ, word=emblem))
        self.assertEqual(a.request(union.SET_BADGE_REQ, body, flow=21)[0],
                         union.build_result(union.SET_BADGE_REQ, word=emblem))
        self.assertEqual(a.request(union.SET_BADGE_REQ, body, flow=21)[0],
                         union.build_result(union.SET_BADGE_REQ, word=emblem))
        self.sent[actors[1]].clear()
        self.advance(2)
        changed = [p for p in self.sent[actors[1]] if p[4:8] == struct.pack('>I', union.INFO_NFY)][-1]
        current = decode(changed)
        self.assertEqual(summary(current), (union_id, 1_000_000, 900, 0))
        self.assertEqual(current.bytes(OUTPUT+5+0x8e5, 7), emblem.encode()+b'\0')
        self.assertEqual(current.read(OUTPUT+5+0x8ec, 1), 1)

        # Exercise the two funding ledgers with an already-funded alliance save.
        guilds = tuple(owner.store.state.social['owned_family']['id'] for owner in (a, b))

        def fund_treasury():
            draft = copy.deepcopy(a.store.state)
            draft.social['family_union']['owned'][f'{union_id:016x}'].update(treasury_money=70_000, treasury_jade=25)
            a.store._commit(draft)

        a.call(fund_treasury)
        self.advance(2)
        prior_guilds = tuple(owner.call(lambda: owner.c.social.family_for(owner.role['actor_id'])) for owner in (a, b))
        prior_saves = tuple(copy.deepcopy(owner.store.state.social['owned_family']) for owner in (a, b))

        def balances(owner):
            cpu = decode(owner.request(union.QUERY_REQ, b'\0')[0])
            return tuple(cpu.read(OUTPUT+5+offset, 8) for offset in (0x864, 0x86c, 0x874))

        def distribution_result(owner, mid, flow, shares):
            count = len(shares)
            body = struct.pack(f'>B{count}Q{count}i', count, *shares, *shares.values())
            return decode(owner.request(mid, body, flow=flow)[0])

        self.assertEqual(balances(b), (1_000_000, 70_000, 25))
        rejected = distribution_result(b, union.DIST_MONEY_REQ, 22, {guilds[0]: 10})
        self.assertEqual(rejected.read(OUTPUT+4, 4), family.LOCAL_REJECT & 0xffffffff)
        rejected = distribution_result(a, union.DIST_MONEY_REQ, 23, {guilds[0]: 10, guilds[1]: 70_000})
        self.assertEqual(rejected.read(OUTPUT+4, 4), family.LOCAL_REJECT & 0xffffffff)
        rejected = distribution_result(a, union.DIST_MONEY_REQ, 24, {guilds[0]: 10, 0x991234: 20})
        self.assertEqual(rejected.read(OUTPUT+4, 4), family.LOCAL_REJECT & 0xffffffff)
        rejected = distribution_result(a, union.DIST_JADE_REQ, 25, {guilds[0]: -10, guilds[1]: 20})
        self.assertEqual(rejected.read(OUTPUT+4, 4), family.LOCAL_REJECT & 0xffffffff)
        self.assertEqual(balances(a), (1_000_000, 70_000, 25))
        self.assertEqual(tuple(owner.store.state.social['owned_family'] for owner in (a, b)), prior_saves)

        for _ in range(2):
            success = distribution_result(a, union.DIST_MONEY_REQ, 25, dict(zip(guilds, (20_000, 30_000))))
            self.assertEqual((success.read(OUTPUT+4, 4), success.read(OUTPUT+8, 1)), (0, 2))
            self.assertEqual(tuple(success.read(OUTPUT+9+8*i, 8) for i in range(2)), guilds)
            self.assertEqual(tuple(success.read(OUTPUT+0x49+4*i, 4) for i in range(2)), (0, 0))
        self.sent[actors[1]].clear()
        self.advance(2)
        simple = next(p for p in self.sent[actors[1]] if p[4:8] == struct.pack('>I', family.SIMPLE_RSP))
        native = CPU(simple[12:])
        self.assertEqual(native.run(0x39d3750), (0, len(simple)-12))
        self.assertEqual(native.read(OUTPUT+8+0x45, 8), prior_guilds[1]['money']+30_000)

        mask = union.duty_rules()[union.VICE][1] | (1 << union.AUTH_BITS['bDistJade'])
        self.assertEqual(a.request(union.AUTH_REQ, struct.pack('>BI', union.VICE, mask), flow=26)[0],
                         union.build_result(union.AUTH_REQ))
        rejected = distribution_result(b, union.DIST_MONEY_REQ, 27, {guilds[0]: 10})
        self.assertEqual(rejected.read(OUTPUT+4, 4), family.LOCAL_REJECT & 0xffffffff)
        success = distribution_result(b, union.DIST_JADE_REQ, 28, dict(zip(guilds, (0, 12))))
        self.assertEqual((success.read(OUTPUT+4, 4), success.read(OUTPUT+8, 1), success.read(OUTPUT+9, 8)),
                         (0, 1, guilds[1]))
        for owner in (a, b):
            self.assertEqual(balances(owner), (1_000_000, 20_000, 13))
        self.assertEqual(tuple(owner.store.state.social['owned_family']['money'] for owner in (a, b)),
                         (prior_saves[0]['money']+20_000, prior_saves[1]['money']+30_000))
        self.assertEqual(tuple(owner.store.state.social['owned_family']['jade'] for owner in (a, b)),
                         (prior_saves[0]['jade'], prior_saves[1]['jade']+12))
        saved = [PurchaseStore(owner.store.path, owner.store.actor, owner.store.policies,
                               wall_clock=lambda: wall[0]).state.social for owner in (a, b)]
        record = saved[0]['family_union']['owned'][f'{union_id:016x}']
        self.assertEqual((record['money'], record['treasury_money'], record['treasury_jade']),
                         (1_000_000, 20_000, 13))
        self.assertEqual([sum(row['action'] in union.DISTRIBUTIONS.values() for row in state['operations'].values())
                          for state in saved], [1, 1])

        def event_page(owner, category, index, count):
            packet, = owner.request(union.EVENT_REQ, struct.pack('>Biii', category, index, 0, count))
            self.assertEqual(packet[4:8], struct.pack('>I', union.EVENT_RSP))
            return decode(packet)

        first = event_page(b, union.EVENT_GENERAL, 0, 2)
        self.assertEqual((first.read(OUTPUT+9, 4), first.read(OUTPUT+0x11, 4)), (2, 2))
        self.assertEqual((first.read(OUTPUT+0x15, 4), first.read(OUTPUT+0x89, 4)), (0, 7))
        money_page = event_page(b, union.EVENT_GENERAL, 2, 2)
        self.assertEqual((money_page.read(OUTPUT+9, 4), money_page.read(OUTPUT+0x11, 4)), (4, 2))
        for index, (prior, expected) in enumerate(zip(prior_guilds, (20_000, 30_000), strict=True)):
            row = OUTPUT+0x15+0x74*index
            name = prior['name'].encode()+b'\0'
            self.assertEqual(money_page.read(row, 4), 9)
            self.assertEqual(money_page.bytes(row+0x24, len(name)), name)
            self.assertEqual((money_page.read(row+0x44, 8), money_page.read(row+0x4c, 4)), (expected, 0))
        jade_page = event_page(a, union.EVENT_GENERAL, 4, 10)
        row = OUTPUT+0x15
        self.assertEqual((jade_page.read(OUTPUT+9, 4), jade_page.read(OUTPUT+0x11, 4)), (5, 1))
        self.assertEqual((jade_page.read(row, 4), jade_page.read(row+0x44, 8), jade_page.read(row+0x4c, 4)),
                         (9, 0, 12))
        self.assertEqual(event_page(a, union.EVENT_GENERAL, 5, 10).read(OUTPUT+0x11, 4), 0)
        self.assertEqual(event_page(b, union.EVENT_GIFTS, 0, 10).read(OUTPUT+0x11, 4), 0)
        self.assertEqual(record['events']['cursor'], 5)
        self.assertEqual(b.request(union.EXIT_REQ, b'\0', flow=30)[0], union.build_result(union.EXIT_REQ))
        denied = event_page(b, union.EVENT_GENERAL, 0, 100)
        self.assertEqual((denied.read(OUTPUT+4, 4), denied.read(OUTPUT+0x11, 4)),
                         (family.LOCAL_REJECT & 0xffffffff, 0))

    def test_family_manor_construction_runs_through_selected_coordinators(self):
        from actor_activity_state import DAY
        import family_manor as manor
        import family_manor_buildings as building
        import family_protocol as family
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        a, b = self.a, self.b
        now = [1800000000]

        def prepare():
            a.store.wall_clock = lambda: now[0]
            self.create_league_guild(a)
            draft = copy.deepcopy(a.store.state)
            draft.social['owned_family']['money'] = 30_000_000
            a.store._commit(draft)

        a.call(prepare)
        b.call(lambda: setattr(b.store, 'wall_clock', lambda: now[0]))
        a.request(manor.LIST_REQ, bytes(4))
        now[0] += DAY
        start = struct.pack('>iB', 21, 1)
        self.assertEqual(b.request(building.BUILD_REQ, start, flow=29)[0],
                         building.result(building.BUILD_REQ, dict(slot=21, kind=1), error=family.LOCAL_REJECT))
        self.assertEqual(a.request(building.BUILD_REQ, start, flow=30)[0],
                         building.result(building.BUILD_REQ, dict(slot=21, kind=1), error=family.LOCAL_REJECT))

        def decode(packet, codec=0x3a598b0):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(codec), (0, len(packet)-8))
            return cpu

        for resource in (0, 1):
            for _ in range(2):
                result, overview, _, summary = a.request(building.BUY_REQ, bytes((resource,)), flow=31+resource)
                bought = decode(result, 0x3a42d60)
                self.assertEqual((bought.read(OUTPUT+4, 1), bought.read(OUTPUT+5, 4)), (resource, 0))
                detail = decode(overview)
                self.assertEqual((detail.read(OUTPUT+0x1b6f, 4), detail.read(OUTPUT+0x1b73, 4)),
                                 (2000, 1500+resource*500))
                simple = CPU(summary[12:])
                self.assertEqual(simple.run(0x39d3750), (0, len(summary)-12))
                self.assertEqual((simple.read(OUTPUT+0x460, 4), simple.read(OUTPUT+0x464, 4)),
                                 (1, resource))
        snapshot = family.build_family_info(a.call(lambda: a.c.social.family_for(a.store.actor)))
        info = CPU(snapshot[12:])
        self.assertEqual(info.run(0x39ca6a0), (0, len(snapshot)-12))
        self.assertEqual((info.read(OUTPUT+0x20dbd, 4), info.read(OUTPUT+0x20dc1, 4)), (1, 1))
        account = a.store.state.social['owned_family']
        self.assertEqual((account['money'], account['manor']['resources'],
                          account['manor']['purchases']), (24_000_000, [2000, 2000], [1, 1]))
        first = a.request(building.BUILD_REQ, start, flow=33)
        self.assertEqual(first[0], building.result(building.BUILD_REQ, dict(slot=21, kind=1)))
        self.assertEqual(a.request(building.BUILD_REQ, start, flow=33)[0], first[0])
        account = a.store.state.social['owned_family']
        self.assertEqual((account['money'], account['manor']['resources']), (22_000_000, [0, 0]))
        self.assertEqual(a.store.state.social['family_free_war']['power'], 50)

        row = OUTPUT+13

        def status(owner):
            cpu = decode(owner.request(manor.BUILDINGS_REQ, bytes((10,)))[0])
            self.assertEqual(cpu.read(OUTPUT+9, 4), 1)
            self.assertEqual(cpu.read(row, 4), 21)
            return tuple(cpu.read(row+offset, size) for offset, size in ((4, 1), (5, 1), (6, 4), (10, 1), (11, 1), (20, 4)))

        self.assertEqual(status(b), (1, 0, 0, 1, 0, 0))
        for flag in (0, 1):
            command = struct.pack('>iB', 21, flag)
            self.assertEqual(a.request(building.STOP_REQ, command, flow=34+flag)[0],
                             building.result(building.STOP_REQ, dict(slot=21, flag=flag), kind=1))
            if not flag:
                now[0] += 2*DAY
                self.assertEqual(status(a), (1, 0, 0, 1, 1, 0))
        now[0] += DAY
        self.assertEqual(status(a), (1, 0, 600, 1, 0, 0))
        now[0] += 3*DAY
        self.assertEqual(status(b), (1, 1, 0, 0, 0, 2000))
        saved = PurchaseStore(a.store.path, a.store.actor, a.store.policies, wall_clock=lambda: now[0])
        projected = building.project(manor.sites()[10], saved.state.social['owned_family']['manor'], now[0])
        self.assertEqual((projected['exp'], projected['buildings']['21']['level'], projected['purchases']),
                         (2000, 1, [0, 0]))
        now[0] += DAY
        self.assertEqual(a.request(building.RUIN_REQ, struct.pack('>i', 21), flow=36)[0],
                         building.result(building.RUIN_REQ, dict(slot=21)))
        cpu = decode(a.request(manor.BUILDINGS_REQ, bytes((10,)))[0])
        self.assertEqual(cpu.read(OUTPUT+9, 4), 0)

        path = self.f.root / manor.DISTRIBUTION_FILE
        world = manor.decode_world(path.read_bytes())
        world['guards'][10] = {'0': [0, 3], '1': [0], '2': [0]}
        path.write_bytes(manor.encode_world(world))
        for owner in (a, b):
            overview = decode(owner.request(manor.INFO_REQ, bytes((10,)))[0])
            base = OUTPUT+8
            self.assertEqual(overview.read(base+0x1b6f, 4), 3)
            rows = [(overview.read(base+0x1b73+5*i, 1), overview.read(base+0x1b74+5*i, 4))
                    for i in range(3)]
            self.assertEqual(rows, [(0, 2), (1, 1), (2, 1)])

    def test_family_research_shares_progress_and_schedules_through_native_requests(self):
        from actor_activity_state import DAY, day_start
        import family_manor as manor
        import family_manor_treasure as treasure
        import family_protocol as family
        import family_tech as tech
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        a, b = self.a, self.b
        leader, officer = a.role['actor_id'], b.role['actor_id']
        wall = [day_start(1800000000)+9*3600]
        for role in (a, b):
            role.store.wall_clock = lambda: wall[0]
        guild = a.call(lambda: self.create_league_guild(a))
        b.call(lambda: b.c.social.join_alliance(officer, 5))
        a.call(lambda: a.c.social.invite_to_family(officer, 'd1'*32))
        b.call(lambda: b.c.social.answer_family_invitation(leader, guild, True, 'd2'*32))

        def prepare():
            state = copy.deepcopy(a.store.state)
            state.social['owned_family'].update(money=40_000_000, jade=5000)
            a.store._commit(state)

        a.call(prepare)
        site = 1
        path = self.f.root / manor.DISTRIBUTION_FILE
        world = manor.blank_world(wall[0]-DAY, {site: guild})
        world['treasure'] = dict(month=treasure.month_start(wall[0]), checked=day_start(wall[0]),
                                 sites={str(site): [1, 12]})
        path.write_bytes(manor.encode_world(world))

        def check(role, queue, completed=(), mode=1):
            packet, = role.request(tech.INFO_REQ, struct.pack('>Q', guild))
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x39d7320), (0, len(packet)-12))
            self.assertEqual((cpu.read(OUTPUT, 4), cpu.read(OUTPUT+4, 8)), (0, guild))
            self.assertEqual(cpu.read(OUTPUT+12, 4), len(completed))
            self.assertEqual(tuple(cpu.read(OUTPUT+16+4*i, 4) for i in range(len(completed))), completed)
            self.assertEqual(cpu.read(OUTPUT+0x1a0, 4), len(queue))
            rows = tuple(tuple(cpu.read(OUTPUT+0x1a4+9*i+offset, size)
                               for offset, size in ((0, 4), (4, 4), (8, 1))) for i in range(len(queue)))
            self.assertEqual(rows, queue)
            self.assertEqual(cpu.read(OUTPUT+0x528, 1), mode)

        def auto(role, flag, flow, expected=0, reply=None):
            packet = next(p for p in role.request(tech.AUTO_REQ, bytes([flag]), flow=flow)
                          if int.from_bytes(p[4:8], 'big') == tech.AUTO_RSP)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x38f4dd0), (0, len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT, 4), expected & 0xffffffff)
            if not expected:
                self.assertEqual(cpu.read(OUTPUT+4, 1), flag if reply is None else reply)

        def change(role, tech_id, flow, *, flag=None, expected=0):
            if flag is None:
                mid, rsp, decoder = tech.START_REQ, tech.START_RSP, 0x38ff400
                body = struct.pack('>i', tech_id)
            else:
                mid, rsp, decoder = tech.STOP_REQ, tech.STOP_RSP, 0x3922530
                body = struct.pack('>iB', tech_id, flag)
            packet = next(p for p in role.request(mid, body, flow=flow) if p[4:8] == struct.pack('>I', rsp))
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(decoder), (0, len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT, 4), expected & 0xffffffff)
            self.assertEqual(cpu.read(OUTPUT+4, 4), tech_id)
            if flag is not None:
                self.assertEqual(cpu.read(OUTPUT+8, 1), flag)

        check(b, ())
        change(a, 13, 200, expected=family.LOCAL_REJECT)
        change(b, 13, 201, expected=family.LOCAL_REJECT)
        auto(b, 0, 208, expected=family.LOCAL_REJECT)
        auto(a, 2, 209, expected=family.LOCAL_REJECT)

        def build_lab():
            state = copy.deepcopy(a.store.state)
            state.social['commission']['projects']['3'] = [4, 0, 0]
            a.store._commit(state)
            a.c.social.set_family_duty([officer], 12, 'd3'*32)

        a.call(build_lab)
        before = tuple(role.store.path.read_bytes() for role in (a, b))
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('research journal')):
            change(b, 13, 201, expected=family.LOCAL_REJECT)
        self.assertEqual(tuple(role.store.path.read_bytes() for role in (a, b)), before)
        change(b, 13, 201)
        change(b, 13, 201)
        change(a, 3652, 202)
        change(a, 19, 203, expected=family.LOCAL_REJECT)
        check(b, ((13, 0, 0), (3652, 0, 0)))
        self.assertEqual(a.store.state.social['owned_family']['money'], 37_800_000)
        self.assertEqual(a.store.state.social['family_economy']['jade_spent'], 1000)

        world = manor.decode_world(path.read_bytes())
        world['treasure']['sites'][str(site)] = [2, 12]
        path.write_bytes(manor.encode_world(world))
        change(a, 19, 203)
        check(b, ((13, 0, 0), (19, 0, 0), (3652, 0, 0)))
        wall[0] += DAY
        a.call(a.c.family._maintain)
        check(b, ((13, 150, 0), (19, 150, 0), (3652, 150, 0)))
        change(b, 19, 204, flag=0)
        wall[0] += DAY
        a.call(a.c.family._maintain)
        check(a, ((19, 150, 1), (3652, 375, 0)), (13,))
        change(b, 19, 205, flag=1)
        for _ in range(2):
            wall[0] += DAY
            a.call(a.c.family._maintain)
        check(b, (), (13, 19, 3652))
        loaded = PurchaseStore(a.store.path, leader, a.store.policies, wall_clock=a.store.wall_clock,
                               mono_clock=a.store.mono_clock)
        self.assertEqual(loaded.state.social['owned_family']['tech'],
                         {'1': [1, 0, 0], '2': [1, 0, 0], '60': [1, 0, 0]})

        change(a, 37, 206)
        change(b, 3653, 207)
        balances = a.store.state.social['owned_family']
        wall[0] += DAY
        a.call(a.c.family._maintain)
        check(b, ((3653, 225, 0),), (13, 19, 37, 3652))
        self.assertEqual(a.store.state.social['owned_family']['jade']-balances['jade'], 100)
        balances = a.store.state.social['owned_family']
        wall[0] += DAY
        a.call(a.c.family._maintain)
        check(b, ((3653, 688, 0),), (13, 19, 37, 3652))
        self.assertEqual(a.store.state.social['owned_family']['jade']-balances['jade'], 103)

        before = tuple(role.store.path.read_bytes() for role in (a, b))
        funded = a.store.state.social['owned_family']['money']
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('automatic research journal')):
            auto(b, 0, 208, expected=family.LOCAL_REJECT)
        self.assertEqual(tuple(role.store.path.read_bytes() for role in (a, b)), before)
        auto(b, 0, 208)
        auto(b, 0, 208)
        check(a, ((25, 0, 0), (31, 0, 0), (3653, 688, 0)), (13, 19, 37, 3652), mode=0)
        self.assertEqual(a.store.state.social['owned_family']['money'], funded-400_000)
        persisted = PurchaseStore(a.store.path, leader, a.store.policies, wall_clock=a.store.wall_clock,
                                  mono_clock=a.store.mono_clock)
        self.assertIs(persisted.state.social['owned_family']['tech_auto'], True)

        jade_spent = a.store.state.social['family_economy']['jade_spent']
        wall[0] += DAY
        saved = a.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('automatic maintenance journal')):
            self.assertIsNone(b.call(b.c.family._maintain))
        self.assertEqual(a.store.path.read_bytes(), saved)
        b.call(b.c.family._maintain)
        check(b, ((25, 155, 0), (31, 154, 0), (3668, 0, 0)), (13, 19, 37, 3653), mode=0)
        self.assertEqual(a.store.state.social['family_economy']['jade_spent'], jade_spent+1000)
        saved = a.store.path.read_bytes()
        a.call(a.c.family._maintain)
        self.assertEqual(a.store.path.read_bytes(), saved)
        change(b, 25, 210, flag=0)
        auto(a, 1, 211)
        auto(b, 0, 208, reply=1)
        wall[0] += DAY
        a.call(a.c.family._maintain)
        check(b, ((25, 155, 1), (3668, 231, 0)), (13, 19, 31, 37, 3653))

    def test_family_tour_uses_native_directory_and_settles_both_guilds(self):
        from actor_activity_state import DAY, day_start
        import family_protocol as family
        import family_tech as tech
        import family_tour as tour
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM

        teacher, student = self.a, self.b
        day = day_start(1800000000)
        wall = [day+9*3600]
        for role in (teacher, student):
            role.store.wall_clock = lambda: wall[0]
        host = teacher.call(lambda: self.create_league_guild(teacher))
        guild = student.call(lambda: self.create_league_guild(student))

        def fund(role, *, tech_levels=None):
            state = copy.deepcopy(role.store.state)
            state.social['owned_family'].update(money=20_000_000, jade=1000)
            if tech_levels is not None:
                state.social['owned_family']['tech'] = tech_levels
            state.social['family_free_war'].update(day=day, power=500)
            role.store._commit(state)

        teacher.call(lambda: fund(teacher, tech_levels={'1': [1, 0, 0]}))
        student.call(lambda: fund(student))

        def change(role, mid, body, flow, expected=0):
            packets = role.request(mid, body, flow=flow)
            result = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == tour.ACTIONS[mid][1])
            decoder = (0x3922530 if mid in (tour.OPEN_REQ, tour.PRICE_REQ) else
                       0x39d1ec0 if mid == tour.JOIN_REQ else
                       0x38f24d0 if mid == tour.SET_BLACK_LIST_REQ else 0x38e83d0)
            cpu = CPU(result[12:])
            if decoder == 0x38e83d0:
                cpu.reg['rcx'], cpu.reg['rdx'] = STREAM, OUTPUT
            self.assertEqual(cpu.run(decoder), (0, len(result)-12))
            self.assertEqual(cpu.read(OUTPUT, 4), expected & 0xffffffff)
            return cpu, packets

        def directory(role, expected):
            packet, = role.request(tour.LIST_REQ, bytes((5,)))
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x39db1b0), (0, len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT, 4), 0)
            self.assertEqual(cpu.read(OUTPUT+4, 4), len(expected))
            rows = [tuple(cpu.read(OUTPUT+8+0x4a*i+n, size) for n, size in ((0, 8), (0x40, 4), (0x44, 1)))
                    for i in range(len(expected))]
            self.assertEqual(rows, expected)

        def balances():
            return tuple((project['money'], project['jade']) for role in (teacher, student)
                         for project in (role.call(lambda: role.c.social.family_for(role.role['actor_id'])),))

        directory(student, [])
        change(teacher, tour.OPEN_REQ, struct.pack('>iB', 99, tour.JADE), 212, family.LOCAL_REJECT)
        change(teacher, tour.OPEN_REQ, struct.pack('>iB', 150, tour.JADE), 213)
        change(teacher, tour.OPEN_REQ, struct.pack('>iB', 150, tour.JADE), 213)
        self.assertEqual(teacher.store.state.social['family_free_war']['power'], 400)
        directory(teacher, [])
        directory(student, [(host, 150, tour.JADE)])
        change(student, tour.JOIN_REQ, struct.pack('>Q', guild), 214, family.LOCAL_REJECT)
        change(student, tour.UPDATE_REQ, struct.pack('>iQQ', 2, host, guild), 215, family.LOCAL_REJECT)
        saved = tuple(role.store.path.read_bytes() for role in (teacher, student))
        body = struct.pack('>iQ', 1, host)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('tour enrollment journal')):
            change(student, tour.UPDATE_REQ, body, 216, family.LOCAL_REJECT)
        self.assertEqual(tuple(role.store.path.read_bytes() for role in (teacher, student)), saved)
        _, packets = change(student, tour.UPDATE_REQ, body, 216)
        change(student, tour.UPDATE_REQ, body, 216)
        simple = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == family.SIMPLE_RSP)
        cpu = CPU(simple[20:])
        self.assertEqual(cpu.run(0x39ce880), (0, len(simple)-20))
        self.assertEqual((cpu.read(OUTPUT+0x2fb, 4), cpu.read(OUTPUT+0x2ff, 8),
                          cpu.read(OUTPUT+0x2ff+0x45, 4), cpu.read(OUTPUT+0x3e1, 4)), (1, host, 5, 150))
        self.assertEqual(balances(), ((20_000_000, 1150), (20_000_000, 850)))
        research, = student.request(tech.INFO_REQ, struct.pack('>Q', host))
        cpu = CPU(research[12:])
        self.assertEqual(cpu.run(0x39d7320), (0, len(research)-12))
        self.assertEqual((cpu.read(OUTPUT+4, 8), cpu.read(OUTPUT+12, 4), cpu.read(OUTPUT+16, 4)), (host, 1, 13))

        change(teacher, tour.PRICE_REQ, struct.pack('>iB', 1_000_000, tour.MONEY), 217)
        self.assertEqual(teacher.store.state.social['family_free_war']['power'], 300)
        directory(student, [(host, 1_000_000, tour.MONEY)])
        wall[0] += DAY
        saved = tuple(role.store.path.read_bytes() for role in (teacher, student))
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('tour daily journal')):
            with self.assertRaises(OSError):
                teacher.call(teacher.c.social.settle_family_tours)
        self.assertEqual(tuple(role.store.path.read_bytes() for role in (teacher, student)), saved)
        teacher.call(teacher.c.social.settle_family_tours)
        student.call(student.c.social.settle_family_tours)
        self.assertEqual(balances(), ((20_000_000, 1300), (20_000_000, 700)))

        wall[0] += 4*DAY
        student.call(student.c.social.settle_family_tours)
        self.assertEqual(balances(), ((20_000_000, 1750), (20_000_000, 250)))
        self.assertEqual(student.store.state.social['owned_family']['tour']['visits'], {})
        target = struct.pack('>Q', host)
        blacklist = struct.pack('>iQ', 1, guild)
        change(teacher, tour.SET_BLACK_LIST_REQ, blacklist, 221)
        reply, = teacher.request(tour.BLACK_LIST_REQ, bytes(4))
        cpu = CPU(reply[12:])
        self.assertEqual(cpu.run(0x39e2380), (0, len(reply)-12))
        self.assertEqual((cpu.read(OUTPUT+4, 4), cpu.read(OUTPUT+8, 8),
                          cpu.read(OUTPUT+0x6808, 4), cpu.read(OUTPUT+0x680c, 8)), (1, guild, 1, guild))
        directory(student, [])
        change(student, tour.JOIN_REQ, target, 218, family.LOCAL_REJECT)
        change(teacher, tour.SET_BLACK_LIST_REQ, bytes(4), 222)
        reply, _ = change(student, tour.JOIN_REQ, target, 218)
        self.assertEqual(reply.read(OUTPUT+4, 8), host)
        change(student, tour.JOIN_REQ, target, 218)
        change(teacher, tour.STOP_REQ, bytes(4), 219)
        directory(student, [])
        self.assertEqual(balances(), ((21_000_000, 1750), (19_000_000, 250)))
        actor = student.role['actor_id']
        loaded = PurchaseStore(student.store.path, actor, student.store.policies, wall_clock=student.store.wall_clock,
                               mono_clock=student.store.mono_clock)
        self.assertEqual(loaded.state.social['owned_family']['tour']['visits'][f'{host:016x}'][:2], [tour.MONEY, 1_000_000])
        change(teacher, tour.SET_BLACK_LIST_REQ, blacklist, 223)
        wall[0] += DAY
        teacher.call(teacher.c.social.settle_family_tours)
        self.assertEqual(student.store.state.social['owned_family']['tour']['visits'], {})
        change(student, tour.UPDATE_REQ, bytes(4), 220)
        self.assertEqual(balances(), ((21_000_000, 1750), (19_000_000, 250)))

    def test_manor_rename_through_native_requests_and_shared_map(self):
        from build_create_role_probe import cs
        import family_manor as manor
        import family_protocol as family
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        a, b = self.a, self.b
        wall = [1800000000]
        for role in (a, b):
            role.store.wall_clock = lambda: wall[0]
        guild = a.call(lambda: self.create_league_guild(a, 5))
        path = self.f.root / manor.DISTRIBUTION_FILE
        site = 10
        path.write_bytes(manor.encode_world(manor.blank_world(wall[0], {site: guild})))

        def check_name(role, expected, renamed_at, *, directory=False):
            mid = manor.LIST_REQ if directory else manor.INFO_REQ
            rsp = manor.LIST_RSP if directory else manor.INFO_RSP
            packet = next(p for p in role.request(mid, bytes(4) if directory else bytes((site,)))
                          if int.from_bytes(p[4:8], 'big') == rsp)
            decoded = CPU(packet[8:])
            self.assertEqual(decoded.run(0x3a598b0), (0, len(packet)-8))
            self.assertEqual(decoded.read(OUTPUT+4, 4), 0)
            row = OUTPUT+12+(site-1)*0x1b42 if directory else OUTPUT+8
            self.assertEqual(decoded.read(row, 1), site)
            text = expected.encode()+b'\0'
            self.assertEqual(decoded.bytes(row+0x1af9, len(text)), text)
            self.assertEqual(decoded.read(row+0x1b39, 4), renamed_at)

        def change(role, body, flow, expected=0):
            packet = next(p for p in role.request(manor.RENAME_REQ, body, flow=flow)
                          if int.from_bytes(p[4:8], 'big') == manor.RENAME_RSP)
            decoded = CPU(packet[8:])
            self.assertEqual(decoded.run(0x3a598b0), (0, len(packet)-8))
            self.assertEqual(decoded.read(OUTPUT+4, 4), expected & 0xffffffff)

        renamed = cs('青云'.encode())
        alternate = cs('栖霞峰'.encode())
        request_decoder = CPU(struct.pack('>I', manor.RENAME_REQ)+renamed)
        self.assertEqual(request_decoder.run(0x3a598b0), (0, len(renamed)+4))
        self.assertEqual(request_decoder.bytes(OUTPUT+4, 7), '青云'.encode()+b'\0')
        check_name(a, '', 0)
        check_name(b, '', 0, directory=True)
        base = path.read_bytes()
        before = a.store.path.read_bytes()
        change(b, renamed, 202, family.LOCAL_REJECT)
        for flow, invalid in enumerate((cs(b''), cs(b'123'), cs('四个汉字'.encode()),
                                        cs(b'\xff'), renamed+b'\0'), 203):
            change(a, invalid, flow, family.LOCAL_REJECT)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('rename journal')):
            change(a, renamed, 220, family.LOCAL_REJECT)
        self.assertEqual(path.read_bytes(), base)
        self.assertEqual(a.store.path.read_bytes(), before)

        change(a, renamed, 220)
        initial_time = wall[0]
        check_name(a, '青云', initial_time)
        check_name(b, '青云', initial_time, directory=True)
        saved = path.read_bytes()
        change(a, renamed, 220)
        self.assertEqual(path.read_bytes(), saved)
        loaded = PurchaseStore(a.store.path, a.role['actor_id'], a.store.policies,
                               wall_clock=a.store.wall_clock, mono_clock=a.store.mono_clock)
        self.assertEqual(loaded.state.social, a.store.state.social)
        self.assertEqual(manor.decode_world(saved)['names'], {site: ['青云', initial_time]})

        wall[0] = initial_time+manor.RENAME_COOLDOWN-1
        change(a, alternate, 221, family.LOCAL_REJECT)
        check_name(b, '青云', initial_time)
        wall[0] += 1
        change(a, alternate, 221)
        change(a, renamed, 220)
        check_name(a, '栖霞峰', wall[0])
        check_name(b, '栖霞峰', wall[0], directory=True)

    def test_manor_treasure_monthly_detail_and_salary_bonus_through_native_requests(self):
        from actor_activity_state import DAY
        import family_manor as manor
        import family_manor_treasure as treasure
        import family_protocol as family
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        a, b = self.a, self.b
        month = treasure.month_start(1800000000)
        wall = [month-7*DAY]
        owners = {}
        for role, site, camp in ((a, 1, 5), (b, 4, 6)):
            def create():
                role.store.wall_clock = lambda: wall[0]
                guild = self.create_league_guild(role, camp)
                state = copy.deepcopy(role.store.state)
                state.wallets['bound_silver'] = 2_000_000
                role.store._commit(state)
                return guild

            owners[site] = role.call(create)
        path = self.f.root / manor.DISTRIBUTION_FILE
        before = manor.encode_world(manor.blank_world(month-6*DAY, owners))
        path.write_bytes(before)
        wall[0] = month

        def native_detail(role, site, expected=0):
            packets = role.request(manor.INFO_REQ, bytes((site,)))
            packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == manor.INFO_RSP)
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a598b0), (0, len(packet)-8))
            self.assertEqual(cpu.read(OUTPUT+4, 4), expected & 0xffffffff)
            return tuple(cpu.read(OUTPUT+8+offset, 4) for offset in (0x1b57, 0x1b5b))

        def claim(role, expected=0):
            packets = role.request(family.SALARY_REQ, bytes(4))
            packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == family.SALARY_RSP)
            self.assertEqual(struct.unpack('>ii', packet[12:])[1], expected)

        def stock(role):
            return sum(item.count for item in role.store.state.items if item.template_id == treasure.SALARY_REWARD[0])

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('treasure journal')):
            self.assertEqual(native_detail(a, 1, family.LOCAL_REJECT), (0, 0))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(native_detail(a, 1), (1, 20))
        saved = path.read_bytes()
        self.assertEqual(native_detail(b, 1), (1, 20))
        self.assertEqual(native_detail(b, 4), (4, 20))
        self.assertEqual(path.read_bytes(), saved)
        self.assertEqual(manor.decode_world(saved)['treasure']['sites'], {'1': [1, 20], '4': [4, 20]})

        wall[0] = month+treasure.DAILY_CHECK-1
        self.assertEqual(native_detail(a, 1), (1, 20))
        wall[0] += 1
        self.assertEqual(native_detail(a, 1), (1, 19))
        balances = stock(a), stock(b)
        with patch.object(a.store, '_commit', side_effect=OSError('salary save')):
            claim(a, family.LOCAL_REJECT)
        self.assertEqual(stock(a), balances[0])
        claim(a)
        claim(b)
        self.assertEqual((stock(a), stock(b)), (balances[0]+1, balances[1]))
        claim(a, family.LOCAL_REJECT)
        self.assertEqual(stock(a), balances[0]+1)

        wall[0] = month+19*DAY+treasure.DAILY_CHECK
        self.assertEqual(native_detail(b, 1), (0, 0))
        claim(a)
        self.assertEqual(stock(a), balances[0]+1)
        self.assertEqual(manor.decode_world(path.read_bytes())['treasure']['sites'], {})

        box = next(item for item in a.store.state.items if item.template_id == treasure.SALARY_REWARD[0])
        reward_ids = (10701018, 2500006)
        counts = lambda: [sum(item.count for item in a.store.state.items if item.template_id == tid)
                          for tid in reward_ids]
        before_rewards = counts()
        self.assertGreaterEqual(a.role['level'], 80)
        contents = struct.pack('>BBHBIHHHi', 3, 2, box.position, 0, 0, 1, 0, 0, 77)
        for _ in range(2):
            packets = a.request(0x3e80, contents, flow=237)
            receipt = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
            self.assertEqual(struct.unpack_from('>i', receipt, 13)[0], 0)
            self.assertEqual(counts(), [before_rewards[0]+5, before_rewards[1]+1])
            self.assertEqual(stock(a), balances[0])

        wall[0] = month+31*DAY
        gem, life = native_detail(a, 1)
        self.assertIn(gem, treasure.KINDS)
        self.assertEqual(life, 20)
        self.assertEqual(manor.decode_world(path.read_bytes())['treasure']['month'], wall[0])

    def test_manor_bids_escrow_rank_extend_and_refund_through_native_requests(self):
        import json
        from actor_activity_state import DAY
        import family_manor as manor
        import family_manor_battle as manor_battle
        import family_manor_bids as bids
        import family_manor_buildings as buildings
        import family_protocol as family
        from native_purchase_store import PurchaseStore, _replace_purchase_bytes
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        third_role = dict(b.role, actor_id=b.role['actor_id'] + 1, name='竞标第三人')
        save_roles(self.f.root / 'offline_roles.json', [a.role, b.role, third_role])
        c = ConnectionOwner(self, third_role, 10300)
        self.addCleanup(c.close)
        day = week_start(1800000000) + 2 * DAY
        wall = [day - 8 * DAY]
        funds, site, kind = 100_000_000, 7, 3

        def prepare(owner, direct):
            owner.store.wall_clock = lambda: wall[0]
            guild = self.create_league_guild(owner)
            draft = copy.deepcopy(owner.store.state)
            draft.social['owned_family']['money'] = funds if direct else 0
            if not direct:
                draft.social['family_funds'][f'{guild:016x}'] = funds
            owner.store._commit(draft)
            return guild

        alpha, beta, defender = (owner.call(lambda: prepare(owner, owner is not a)) for owner in (a, b, c))
        (self.f.root / manor.DISTRIBUTION_FILE).write_text(
            json.dumps(dict(version=1, distributed_at=wall[0], owners={site: defender})), encoding='ascii')
        estate = buildings.project(manor.sites()[site], None, wall[0])
        estate['buildings']['13'] = dict(kind=2, level=1, exp=0, started=0, paused=False, pauses=0)
        estate['resources'] = [750, 875]

        def build_defender_estate():
            state = copy.deepcopy(c.store.state)
            state.social['owned_family']['manor'] = estate
            c.store._commit(state)

        c.call(build_defender_estate)
        opens, closes = bids.window(day, kind)
        wall[0] = opens - 1

        def submit(owner, price, expected=0, *, flow=50, group=0):
            raw = struct.pack('>BBqi', kind, site, price // 10_000, group)
            request = CPU(struct.pack('>I', bids.BID_REQ) + raw)
            self.assertEqual(request.run(0x3a598b0), (0, 4 + len(raw)))
            packets = owner.request(bids.BID_REQ, raw, flow=flow)
            self.assertEqual(packets[0], bids.bid_reply(site=site, kind=kind, error=expected))
            self.assertEqual(decode(packets[0]).read(OUTPUT+4, 4), expected & 0xffffffff)
            return packets

        def decode(packet):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a598b0), (0, len(packet)-8))
            return cpu

        def cash(owner):
            return owner.call(lambda: owner.c.social.family_for(owner.store.actor)['money'])

        def rank(owner, defend=0):
            return decode(owner.request(bids.TOP_REQ, bytes((site, kind, defend)), flow=79)[0])

        def bid_info(owner, *, summary=manor.INFO_REQ):
            body = bytes((site,)) if summary == manor.INFO_REQ else bytes(4)
            decoded = decode(owner.request(summary, body, flow=81)[0])
            base = OUTPUT+8 if summary == manor.INFO_REQ else OUTPUT+12+(site-1)*0x1b42
            self.assertEqual(decoded.read(base+0x58, 1), 4)
            battle = base+0x59+kind*0x14d
            self.assertEqual(decoded.read(battle, 1), kind)
            return decoded, battle

        submit(a, 5_000_000, family.LOCAL_REJECT)
        wall[0] = opens
        submit(c, 5_000_000, family.LOCAL_REJECT)
        submit(a, 5_000_000, family.LOCAL_REJECT, group=1)
        submit(a, 4_990_000, family.LOCAL_REJECT)
        submit(a, 5_000_000)
        submit(a, 5_000_000)
        submit(a, 7_000_000, family.LOCAL_REJECT, flow=51)
        self.assertEqual(cash(a), funds - 5_000_000)
        self.assertEqual(rank(c).read(OUTPUT+0xb, 4), 1)
        self.assertEqual(rank(c, 1).read(OUTPUT+0xb, 4), 0)
        wall[0] = closes - 60
        submit(b, 6_990_000, family.LOCAL_REJECT)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test bid write')):
            submit(b, 7_000_000, family.LOCAL_REJECT)
        self.assertEqual(cash(b), funds)
        submit(b, 7_000_000)
        wall[0] = closes
        submit(a, 9_000_000, flow=52)
        wall[0] += 60
        submit(b, 11_000_000, flow=53)
        wall[0] += 60
        submit(a, 13_000_000, flow=54)
        wall[0] += 60
        submit(b, 17_000_000, flow=55)
        live, battle = bid_info(c, summary=manor.LIST_REQ)
        end = closes + 240
        self.assertEqual(live.read(battle+0x8d+4, 8), 1700)
        self.assertEqual(live.read(battle+0x8d+0x34, 4), end)
        ranks = rank(c)
        self.assertEqual(ranks.read(OUTPUT+0xb, 4), 2)
        self.assertEqual([ranks.read(OUTPUT+0xf+i*44+32, 8) for i in range(2)], [1700, 1300])
        self.assertEqual(cash(a), funds - 13_000_000)
        self.assertEqual(cash(b), funds - 17_000_000)

        wall[0] = end
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test settlement write')):
            self.assertEqual(rank(c).read(OUTPUT+4, 4), family.LOCAL_REJECT & 0xffffffff)
            for owner in (a, b):
                self.assertEqual(owner.call(lambda: owner.store.state.social['owned_family']
                                            ['manor_bids'][str(day)]['status']), 'pending')
        self.assertEqual((cash(a), cash(b)), (funds, funds - 17_000_000))
        submit(a, 21_000_000, family.LOCAL_REJECT)
        won, battle = bid_info(c)
        self.assertEqual((won.read(battle+1, 4), won.read(battle+5, 8)), (1, beta))
        self.assertEqual((won.read(battle+0x85, 4), won.read(battle+0x89, 4)),
                         (day+DAY+bids.FIGHT_END, day+DAY+bids.FIGHT_START))
        self.assertEqual((cash(a), cash(b)), (funds, funds - 17_000_000))
        for owner, guild, status in ((a, alpha, 'refunded'), (b, beta, 'winner')):
            restored = PurchaseStore(owner.store.path, owner.store.actor, owner.store.policies)
            owned = restored.state.social['owned_family']
            self.assertEqual((owned['id'], owned['manor_bids'][str(day)]['status']), (guild, status))
        wall[0] = day+DAY+bids.FIGHT_END
        world_path = self.f.root / manor.DISTRIBUTION_FILE

        def interrupt_world(path, data):
            if path == world_path:
                raise OSError('test world write')
            _replace_purchase_bytes(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=interrupt_world):
            self.assertEqual(rank(c).read(OUTPUT+4, 4), family.LOCAL_REJECT & 0xffffffff)
            self.assertEqual(json.loads(world_path.read_bytes())['owners'], {str(site): defender})
            self.assertTrue((self.f.root / 'offline_family_leadership.pending.json').exists())
        expired, battle = bid_info(c)
        self.assertEqual(expired.read(battle+1, 4), 0)
        self.assertEqual(expired.read(OUTPUT+8+0x5a1, 8), beta)
        self.assertEqual((cash(a), cash(b)), (funds, funds - 17_000_000))
        self.assertEqual(rank(c).read(OUTPUT+0xb, 4), 2)
        record = json.loads(world_path.read_bytes())['results'][str(manor_battle.instance_id(day, site))]
        self.assertEqual((record['winner'], record['morale'], record['captured']), (1, [0, 0], beta))
        self.assertEqual(record['ended'], day+DAY+bids.FIGHT_START+600)
        for owner in (b, c):
            cold = PurchaseStore(owner.store.path, owner.store.actor, owner.store.policies)
            owned = cold.state.social['owned_family']
            if owner is b:
                self.assertEqual(owned['manor'], estate)
                self.assertEqual(owned['manor_bids'][str(day)]['status'], 'played')
            else:
                self.assertNotIn('manor', owned)
        world_bytes = world_path.read_bytes()
        rank(c)
        self.assertEqual(world_path.read_bytes(), world_bytes)

    def test_manor_raid_bid_uses_guild_balance_and_native_type_zero(self):
        import json
        from actor_activity_state import DAY
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_bids as bids
        import family_manor_raid as raid
        import family_protocol as family
        from native_purchase_store import PurchaseStore, _replace_purchase_bytes
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        base_actor = b.role['actor_id']
        enemy = dict(b.role, actor_id=base_actor + 1, name='掠夺守方')
        strategist = dict(a.role, actor_id=base_actor + 2, name='掠夺军师')
        second_enemy = dict(b.role, actor_id=base_actor + 3, name='掠夺另一守方')
        save_roles(self.f.root / 'offline_roles.json', [a.role, b.role, enemy, strategist, second_enemy])
        c, d = ConnectionOwner(self, enemy, 10300), ConnectionOwner(self, strategist, 10400)
        e = ConnectionOwner(self, second_enemy, 10500)
        self.addCleanup(c.close)
        self.addCleanup(d.close)
        self.addCleanup(e.close)
        day = week_start(1800000000) + DAY
        wall = [day - 7*DAY]
        funds, source, rival_source, site, other_site = 100_000_000, 10, 1, 15, 4
        for owner in (a, b, c, d, e):
            owner.call(lambda: setattr(owner.store, 'wall_clock', lambda: wall[0]))

        def prepare(owner, camp, *, direct=True):
            guild = self.create_league_guild(owner, camp)
            state = copy.deepcopy(owner.store.state)
            if direct:
                state.social['owned_family']['money'] = funds
            else:
                state.social['family_funds'][f'{guild:016x}'] = funds
            state.social['owned_family']['jade'] = 2000
            state.social['family_economy']['day'] = day
            state.social['family_free_war'].update(day=wall[0], power=2400)
            owner.store._commit(state)
            return guild

        alpha = a.call(lambda: prepare(a, 5, direct=False))
        beta = b.call(lambda: prepare(b, 5))
        defender = c.call(lambda: prepare(c, 6))
        other_defender = e.call(lambda: prepare(e, 6))
        military = strategist['actor_id']
        d.call(lambda: d.c.social.join_alliance(military, 5))
        d.call(lambda: d.c.social.join_family(military, alpha, ''))
        a.call(lambda: a.c.social.join_list(a.e.actor, applicant_ids=[military], agree=True, request_key='b'*64))
        d.call(d.c.social.receive_reviews)
        world_path = self.f.root / manor.DISTRIBUTION_FILE
        land = {source: alpha, rival_source: beta, site: defender, other_site: other_defender}
        world_path.write_text(json.dumps(dict(version=1, distributed_at=wall[0], owners=land)), encoding='ascii')

        def decode(packet):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a598b0), (0, len(packet)-8))
            return cpu

        def submit(owner, amount, flow, *, expected=0, target=site, group=0):
            raw = struct.pack('>BBqi', 0, target, amount // bids.PRICE_UNIT, group)
            packet = owner.request(bids.BID_REQ, raw, flow=flow)[0]
            self.assertEqual(packet, bids.bid_reply(site=target, error=expected))
            self.assertEqual(decode(packet).read(OUTPUT+4, 4), expected & 0xffffffff)

        def balance(owner):
            return owner.call(lambda: owner.c.social.family_for(owner.e.actor)['money'])

        def snapshot(phase, end, guild=0, price=0, count=0, *, ready=False):
            info = decode(c.request(manor.INFO_REQ, bytes((site,)))[0])
            base = OUTPUT+8
            self.assertEqual(info.read(base+0x58, 1), 4)
            self.assertEqual(tuple(info.read(base+offset, size) for offset, size in (
                (0xd9, 4), (0xe6, 4), (0xea, 8), (0x11a, 4), (0x11e, 8), (0x5a1, 8))),
                (count, phase, price // bids.PRICE_UNIT, end, guild, defender))
            if ready:
                self.assertEqual(tuple(info.read(base+offset, size) for offset, size in (
                    (0x5a, 4), (0x5e, 8), (0xdd, 1), (0xde, 4), (0xe2, 4))),
                    (1, guild, 1, day+raid.FIGHT_END, day+raid.FIGHT_START))

        rejected = family.LOCAL_REJECT
        closes = day + raid.CLOSE
        wall[0] = day + raid.OPEN - 1
        snapshot(0, 0)
        submit(a, 5_000_000, 51, expected=rejected)
        wall[0] += 1
        snapshot(1, closes)
        submit(d, 5_000_000, 52, expected=rejected)
        a.call(lambda: a.c.social.set_family_duty([military], 12, 'c'*64))
        submit(a, 5_000_000, 53, expected=rejected, target=rival_source)
        submit(c, 5_000_000, 54, expected=rejected)
        submit(d, 4_990_000, 55, expected=rejected)
        submit(d, 5_000_000, 56, expected=rejected, group=1)
        submit(d, raid.MAX_PRICE + bids.PRICE_UNIT, 57, expected=rejected)
        def set_bid_requirements(level, power):
            state = copy.deepcopy(a.store.state)
            state.social['owned_family']['level'] = level
            state.social['family_free_war'].update(day=day, power=power)
            a.store._commit(state)

        a.call(lambda: set_bid_requirements(4, 2400))
        submit(d, 5_000_000, 52, expected=rejected)
        a.call(lambda: set_bid_requirements(6, 1599))
        submit(d, 5_000_000, 52, expected=rejected)
        a.call(lambda: set_bid_requirements(6, 1600))
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('raid journal write')):
            submit(d, 5_000_000, 52, expected=rejected)
        self.assertEqual(balance(a), funds)

        def interrupt_payer(path, data):
            if path == a.store.path:
                raise OSError('raid payer write')
            _replace_purchase_bytes(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=interrupt_payer):
            submit(d, 5_000_000, 52, expected=rejected)
        self.assertTrue((self.f.root / 'offline_family_leadership.pending.json').exists())
        submit(d, 5_000_000, 52)
        submit(d, 5_000_000, 52)
        self.assertFalse((self.f.root / 'offline_family_leadership.pending.json').exists())
        self.assertEqual(balance(a), funds-5_000_000)
        snapshot(1, closes, alpha, 5_000_000)

        wall[0] = closes-1
        submit(b, 15_000_000, 58)
        snapshot(1, closes+raid.EXTENSION, beta, 15_000_000)
        wall[0] = closes+raid.EXTENSION-1
        submit(d, 25_000_000, 59)
        wall[0] = closes+raid.MAX_EXTENSION-1
        submit(b, 35_000_000, 60)
        snapshot(1, closes+raid.MAX_EXTENSION, beta, 35_000_000)
        rank = decode(c.request(bids.TOP_REQ, bytes((site, 0, 0)))[0])
        self.assertEqual(rank.read(OUTPUT+0xb, 4), 2)
        self.assertEqual(decode(c.request(bids.TOP_REQ, bytes((site, 0, 1)))[0]).read(OUTPUT+0xb, 4), 0)
        self.assertEqual((balance(a), balance(b)), (funds-25_000_000, funds-35_000_000))

        wall[0] += 1
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('raid settlement journal write')):
            packet = c.request(bids.TOP_REQ, bytes((site, 0, 0)))[0]
            self.assertEqual(decode(packet).read(OUTPUT+4, 4), rejected & 0xffffffff)

        def interrupt_declaration(path, data):
            if path == world_path:
                raise OSError('raid world write')
            _replace_purchase_bytes(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=interrupt_declaration):
            packet = c.request(bids.TOP_REQ, bytes((site, 0, 0)))[0]
            self.assertEqual(decode(packet).read(OUTPUT+4, 4), rejected & 0xffffffff)
        self.assertTrue((self.f.root / 'offline_family_leadership.pending.json').exists())
        self.assertFalse(manor.decode_world(world_path.read_bytes())['raids'])
        submit(d, 45_000_000, 61, expected=rejected)
        self.assertFalse((self.f.root / 'offline_family_leadership.pending.json').exists())
        self.assertEqual((balance(a), balance(b), balance(c)), (funds, funds-35_000_000, funds-10_000_000))
        self.assertEqual(b.store.state.social['family_free_war']['power'], 800)
        self.assertEqual(c.store.state.social['family_economy']['jade_spent'], 50)
        snapshot(2, closes+raid.MAX_EXTENSION, beta, 35_000_000, 1, ready=True)
        for owner, status in ((a, 'refunded'), (b, 'winner')):
            fresh = PurchaseStore(owner.store.path, owner.store.actor, owner.store.policies)
            self.assertEqual(fresh.state.social['owned_family'][raid.LEDGER][f'{day}:{site}']['status'], status)
        instance = raid.instance_id(day, site)
        key = str(instance)
        world = manor.decode_world(world_path.read_bytes())
        self.assertEqual(world['owners'], land)
        self.assertEqual((world['raids'][key]['pair'], world['raids'][key]['reserve']), ([beta, defender], [10_000_000, 50]))

        body = struct.pack('>iB', site, raid.KIND)
        target_map = battle.routes()[site]['map']
        opens = day + raid.FIGHT_START
        b.call(lambda: b.c.social.edit_family_elites([b.store.actor], grant=True, request_key='d'*64))
        self.assertEqual(c.request(family.SET_CHANCELLORS_REQ, struct.pack('>iQ', 1, c.store.actor), flow=95)[0],
                         family.build_set_chancellors_result())
        wall[0] = opens-1
        self.assertEqual(b.request(battle.ENTER_REQ, body, flow=90)[0], battle.enter_reply(site, raid.KIND, rejected))
        wall[0] = opens
        self.assertEqual(c.request(battle.ENTER_REQ, body, flow=90)[0], battle.enter_reply(site, raid.KIND, rejected))
        self.assertEqual(a.request(battle.ENTER_REQ, body, flow=90)[0], battle.enter_reply(site, raid.KIND, rejected))

        def enter(owner, side):
            packets = owner.request(battle.ENTER_REQ, body, flow=91)
            self.assertEqual(packets[0], battle.enter_reply(site, raid.KIND))
            self.assertNotIn(key, owner.store.state.social['manor_combat'])
            arrival = owner.request(0xd47, struct.pack('>III', target_map, 0, 0))
            self.assertEqual(owner.call(lambda: owner.c.instance_id), instance)
            self.assertTrue(any(packet[4:8] == struct.pack('>I', 0x138b)
                                and packet[16:20] == struct.pack('>I', raid.EVENT) for packet in arrival))
            self.assertEqual(owner.store.state.social['manor_combat'][key]['side'], side)
            owner.x, owner.y = 191000+side*100, 146000
            owner.call(owner.sample)

        enter(b, 1)
        wall[0] = opens+raid.ELITE_SECONDS-1
        self.assertEqual(c.request(battle.ENTER_REQ, body, flow=92)[0], battle.enter_reply(site, raid.KIND, rejected))
        wall[0] += 1
        enter(c, 2)
        present = self.registry.scene_actors(target_map, instance, day)
        progress = {owner.store.actor: owner.store.state.social for owner in (a, b, c)}
        self.assertEqual(present, {b.store.actor, c.store.actor})
        self.assertEqual(raid.attendance(world['raids'][key], present, progress), [1, 1])

        def lower_hp():
            state = copy.deepcopy(c.store.state)
            state.powers[0] = (1, state.powers[0][1])
            c.store._commit(state)
            c.c.active[2]._restore()

        c.call(lower_hp)
        self.flush(4, extra=(c,))
        b.dispatch(skill_request(ROOT, 112, c.store.actor, actor=b.store.actor, direction=0.))
        self.flush(6, extra=(c,))
        self.assertEqual(c.state()['hp'][0], 0)
        saved = c.store.state.social['manor_combat'][key]
        self.assertEqual((saved['raid'], saved['killers']), (True, {str(b.store.actor): 1}))
        self.assertEqual(saved['commander_killers'], {str(b.store.actor): 1})
        wall[0] = c.store.state.social['manor_revive_at']
        self.flush(4, extra=(c,))
        self.assertEqual(c.state()['hp'][0], c.state()['hp'][1])
        panel = next(packet for packet in reversed(self.sent[b.store.actor])
                     if packet[4:8] == struct.pack('>I', 0x138b) and packet[16:20] == struct.pack('>I', raid.EVENT))
        self.assertEqual(struct.unpack_from('>32i', panel, 24)[4:6], (0, 13))

        def seed_remaining_kills(owner, defeated_by, deaths, reward_level):
            # 首杀走实际伤害链，补齐发奖门槛所需的其余战绩。
            state = copy.deepcopy(owner.store.state)
            row = state.social['manor_combat'][key]
            stamps = row.get('losses', [])
            row.update(deaths=deaths, losses=stamps + [wall[0]]*(deaths-len(stamps)),
                       killers={str(defeated_by.store.actor): deaths}, reward_level=reward_level)
            owner.store._commit(state)

        b.call(lambda: seed_remaining_kills(b, c, 17, 110))
        c.call(lambda: seed_remaining_kills(c, b, 18, 80))
        base_fame = {owner.store.actor: owner.store.state.renown['dwFame_cur_value'] for owner in (b, c)}
        base_tokens = c.store.state.wallets.get('native_money_6', 0)
        self.assertTrue(c.request(0x5079, b'\0', flow=94))
        c.request(0xd47, struct.pack('>III', c.role['map_id'], 0, 0))
        from intro_protocol import build_generic_event
        for notice in raid.SHORTAGE_NOTICES:
            self.assertIn(build_generic_event(1, raid.EVENT, notice), self.sent[b.store.actor])
        shortage_end = opens + raid.ELITE_SECONDS + raid.SHORTAGE_SECONDS
        wall[0] = shortage_end-1
        self.flush(2, extra=(c,))
        self.assertFalse(manor.decode_world(world_path.read_bytes())['raids'][key]['closed'])
        wall[0] = shortage_end
        with patch.object(c.store, '_commit', side_effect=OSError('raid reward write')):
            self.flush(4, extra=(c,))
        self.assertNotIn('rewarded', c.store.state.social['manor_combat'][key])
        self.assertFalse(c.store.state.social['family_dkp'])
        c.call(lambda: setattr(c.c.family, 'next_review_poll', 0.0))
        self.flush(4, extra=(c,))
        for owner in (b, c):
            owner.request(0xd47, struct.pack('>III', owner.role['map_id'], 0, 0))
            self.assertIsNone(owner.call(lambda: owner.c.instances.context))
            owner.call(lambda: setattr(owner.c.family, 'next_review_poll', 0.0))
        self.flush(3, extra=(c,))
        self.assertEqual(balance(c), funds)
        self.assertNotIn('jade_spent', c.store.state.social['family_economy'])
        result = manor.decode_world(world_path.read_bytes())['raids'][key]
        self.assertEqual((result['closed'], result['winner'], result['honor']), (shortage_end, 2, [64, 51]))
        self.assertEqual(result['ranking'], [[b.store.actor, 1, 18, 64, 17], [c.store.actor, 2, 17, 51, 18]])
        self.assertIn(build_generic_event(1, raid.EVENT, raid.SHOW_RESULT), self.sent[b.store.actor])

        def dkp_reply(owner, mid, payload, decoder):
            packet = next(packet for packet in owner.request(mid, payload)
                          if struct.unpack_from('>I', packet, 4)[0] == mid+1)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(decoder), (0, len(packet)-12))
            return cpu

        for owner, guild, fame in ((b, beta, 480), (c, defender, 744)):
            cold = PurchaseStore(owner.store.path, owner.store.actor, owner.store.policies)
            self.assertEqual(cold.state.renown['dwFame_cur_value'], base_fame[owner.store.actor] + fame)
            self.assertEqual(cold.state.social['item_contributions'][f'{guild:016x}'], 300)
            self.assertTrue(cold.state.social['manor_combat'][key]['rewarded'])
            self.assertEqual(owner.call(lambda: owner.c.social.settle_manor_raid_rewards(wall[0])), [])
            ledger = cold.state.social['family_dkp'][f'{guild:016x}']
            self.assertEqual(ledger['activities'], [[shortage_end, 12, 50]])

            target = struct.pack('>Q', owner.store.actor)
            current = dkp_reply(owner, family.DKP_CURRENT_REQ, target, 0x3942020)
            self.assertEqual(tuple(current.read(OUTPUT+i, 8) for i in (0, 8, 16)), (owner.store.actor, 0, 50))
            detail = dkp_reply(owner, family.DKP_RECORD_REQ, target, 0x39e6720)
            self.assertEqual(tuple(detail.read(OUTPUT+i, n) for i, n in (
                (0, 8), (8, 8), (16, 4), (20, 4), (24, 4), (28, 8), (36, 4))),
                (owner.store.actor, guild, 1, shortage_end, 0, 50, 12))
            self.assertEqual([detail.read(OUTPUT+0x15b8+8*i, 8) for i in range(5)], [50, 50, 0, 50, 0])
            roster = dkp_reply(owner, family.DKP_MEMBERS_REQ, struct.pack('>BQ', 1, guild), 0x39e47d0)
            self.assertEqual((roster.read(OUTPUT, 1), roster.read(OUTPUT+1, 4), roster.read(OUTPUT+21, 8)),
                             (1, 1, 50))
        current = dkp_reply(a, family.DKP_CURRENT_REQ, struct.pack('>Q', a.store.actor), 0x3942020)
        self.assertEqual(current.read(OUTPUT+16, 8), 0)
        self.assertEqual(c.store.state.wallets['native_money_6'], base_tokens+240)
        history = decode(c.request(manor.HISTORY_REQ, bytes((site,)), flow=93)[0])
        self.assertEqual(history.read(OUTPUT+9, 4), 1)

        wall[0] = day + 2*DAY + raid.OPEN
        snapshot(1, day+2*DAY+raid.CLOSE, count=1)
        def replenish_b():
            state = copy.deepcopy(b.store.state)
            state.social['family_free_war'].update(day=day+2*DAY, power=2400)
            b.store._commit(state)
        b.call(replenish_b)
        submit(a, 5_000_000, 62)
        submit(a, 5_000_000, 63, expected=rejected, target=other_site)
        submit(b, 15_000_000, 64)
        submit(a, 5_000_000, 63, target=other_site)
        submit(a, 25_000_000, 65, expected=rejected)
        wall[0] = day + 7*DAY + raid.OPEN
        snapshot(1, day+7*DAY+raid.CLOSE)
        self.assertEqual((balance(a), balance(b)), (funds-5_000_000, funds-50_000_000))

    def test_manor_raid_commanders_share_waves_and_original_announcements(self):
        from actor_activity_state import DAY
        from additional_attributes import normalize_node_attributes
        import entity_protocol as entity
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_bids as bids
        import family_manor_raid as raid
        import family_manor_raid_guards as commanders
        import family_manor_treasure as treasure
        import family_protocol as family
        import family_resource_donation as donation
        import native_manor_raid_loot as loot
        from intro_protocol import build_generic_event
        from native_purchase_store import _FAMILY_JOURNAL, _replace_purchase_bytes
        from native_growth_profile import apply_sources
        from native_social import _read, _world
        from native_world_npcs import npc_actor_id
        from skill_support import build_cast_failure
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        day = week_start(1800000000)+DAY
        wall = [day-8*DAY]
        source, site = 10, 15
        points = commanders.scene(site)['points']
        target_map = battle.routes()[site]['map']
        instance = str(raid.instance_id(day, site))
        gem_kind, gem_life = 1, 12
        gem_item = treasure.ITEM_BASE+gem_kind

        def create(owner, camp):
            owner.store.wall_clock = lambda: wall[0]
            guild = self.create_league_guild(owner, camp)
            state = copy.deepcopy(owner.store.state)
            state.social['owned_family'].update(money=100_000_000, jade=2000)
            state.social['family_free_war'].update(day=wall[0], power=2400)
            owner.store._commit(state)
            return guild

        alpha = a.call(lambda: create(a, 5))
        beta = b.call(lambda: create(b, 6))

        def reseed():
            state = copy.deepcopy(a.store.state)
            state.social['owned_family']['tech'] = {'39': [2, 0, 0], '40': [3, 0, 0],
                                                    '41': [4, 0, 0], '49': [5, 0, 0]}
            a.store._commit(state)

        a.call(reseed)
        assign = struct.pack('>iQ', 1, a.store.actor)
        self.assertEqual(a.request(family.SET_CHANCELLORS_REQ, assign, flow=205)[0],
                         family.build_set_chancellors_result())
        outside = copy.deepcopy(a.c.profile)
        outside_hp = a.store.state.powers[0][0]
        boosted = apply_sources(outside, [normalize_node_attributes(dict(
            m_nHpMax=300, m_nWaigongAtkMin=18, m_nWaigongAtkMax=18, m_nNeigongAtkMin=9, m_nNeigongAtkMax=9,
            m_nWaigongDef=160, m_nNeigongDef=160, m_nLidao=15, m_nGengu=15, m_nQijin=15,
            m_nShenfa=15, m_nDongcha=15))])
        path = self.f.root / manor.DISTRIBUTION_FILE
        world = manor.blank_world(wall[0], {source: alpha, site: beta})
        world['treasure'] = dict(month=treasure.month_start(day), checked=day, sites={str(site): [gem_kind, gem_life]})
        path.write_bytes(manor.encode_world(world))
        wall[0] = day+raid.OPEN
        for owner in (a, b):
            results, _ = owner.call(lambda: owner.c.social.edit_family_elites(
                [owner.store.actor], grant=True, request_key='b'*64))
            self.assertEqual(results, [[owner.store.actor, 0]])
        self.assertEqual(a.request(bids.BID_REQ, struct.pack('>BBqi', raid.KIND, site, 500, 0), flow=208)[0],
                         bids.bid_reply(site=site))
        wall[0] = day+raid.FIGHT_START

        def notice(code):
            return build_generic_event(1, raid.EVENT, code)

        def move(owner):
            first = points[0]
            owner.x, owner.y = first['x']-100, first['y']
            owner.call(lambda: owner.sample(height=round(first['z'])-3000))

        def enter(owner, flow):
            self.assertEqual(owner.request(battle.ENTER_REQ, struct.pack('>iB', site, raid.KIND), flow=flow)[0],
                             battle.enter_reply(site, raid.KIND))
            result = owner.request(0xd47, struct.pack('>III', target_map, 0, 0))
            move(owner)
            return result

        def advance(seconds):
            until = self.now+seconds
            while self.now < until:
                self.now = min(self.now+.4, until)
                move(a)
                move(b)
                self.flush()

        def alive(owner):
            return owner.call(lambda: {mob['point_id']: mob['actor'] for mob in owner.c.world_mobs.state['mobs'].values()
                                       if mob['alive']})

        def native(packets, mid, codec=0x3c12130):
            decoded = {int.from_bytes(packet[4:8], 'big'): packet for packet in packets}
            self.assertIn(mid, decoded, [hex(op) for op in decoded])
            packet = decoded[mid]
            cpu = CPU(packet[12:])
            if codec == 0x3c12130:
                cpu.reg.update(rdx=mid, r8=STREAM)
            self.assertEqual(cpu.run(codec), (0, len(packet)-12))
            return cpu

        def bag(owner):
            return [sum(item.count for item in owner.store.state.items if item.template_id == template)
                    for template in raid.LOOT_ITEMS]

        def activate(owner, rid):
            return owner.request(entity.ACTIVATE_REQ, struct.pack('>iQQ', 1, rid, owner.store.actor))

        self.assertIn(notice(12963), enter(a, 209))
        self.assertIn(notice(12963), enter(b, 209))
        self.assertEqual(a.c.profile['fight'], boosted['fight'])
        self.assertEqual(a.c.profile['primary'], boosted['primary'])
        self.assertEqual(a.c.profile['_ratings'], outside['_ratings'])
        self.assertEqual(a.store.state.powers[0], (outside_hp, boosted['powers'][0]))
        self.assertNotIn('_manor_commander_ranks', b.c.profile)
        self.assertEqual(a.request(family.SET_CHANCELLORS_REQ, bytes(4), flow=206)[0],
                         family.build_set_chancellors_result())
        wall[0] += 1
        advance(.6)
        self.assertEqual(a.c.profile['fight'], outside['fight'])
        self.assertEqual(a.request(family.SET_CHANCELLORS_REQ, assign, flow=207)[0],
                         family.build_set_chancellors_result())
        wall[0] += 1
        advance(.6)
        self.assertEqual(a.c.profile['fight'], boosted['fight'])
        before_bag = bag(a)
        a.call(lambda: setattr(a.c.world_mobs.manor_guard_combat, 'rng', random.Random(1)))
        advance(.6)
        self.assertTrue(any(event == 'family_manor_counterattack' and row['damage'] > 0 for event, row in a.events))
        first_actor = next(iter(alive(a).values()))
        friendly = skill_request(ROOT, 210, first_actor, actor=b.store.actor, direction=0.)
        self.assertIn(build_cast_failure(ROOT, 210), b.dispatch(friendly))

        for wave, point in enumerate(points):
            key = str(point['point_id'])
            active = alive(a)
            self.assertEqual(set(active), {key})
            self.assertEqual(active, alive(b))
            maximum = commanders.point_definitions()[key]['hp']

            def seed_remaining_hp():
                state = copy.deepcopy(a.store.state)
                hits = state.social['manor_combat'][instance].setdefault('guard_hits', {})
                hits[key] = [maximum-1, 0]
                a.store._commit(state)

            a.call(seed_remaining_hp)
            self.now += 21
            advance(.6)
            a.call(lambda: setattr(a.c.world_mobs, 'rng', random.Random(0)))
            cast = skill_request(ROOT, 220+wave, active[key], actor=a.store.actor, direction=0.)
            a.dispatch(cast)
            advance(1.8)
            saved = _read(self.f.root, a.store.actor)['manor_combat'][instance]
            self.assertEqual(saved['guard_hits'][key][0], maximum, a.events[-12:])
            wall[0] += 1
            advance(.6)
            for owner in (a, b):
                self.assertEqual(self.sent[owner.store.actor].count(notice(commanders.DEFEATED_NOTICE)), wave+1)
            if wave+1 < len(points):
                for code in commanders.WAVES[wave+1][1]:
                    self.assertIn(notice(code), self.sent[b.store.actor])
            if wave in (0, 1):
                chests = [packet for packet in self.sent[a.store.actor] if int.from_bytes(packet[4:8], 'big') == entity.ENTER]
                chest = native(chests[-1:], entity.ENTER, 0x3954bf0)
                rid, find = chest.read(OUTPUT+4, 8), chest.read(OUTPUT+0x8a, 4)
                self.assertEqual((chest.read(OUTPUT, 4), chest.read(OUTPUT+0x71, 4), chest.read(OUTPUT+0x81, 1)),
                                 (loot.TEMPLATE, 1, 1))
                self.assertFalse(any(int.from_bytes(packet[4:8], 'big') == loot.OPEN for packet in activate(b, rid)))
                if wave == 0:
                    a.x -= 500
                    a.call(lambda: a.sample(height=round(point['z'])-3000))
                    self.assertFalse(any(int.from_bytes(packet[4:8], 'big') == loot.OPEN for packet in activate(a, rid)))
                    move(a)
                activation = activate(a, rid)
                self.assertIn(entity.build_activate_notify(rid, a.store.actor, 0), activation)
                opened = native(activation, loot.OPEN)
                self.assertEqual((opened.read(OUTPUT, 4), opened.read(OUTPUT+8, 8), opened.read(OUTPUT+16, 4)),
                                 (find, rid, 2))
                self.assertEqual(struct.unpack('<iiiiB', opened.bytes(OUTPUT+20, 17)), (0, 1, 3000006, 200, 1))
                self.assertEqual(struct.unpack('<iiiiB', opened.bytes(OUTPUT+37, 17)), (1, 1, 3000007, 2, 1))
                if wave == 0:
                    pick = struct.pack('>ii', find, 0)
                    before = path.read_bytes()
                    with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('loot journal')):
                        a.request(loot.PICK_REQ, pick)
                    self.assertEqual((bag(a), path.read_bytes()), (before_bag, before))
                    rsp = native(a.request(loot.PICK_REQ, pick), loot.PICK_RSP)
                    self.assertEqual(struct.unpack('<iiBiiB', rsp.bytes(OUTPUT, 18)), (find, 0, 1, 3000006, 200, 1))
                    a.request(loot.PICK_REQ, pick)
                    self.assertEqual(bag(a), [before_bag[0]+200, before_bag[1]])
                    native(a.request(loot.CLOSE_REQ, struct.pack('>i', find)), loot.CLOSE_RSP)
                    reopened = native(activate(a, rid), loot.OPEN)
                    self.assertEqual(reopened.read(OUTPUT+16, 4), 1)
                    self.assertEqual(reopened.read(OUTPUT+20, 4), 1)
                else:
                    pick = struct.pack('>iQQQ', find, rid, 0, 0)

                    def interrupt_world(file, data):
                        if file == path:
                            raise OSError('loot world write')
                        _replace_purchase_bytes(file, data)

                    with patch('native_purchase_store._replace_purchase_bytes', side_effect=interrupt_world):
                        pickup = a.request(loot.PICK_ALL_REQ, pick)
                    rsp = native(pickup, loot.PICK_ALL_RSP)
                    self.assertIn(entity.build_leave(rid), pickup)
                    self.assertEqual(struct.unpack('<iiQQQ', rsp.bytes(OUTPUT, 32)), (0, find, rid, 0, 0))
                    self.assertTrue((self.f.root / _FAMILY_JOURNAL).exists())
                    a.request(loot.PICK_ALL_REQ, pick)
                    self.assertEqual(bag(a), [before_bag[0]+400, before_bag[1]+2])
                    self.assertEqual(manor.world(self.f.root, {}, wall[0])['raids'][instance]['loot'], {'0': 1, '1': 3})
                    self.assertFalse((self.f.root / _FAMILY_JOURNAL).exists())
            if wave == 0:
                b.request(0x5079, bytes(1), flow=240)
                b.request(0xd47, struct.pack('>III', b.role['map_id'], 0, 0))
                self.assertIn(notice(12930), enter(b, 241))
                advance(.6)
                self.assertNotIn(key, alive(b))
        self.assertFalse(alive(a) or alive(b))

        for owner in (a, b):
            self.assertIn(notice(treasure.DROP_NOTICE), self.sent[owner.store.actor])
        self.assertEqual(treasure.at_site(manor.decode_world(path.read_bytes()), site), (0, 0))
        gem_find = (day//DAY << 8) | (site << 3) | loot.TREASURE_WAVE
        gem_rid = (3 << 48) | gem_find
        request_pick = struct.pack('>ii', gem_find, 0)
        for owner in (a, b):
            opened = native(activate(owner, gem_rid), loot.OPEN)
            self.assertEqual(struct.unpack('<iiiiB', opened.bytes(OUTPUT+20, 17)), (0, 1, gem_item, 1, 1))
        native(a.request(loot.PICK_REQ, request_pick, flow=245), loot.PICK_RSP)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == loot.PICK_RSP
                             for p in b.request(loot.PICK_REQ, request_pick, flow=246)))
        self.assertFalse(any(i.template_id == gem_item for i in b.store.state.items))
        gem = next(i for i in a.store.state.items if i.template_id == gem_item)
        self.assertEqual(gem.expire_time, day+gem_life*DAY+treasure.DAILY_CHECK)
        self.assertEqual(treasure.at_raid(manor.decode_world(path.read_bytes()), instance),
                         [gem_kind, gem_life, a.store.actor, gem.guid])
        wall[0] += 1
        advance(.6)
        a.request(0x5079, bytes(1), flow=247)
        self.assertFalse(any(i.template_id == gem_item for i in a.store.state.items))
        a.request(0xd47, struct.pack('>III', a.role['map_id'], 0, 0))
        self.assertEqual(a.c.profile['fight'], outside['fight'])
        self.assertEqual(a.store.state.powers[0][1], outside['powers'][0])
        enter(a, 248)
        self.assertEqual(a.c.profile['fight'], boosted['fight'])
        wall[0] += 1
        advance(.6)
        self.assertEqual(treasure.at_raid(manor.decode_world(path.read_bytes()), instance), [gem_kind, gem_life, 0, 0])
        self.assertEqual(self.sent[b.store.actor].count(notice(treasure.DROP_NOTICE)), 2)
        native(activate(a, gem_rid), loot.OPEN)
        native(a.request(loot.PICK_REQ, request_pick, flow=249), loot.PICK_RSP)
        self.assertEqual(sum(i.count for i in a.store.state.items if i.template_id == gem_item), 1)

        _, before_refund = _world(self.f.root)
        wall[0] = day+raid.FIGHT_END
        b.request(manor.INFO_REQ, bytes((site,)))
        closed = manor.decode_world(path.read_bytes())['raids'][instance]
        self.assertEqual((closed['winner'], closed['honor']), (2, [0, 0]))
        self.assertEqual(raid.unclaimed_resources(closed), [6_000_000, 40])
        final = _read(self.f.root, b.store.actor)
        _, families = _world(self.f.root)
        self.assertEqual((families[beta]['money']-before_refund[beta]['money'],
                          families[beta]['jade']-before_refund[beta]['jade']), (6_000_000, 40))
        self.assertEqual(final['family_economy']['jade_spent'], 10)

        self.flush()
        a.request(0xd47, struct.pack('>III', a.role['map_id'], 0, 0))
        a.request(0x4e25, struct.pack('>Ii', 27, 0), flow=250)
        a.request(0xd47, struct.pack('>III', 10010, 0, 0))
        a.x, a.y = donation.NPC_POINTS[(10010, 12195)]
        a.call(a.sample)
        self.flush()

        def ground():
            for _, payload in tuple(a.terrain.waiting.values()):
                points = [dict(row, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for row in payload['points']]
                self.assertTrue(a.terrain.receive(dict(payload, kind='npc_height_result', points=points)))

        a.call(ground)
        self.flush()
        npc = npc_actor_id(10010, 12195)
        self.assertTrue(a.call(lambda: a.c.npcs.family_resource_npc(npc)))

        family_key = f'{alpha:016x}'
        before_contribution = a.store.state.social['item_contributions'].get(family_key, 0)
        item = next(i for i in a.store.state.items if i.template_id == 3000007)
        packets = a.request(donation.REQUEST, struct.pack('>BQi', donation.BAG, 0, item.position))
        self.assertIn(donation.result(a.store.actor, donation.BAG), packets)
        self.assertEqual(bag(a)[1], before_bag[1]+2-item.count)
        self.assertGreater(a.store.state.social['item_contributions'][family_key], before_contribution)
        hand_in = struct.pack('>BQi', donation.NPC_PERSONAL, npc, 0)
        before = path.read_bytes(), a.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('gem deposit')):
            rejected = a.request(donation.REQUEST, hand_in, flow=251)
        self.assertIn(donation.result(a.store.actor, donation.NPC_PERSONAL, family.LOCAL_REJECT), rejected)
        self.assertEqual((path.read_bytes(), a.store.path.read_bytes()), before)
        for _ in range(2):
            deposit = a.request(donation.REQUEST, hand_in, flow=251)
            self.assertIn(donation.result(a.store.actor, donation.NPC_PERSONAL), deposit)
        world = manor.decode_world(path.read_bytes())
        self.assertEqual(treasure.at_site(world, source), [gem_kind, gem_life-treasure.TRANSFER_COST])
        self.assertIsNone(treasure.at_raid(world, instance))
        self.assertFalse(any(i.template_id == gem_item for i in a.store.state.items))

    def test_manor_hire_native_transaction_and_guard_roles(self):
        from actor_activity_state import DAY
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_bids as bids
        import family_manor_buildings as buildings
        import family_manor_guards as guards
        import family_protocol as family
        import family_union as union
        from native_player_combat_damage import quote as player_quote
        from native_purchase_store import _FAMILY_JOURNAL, _replace_purchase_bytes
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        site, kind = 14, 3
        maps = guards.rules()['sites'][str(site)]
        buyer_role = dict(b.role, actor_id=b.store.actor+1, name='雇佣守卫帮众', map_id=maps['map'])
        save_roles(self.f.root/'offline_roles.json', [a.role, b.role, buyer_role])
        buyer = ConnectionOwner(self, buyer_role, 10300)
        self.addCleanup(buyer.close)
        day = week_start(1800000000)+2*DAY
        wall = [day-8*DAY]

        def prepare(owner):
            owner.store.wall_clock = lambda: wall[0]
            guild = self.create_league_guild(owner, 6)
            state = copy.deepcopy(owner.store.state)
            state.social['owned_family']['money'] = 10_000_000
            owner.store._commit(state)
            return guild

        attacker = a.call(lambda: prepare(a))
        defender = b.call(lambda: prepare(b))
        buyer.call(lambda: setattr(buyer.store, 'wall_clock', lambda: wall[0]))
        buyer.call(lambda: buyer.c.social.join_alliance(buyer.store.actor, 6))
        b.call(lambda: b.c.social.invite_to_family(buyer.store.actor, 'c'*64))
        buyer.call(lambda: buyer.c.social.answer_family_invitation(b.store.actor, defender, True, 'd'*64))

        def fund_buyer():
            state = copy.deepcopy(buyer.store.state)
            state.wallets['silver'] = 100_000
            buyer.store._commit(state)

        buyer.call(fund_buyer)
        path = self.f.root / manor.DISTRIBUTION_FILE
        path.write_bytes(manor.encode_world(manor.blank_world(wall[0], {site: defender})))
        before = path.read_bytes()
        hire = struct.pack('>BBiBiBiBi', site, 1, 3, 0, 1, 1, 1, 2, 1)
        rejected = guards.hire_reply(site, error=family.LOCAL_REJECT)
        self.assertEqual(buyer.request(guards.HIRE_REQ, hire, flow=200)[0], rejected)

        def completed_building():
            state = copy.deepcopy(b.store.state)
            estate = buildings.project(manor.sites()[site], None, wall[0])
            estate['buildings']['1'] = dict(kind=guards.BUILDING_KIND, level=1, exp=0, started=0, paused=False, pauses=0)
            state.social['owned_family']['manor'] = estate
            state.social['family_union']['owned']['000000000000002a'] = dict(
                name='领地测试联盟', word='领地', members=[defender, attacker], created_at=wall[0])
            b.store._commit(state)

        b.call(completed_building)
        self.assertEqual(buyer.c.npcs.map_id, maps['map'])
        self.assertEqual(a.request(guards.HIRE_REQ, hire, flow=200)[0], rejected)

        def interrupt_journal(file, payload):
            if file.name == _FAMILY_JOURNAL:
                raise OSError('guard hire journal')
            return _replace_purchase_bytes(file, payload)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=interrupt_journal):
            self.assertEqual(buyer.request(guards.HIRE_REQ, hire, flow=201)[0], rejected)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(buyer.store.state.wallets['silver'], 100_000)
        self.assertEqual(b.store.state.social['owned_family']['money'], 10_000_000)

        def interrupt_world(file, payload):
            if file == path:
                raise OSError('guard hire world update')
            return _replace_purchase_bytes(file, payload)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=interrupt_world):
            self.assertEqual(buyer.request(guards.HIRE_REQ, hire, flow=201)[0], rejected)
        self.assertTrue((path.parent/_FAMILY_JOURNAL).is_file())
        packets = buyer.request(guards.HIRE_REQ, hire, flow=201)
        self.assertEqual(packets[0], guards.hire_reply(site, ((0, 1), (1, 1), (2, 1))))
        cpu = CPU(packets[0][8:])
        self.assertEqual(cpu.run(0x3a598b0), (0, len(packets[0])-8))
        self.assertEqual((cpu.read(OUTPUT+4, 4), cpu.read(OUTPUT+8, 1), cpu.read(OUTPUT+9, 4)), (0, site, 3))
        self.assertFalse((path.parent/_FAMILY_JOURNAL).exists())
        self.assertEqual(buyer.request(guards.HIRE_REQ, hire, flow=201)[0], packets[0])
        roster = {'0': [0], '1': [0], '2': [0]}
        self.assertEqual(manor.decode_world(path.read_bytes())['guards'][site], roster)
        self.assertEqual(buyer.store.state.wallets['silver'], 50_000)
        self.assertEqual(b.store.state.social['owned_family']['money'], 9_400_000)
        self.assertEqual(buyer.request(guards.HIRE_REQ, hire, flow=202)[0], rejected)
        page = buyer.request(union.EVENT_REQ, struct.pack('>Biii', 0, 0, 0, 10))[0]
        history = CPU(page[8:])
        self.assertEqual(history.run(0x3a42d60), (0, len(page)-8))
        base = OUTPUT+0x15
        self.assertEqual(tuple(history.read(OUTPUT+i, size) for i, size in (
            (0x11, 4), (0x15, 4), (0x19, 1))), (1, 13, site))
        self.assertEqual(history.read(base+0x45, 4), 3)
        self.assertEqual([(history.read(base+0x49+5*i, 1), history.read(base+0x4a+5*i, 4)) for i in range(3)],
                         [(0, 1), (1, 1), (2, 1)])

        wall[0] = bids.window(day, kind)[0]
        for owner in (a, b):
            results, _ = owner.call(lambda: owner.c.social.edit_family_elites(
                [owner.store.actor], grant=True, request_key='b'*64))
            self.assertEqual(results, [[owner.store.actor, 0]])
        self.assertEqual(a.request(bids.BID_REQ, struct.pack('>BBqi', kind, site, 500, 0), flow=203)[0],
                         bids.bid_reply(site=site, kind=kind))
        wall[0] = day+DAY+bids.FIGHT_START
        target_map = battle.routes()[site]['map']
        for owner in (a, b):
            self.assertEqual(owner.request(battle.ENTER_REQ, struct.pack('>iB', site, kind), flow=204)[0],
                             battle.enter_reply(site, kind))
            owner.request(0xd47, struct.pack('>III', target_map, 0, 0))

        def move(owner, point, offset=0):
            owner.x, owner.y = point['x'] + offset, point['y']
            owner.call(lambda: owner.sample(height=round(point['z'])-3000))

        def set_hp(owner, hp):
            state = copy.deepcopy(owner.store.state)
            state.powers[0] = (hp, state.powers[0][1])
            owner.store._commit(state)
            owner.c.active[2]._restore()

        archer, healer, physician = guards.scene(site, roster)['points']
        heal_start, maximum = b.state()['hp'][1]//2, b.state()['hp'][1]
        b.call(lambda: set_hp(b, heal_start))
        move(a, archer, -90)
        move(b, healer)
        a.call(lambda: setattr(a.c.world_mobs.manor_guard_combat, 'rng', random.Random(1)))
        self.flush(3)
        self.assertTrue(any(event == 'family_manor_counterattack' and row['damage'] > 0 for event, row in a.events),
                        [row for event, row in a.events[-15:]])
        self.assertEqual(b.state()['hp'][0], heal_start+maximum//20)
        self.assertFalse(buyer.store.state.social['manor_combat'])

        move(b, physician)
        move(a, physician, -90)
        self.flush(4)
        with patch('native_player_combat_damage.quote', wraps=player_quote) as quoted:
            a.dispatch(skill_request(ROOT, 205, b.store.actor, actor=a.store.actor, direction=0.))
            for _ in range(5):
                self.now += .4
                move(a, physician, -90)
                move(b, physician)
                self.flush()
        self.assertTrue(any(args[4].hp_damage_multiplier == .9 for args, _ in quoted.call_args_list),
                        a.events[-10:])

        self.now += 2
        a.call(lambda: set_hp(a, 1))
        a.call(lambda: setattr(a.c.world_mobs.manor_guard_combat, 'rng', random.Random(1)))
        move(a, archer, -90)
        self.flush(3)
        self.assertEqual(a.state()['hp'][0], 0)
        self.assertEqual(a.store.state.social['manor_revive_at'], wall[0]+5)
        record = a.store.state.social['manor_combat'][str(battle.instance_id(day, site))]
        self.assertEqual((record['deaths'], record.get('killers')), (1, None))
        wall[0] += 5
        self.flush(3)
        self.assertEqual(a.state()['hp'][0], a.state()['hp'][1])

    def test_manor_guards_share_spawn_damage_and_defeat(self):
        from actor_activity_state import DAY
        from camp_protocol import decode_camp_info_body
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_bids as bids
        import family_manor_guards as guards
        from native_social import _read
        from skill_support import build_cast_failure
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        third_role = dict(a.role, actor_id=b.store.actor+1, name='守卫战第二攻方')
        save_roles(self.f.root/'offline_roles.json', [a.role, b.role, third_role])
        helper = ConnectionOwner(self, third_role, 10300)
        self.addCleanup(helper.close)
        day = week_start(1800000000) + 2*DAY
        wall = [day-8*DAY]
        site, kind = 7, 3
        roster = {'0': [0, 2]}
        point = guards.scene(site, {'0': [0]})['points'][0]
        point_key = str(point['point_id'])
        target_map = battle.routes()[site]['map']
        instance = str(battle.instance_id(day, site))

        def prepare(owner):
            owner.store.wall_clock = lambda: wall[0]
            guild = self.create_league_guild(owner)
            draft = copy.deepcopy(owner.store.state)
            draft.social['owned_family']['money'] = 10_000_000
            owner.store._commit(draft)
            return guild

        alpha, beta = (owner.call(lambda: prepare(owner)) for owner in (a, b))
        helper.call(lambda: setattr(helper.store, 'wall_clock', lambda: wall[0]))
        helper.call(lambda: helper.c.social.join_alliance(helper.store.actor, 5))
        a.call(lambda: a.c.social.invite_to_family(helper.store.actor, 'c'*64))
        helper.call(lambda: helper.c.social.answer_family_invitation(a.store.actor, alpha, True, 'd'*64))
        path = self.f.root / manor.DISTRIBUTION_FILE
        world = manor.blank_world(wall[0], {site: beta})
        world['guards'][site] = roster
        path.write_bytes(manor.encode_world(world))
        wall[0] = bids.window(day, kind)[0]
        for owner in (a, b):
            ids = [a.store.actor, helper.store.actor] if owner is a else [b.store.actor]
            results, _ = owner.call(lambda: owner.c.social.edit_family_elites(
                ids, grant=True, request_key='b'*64))
            self.assertEqual(results, [[actor, 0] for actor in ids])
        self.assertEqual(a.request(bids.BID_REQ, struct.pack('>BBqi', kind, site, 500, 0), flow=100)[0],
                         bids.bid_reply(site=site, kind=kind))
        wall[0] = day+DAY+bids.FIGHT_START

        def enter(owner, flow):
            cmd = struct.pack('>iB', site, kind)
            self.assertEqual(owner.request(battle.ENTER_REQ, cmd, flow=flow)[0], battle.enter_reply(site, kind),
                             [row for event, row in owner.events if event == 'family_manor_entry_failed'])
            arrival = owner.request(0xd47, struct.pack('>III', target_map, 0, 0))
            camp = next(packet for packet in reversed(arrival) if packet[4:8] == struct.pack('>I', 0x100f))
            self.assertEqual(decode_camp_info_body(camp[12:]).hostile(10), owner is not b)
            owner.x, owner.y = point['x']-90, point['y']
            owner.call(lambda: owner.sample(height=round(point['z'])-3000))

        def guard(owner, actor):
            return owner.call(lambda: copy.deepcopy(owner.c.world_mobs.state['mobs'].get(actor)))

        def advance(seconds):
            until = self.now+seconds
            while self.now < until:
                self.now = min(self.now+.4, until)
                for owner in (a, b, helper):
                    owner.call(lambda: owner.sample(height=round(point['z'])-3000))
                self.flush(extra=(helper,))

        enter(a, 130)
        enter(b, 130)
        enter(helper, 130)
        self.flush(3, extra=(helper,))
        actor = a.call(lambda: a.c.world_mobs.entries[point_key]['actor'])
        self.assertEqual(b.call(lambda: b.c.world_mobs.entries[point_key]['actor']), actor)
        self.assertEqual(helper.call(lambda: helper.c.world_mobs.entries[point_key]['actor']), actor)
        self.assertTrue(guard(a, actor)['enemy'])
        self.assertFalse(guard(b, actor)['enemy'])
        full = guard(a, actor)['hp'][1]
        blocked = skill_request(ROOT, 131, actor, actor=b.store.actor, direction=0.)
        self.assertIn(build_cast_failure(ROOT, 131), b.dispatch(blocked))
        self.assertEqual(guard(b, actor)['hp'], (full, full))

        a.call(lambda: setattr(a.c.world_mobs, 'rng', random.Random(0)))
        strike = skill_request(ROOT, 132, actor, actor=a.store.actor, direction=0.)
        a.dispatch(strike)
        advance(1.5)
        hp = guard(a, actor)['hp'][0]
        self.assertLess(hp, full, a.events[-15:])
        advance(.6)
        self.assertEqual(guard(b, actor)['hp'], (hp, full))
        self.assertEqual(guard(helper, actor)['hp'], (hp, full))
        record = _read(self.f.root, a.store.actor)['manor_combat'][instance]
        self.assertEqual(record['guard_hits'][point_key][0], full-hp)
        self.assertEqual(record['deaths'], 0)

        def prepare_lethal():
            draft = copy.deepcopy(a.store.state)
            draft.social['manor_combat'][instance]['guard_hits'][point_key][0] = full-1
            a.store._commit(draft)

        a.call(prepare_lethal)
        self.now += 31
        advance(.6)
        helper.call(lambda: setattr(helper.c.world_mobs, 'rng', random.Random(0)))
        lethal = skill_request(ROOT, 133, actor, actor=helper.store.actor, direction=0.)
        with patch.object(helper.store, '_commit', side_effect=OSError('guard hit write')) as save:
            helper.dispatch(lethal)
            advance(1.5)
        self.assertTrue(save.called)
        self.assertEqual(_read(self.f.root, a.store.actor)['manor_combat'][instance]['guard_hits'][point_key][0], full-1)
        self.assertNotIn('guard_hits', _read(self.f.root, helper.store.actor)['manor_combat'][instance])
        self.assertEqual(guard(b, actor)['hp'][0], 1)
        lethal = skill_request(ROOT, 134, actor, actor=helper.store.actor, direction=0.)
        helper.dispatch(lethal)
        advance(2.1)
        self.assertEqual(_read(self.f.root, helper.store.actor)['manor_combat'][instance]['guard_hits'][point_key][0], 1)
        fallen = guard(b, actor)
        self.assertTrue(fallen is None or not fallen['alive'])

        def counts(owner):
            packet = owner.request(manor.INFO_REQ, bytes((site,)))[0]
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a598b0), (0, len(packet)-8))
            return cpu.read(OUTPUT+8+0x1b6f, 4), cpu.read(OUTPUT+8+0x1b74, 4)

        self.assertEqual(counts(b), (1, 1))
        b.request(0x5079, bytes(1), flow=135)
        b.request(0xd47, struct.pack('>III', b.role['map_id'], 0, 0))
        enter(b, 136)
        self.flush(2)
        self.assertIsNone(guard(b, actor))
        wall[0] = day+DAY+bids.FIGHT_END
        self.assertEqual(counts(b), (1, 1))
        self.assertEqual(manor.decode_world(path.read_bytes())['guards'][site], {'0': [2]})

    def test_manor_challenge_elites_enter_fight_and_revive_in_the_same_instance(self):
        import json
        from actor_activity_state import DAY
        import family_dkp as dkp
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_bids as bids
        import family_manor_imprints as imprints
        import family_protocol as family
        from native_career_speed_owner import decode as decode_speed
        from native_player_combat_damage import quote as damage_quote
        from native_social import _read
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start
        from intro_protocol import build_generic_event

        a, b = self.a, self.b
        third_role = dict(a.role, actor_id=b.role['actor_id']+1, name='领地战助攻')
        save_roles(self.f.root/'offline_roles.json', [a.role, b.role, third_role])
        helper = ConnectionOwner(self, third_role, 10300)
        self.addCleanup(helper.close)
        day = week_start(1800000000) + 2 * DAY
        wall = [day - 8 * DAY]
        site, kind = 7, 3
        target_map = battle.routes()[site]['map']
        instance = battle.instance_id(day, site)

        def prepare(owner):
            store = owner.store
            store.wall_clock = lambda: wall[0]
            guild = self.create_league_guild(owner)
            draft = copy.deepcopy(store.state)
            draft.social['owned_family']['money'] = 10_000_000
            store._commit(draft)
            return guild

        def grant_elite(owner):
            return owner.c.social.edit_family_elites([owner.store.actor], grant=True, request_key='b'*64)

        alpha, beta = (owner.call(lambda: prepare(owner)) for owner in (a, b))
        helper.call(lambda: setattr(helper.store, 'wall_clock', lambda: wall[0]))
        helper.call(lambda: helper.c.social.join_alliance(helper.store.actor, 5))
        a.call(lambda: a.c.social.invite_to_family(helper.store.actor, 'c'*64))
        helper.call(lambda: helper.c.social.answer_family_invitation(a.store.actor, alpha, True, 'd'*64))
        (self.f.root / manor.DISTRIBUTION_FILE).write_text(
            json.dumps(dict(version=1, distributed_at=wall[0], owners={site: beta})), encoding='ascii')
        wall[0] = bids.window(day, kind)[0]
        self.assertEqual(a.request(bids.BID_REQ, struct.pack('>BBqi', kind, site, 500, 0), flow=100)[0],
                         bids.bid_reply(site=site, kind=kind))
        body = struct.pack('>iB', site, kind)
        decoder = CPU(struct.pack('>I', battle.ENTER_REQ) + body)
        self.assertEqual(decoder.run(0x3a598b0), (0, 9))
        a.call(lambda: grant_elite(a))
        opens = day + DAY + bids.FIGHT_START
        loadouts = {
            a.store.actor: [[101, 0], [102, 0], [103, 0], [104, 1], [105, 0], [106, 2], [124, 2]],
            b.store.actor: [[101, 1], *[[tid, 0] for tid in range(102, 110)], [127, 2]],
        }

        def save_imprints(owner):
            draft = copy.deepcopy(owner.store.state)
            draft.social['manor_imprint'] = dict(week=week_start(opens), resets=0,
                                                 selected=loadouts[owner.store.actor], receipts={})
            draft.wallets['silver'] = 25_000_000
            owner.store._commit(draft)

        pools = {owner.store.actor: owner.state()['hp'] for owner in (a, b)}
        base_hp = {actor: hp[1] for actor, hp in pools.items()}
        base_hit = a.c.profile['fight'][38]
        base_speed = {owner.store.actor: decode_speed(next(p for p in owner.c.roles.scene_packets
                      if len(p) == 32 and p[4:8] == b'\x00\x00\x0d\xa3' and p[22] == 11))['walk'] for owner in (a, b)}
        for owner in (a, b):
            owner.call(lambda: save_imprints(owner))
            self.assertEqual(owner.state()['hp'][1], base_hp[owner.store.actor])
        wall[0] = opens - 1
        self.assertEqual(a.request(battle.ENTER_REQ, body, flow=102)[0], battle.enter_reply(site, kind, -120008))
        wall[0] = opens
        self.assertEqual(b.request(battle.ENTER_REQ, body, flow=102)[0], battle.enter_reply(site, kind, -120008))
        self.assertIsNone(b.call(lambda: b.c.instances.context))
        b.call(lambda: grant_elite(b))
        a.call(lambda: a.c.social.edit_family_elites([helper.store.actor], grant=True, request_key='e'*64))
        def train_defender():
            draft = copy.deepcopy(b.store.state)
            draft.social['owned_family']['tech'] = {'39': [2, 0, 0]}
            b.store._commit(draft)

        b.call(train_defender)
        self.assertEqual(b.request(family.SET_CHANCELLORS_REQ, struct.pack('>iQ', 1, b.store.actor), flow=108)[0],
                         family.build_set_chancellors_result())
        self.assertEqual(a.request(0x3f4, struct.pack('>I', battle.routes()[site]['plane']), flow=103)[0][4:8],
                         struct.pack('>I', 0x3f5))

        for index, owner in ((1, a), (2, b), (1, helper)):
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('test travel write')):
                self.assertEqual(owner.request(battle.ENTER_REQ, body, flow=104)[0],
                                 battle.enter_reply(site, kind, -120008))
            self.assertIsNone(owner.call(lambda: owner.c.instances.context))
            packets = owner.request(battle.ENTER_REQ, body, flow=104)
            decoded = CPU(packets[0][8:])
            self.assertEqual(decoded.run(0x3a598b0), (0, len(packets[0])-8))
            self.assertEqual((decoded.read(OUTPUT+4, 4), decoded.read(OUTPUT+8, 1), decoded.read(OUTPUT+9, 4)),
                             (site, kind, 0))
            self.assertEqual(owner.request(battle.ENTER_REQ, body, flow=104), [])
            scene = owner.call(lambda: owner.c.instances.context)
            self.assertEqual((scene['id'], scene['map_id'], scene['phase']), (instance, target_map, 'loading'))
            self.assertEqual(scene['location'], battle.destination(site, index))
            self.assertNotIn(str(instance), _read(self.f.root, owner.store.actor)['manor_combat'])
            arrival = owner.request(0xd47, struct.pack('>III', target_map, 0, 0))
            self.assertEqual(owner.call(lambda: owner.c.instance_id), instance)
            if owner is not helper:
                key = owner.store.actor
                hp_bonus, speed_bonus = (125, 60) if owner is a else (525, 30)
                self.assertEqual(owner.state()['hp'], (pools[key][0], base_hp[key]+hp_bonus))
                speeds = [decode_speed(p)['walk'] for p in arrival
                          if len(p) == 32 and p[4:8] == b'\x00\x00\x0d\xa3' and p[22] == 11]
                self.assertEqual(speeds[-1], base_speed[key]+speed_bonus)
            self.assertEqual(_read(self.f.root, owner.store.actor)['manor_combat'][str(instance)],
                             dict(day=day, site=site, pair=[alpha, beta], side=index, deaths=0))
            owner.x, owner.y = 152000 + index * 100, 140000
            owner.call(owner.sample)
        self.assertEqual(a.c.profile['fight'][38], base_hit+120)
        self.assertEqual(a.c.profile['_manor_imprint_resonances'], 2)

        self.flush(4, extra=(helper,))
        help_hit = skill_request(ROOT, 112, b.store.actor, actor=helper.store.actor, direction=0.)
        helper.dispatch(help_hit)
        self.flush(4, extra=(helper,))
        self.assertTrue(0 < b.state()['hp'][0] < b.state()['hp'][1])
        saved = _read(self.f.root, b.store.actor)['manor_combat'][str(instance)]
        self.assertEqual(saved['contacts'], {str(helper.store.actor): opens})
        self.assertNotIn('assists', saved)

        def lower_defender_hp():
            draft = copy.deepcopy(b.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            b.store._commit(draft)
            b.c.active[2]._restore()

        b.call(lower_defender_hp)
        self.flush(4, extra=(helper,))
        mode, = (p for p in a.request(0xc78, struct.pack('>i', 3)) if p[4:8] == struct.pack('>I', 0xc77))
        self.assertEqual(struct.unpack('>ii', mode[12:]), (-120008, 4))
        with patch('native_player_combat_damage.quote', wraps=damage_quote) as quoted:
            lethal, cast_packets = self.cast(105)
            self.flush(5, extra=(helper,))
        self.assertTrue(any(args[3].outgoing_hp_multiplier == 1.2 and args[4].max_hp == base_hp[b.store.actor]+525
                            and args[4].hp_damage_multiplier == .8
                            for args, _ in quoted.call_args_list))
        a.dispatch(lethal)
        self.flush(2, extra=(helper,))
        self.assertEqual(b.state()['hp'][0], 0,
                         (cast_packets, [(name, row) for owner in (a, b) for name, row in owner.events
                                         if 'combat' in name or 'skill_cast' in name or 'entry_rejected' in name]))
        saved = _read(self.f.root, b.store.actor)
        self.assertEqual(saved['manor_combat'][str(instance)]['deaths'], 1)
        self.assertEqual(saved['manor_combat'][str(instance)]['losses'], [opens])
        self.assertEqual(saved['manor_combat'][str(instance)]['commander_losses'], [opens])
        self.assertEqual(saved['manor_combat'][str(instance)]['killers'], {str(a.store.actor): 1})
        self.assertEqual(saved['manor_combat'][str(instance)]['assists'], {str(helper.store.actor): 1})
        self.assertNotIn('contacts', saved['manor_combat'][str(instance)])
        self.assertFalse(saved['league_hits'] or saved['xiaoye_pvp'])
        self.assertEqual(_read(self.f.root, a.store.actor)['manor_combat'][str(instance)]['deaths'], 0)
        self.assertGreater(saved['manor_revive_at'], wall[0])
        wall[0] = saved['manor_revive_at']
        self.flush(4, extra=(helper,))
        self.assertEqual(b.state()['hp'][0], b.state()['hp'][1])
        self.assertEqual(_read(self.f.root, b.store.actor)['manor_revive_at'], 0)
        revived, = (packet for packet in self.sent[b.store.actor] if packet[4:8] == struct.pack('>I', 0x53d))
        point = battle.destination(site, 2, revive=True)
        self.assertEqual(struct.unpack_from('>3iB', revived, 28), tuple(point[axis] for axis in ('x','y','z','layer')))
        wall[0] = opens+60
        self.flush(3, extra=(helper,))
        panel = next(packet for packet in reversed(self.sent[a.store.actor])
                     if packet[4:8] == struct.pack('>I', 0x138b) and packet[16:20] == struct.pack('>I', battle.EVENT))
        event = struct.unpack_from('>32i', panel, 24)
        self.assertEqual((event[1], event[4], event[5]), (site, 896, 900))
        for owner in (a, b):
            notice = build_generic_event(1, battle.EVENT, 20003)
            self.assertEqual(self.sent[owner.store.actor].count(notice), 1)
        for hint in (20116, 20124):
            self.assertIn(build_generic_event(1, battle.EVENT, hint), self.sent[a.store.actor])
        count = struct.unpack_from('>I', panel, 8608)[0]
        self.assertEqual(count, 3)
        scores = {}
        for i in range(count):
            actor, *slots = struct.unpack_from('>Q40i', panel, 8612+168*i)
            scores[actor] = slots
        self.assertEqual((scores[a.store.actor][3], scores[a.store.actor][5]), (1, 2))
        self.assertEqual((scores[helper.store.actor][2], scores[helper.store.actor][3]), (1, 0))
        self.assertEqual((scores[b.store.actor][1], scores[b.store.actor][5], scores[b.store.actor][6]), (999, 3, 1))

        self.assertTrue(b.request(0x5079, b'\0', flow=109))
        self.assertEqual(b.request(0x5079, b'\0', flow=109), [])
        self.assertTrue(b.store.state.travel['pending']['manor_early_exit'])
        self.assertNotIn('early_exits', _read(self.f.root, b.store.actor)['manor_combat'][str(instance)])
        b.call(b.c.travel.cancel_pending)
        resumed = b.request(0xd47, struct.pack('>III', target_map, 0, 0))
        speeds = [decode_speed(p)['walk'] for p in resumed
                  if len(p) == 32 and p[4:8] == b'\x00\x00\x0d\xa3' and p[22] == 11]
        self.assertEqual(speeds[-1], base_speed[b.store.actor]+30)
        self.assertNotIn('early_exits', _read(self.f.root, b.store.actor)['manor_combat'][str(instance)])
        self.assertTrue(b.request(0x5079, b'\0', flow=110))
        b.request(0xd47, struct.pack('>III', b.role['map_id'], 0, 0))
        b.request(0xd47, struct.pack('>III', b.role['map_id'], 0, 0))
        record = _read(self.f.root, b.store.actor)['manor_combat'][str(instance)]
        self.assertEqual((record['early_exits'], battle.personal_morale(record)), (1, 994))
        self.assertEqual(b.state()['hp'][1], base_hp[b.store.actor])
        self.assertEqual(b.request(battle.ENTER_REQ, body, flow=111)[0], battle.enter_reply(site, kind))
        reentry = b.request(0xd47, struct.pack('>III', target_map, 0, 0))
        self.assertEqual(b.state()['hp'][1], base_hp[b.store.actor]+525)
        panel = next(packet for packet in reentry if packet[4:8] == struct.pack('>I', 0x138b)
                     and packet[16:20] == struct.pack('>I', battle.EVENT))
        self.assertEqual(struct.unpack_from('>32i', panel, 24)[4:6], (896, 900))
        for i in range(struct.unpack_from('>I', panel, 8608)[0]):
            actor, *slots = struct.unpack_from('>Q40i', panel, 8612+168*i)
            if actor == b.store.actor:
                self.assertEqual((slots[1], slots[6]), (994, 6))
                break
        else:
            self.fail('帮派领地面板缺少重入角色')
        reset_body = struct.pack('>2i', imprints.DIPAN, 0)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test active imprint reset')):
            failed = a.request(imprints.RESET_REQ, reset_body, flow=113)
        self.assertEqual(failed[0], imprints.result(imprints.RESET_REQ, error=family.LOCAL_REJECT))
        self.assertEqual(a.state()['hp'][1], base_hp[a.store.actor]+125)
        self.assertEqual(a.c.profile['_manor_imprint_resonances'], 2)
        reset = a.request(imprints.RESET_REQ, reset_body, flow=113)
        self.assertEqual(reset[0], imprints.result(imprints.RESET_REQ))
        self.assertEqual(a.state()['hp'][1], base_hp[a.store.actor])
        self.assertEqual(a.c.profile['fight'][38], base_hit)
        self.assertEqual(a.store.state.wallets['silver'], 5_000_000)
        wall[0] = opens+600
        self.flush(3, extra=(helper,))
        for owner in (a, b, helper):
            draft = owner.call(lambda: owner.store.state.travel)
            self.assertIsNone(draft['instance'])
            self.assertEqual(draft['pending']['scope'], 'instance_exit')
            self.assertEqual(draft['pending']['target']['map_id'], owner.role['map_id'])
            self.assertEqual(owner.request(battle.ENTER_REQ, body, flow=106)[0],
                             battle.enter_reply(site, kind, -120008))
            owner.request(0xd47, struct.pack('>III', owner.role['map_id'], 0, 0))
            self.assertEqual(owner.call(lambda: owner.c.instance_id), 0)
        self.assertEqual(_read(self.f.root, b.store.actor)['manor_combat'][str(instance)]['early_exits'], 1)
        self.assertEqual(b.state()['hp'][1], base_hp[b.store.actor])
        result = json.loads((self.f.root / manor.DISTRIBUTION_FILE).read_bytes())['results'][str(instance)]
        self.assertEqual((result['winner'], result['morale'], result['captured']), (1, [0, 0], alpha))
        raw = a.request(battle.HISTORY_REQ, bytes((site,)), flow=107)[0]
        history = CPU(raw[8:])
        self.assertEqual(history.run(0x3a598b0), (0, len(raw)-8))
        self.assertEqual((history.read(OUTPUT+8, 1), history.read(OUTPUT+9, 4)), (site, 1))
        self.assertEqual(history.read(OUTPUT+13, 4), wall[0])
        self.assertIn(result['names'][0].encode() + b'\0', raw)
        self.assertIn(result['names'][1].encode() + b'\0', raw)
        self.assertEqual(raw[-5:], bytes((0, kind, 0, 0, 1)))
        for owner, guild in ((a, alpha), (b, beta), (helper, alpha)):
            actor = owner.store.actor
            records = dkp.pvp_records(_read(self.f.root, actor), guild, wall[0])
            self.assertEqual(records, [(result['ended'], dkp.ACTIVITY, 20, dkp.MANOR_CHALLENGE)])
            reply = owner.request(family.DKP_RECORD_REQ, struct.pack('>Q', actor))[0]
            decoded = CPU(reply[12:])
            self.assertEqual(decoded.run(0x39E6720), (0, len(reply)-12))
            self.assertEqual(struct.unpack('<iiqi', decoded.bytes(OUTPUT+20, 20)), records[0])

    def test_manor_main_fort_repairs_charge_each_tier_and_show_contributions(self):
        import json
        from actor_activity_state import DAY, day_start
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_bids as bids
        import family_protocol as family
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        day = week_start(1800000000) + 2*DAY
        wall = [day - 8*DAY]
        site, kind = 10, 2
        route = battle.routes()[site]
        funds = 300_000_000

        def prepare(owner):
            store = owner.store
            store.wall_clock = lambda: wall[0]
            guild = self.create_league_guild(owner)
            state = copy.deepcopy(store.state)
            state.social['owned_family'].update(level=7, money=funds)
            store._commit(state)
            return guild

        alpha, bravo = (owner.call(lambda: prepare(owner)) for owner in (a, b))
        path = self.f.root / manor.DISTRIBUTION_FILE
        path.write_text(json.dumps(dict(version=1, distributed_at=wall[0], owners={1: alpha, site: bravo})),
                        encoding='ascii')
        wall[0] = bids.window(day, kind)[0]
        self.assertEqual(a.request(bids.BID_REQ, struct.pack('>BBqi', kind, site, 1000, 0), flow=121)[0],
                         bids.bid_reply(site=site, kind=kind))
        wall[0] = day + DAY + bids.FIGHT_START
        results, _ = b.call(lambda: b.c.social.edit_family_elites([b.store.actor], grant=True, request_key='b'*64))
        self.assertEqual(results, [[b.store.actor, 0]])
        self.assertEqual(b.request(battle.ENTER_REQ, struct.pack('>iB', site, kind), flow=122)[0],
                         battle.enter_reply(site, kind))
        b.request(0xd47, struct.pack('>III', route['map'], 0, 0))
        wall[0] = day + DAY + bids.FIGHT_END
        self.flush(2)
        b.request(0xd47, struct.pack('>III', b.role['map_id'], 0, 0))

        def decode(packet):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a598b0), (0, len(packet)-8), packet[:16].hex())
            return cpu

        def info():
            cpu = decode(a.request(manor.INFO_REQ, bytes((site,)), flow=123)[0])
            base = OUTPUT+8
            self.assertEqual((cpu.read(base+0x5dd, 4), cpu.read(base+0x5e1, 8), cpu.read(base+0x5e9, 8)),
                             (1, alpha, 650))
            self.assertEqual(cpu.read(base+0x5e1+0x35, 1), 1)
            return cpu.read(base+0x5c9, 8), cpu.read(base+0x1b3d, 4)

        def repair(owner, flow, count=0, error=0, *, actor=None):
            body = struct.pack('>Q', owner.store.actor if actor is None else actor)
            request = CPU(struct.pack('>I', battle.REPAIR_REQ)+body)
            self.assertEqual(request.run(0x3a598b0), (0, 12))
            packets = owner.request(battle.REPAIR_REQ, body, flow=flow)
            self.assertEqual(packets[0], battle.repair_reply(error, count))
            self.assertEqual(decode(packets[0]).read(OUTPUT+8, 4), count)
            return packets

        def money():
            return b.call(lambda: b.c.social.family_for(b.store.actor)['money'])

        self.assertEqual(info(), (400, 0))
        records = decode(a.request(battle.RECORD_REQ, bytes((site,)), flow=124)[0])
        self.assertEqual(records.read(OUTPUT+8, 4), 2)
        row = OUTPUT+12
        self.assertEqual((records.read(row, 8), records.read(row+0x10, 4), records.bytes(row+0x14, 4)),
                         (alpha, 600, bytes((0, 0, 1, 0))))
        self.assertEqual(a.request(battle.HISTORY_REQ, bytes((site,)), flow=124)[0][-5:],
                         bytes((1, kind, 1, 0, 0)))
        balance = money()
        repair(a, 125, error=family.LOCAL_REJECT)
        repair(a, 126, error=family.LOCAL_REJECT, actor=b.store.actor)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test repair write')):
            repair(b, 127, error=family.LOCAL_REJECT)
        self.assertEqual((money(), info()), (balance, (400, 0)))
        hp = 400
        for index, (fee, increase) in enumerate(zip((20_000_000, 30_000_000, 40_000_000, 50_000_000),
                                                    (30, 30, 20, 20)), 1):
            reply = repair(b, 126+index, index)
            self.assertEqual(reply[1][4:8], struct.pack('>I', manor.INFO_RSP))
            repair(b, 126+index, index)
            hp += increase
            balance -= fee
            self.assertEqual((money(), info()), (balance, (hp, index)))
        repair(b, 132, error=family.LOCAL_REJECT)
        cold = PurchaseStore(b.store.path, b.store.actor, b.store.policies)
        self.assertEqual(cold.state.social['owned_family']['money'], balance)
        wall[0] = day_start(wall[0]) + DAY
        self.assertEqual(info(), (500, 0))
        repair(b, 133, 1)
        self.assertEqual((money(), info()), (balance-20_000_000, (530, 1)))
        state = manor.decode_world(path.read_bytes())
        state['forts'][site]['hp'] = 985
        path.write_bytes(manor.encode_world(state))
        repair(b, 134, 2)
        self.assertEqual((money(), info()), (balance-50_000_000, (1000, 2)))
        repair(b, 135, error=family.LOCAL_REJECT)
        self.assertEqual(money(), balance-50_000_000)

    def test_manor_defeat_penalty_changes_paid_escrow_and_expires_on_native_panels(self):
        import json
        from actor_activity_state import DAY
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_bids as bids
        import family_protocol as family
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        third_role = dict(b.role, actor_id=b.role['actor_id'] + 1, name='总舵竞标第三人')
        save_roles(self.f.root / 'offline_roles.json', [a.role, b.role, third_role])
        c = ConnectionOwner(self, third_role, 10300)
        self.addCleanup(c.close)
        day = week_start(1800000000) + 2 * DAY
        wall = [day - 8 * DAY]
        site, kind = 10, 2

        def prepare(owner):
            owner.store.wall_clock = lambda: wall[0]
            guild = self.create_league_guild(owner)
            state = copy.deepcopy(owner.store.state)
            state.social['owned_family'].update(level=7, money=1_250_000_000)
            owner.store._commit(state)
            return guild

        alpha, bravo, charlie = (owner.call(lambda: prepare(owner)) for owner in (a, b, c))
        path = self.f.root / manor.DISTRIBUTION_FILE
        path.write_text(json.dumps(dict(version=1, distributed_at=wall[0], owners={1: alpha, 2: charlie, site: bravo})),
                        encoding='ascii')

        def submit(owner, nominal, flow):
            packets = owner.request(bids.BID_REQ, struct.pack('>BBqi', kind, site, nominal, 0), flow=flow)
            self.assertEqual(packets[0], bids.bid_reply(site=site, kind=kind))
            return packets

        def decoded_penalty(packet, address, offset):
            data = CPU(packet[12:])
            self.assertEqual(data.run(address), (0, len(packet)-12))
            return data.read(OUTPUT+offset, 1), data.read(OUTPUT+offset+1, 4)

        def summary():
            return decoded_penalty(a.request(family.SIMPLE_REQ, bytes(4))[0], 0x39d3750, 0x5ca)

        def owned(owner):
            store = owner.store
            return PurchaseStore(store.path, store.actor, store.policies).state.social['owned_family']

        wall[0] = bids.window(day, kind)[0]
        submit(a, 1000, 136)
        self.assertEqual(summary(), (0, 0))
        start = day + DAY + bids.FIGHT_START
        ended = start + 120

        def record_losses():
            state = copy.deepcopy(a.store.state)
            side = battle.CombatSide(day, site, (alpha, bravo), 1)
            for _ in range(810):
                battle.record_defeat(state.social, side, start+1, b.store.actor)
            a.store._commit(state)

        wall[0] = start + 1
        a.call(record_losses)
        self.assertEqual(summary(), (0, 0))
        wall[0] = ended
        a.request(battle.HISTORY_REQ, bytes((site,)), flow=137)
        row = manor.decode_world(path.read_bytes())['results'][str(battle.instance_id(day, site))]
        self.assertEqual((row['winner'], row['morale'], row['ended']), (2, [0, 800], ended))
        self.assertEqual(owned(a)['manor_penalty'], [1, ended])
        self.assertEqual(summary(), (1, ended))
        self.assertEqual(summary(), (1, ended))

        wall[0], closes = bids.window(day+DAY, kind)
        balance = owned(a)['money']
        packets = submit(a, 1000, 138)
        self.assertEqual(decoded_penalty(packets[1], 0x39d3750, 0x5ca), (1, ended))
        submit(a, 1000, 138)
        self.assertEqual(owned(a)['money'], balance-500_000_000)
        submit(c, 1500, 139)
        rejected = a.request(bids.BID_REQ, struct.pack('>BBqi', kind, site, 3000, 0), flow=144)
        self.assertEqual(rejected[0], bids.bid_reply(site=site, kind=kind, error=family.LOCAL_REJECT))
        self.assertEqual(owned(a)['money'], balance-500_000_000)
        submit(a, 2000, 140)
        self.assertEqual(owned(a)['money'], balance-1_000_000_000)
        submit(c, 2500, 141)
        entry = owned(a)['manor_bids'][str(day+DAY)]
        self.assertEqual((entry['price'], entry['paid']), (20_000_000, 1_000_000_000))
        wall[0] = closes
        a.request(bids.TOP_REQ, bytes((site, kind, 0)), flow=142)
        self.assertEqual(owned(a)['money'], balance)
        self.assertEqual(owned(a)['manor_bids'][str(day+DAY)]['status'], 'refunded')
        self.assertEqual(owned(c)['manor_bids'][str(day+DAY)]['status'], 'winner')
        a.request(bids.TOP_REQ, bytes((site, kind, 0)), flow=143)
        self.assertEqual(owned(a)['money'], balance)

        wall[0] = ended + bids.PENALTY_INTERVAL - 1
        payload = next(packet for packet in a.call(a.c.family.initial)
                       if packet[4:8] == struct.pack('>I', family.INFO_NFY))
        self.assertEqual(decoded_penalty(payload, 0x39ca6a0, 0x20dc5), (1, ended))
        self.assertEqual(summary(), (1, ended))
        wall[0] += 1
        self.assertEqual(summary(), (0, 0))
        self.assertEqual(owned(a)['manor_penalty'], [1, ended])

    def test_manor_imprint_native_selection_reset_and_weekly_rollover(self):
        from actor_activity_state import DAY
        import family_manor_imprints as imprint
        import family_protocol as family
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        week = week_start(1800000000)
        wall = [week]
        silver = 120_000_000

        def prepare():
            a.store.wall_clock = lambda: wall[0]
            self.create_league_guild(a)
            draft = copy.deepcopy(a.store.state)
            draft.wallets.update(silver=silver, bound_silver=9_000_000)
            a.store._commit(draft)

        a.call(prepare)
        b.call(lambda: setattr(b.store, 'wall_clock', lambda: wall[0]))

        def decode(packet, response):
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), response)
            cpu = CPU(packet[12:])
            cpu.put('rdx', response)
            cpu.put('r8', STREAM)
            self.assertEqual(cpu.run(0x3cde160), (0, len(packet)-12))
            return cpu

        typed = struct.pack('>i', imprint.DIPAN)
        denied = decode(b.request(imprint.QUERY, typed)[0], imprint.SYNC)
        self.assertEqual(denied.read(OUTPUT, 4), family.LOCAL_REJECT & 0xffffffff)
        self.assertIsNone(b.store.state.social['manor_imprint'])
        before = decode(a.request(imprint.QUERY, typed)[0], imprint.SYNC)
        self.assertEqual(tuple(before.read(OUTPUT+offset, 4) for offset in (4, 8, 12, 16, 20)),
                         (2, 0, 20_000_000, 9, 0))
        offers = a.request(imprint.GET_REQ, typed, flow=120)[0]
        decoded = decode(offers, imprint.GET_RSP)
        self.assertEqual(decoded.read(OUTPUT+8, 4), 2)
        picked = [decoded.read(OUTPUT+12, 4), decoded.read(OUTPUT+16, 4)]
        self.assertEqual(a.request(imprint.GET_REQ, typed, flow=121)[0], offers)
        self.assertIsNone(a.store.state.social['manor_imprint'])

        select = typed + struct.pack('>2i', 0, 0)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('test imprint write')):
            failed = decode(a.request(imprint.SELECT_REQ, select, flow=122)[0], imprint.SELECT_RSP)
        self.assertEqual(failed.read(OUTPUT, 4), family.LOCAL_REJECT & 0xffffffff)
        self.assertEqual(a.store.state.wallets['silver'], silver)
        packets = a.request(imprint.SELECT_REQ, select, flow=122)
        selected = decode(packets[0], imprint.SELECT_RSP)
        self.assertEqual([selected.read(OUTPUT+offset, 4) for offset in (8, 12, 16)], [0, *picked])
        snapshot = decode(packets[1], imprint.SYNC)
        self.assertEqual([snapshot.read(OUTPUT+offset, 4) for offset in (20, 24, 28)], [1, *picked])
        self.assertEqual(a.request(imprint.SELECT_REQ, select, flow=122), packets)
        stale = decode(a.request(imprint.SELECT_REQ, select, flow=123)[0], imprint.SELECT_RSP)
        self.assertEqual(stale.read(OUTPUT, 4), family.LOCAL_REJECT & 0xffffffff)
        self.assertEqual(a.store.state.wallets['silver'], silver-500_000)

        reset = a.request(imprint.RESET_REQ, typed+bytes(4), flow=124)
        self.assertEqual(decode(reset[0], imprint.RESET_RSP).read(OUTPUT, 4), 0)
        snapshot = decode(reset[1], imprint.SYNC)
        self.assertEqual(tuple(snapshot.read(OUTPUT+offset, 4) for offset in (8, 12, 20)), (1, 30_000_000, 0))
        self.assertEqual(a.request(imprint.RESET_REQ, typed+bytes(4), flow=124), reset)
        self.assertEqual((a.store.state.wallets['silver'], a.store.state.wallets['bound_silver']),
                         (silver-20_500_000, 9_000_000))
        self.assertNotEqual(a.request(imprint.GET_REQ, typed, flow=125)[0], offers)
        saved = a.store.path.read_bytes()
        wall[0] = week + 7*DAY - 1
        end = decode(a.request(imprint.QUERY, typed)[0], imprint.SYNC)
        self.assertEqual((end.read(OUTPUT+8, 4), end.read(OUTPUT+16, 4)), (1, 15))
        wall[0] += 1
        rolled = decode(a.request(imprint.QUERY, typed)[0], imprint.SYNC)
        self.assertEqual((rolled.read(OUTPUT+8, 4), rolled.read(OUTPUT+16, 4)), (0, 9))
        stale = decode(a.request(imprint.SELECT_REQ, select, flow=122)[0], imprint.SELECT_RSP)
        self.assertEqual(stale.read(OUTPUT, 4), family.LOCAL_REJECT & 0xffffffff)
        self.assertEqual(a.store.path.read_bytes(), saved)

    def test_manor_production_runs_from_union_funds_to_member_mail(self):
        from actor_activity_state import DAY
        from build_create_role_probe import cs
        import family_drunk_mail_protocol as mail
        import family_manor as manor
        import family_manor_buildings as building
        import family_manor_production as production
        import family_protocol as family
        import family_union as union
        from native_purchase_store import PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start

        a, b = self.a, self.b
        actors = (a.store.actor, b.store.actor)
        wall = [week_start(1800000000)+6*DAY+600]
        slot, balance = 13, 500_000_000
        start_at = wall[0]

        def prepare(owner):
            owner.store.wall_clock = lambda: wall[0]
            self.create_league_guild(owner)
            draft = copy.deepcopy(owner.store.state)
            draft.social['owned_family']['money'] = 10_000_000
            draft.wallets['bound_silver'] = 600_000
            if owner is a:
                estate = building.project(manor.sites()[10], None, wall[0])
                estate['buildings']['21'] = dict(kind=1, level=1, exp=0, started=0, paused=False, pauses=0)
                estate['buildings'][str(slot)] = dict(kind=production.KIND, level=1, exp=0, started=0, paused=False, pauses=0)
                draft.social['owned_family'].update(exp=10_000, manor=estate)
            owner.store._commit(draft)

        for owner in (a, b):
            owner.call(lambda: prepare(owner))
        room = dict(team_id=825, leader=actors[1], members=actors, member_readiness=dict.fromkeys(actors, True),
                    scopes=[(actor, union.CITY, str(actor), 0) for actor in actors])
        b.call(lambda: b.c.social.manage_family_union_creation(
            union.CREATE_REQ, dict(name='歃血生产', word='歃血'), '1'*64, room))
        group = a.call(lambda: a.c.social.family_union_view(notifications=True)[2][0][0])
        a.call(lambda: a.c.social.manage_family_union_creation(
            union.CREATE_ANSWER, dict(session=group, agree=True), '2'*64, room))

        def fund():
            draft = copy.deepcopy(b.store.state)
            draft.social['family_union']['owned'][f'{group:016x}']['money'] = balance
            b.store._commit(draft)

        b.call(fund)

        def account():
            return b.store.state.social['family_union']['owned'][f'{group:016x}']

        def native(packet, mid):
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), mid)
            decoder = CPU(packet[8:])
            self.assertEqual(decoder.run(0x3a598b0 if mid < 0x5dc1 else 0x3a42d60), (0, len(packet)-8))
            return decoder

        def status(owner):
            decoder = native(owner.request(production.STATUS_REQ, b'\x0a')[0], production.STATUS_RSP)
            self.assertEqual(decoder.read(OUTPUT+4, 4), 1)
            return struct.unpack('<11i', decoder.bytes(OUTPUT+8, 44))

        def stock(owner):
            decoder = native(owner.request(production.STOCK_REQ, bytes(4))[0], production.STOCK_RSP)
            return decoder.read(OUTPUT+12, 4) if decoder.read(OUTPUT+4, 4) else 0

        start = struct.pack('>3i', slot, production.ITEM, 1)
        cancel = struct.pack('>i', slot)
        self.assertEqual(status(b), (slot, 0, 0, 0, 0, 0, 0, 1, production.ITEM, 0, 1))
        rejected = production.result(production.START_REQ, family.LOCAL_REJECT)
        self.assertEqual(b.request(production.START_REQ, start, flow=49)[0], rejected)
        before = [owner.store.path.read_bytes() for owner in (a, b)]
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('temporary journal failure')):
            self.assertEqual(a.request(production.START_REQ, start, flow=50)[0], rejected)
        self.assertEqual([owner.store.path.read_bytes() for owner in (a, b)], before)
        accepted = a.request(production.START_REQ, start, flow=50)
        self.assertEqual(accepted[0], production.result(production.START_REQ))
        native(accepted[1], manor.BUILDINGS_RSP)
        native(accepted[2], union.INFO_NFY)
        self.assertEqual(a.request(production.START_REQ, start, flow=50)[0], accepted[0])
        self.assertEqual(a.request(production.START_REQ, start, flow=51)[0], rejected)
        finish = start_at + production.DURATIONS[0]
        self.assertEqual(status(a), (slot, 1, production.ITEM, 1, 1, start_at, finish, 1, production.ITEM, 1, 1))
        self.assertEqual(account()['money'], balance-production.FEE)
        self.assertEqual(stock(a), 0)
        self.assertEqual(a.request(production.CANCEL_REQ, cancel, flow=52)[0],
                         production.result(production.CANCEL_REQ, family.LOCAL_REJECT))

        wall[0] += DAY
        self.assertEqual(a.request(production.START_REQ, start, flow=53)[0], accepted[0])
        self.assertEqual(status(b)[3:5], (2, 2))
        self.assertEqual(account()['money'], balance-2*production.FEE)
        for _ in range(2):
            self.assertEqual(a.request(production.CANCEL_REQ, cancel, flow=54)[0],
                             production.result(production.CANCEL_REQ))
        self.assertEqual(account()['money'], balance-production.FEE)
        self.assertEqual(status(a)[3:5], (1, 1))
        wall[0] = finish-1
        self.assertEqual(stock(b), 0)
        wall[0] = finish
        with patch('native_purchase_store._finish_family_save', side_effect=OSError('interrupted final write')):
            self.assertEqual(stock(a), 0)
        self.assertEqual(stock(b), 1)
        self.assertEqual(stock(a), 1)
        self.assertEqual(status(a)[1:7], (0, 0, 0, 0, 0, 0))
        cold = PurchaseStore(b.store.path, actors[1], b.store.policies, wall_clock=lambda: wall[0])
        self.assertEqual(cold.state.social['family_union']['owned'][f'{group:016x}'], account())

        reason = '歃血堂产出'
        gift = struct.pack('>Qii', actors[0], production.ITEM, 1) + cs(reason.encode())
        denied = native(a.request(production.GIVE_REQ, gift, flow=55)[0], production.GIVE_RSP)
        self.assertEqual(denied.read(OUTPUT+0x50, 4), family.LOCAL_REJECT & 0xffffffff)
        for _ in range(2):
            given = native(b.request(production.GIVE_REQ, gift, flow=56)[0], production.GIVE_RSP)
            self.assertEqual(given.read(OUTPUT+0x50, 4), 0)
        self.assertEqual(stock(b), 0)
        request = struct.pack('>Biii', union.EVENT_GIFTS, 0, 0, 10)
        events = native(a.request(union.EVENT_REQ, request)[0], union.EVENT_RSP)
        event = OUTPUT+21
        self.assertEqual((events.read(OUTPUT+17, 4), events.read(event, 4)), (1, 16))
        self.assertEqual(events.read(event+4, 8), actors[1])
        self.assertEqual((events.read(event+44, 4), events.read(event+48, 4)), (production.ITEM, 1))
        self.assertEqual(events.bytes(event+52, len(reason.encode())+1), reason.encode()+b'\0')
        next_page = struct.pack('>Biii', union.EVENT_GIFTS, 1, 0, 10)
        self.assertEqual(native(a.request(union.EVENT_REQ, next_page)[0], union.EVENT_RSP).read(OUTPUT+17, 4), 0)
        inbox = a.call(lambda: a.c.social.gift_inbox(wall[0]))
        letter, = (row for row in inbox if row['sender'] == '帮派联盟')
        self.assertEqual(letter['attachments'], ((production.ITEM, 1),))
        claim = struct.pack('>iQQi', 1, 0, letter['id'], 2)
        a.request(mail.CLAIM_REQ, claim, flow=57)
        a.request(mail.CLAIM_REQ, claim, flow=58)
        self.assertEqual(sum(item.count for item in a.store.state.items if item.template_id == production.ITEM), 1)

    def test_family_manor_recycle_commission_commits_with_alliance_treasury(self):
        import family_manor as manor
        import family_manor_buildings as building
        import family_manor_quests as quests
        import family_protocol as family
        import family_union as union
        from native_purchase_store import Offer, PurchaseStore
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        a, b = self.a, self.b
        actors = (a.store.actor, b.store.actor)
        wall = [1800000000]

        def prepare(owner):
            owner.store.wall_clock = lambda: wall[0]
            self.create_league_guild(owner)
            draft = copy.deepcopy(owner.store.state)
            draft.social['owned_family']['money'] = 10_000_000
            draft.wallets['bound_silver'] = 600_000
            if owner is a:
                estate = building.project(manor.sites()[10], None, wall[0])
                estate['buildings']['21'] = dict(kind=1, level=1, exp=0, started=0, paused=False, pauses=0)
                draft.social['owned_family'].update(exp=10_000, manor=estate)
            owner.store._commit(draft)

        for owner in (a, b):
            owner.call(lambda: prepare(owner))
        room = dict(team_id=821, leader=actors[1], members=actors, member_readiness=dict.fromkeys(actors, True),
                    scopes=[(actor, union.CITY, str(actor), 0) for actor in actors])
        b.call(lambda: b.c.social.manage_family_union_creation(
            union.CREATE_REQ, dict(name='地盘委任', word='委任'), '1'*64, room))
        group = a.call(lambda: a.c.social.family_union_view(notifications=True)[2][0][0])
        a.call(lambda: a.c.social.manage_family_union_creation(
            union.CREATE_ANSWER, dict(session=group, agree=True), '2'*64, room))

        def decode(packet, mid):
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), mid)
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3a598b0), (0, len(packet)-8))
            return cpu

        slot = struct.pack('>i', 14)
        rejected = decode(b.request(quests.ACCEPT_REQ, slot, flow=41)[0], quests.ACCEPT_RSP)
        self.assertEqual(rejected.read(OUTPUT+8, 4), family.LOCAL_REJECT & 0xffffffff)
        assigned = decode(a.request(quests.ACCEPT_REQ, slot, flow=42)[0], quests.ACCEPT_RSP)
        self.assertEqual(assigned.read(OUTPUT+8, 4), 0)
        active = a.store.state.social['manor_quest']['active']
        self.assertEqual(assigned.read(OUTPUT+12, 4), active['quest'])
        status = decode(a.request(quests.INFO_REQ, bytes(4))[0], quests.INFO_RSP)
        self.assertEqual((status.read(OUTPUT+12, 4), status.read(OUTPUT+0x24, 4)), (active['quest'], active['item']))
        saved = PurchaseStore(a.store.path, actors[0], a.store.policies, wall_clock=lambda: wall[0])
        self.assertEqual(saved.state.social['manor_quest']['active'], active)
        cancelled = decode(a.request(quests.DISCARD_REQ, slot, flow=43)[0], quests.DISCARD_RSP)
        self.assertEqual(cancelled.read(OUTPUT+8, 4), 0)
        self.assertIsNone(a.store.state.social['manor_quest']['active'])
        a.request(quests.ACCEPT_REQ, slot, flow=44)
        current = a.store.state.social['manor_quest']['active']
        self.assertEqual(current, active)
        row = quests.rules()['quests'][str(active['quest'])]
        payload = struct.pack('>2i', 14, active['quest'])
        rejected = decode(a.request(quests.SUBMIT_REQ, payload, flow=45)[0], quests.SUBMIT_RSP)
        self.assertEqual(rejected.read(OUTPUT+12, 4), family.LOCAL_REJECT & 0xffffffff)

        def pack_materials():
            item = active['item']
            self.assertEqual(a.store.policies[item].kind, 'normal')
            draft = copy.deepcopy(a.store.state)
            a.store._deliver(draft, Offer('test.manor', item, 1, 'points', 0, 1), row['quantity']+2)
            a.store._commit(draft)

        a.call(pack_materials)
        before = [owner.store.path.read_bytes() for owner in (a, b)]
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('temporary journal failure')):
            failed = decode(a.request(quests.SUBMIT_REQ, payload, flow=45)[0], quests.SUBMIT_RSP)
        self.assertEqual(failed.read(OUTPUT+12, 4), family.LOCAL_REJECT & 0xffffffff)
        self.assertEqual([owner.store.path.read_bytes() for owner in (a, b)], before)
        answer = a.request(quests.SUBMIT_REQ, payload, flow=45)
        submitted = decode(answer[0], quests.SUBMIT_RSP)
        self.assertEqual((submitted.read(OUTPUT+12, 4), submitted.read(OUTPUT+16, 4)),
                         (0, wall[0]+1200))
        self.assertEqual(decode(answer[2], quests.BUILD_REWARD).read(OUTPUT+12, 4), 1)
        guild = a.store.state.social['owned_family']
        self.assertEqual((guild['manor']['exp'], guild['manor']['build_points']), (1, 599))
        self.assertEqual(a.store.state.social['item_contributions'][f"{guild['id']:016x}"],
                         4*row['contribution']+row['extra_contribution'])
        self.assertEqual(sum(item.count for item in a.store.state.items if item.template_id == active['item']), 2)
        account = b.store.state.social['family_union']['owned'][f'{group:016x}']
        self.assertEqual((account['treasury_money'], account['treasury_jade']), (10000, 1))
        retried = decode(a.request(quests.SUBMIT_REQ, payload, flow=45)[0], quests.SUBMIT_RSP)
        self.assertEqual(retried.read(OUTPUT+12, 4), family.LOCAL_REJECT & 0xffffffff)
        for owner in (a, b):
            cold = PurchaseStore(owner.store.path, owner.store.actor, owner.store.policies, wall_clock=lambda: wall[0])
            self.assertEqual(cold.state.social, owner.store.state.social)
            self.assertEqual(cold.state.items, owner.store.state.items)
        a.request(quests.ACCEPT_REQ, slot, flow=46)
        second = a.store.state.social['manor_quest']['active']
        self.assertIsNotNone(second)
        wall[0] = second['expires']
        status = decode(a.request(quests.INFO_REQ, bytes(4))[0], quests.INFO_RSP)
        self.assertEqual(status.read(OUTPUT+12, 4), 0)
        expired = a.request(quests.SUBMIT_REQ, struct.pack('>2i', 14, second['quest']), flow=47)[0]
        self.assertEqual(decode(expired, quests.SUBMIT_RSP).read(OUTPUT+12, 4), family.LOCAL_REJECT & 0xffffffff)

    def test_family_badge_display_follows_real_visibility_and_reconnect(self):
        import family_protocol as family
        import family_union as union
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        a, b = self.a, self.b
        roles = (a.role['actor_id'], b.role['actor_id'])
        wall = 1800000000
        guilds = []
        for owner in (a, b):
            def prepare():
                owner.store.wall_clock = lambda: wall
                owner.c.family.clock = lambda: self.now
                owner.c.family.next_review_poll = 0
                guild = self.create_league_guild(owner)
                draft = copy.deepcopy(owner.store.state)
                draft.social['owned_family']['money'] = 10_000_000
                draft.wallets['bound_silver'] = 600_000
                owner.store._commit(draft)
                return guild
            guilds.append(owner.call(prepare))
        room = dict(team_id=315, leader=roles[0], members=roles, member_readiness=dict.fromkeys(roles, True),
                    scopes=[(actor, union.CITY, str(actor), 0) for actor in roles])
        a.call(lambda: a.c.social.manage_family_union_creation(
            union.CREATE_REQ, dict(name='江湖徽章', word='星河'), '1'*64, room))
        union_id = b.call(lambda: b.c.social.family_union_view(notifications=True)[2][0][0])
        b.call(lambda: b.c.social.manage_family_union_creation(
            union.CREATE_ANSWER, dict(session=union_id, agree=True), '2'*64, room))
        self.advance(2)

        def packets_to(owner, mid, *, actor=None, decoded_updates=False):
            records = [p for p in self.sent[owner] if struct.unpack_from('>I', p, 4)[0] == mid]
            if actor is not None:
                records = [p for p in records if struct.unpack_from('>Q', p, 12)[0] == actor]
            if decoded_updates:
                records = [p for p in records if p[20:23] == b'\3\0\x25']
            return records

        def peer_update(expected_union, choice):
            packet, = packets_to(roles[0], 0xda3, actor=roles[1], decoded_updates=True)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x3ade570), (0,len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT+0xb,8), expected_union)
            base = OUTPUT+0xb+2*0x4d85
            self.assertEqual((cpu.read(base,8),cpu.read(base+0x47,4)), (guilds[1],choice))
            return cpu

        def choose(owner, choice, flow):
            reply = owner.request(family.BADGE_DISPLAY_REQ, struct.pack('>i', choice), flow=flow)
            self.assertEqual(reply[0], family.build_badge_display(choice))
            self.assertIn(family.build_badge_display_notice(choice), reply)

        self.sent[roles[0]].clear()
        choose(b, family.DISPLAY_FAMILY, 14)
        self.advance(2)
        self.assertEqual(peer_update(union_id,1).bytes(OUTPUT+0xb+0x35,7),'星河'.encode()+b'\0')
        self.assertFalse(packets_to(roles[0],0x583))
        self.assertFalse(packets_to(roles[0],0x579))
        self.assertFalse(packets_to(roles[0],family.BADGE_DISPLAY_NFY))

        b.close()
        self.sent[roles[0]].clear()
        self.a.pump()
        b = self.b = ConnectionOwner(self, b.role, 10100)
        self.addCleanup(b.close)
        b.call(lambda: setattr(b.store, 'wall_clock', lambda: wall))
        b.call(lambda: setattr(b.c.family, 'clock', lambda: self.now))
        b.call(lambda: setattr(b.c.family, 'next_review_poll', 0))
        self.advance(2)
        reentry, = packets_to(roles[0],0x579)
        cpu = CPU(reentry[12:])
        self.assertEqual(cpu.run(0x3ac6c70),(0,len(reentry)-12))
        self.assertEqual((cpu.read(OUTPUT+0x7f2+0x47,4),cpu.read(OUTPUT+0x843,8)), (1,union_id))

        b.x += 6000
        self.advance(1)
        self.sent[roles[0]].clear()
        choose(b, family.DISPLAY_UNION, 15)
        self.advance(1)
        self.assertFalse(packets_to(roles[0],0xda3,actor=roles[1],decoded_updates=True))
        b.x -= 6000
        self.advance(1)
        reentry, = packets_to(roles[0],0x579)
        cpu = CPU(reentry[12:])
        self.assertEqual(cpu.run(0x3ac6c70),(0,len(reentry)-12))
        self.assertEqual(cpu.read(OUTPUT+0x7f2+0x47,4),0)

        self.sent[roles[0]].clear()
        self.sent[roles[1]].clear()
        self.assertEqual(b.request(union.EXIT_REQ, b'\0')[0], union.build_result(union.EXIT_REQ))
        self.advance(2)
        self.assertEqual(peer_update(0,1).bytes(OUTPUT+0xb+0x35,7),bytes(7))
        self.assertIn(family.build_badge_display_notice(1), self.sent[roles[1]])
        denied = b.request(family.BADGE_DISPLAY_REQ, struct.pack('>i', 0), flow=16)
        self.assertEqual(denied[0], family.build_badge_display(1, error=family.LOCAL_REJECT))

        city = dict(map_id=union.CITY, x=214587, y=135526, z=1500, layer=0, direction=0.)
        self.sent[roles[0]].clear()
        b.call(lambda: b.c.travel.story_transfer(9541, city))
        b.x, b.y = city['x'], city['y']
        loaded = b.request(0xd47, struct.pack('>III', union.CITY, 0, 0))
        self.assertIn(family.build_badge_display_notice(1), loaded)
        for packet in loaded:
            if packet[4:8] == struct.pack('>I', 0xda3) and packet[20:23] == b'\3\0\x25':
                cpu = CPU(packet[12:])
                self.assertEqual(cpu.run(0x3ade570), (0,len(packet)-12))
                self.assertEqual(cpu.read(OUTPUT+0xb+2*0x4d85+0x47,4),1)
                break
        else:
            self.fail('跨图缺少原角色徽章资料')
        self.advance(2)
        self.assertFalse(packets_to(roles[0],0xda3,actor=roles[1],decoded_updates=True))

    def test_family_badge_updates_both_selected_guild_members(self):
        from build_create_role_probe import cs
        import family_protocol as family
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        leader, deputy = self.a, self.b
        leader_id, deputy_id = (owner.role['actor_id'] for owner in (leader, deputy))
        wall = 1800000000
        for owner in (leader, deputy):
            def prepare():
                owner.store.wall_clock = lambda: wall
                owner.c.family.clock = lambda: self.now
                owner.c.family.next_review_poll = 0
            owner.call(prepare)
        guild = leader.call(lambda: self.create_league_guild(leader))

        def fund():
            draft = copy.deepcopy(leader.store.state)
            draft.social['owned_family']['money'] = 30_000_000
            leader.store._commit(draft)
            leader.c.social.invite_to_family(deputy_id, 'a1'*32)

        deputy.call(lambda: deputy.c.social.join_alliance(deputy_id, 5))
        leader.call(fund)
        deputy.call(lambda: deputy.c.social.answer_family_invitation(leader_id, guild, True, 'a2'*32))
        leader.call(lambda: leader.c.social.set_family_duty([deputy_id], 2, 'a3'*32))
        self.advance(2)
        self.sent[leader_id].clear()
        emblem = '星辰'.encode()
        body = struct.pack('>i', 1)+cs(emblem)
        replies = deputy.request(family.SET_LOGO_REQ, body, flow=17)
        self.assertEqual(replies[0], family.build_set_logo_result())
        self.assertIn(0xda3, {int.from_bytes(p[4:8], 'big') for p in replies})
        self.assertEqual(deputy.request(family.SET_LOGO_REQ, body, flow=17)[0], replies[0])

        self.advance(2)
        incoming = self.sent[leader_id]
        self.assertIn(0xda3, {int.from_bytes(p[4:8], 'big') for p in incoming})
        for packets in (replies, incoming):
            packet, = (p for p in packets if p[4:8] == struct.pack('>I', family.INFO_NFY))
            original = CPU(packet[12:])
            self.assertEqual(original.run(0x39ca6a0), (0, len(packet)-12))
            self.assertEqual(original.bytes(OUTPUT+0x10, 7), emblem+b'\0')
            self.assertEqual(original.read(OUTPUT+0x65, 8), 20_000_000)

    def declare_public_war(self):
        from actor_activity_state import DAY
        import family_free_war as war

        wall = [1800000000]
        def create(owner):
            owner.store.wall_clock = lambda: wall[0]
            guild = self.create_league_guild(owner)
            draft = copy.deepcopy(owner.store.state)
            draft.social['owned_family']['money'] = 20_000_000
            owner.store._commit(draft)
            return guild

        guilds = tuple(owner.call(lambda: create(owner)) for owner in (self.a, self.b))
        wall[0] += 2 * DAY
        map_id = self.a.role['map_id']
        unsupported = struct.pack('>QB3i', guilds[1], 1, 10021, 0, 0)
        self.assertNotEqual(self.a.request(war.DECLARE_REQ, unsupported)[0], war.build_result(war.DECLARE_REQ))
        body = struct.pack('>QB3i', guilds[1], 1, map_id, 0, 0)
        self.assertEqual(self.a.request(war.DECLARE_REQ, body, flow=11)[0], war.build_result(war.DECLARE_REQ))
        self.flush(2)
        return wall, guilds

    def test_public_free_war_commits_lethal_damage_and_revives_only_the_defeated_player(self):
        from native_player_combat_relation import Rejected
        from native_social import _read
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        wall, _ = self.declare_public_war()
        a, b = self.a, self.b
        defeated = b.role['actor_id']
        def low_hp():
            draft = copy.deepcopy(b.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            b.store._commit(draft)
            b.c.active[2]._restore()

        b.call(low_hp)
        self.flush(2)
        self.cast()
        self.flush(4)
        self.assertEqual(b.state()['hp'][0], 0)
        persisted = b.call(lambda: b.store.state.social)
        self.assertFalse(persisted['xiaoye_pvp'])
        self.assertFalse(persisted['league_hits'])
        self.assertTrue(persisted['free_war_revive_at'])
        self.assertEqual(a.state()['powers'][9][0], 30)
        for owner in(a,b):
            counters=owner.store.state.achievements.get('counters',{})
            self.assertFalse({'8','253','5','6','254'}&counters.keys())
        self.assertFalse(self.service.relations.duels)
        wall[0] = persisted['free_war_revive_at']
        b.call(b.sample)
        self.flush(4)
        self.assertEqual(b.state()['hp'][0], b.state()['hp'][1])
        self.assertFalse(b.call(lambda: b.store.state.social['free_war_revive_at']))
        ward = _read(self.f.root, defeated)['free_war_ward']
        self.assertEqual(ward, dict(map_id=b.role['map_id'], until_ms=(wall[0]+8)*1000))

        def ward_packets(owner, mid):
            offset = 24 if mid == 0x161 else 28
            return [p for p in self.sent[owner.role['actor_id']]
                    if int.from_bytes(p[4:8], 'big') == mid and int.from_bytes(p[12:20], 'big') == defeated
                    and int.from_bytes(p[offset:offset+4], 'big') == 1803]

        instances = {}
        for owner in (a, b):
            packet, = ward_packets(owner, 0x161)
            native = CPU(packet[12:])
            self.assertEqual(native.run(0x3bf05b0), (0, len(packet)-12))
            self.assertEqual(native.read(OUTPUT, 8), defeated)
            self.assertEqual(native.read(OUTPUT+12, 4), 1803)
            self.assertEqual(struct.unpack_from('>I', packet, 41)[0], 8000)
            instances[owner] = native.read(OUTPUT+24, 4)
        self.assertEqual(instances[a], instances[b])
        victim_packets = self.sent[defeated]
        self.assertLess(next(i for i, packet in enumerate(victim_packets) if packet[4:8] == b'\0\0\x05\x3d'),
                        victim_packets.index(ward_packets(b, 0x161)[0]))

        wall[0] = (ward['until_ms']-1)/1000
        cooldown_ends = a.state()['cooldowns'][ROOT]
        self.advance(cooldown_ends-self.now+.01)
        lease = a.c.team.lease
        relations = self.service.relations
        target_lease = b.c.team.lease
        self.assertFalse(b.call(lambda: relations.combat_opponents(target_lease, incoming=True)))
        self.assertEqual(a.call(lambda: relations.combat_opponents(lease, incoming=True))[0][0], target_lease)
        with self.assertRaises(Rejected):
            a.call(lambda: relations.authorize(lease, defeated, root=ROOT, flow=72))
        hp, powers = b.state()['hp'], a.state()['powers']
        self.cast(flow=72)
        self.flush(2)
        self.assertEqual(b.state()['hp'], hp)
        after = a.state()['powers']
        self.assertGreaterEqual(after[4][0], powers[4][0])
        self.assertEqual({i: value for i, value in after.items() if i != 4},
                         {i: value for i, value in powers.items() if i != 4})

        wall[0] = ward['until_ms']/1000
        self.flush(3)
        for owner in (a, b):
            self.assertEqual(len(ward_packets(owner, 0x161)), 1)
            removal, = ward_packets(owner, 0x162)
            self.assertEqual(struct.unpack_from('>II', removal, 24), (instances[owner], 1803))
        a.call(lambda: a.c.world_mobs.rng.seed(0))
        self.cast(flow=73)
        self.flush(4)
        self.assertLess(b.state()['hp'][0], hp[0],
                        [(kind, data.get('reason')) for kind, data in a.events[-20:]
                         if 'combat' in kind or 'rejected' in kind])

    def test_public_free_war_checks_map_protection_stop_and_leaving(self):
        from dataclasses import replace
        import family_free_war as war
        import family_free_war_report as report
        from native_player_combat_relation import Rejected
        from native_player_pk_regions import maincity_regions

        wall, guilds = self.declare_public_war()
        al, bl = self.a.c.team.lease, self.b.c.team.lease
        relations = self.service.relations
        def verify_map():
            with relations.registry.lock:
                a, b = relations._pair(al, bl)
                self.assertIsNotNone(relations._free_war(al, bl, a, b))
                self.assertIsNotNone(relations._free_war(bl, al, b, a))
                a = replace(a, scope=(a.scope[0], 10012, a.scope[2], 0))
                b = replace(b, scope=(b.scope[0], 10012, b.scope[2], 0))
                self.assertIsNone(relations._free_war(al, bl, a, b))
        self.a.call(verify_map)
        start = wall[0]
        wall[0] += 1800
        self.assertEqual(self.b.request(war.FINISH_REQ, struct.pack('>Q', guilds[0]))[0],
                         war.build_result(war.FINISH_REQ))
        grant = self.a.call(lambda: relations.authorize(al, bl.actor, root=ROOT, flow=0))
        wall[0] = start + 2100
        with self.assertRaises(Rejected):
            self.a.call(lambda: relations.validate(grant, al))
        for owner, expected in ((self.a, 2), (self.b, 3)):
            from static.mall.emulate_empty_actor import CPU, OUTPUT

            packet = owner.request(report.HISTORY_DETAIL_REQ, struct.pack('>Q', grant.battlefield[0].war))[0]
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x39e1d70), (0, len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT+0x94, 1), expected)

        wall[0] += 86400
        body = struct.pack('>QB3i', guilds[1], 0, 0, 0, 0)
        self.assertEqual(self.a.request(war.DECLARE_REQ, body, flow=13)[0], war.build_result(war.DECLARE_REQ))
        def verify_protection():
            with relations.registry.lock:
                a, b = relations._pair(al, bl)
                a = replace(a, scope=(a.scope[0], 10012, a.scope[2], 0))
                b = replace(b, scope=(b.scope[0], 10012, b.scope[2], 0))
                self.assertIsNotNone(relations._free_war(al, bl, a, b))
                b = replace(b, physical=(255663, 121891, 3000, 0))
                self.assertEqual(b.maincity_protect, 1)
                self.assertIsNone(relations._free_war(al, bl, a, b))
                _, area = next((plane, area) for plane, area in maincity_regions()[10002]
                               if plane == 0 and area['group_plane'] == 0)
                a = replace(a, scope=(a.scope[0], 10002, a.scope[2], 0))
                b = replace(b, scope=(b.scope[0], 10002, b.scope[2], 0),
                            physical=(area['x'], area['y'], 3000, 0))
                self.assertEqual(b.maincity_protect, 1)
                self.assertIsNotNone(relations._free_war(al, bl, a, b))
        self.a.call(verify_protection)
        grant = self.a.call(lambda: relations.authorize(al, bl.actor, root=ROOT, flow=0))
        self.b.call(lambda: self.b.c.social.leave_family(bl.actor, request_key='d'*64))
        with self.assertRaises(Rejected):
            self.a.call(lambda: relations.validate(grant, al))
        self.a.call(lambda: self.a.c.social.invite_to_family(bl.actor, 'e'*64))
        self.b.call(lambda: self.b.c.social.answer_family_invitation(al.actor, guilds[0], True, 'f'*64))
        with self.assertRaises(Rejected):
            self.a.call(lambda: relations.authorize(al, bl.actor, root=ROOT, flow=0))

    def test_public_free_war_expiring_at_commit_does_not_install_damage(self):
        import family_free_war as war
        from native_social import free_war_combat_sides

        wall, _ = self.declare_public_war()
        before = self.b.state()
        self.cast()
        self.a.pump()
        def expire(*args):
            wall[0] += war.DURATION
            return free_war_combat_sides(*args)
        with patch('native_player_combat_service.free_war_combat_sides', side_effect=expire) as gate:
            self.flush(3)
        self.assertEqual(gate.call_count, 1)
        self.assertEqual(self.b.state()['hp'], before['hp'])
        job, = self.service.transfers.jobs.values()
        self.assertFalse(job.target_committed)
        self.assertIn('在命中提交前结束', job.ack.error)
        self.assertEqual(self.a.state()['powers'][9][0], 20)

    def test_public_free_war_friend_aid_changes_real_hits_and_report_after_stop(self):
        import family_free_war as war
        import family_free_war_aid as aid
        import family_free_war_report as report
        import family_friendship as friendship
        from build_create_role_probe import cs
        from native_player_combat_relation import Rejected
        from native_social import _read
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        wall, guilds = self.declare_public_war()
        a, b = self.a, self.b
        al, bl = a.role['actor_id'], b.role['actor_id']
        role = dict(a.role, actor_id=bl+1, name='自由战友帮')
        save_roles(self.f.root/'offline_roles.json', [a.role, b.role, role])
        helper = ConnectionOwner(self, role, 10030)
        self.addCleanup(helper.close)
        hl = role['actor_id']

        def create_helper():
            helper.store.wall_clock = lambda: wall[0]
            helper.c.family.clock = lambda: self.now
            helper.c.family.next_review_poll = 0
            return self.create_league_guild(helper)

        helper_guild = helper.call(create_helper)
        self.flush(3, extra=(helper,))
        h_lease = helper.c.team.lease
        relations = self.service.relations
        with self.assertRaises(Rejected):
            helper.call(lambda: relations.authorize(h_lease, al, root=ROOT, flow=0))

        name = cs(f'联赛{hl % 1000}'.encode())
        self.assertEqual(b.request(friendship.ADD_REQ, name)[0], friendship.build_reply(friendship.ADD_REQ))
        self.assertEqual(helper.request(friendship.ANSWER_REQ, struct.pack('>QB', guilds[1], 1))[0],
                         friendship.build_reply(friendship.ANSWER_REQ))
        self.assertEqual(b.request(aid.REQUEST, struct.pack('>Q', helper_guild))[0], aid.build_result())
        self.advance(2, extra=(helper,))
        inquiries = [packet for packet in self.sent[hl] if int.from_bytes(packet[4:8], 'big') == aid.INQUIRY]
        self.assertEqual(inquiries, [aid.build_inquiry(guilds[1], f'联赛{bl % 1000}', False)])
        response = helper.request(aid.ANSWER, struct.pack('>QB', guilds[1], 1))
        self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == war.INFO_NFY for packet in response))
        self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == friendship.INFO_NFY for packet in response))
        with self.assertRaises(Rejected):
            helper.call(lambda: relations.authorize(h_lease, bl, root=ROOT, flow=0))
        grant = helper.call(lambda: relations.authorize(h_lease, al, root=ROOT, flow=0))
        war_id = grant.battlefield[0].war

        before = a.state()['hp'][0]
        helper.dispatch(skill_request(ROOT, 70, al, actor=hl, direction=0.))
        self.flush(4, extra=(helper,))
        self.assertLess(a.state()['hp'][0], before)

        def low_hp():
            draft = copy.deepcopy(helper.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            helper.store._commit(draft)
            helper.c.active[2]._restore()

        helper.call(low_hp)
        self.flush(2, extra=(helper,))
        a.dispatch(skill_request(ROOT, 71, hl, actor=al, direction=0.))
        self.flush(4, extra=(helper,))
        self.assertEqual(helper.state()['hp'][0], 0)
        saved = _read(self.f.root, hl)['free_war_stats']
        self.assertEqual(saved['deaths'][f'{war_id:016x}'][f'{helper_guild:016x}'], {f'{al:016x}': [1, 0]})

        lookup = struct.pack('>Q', war_id)
        current = helper.request(report.CURRENT_DETAIL_REQ, lookup)[0]
        cpu = CPU(current[12:])
        self.assertEqual(cpu.run(0x39e1d70), (0, len(current)-12))
        self.assertEqual((cpu.read(OUTPUT+0xc, 8), cpu.read(OUTPUT+0x50, 8)), tuple(reversed(guilds)))
        self.assertEqual((cpu.read(OUTPUT+0x48, 8), cpu.read(OUTPUT+0x8c, 8)), (0, 3))
        started = wall[0]
        wall[0] = helper.call(lambda: helper.store.state.social['free_war_revive_at'])
        helper.call(helper.sample)
        self.flush(4, extra=(helper,))
        self.assertEqual(helper.state()['hp'][0], helper.state()['hp'][1])
        wall[0] = started + 1800
        self.assertEqual(b.request(war.FINISH_REQ, struct.pack('>Q', guilds[0]))[0], war.build_result(war.FINISH_REQ))
        wall[0] += 299
        grant = helper.call(lambda: relations.authorize(h_lease, al, root=ROOT, flow=0))
        wall[0] += 1
        with self.assertRaises(Rejected):
            helper.call(lambda: relations.validate(grant, h_lease))
        history = helper.request(report.HISTORY_DETAIL_REQ, lookup)[0]
        cpu = CPU(history[12:])
        self.assertEqual(cpu.run(0x39e1d70), (0, len(history)-12))
        self.assertEqual((cpu.read(OUTPUT, 4), cpu.read(OUTPUT+0x94, 1)), (0, 3))

    def test_public_free_war_union_support_commits_real_damage_and_report(self):
        from actor_activity_state import DAY
        import family_free_war as war
        import family_free_war_report as report
        import family_protocol as family
        import family_union as union
        import family_union_war as support
        from native_player_combat_relation import Rejected
        from native_social import _read
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        a, b = self.a, self.b
        al, bl = a.role['actor_id'], b.role['actor_id']
        auto_role = dict(a.role, actor_id=bl+1, name='自动协战')
        paid_role = dict(a.role, actor_id=bl+2, name='确认协战')
        save_roles(self.f.root/'offline_roles.json', [a.role, b.role, auto_role, paid_role])
        auto_owner = ConnectionOwner(self, auto_role, 10025)
        self.addCleanup(auto_owner.close)
        paid_owner = ConnectionOwner(self, paid_role, 10035)
        self.addCleanup(paid_owner.close)
        auto_actor, paid_actor = auto_role['actor_id'], paid_role['actor_id']
        extras = (auto_owner, paid_owner)
        wall = [1800000000]

        def create(owner):
            owner.store.wall_clock = lambda: wall[0]
            owner.c.family.clock = lambda: self.now
            owner.c.family.next_review_poll = 0
            guild = self.create_league_guild(owner)
            draft = copy.deepcopy(owner.store.state)
            draft.social['owned_family']['money'] = 20_000_000
            draft.wallets['bound_silver'] = 600_000
            owner.store._commit(draft)
            return guild

        ag, bg, auto_guild, paid_guild = [owner.call(lambda: create(owner)) for owner in (a, b, *extras)]
        participants = [al, auto_actor, paid_actor]
        room = dict(team_id=321, leader=al, members=participants,
                    member_readiness=dict.fromkeys(participants, True),
                    scopes=[(actor, union.CITY, f'city-{actor}', 0) for actor in participants])
        a.call(lambda: a.c.social.manage_family_union_creation(
            union.CREATE_REQ, dict(name='协战争锋', word='义'), '1'*64, room))
        pending = auto_owner.call(lambda: auto_owner.c.social.family_union_view(notifications=True)[2])
        confirm = dict(session=pending[0][0], agree=True)
        for owner in extras:
            owner.call(lambda: owner.c.social.manage_family_union_creation(union.CREATE_ANSWER, confirm, '2'*64, room))
        self.assertEqual(paid_owner.request(support.AUTO_REQ, b'\0')[0], support.build_auto(False))
        paid_family = paid_owner.request(family.SIMPLE_REQ, bytes(4))[0]
        cpu = CPU(paid_family[12:])
        self.assertEqual(cpu.run(0x39d3750), (0, len(paid_family)-12))
        self.assertEqual(cpu.read(OUTPUT+0x468, 1), 0)
        self.assertEqual(_read(self.f.root, paid_actor)['family_free_war'].get('auto'), False)
        wall[0] += 2*DAY
        self.flush(3, extra=extras)
        body = struct.pack('>QB3i', bg, 1, a.role['map_id'], 0, 0)
        self.assertEqual(a.request(war.DECLARE_REQ, body, flow=11)[0], war.build_result(war.DECLARE_REQ))
        self.advance(2, extra=extras)
        inquiries = [p for p in self.sent[paid_actor] if p[4:8] == struct.pack('>I', support.INQUIRY)]
        inquiry, = inquiries
        cpu = CPU(inquiry[12:])
        self.assertEqual(cpu.run(0x39e2ae0), (0, len(inquiry)-12))
        war_id = cpu.read(OUTPUT, 8)
        self.assertEqual(cpu.read(OUTPUT+0x48, 8), bg)
        relations = self.service.relations
        auto_lease, paid_lease = auto_owner.c.team.lease, paid_owner.c.team.lease
        grant = auto_owner.call(lambda: relations.authorize(auto_lease, bl, root=ROOT, flow=0))
        self.assertEqual((grant.battlefield[0].war, grant.battlefield[0].guild), (war_id, auto_guild))
        with self.assertRaises(Rejected):
            paid_owner.call(lambda: relations.authorize(paid_lease, bl, root=ROOT, flow=0))
        with self.assertRaises(Rejected):
            auto_owner.call(lambda: relations.authorize(auto_lease, al, root=ROOT, flow=0))
        before = b.state()['hp'][0]
        auto_owner.dispatch(skill_request(ROOT, 69, bl, actor=auto_actor, direction=0.))
        self.flush(4, extra=extras)
        self.assertLess(b.state()['hp'][0], before)

        answer = struct.pack('>QBQ', war_id, 1, bg)
        self.assertEqual(paid_owner.request(support.ANSWER_REQ, answer, flow=19)[0], support.build_answer())
        self.assertEqual(paid_owner.request(support.ANSWER_REQ, answer, flow=19)[0], support.build_answer())
        self.assertEqual(paid_owner.call(lambda: paid_owner.c.social.family_free_war_view()[3]), 1)
        grant = paid_owner.call(lambda: relations.authorize(paid_lease, bl, root=ROOT, flow=0))
        self.assertEqual((grant.battlefield[0].war, grant.battlefield[0].guild), (war_id, paid_guild))

        def low_hp():
            draft = copy.deepcopy(b.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            b.store._commit(draft)
            b.c.active[2]._restore()

        b.call(low_hp)
        self.flush(2, extra=extras)
        paid_owner.dispatch(skill_request(ROOT, 70, bl, actor=paid_actor, direction=0.))
        self.flush(4, extra=extras)
        self.assertEqual(b.state()['hp'][0], 0)
        stats = _read(self.f.root, bl)['free_war_stats']
        self.assertEqual(stats['deaths'][f'{war_id:016x}'][f'{bg:016x}'],
                         {f'{paid_actor:016x}': [1, 0], f'{auto_actor:016x}': [0, 1]})
        key = struct.pack('>Q', war_id)
        for owner in extras:
            current = owner.request(report.CURRENT_DETAIL_REQ, key)[0]
            cpu = CPU(current[12:])
            self.assertEqual(cpu.run(0x39e1d70), (0, len(current)-12))
            self.assertEqual((cpu.read(OUTPUT+0xc, 8), cpu.read(OUTPUT+0x50, 8)), (ag, bg))
            self.assertEqual((cpu.read(OUTPUT+0x48, 8), cpu.read(OUTPUT+0x8c, 8)), (4, 0))

    def test_public_free_war_reports_persist_real_kills_and_assists_for_both_guilds(self):
        import family_free_war as war
        import family_free_war_report as report
        from native_social import _read
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        wall, guilds = self.declare_public_war()
        a, b = self.a, self.b
        role = dict(a.role, actor_id=b.role['actor_id']+1, name='自由战助攻')
        save_roles(self.f.root/'offline_roles.json', [a.role, b.role, role])
        helper = ConnectionOwner(self, role, 10030)
        self.addCleanup(helper.close)
        al, bl, hl = (peer.role['actor_id'] for peer in (a, b, helper))

        def decode(packet, mid, address):
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), mid)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(address), (0, len(packet)-12))
            return cpu

        before = decode(a.request(report.CURRENT_REQ, struct.pack('>Q', al))[0], report.CURRENT_RSP, 0x39eed40)
        self.assertEqual(before.read(OUTPUT, 4), 1)
        war_id = before.read(OUTPUT+4, 8)
        self.assertEqual(before.read(OUTPUT+12, 8), guilds[1])
        lookup = struct.pack('>Q', war_id)
        denied = decode(helper.request(report.CURRENT_DETAIL_REQ, lookup)[0], report.CURRENT_DETAIL_RSP, 0x39e1d70)
        self.assertNotEqual(denied.read(OUTPUT, 4), 0)
        helper.call(lambda: setattr(helper.store, 'wall_clock', lambda: wall[0]))
        helper.call(lambda: helper.c.social.join_alliance(hl, 5))
        a.call(lambda: a.c.social.invite_to_family(hl, 'b'*64))
        helper.call(lambda: helper.c.social.answer_family_invitation(al, guilds[0], True, 'c'*64))
        self.flush(3, extra=(helper,))

        maximum = b.state()['hp'][1]
        raw = skill_request(ROOT, 70, bl, actor=hl, direction=0.)
        helper.dispatch(raw)
        self.flush(4, extra=(helper,))
        self.assertTrue(0 < b.state()['hp'][0] < maximum)
        self.assertFalse(_read(self.f.root, bl)['free_war_stats']['deaths'])

        def low_hp():
            draft = copy.deepcopy(b.store.state)
            draft.powers[0] = (1, maximum)
            b.store._commit(draft)
            b.c.active[2]._restore()

        b.call(low_hp)
        self.flush(2, extra=(helper,))
        finishing, _ = self.cast()
        self.flush(4, extra=(helper,))
        self.assertEqual(b.state()['hp'][0], 0)
        a.dispatch(finishing)
        self.flush(2, extra=(helper,))
        saved = _read(self.f.root, bl)['free_war_stats']
        self.assertFalse(saved['pending'])
        self.assertEqual(saved['deaths'][f'{war_id:016x}'][f'{guilds[1]:016x}'],
                         {f'{al:016x}': [1, 0], f'{hl:016x}': [0, 1]})

        def assert_detail(owner, mid, response, friendly, enemy, friendly_honor, enemy_honor,
                          expected_result=report.NO_RESULT):
            cpu = decode(owner.request(mid, lookup)[0], response, 0x39e1d70)
            self.assertEqual((cpu.read(OUTPUT, 4), cpu.read(OUTPUT+4, 8)), (0, war_id))
            self.assertEqual((cpu.read(OUTPUT+0xc, 8), cpu.read(OUTPUT+0x50, 8)), (friendly, enemy))
            self.assertEqual((cpu.read(OUTPUT+0x48, 8), cpu.read(OUTPUT+0x8c, 8)), (friendly_honor, enemy_honor))
            self.assertEqual(cpu.read(OUTPUT+0x94, 1), expected_result)
            self.assertEqual(cpu.read(OUTPUT+0x95, 4), 3)
            values = {}
            for index in range(3):
                at = OUTPUT+0x99+index*24
                values[cpu.read(at, 8)] = tuple(cpu.read(at+8+j*4, 4) for j in range(4))
            self.assertEqual(values, {al: (3, 1, 0, 0), hl: (1, 0, 1, 0), bl: (0, 0, 0, 1)})

        assert_detail(a, report.CURRENT_DETAIL_REQ, report.CURRENT_DETAIL_RSP, *guilds, 4, 0)
        assert_detail(b, report.CURRENT_DETAIL_REQ, report.CURRENT_DETAIL_RSP, *reversed(guilds), 0, 4)
        page = struct.pack('>ii', 0, 10)
        listed = decode(a.request(report.HISTORY_REQ, page)[0], report.HISTORY_RSP, 0x39e0ac0)
        self.assertEqual(listed.read(OUTPUT+12, 1), 0)

        wall[0] += war.DURATION
        listed = decode(a.request(report.HISTORY_REQ, page)[0], report.HISTORY_RSP, 0x39e0ac0)
        self.assertEqual((listed.read(OUTPUT+12, 1), listed.read(OUTPUT+13, 8)), (1, war_id))
        assert_detail(a, report.HISTORY_DETAIL_REQ, report.HISTORY_DETAIL_RSP, *guilds, 4, 0, 0)
        assert_detail(b, report.HISTORY_DETAIL_REQ, report.HISTORY_DETAIL_RSP, *reversed(guilds), 0, 4, 1)
        b.call(lambda: b.c.social.leave_family(bl, request_key='d'*64))
        assert_detail(a, report.HISTORY_DETAIL_REQ, report.HISTORY_DETAIL_RSP, *guilds, 4, 0, 0)

    def test_lethal_original_hit_keeps_one_hp_grants_hit_resources_and_finishes_both_duel_sides(self):
        import achievement_protocol as achievement_wire
        from achievement_events import record_player_duel_result

        for owner,won in((self.a,True),(self.b,False)):
            def seed_streak():
                draft=copy.deepcopy(owner.store.state)
                for _ in range(2):record_player_duel_result(draft,won)
                owner.store._commit(draft)
            owner.call(seed_streak)
            owner.call(lambda owner=owner:setattr(owner.c.achievements,'next_sync',0))
        self.flush()
        sent_before_duel={actor:len(packets)for actor,packets in self.sent.items()}

        def low_hp():
            draft=copy.deepcopy(self.b.store.state);draft.powers[0]=(1,draft.powers[0][1])
            self.b.store._commit(draft);self.b.c.active[2]._restore()
        self.b.call(low_hp);self.flush(2);self.duel();before=self.b.state();self.cast();self.flush(5)
        self.assertEqual(self.b.state()['hp'],before['hp']);self.assertEqual(self.a.state()['powers'][9][0],30)
        self.assertEqual(self.a.state()['powers'][3][0],25)
        source_counters=self.a.store.state.achievements['counters']
        target_counters=self.b.store.state.achievements['counters']
        self.assertEqual((source_counters['8'],source_counters['5']),(3,3))
        self.assertEqual((target_counters['253'],target_counters['6']),(3,3))
        self.assertEqual((source_counters.get('254'),target_counters.get('254')),(1,1))
        self.assertFalse(self.service.relations.duels)
        for owner,other in((self.a,self.b),(self.b,self.a)):
            self.assertTrue(any(raw[4:8]==bytes.fromhex('00004652')and len(raw)==25 and raw[12]==3
                                and int.from_bytes(raw[17:25],'big')==other.role['actor_id']
                                for raw in self.sent[owner.role['actor_id']]))
        for owner in(self.a,self.b):
            owner.call(lambda owner=owner:setattr(owner.c.achievements,'next_sync',0))
        self.flush()
        for actor,requirements in((self.a.role['actor_id'],((8,3),(5,3),(254,1))),
                                  (self.b.role['actor_id'],((253,3),(6,3),(254,1)))):
            for requirement,value in requirements:
                self.assertIn(achievement_wire.build_requirement_value(requirement,value),
                              self.sent[actor][sent_before_duel[actor]:])
        for actor,ready_requirement in((self.a.role['actor_id'],5),(self.b.role['actor_id'],6)):
            ready=set()
            for packet in self.sent[actor][sent_before_duel[actor]:]:
                if int.from_bytes(packet[4:8],'big')==0x1d79:
                    count,=struct.unpack_from('>i',packet,12)
                    ready.update(struct.unpack_from(f'>{count}I',packet,16))
            self.assertIn(ready_requirement,ready)
            self.assertIn(254,ready)
        saved=copy.deepcopy(self.b.store.state.achievements);self.cast(flow=72);self.flush(2)
        self.assertEqual(self.b.store.state.achievements,saved)
        from native_purchase_store import PurchaseStore
        for owner in(self.a,self.b):
            cold=PurchaseStore(owner.store.path,owner.store.actor,owner.store.policies)
            self.assertEqual(cold.state.achievements['counters']['254'],1)
            response=next(p for p in owner.request(achievement_wire.COMPLETE_REQ,struct.pack('>I',205))
                          if int.from_bytes(p[4:8],'big')==0x1d6e)
            self.assertEqual(struct.unpack_from('>Ii',response,12),(205,0))
            saved=copy.deepcopy(owner.store.state.achievements)
            owner.request(achievement_wire.COMPLETE_REQ,struct.pack('>I',205),flow=100)
            self.assertEqual(owner.store.state.achievements,saved)
            cold=PurchaseStore(owner.store.path,owner.store.actor,owner.store.policies)
            self.assertIn('205',cold.state.achievements['completed'])

    def test_committed_duel_victory_retries_achievement_save_once(self):
        def low_hp():
            draft=copy.deepcopy(self.b.store.state);draft.powers[0]=(1,draft.powers[0][1])
            self.b.store._commit(draft);self.b.c.active[2]._restore()
        self.b.call(low_hp);self.flush(2);self.duel()
        duel=next(iter(self.service.relations.duels.values()))
        self.advance(duel.starts+29.8-self.now)
        self.assertIn(duel.token,self.service.relations.duels)
        self.cast();self.a.pump()

        def poll(owner):
            for packet in owner.call(lambda:owner.c.player_combat.poll()):owner.send(packet)

        poll(self.b)
        with patch.object(self.a.store,'_commit',side_effect=OSError('temporary winner achievement write failure')):
            poll(self.a)
        self.assertEqual(len(self.a.c.player_combat.tx.pending_duel_victories),1)
        self.assertNotIn('8',self.a.store.state.achievements.get('counters',{}))
        self.assertNotIn('254',self.a.store.state.achievements.get('counters',{}))
        self.assertEqual(self.b.store.state.achievements['counters']['253'],1)
        self.assertEqual(self.b.store.state.achievements['counters']['254'],30)
        self.now+=1.
        for owner in(self.a,self.b):owner.call(owner.sample)
        poll(self.a)
        counters=self.a.store.state.achievements['counters']
        self.assertEqual((counters['8'],counters['5']),(1,1))
        self.assertEqual(counters['254'],30)
        self.assertEqual(self.a.c.player_combat.tx.pending_duel_victories,[])
        poll(self.a)
        self.assertEqual((counters['8'],counters['5']),(1,1))
        self.assertEqual(self.a.store.state.achievements['counters']['254'],30)

    def test_duel_time_boundary_and_slower_rematch_keep_best_saved_result(self):
        from achievement_progress import Conditions
        from native_purchase_store import PurchaseStore
        for index,(elapsed,best,ready) in enumerate(((30.001,31,False),(30,30,True),(40,30,True))):
            with self.subTest(elapsed=elapsed):
                def low_hp():
                    draft=copy.deepcopy(self.b.store.state);draft.powers[0]=(1,draft.powers[0][1])
                    self.b.store._commit(draft);self.b.c.active[2]._restore()
                self.b.call(low_hp);self.flush(2);self.duel()
                duel=next(iter(self.service.relations.duels.values()))
                self.advance(duel.starts+elapsed-self.now)
                self.assertIn(duel.token,self.service.relations.duels)
                raw,_=self.cast(flow=700+index);self.flush(5)
                self.assertFalse(self.service.relations.duels)
                for owner in(self.a,self.b):
                    cold=PurchaseStore(owner.store.path,owner.store.actor,owner.store.policies)
                    self.assertEqual(cold.state.achievements['counters']['254'],best)
                    self.assertEqual(Conditions(cold.state,owner.role).term(254,30),ready)
                    self.assertEqual(cold.state.achievements['counters']['8' if owner is self.a else '253'],index+1)
                before=[copy.deepcopy(owner.store.state.achievements)for owner in(self.a,self.b)]
                self.a.dispatch(raw);self.flush(2)
                self.assertEqual([owner.store.state.achievements for owner in(self.a,self.b)],before)
                if index==0:
                    for owner in(self.a,self.b):
                        response=next(p for p in owner.request(0x1d6d,struct.pack('>I',205))
                                      if int.from_bytes(p[4:8],'big')==0x1d6e)
                        self.assertNotEqual(struct.unpack_from('>i',response,16)[0],0)
                        self.assertNotIn('205',owner.store.state.achievements.get('completed',{}))

    def test_lethal_duel_receiver_save_failure_records_only_successful_resolution(self):
        def low_hp():
            draft=copy.deepcopy(self.b.store.state);draft.powers[0]=(1,draft.powers[0][1])
            self.b.store._commit(draft);self.b.c.active[2]._restore()
        self.b.call(low_hp);self.flush(2);self.duel()
        duel=next(iter(self.service.relations.duels.values()))
        self.advance(duel.starts+29.9-self.now)
        self.assertIn(duel.token,self.service.relations.duels)
        self.cast();self.a.pump()
        before=[owner.state()['file']for owner in(self.a,self.b)]
        def poll_receiver():
            for packet in self.b.call(lambda:self.b.c.player_combat.poll()):self.b.send(packet)
        with patch.object(self.b.store,'_commit',side_effect=OSError('temporary defeated save failure')):
            poll_receiver()
        self.assertEqual([owner.state()['file']for owner in(self.a,self.b)],before)
        for owner in(self.a,self.b):
            self.assertFalse({'8','253','254'}&owner.store.state.achievements.get('counters',{}).keys())
        self.now+=.26
        for owner in(self.a,self.b):owner.call(owner.sample)
        poll_receiver();self.flush(5)
        from achievement_progress import Conditions
        from native_purchase_store import PurchaseStore
        for owner in(self.a,self.b):
            cold=PurchaseStore(owner.store.path,owner.store.actor,owner.store.policies)
            self.assertEqual(cold.state.achievements['counters']['254'],31)
            self.assertEqual(cold.state.achievements['counters']['8' if owner is self.a else '253'],1)
            self.assertFalse(Conditions(cold.state,owner.role).term(254,30))
        before=[copy.deepcopy(owner.store.state.achievements)for owner in(self.a,self.b)]
        poll_receiver();self.flush(2)
        self.assertEqual([owner.store.state.achievements for owner in(self.a,self.b)],before)

    def test_actual_paid_liyuan_blocks_health_and_dingli_damage_but_true_hit_still_grants_source_resources(self):
        self.duel()
        # 从离渊阵外出招，单独验证阵内受方的护体与命中后的收益。
        self.a.call(lambda: setattr(self.a,'x',9500))
        self.advance(.05)
        self.b.dispatch(skill_request(18106001,70,0,actor=self.b.role['actor_id'],direction=0.))
        self.flush(4);self.advance(.1);self.flush(2)
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        before=self.b.state();self.cast();self.flush(4)
        self.assertEqual(self.b.state()['hp'],before['hp'])
        self.assertEqual(self.b.state()['powers'][3],before['powers'][3])
        self.assertEqual(self.a.state()['powers'][9][0],30)
        self.assertEqual(self.a.state()['powers'][3][0],25)
        self.assertTrue(self.service.relations.duels)
        jobs=list(self.service.transfers.jobs.values())
        self.assertEqual(len(jobs),1)
        self.assertTrue(jobs[0].ack.accepted)
        self.assertTrue(jobs[0].ack.value['hit'])
        self.assertEqual(jobs[0].ack.value['plan']['damage'],0)
        self.assertEqual(jobs[0].ack.value['plan']['dingli_damage'],0)
        self.assertEqual(jobs[0].ack.value['plan']['hits'][0]['dingli_damage'],0)
        self.assertFalse(jobs[0].ack.value['defeat'])

    def test_receiver_original_self_skill_after_submit_requotes_guard_and_grants_hit_resources(self):
        self.duel();self.cast();self.a.pump()
        self.b.dispatch(skill_request(18106001,70,0,actor=self.b.role['actor_id'],direction=0.))
        before=self.b.state()
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.flush(4)
        self.assertEqual(self.b.state()['hp'],before['hp'])
        self.assertEqual(self.a.state()['powers'][9][0],30)
        self.assertEqual(self.a.state()['powers'][3][0],25)
        jobs=list(self.service.transfers.jobs.values());self.assertEqual(len(jobs),1)
        self.assertTrue(jobs[0].ack.accepted);self.assertTrue(jobs[0].target_committed)
        self.assertTrue(jobs[0].ack.value['hit']);self.assertEqual(jobs[0].ack.value['plan']['damage'],0)

    def test_receiver_store_failure_has_no_hp_or_source_gain_then_same_phase_retries_once(self):
        self.duel();before_a=self.a.state();before_b=self.b.state();self.cast();self.a.pump()
        def poll_receiver():
            for packet in self.b.call(lambda:self.b.c.player_combat.poll()):self.b.send(packet)
        with patch.object(self.b.store,'_commit',side_effect=OSError('temporary receiver write failure')):
            poll_receiver()
        self.assertEqual(self.b.state()['file'],before_b['file']);self.assertEqual(self.b.state()['hp'],before_b['hp'])
        self.assertEqual(self.a.state()['powers'][9],before_a['powers'][9])
        self.now+=.26
        for owner in(self.a,self.b):owner.call(owner.sample)
        with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
            poll_receiver()
            self.assertEqual(writer.call_count,1)
        self.flush(4)
        self.assertLess(self.b.state()['hp'][0],before_b['hp'][0]);self.assertEqual(self.a.state()['powers'][9][0],30)

    def test_pending_source_gm_level_write_is_deferred_until_receiver_ack(self):
        self.duel();self.cast();self.a.pump()
        self.assertTrue(self.a.call(lambda:self.a.c.player_combat.blocked))
        before=self.a.state();job=self.a.call(lambda:self.a.c.gm.bus.submit(self.a.role['actor_id'],dict(action='set_level',level=129)))
        self.a.pump();self.assertEqual(self.a.state()['file'],before['file']);self.assertEqual(self.a.state()['level'],130)
        self.flush(5)
        self.assertEqual(self.a.call(lambda:self.a.c.gm.bus.get(job)['state']),'applied')
        self.assertEqual(self.a.state()['level'],129)

    def test_pending_source_original_skill_key_waits_until_receiver_ack_and_feedback(self):
        self.duel();self.cast();self.a.pump()
        self.assertTrue(self.a.call(lambda:self.a.c.player_combat.blocked))
        before=self.a.state();queued=skill_request(18110001,72,0,actor=self.a.role['actor_id'],direction=0.)
        self.assertEqual(self.a.dispatch(queued),[])
        self.assertEqual(self.a.call(lambda:list(self.a.c._player_requests)),[(0x172,queued)])
        self.a.pump()
        self.assertEqual(self.a.state()['entry'],before['entry'])
        self.assertEqual(self.a.state()['powers'],before['powers'])
        self.flush(5)
        self.assertEqual(self.a.call(lambda:list(self.a.c._player_requests)),[])
        self.assertEqual(self.a.call(lambda:self.a.e.last_result['spell']),18110001)
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']))
        self.assertEqual(self.a.state()['powers'][9][0],30)

    def test_receiver_disconnect_after_committed_hit_preserves_source_settlement(self):
        self.duel();before=self.b.state();self.cast();self.a.pump();self.b.pump()
        committed=self.b.state();self.assertLess(committed['hp'][0],before['hp'][0])
        saved=self.b.call(lambda:self.b.store.path)
        jobs=list(self.service.transfers.jobs.values());self.assertEqual(len(jobs),1)
        self.assertTrue(jobs[0].target_committed);self.assertEqual(jobs[0].status,'acknowledged')
        self.b.close();self.a.pump();self.a.pump()
        self.assertEqual(self.a.state()['powers'][9][0],30)
        self.assertEqual(self.a.state()['powers'][3][0],25)
        self.assertEqual(saved.read_bytes(),committed['file'])
        self.assertEqual(jobs[0].status,'settled');self.assertFalse(self.service.relations.duels)

    def test_committed_scene_change_revokes_duel_and_old_player_target(self):
        import json
        from native_travel_catalog import route

        self.duel()
        self.b.call(lambda:self.b.c.transfer_scene(route(39)['location'],prepare=False))
        self.a.pump();before=self.a.state();other=self.b.state();self.cast();self.flush()
        for owner, previous in ((self.a, before), (self.b, other)):
            actual, expected = json.loads(owner.state()['file']), json.loads(previous['file'])
            del actual['saved_at'], expected['saved_at']
            self.assertEqual(actual, expected)
            self.assertNotIn('254',owner.store.state.achievements.get('counters',{}))
        self.assertFalse(self.service.relations.duels)


if __name__=='__main__':unittest.main()
