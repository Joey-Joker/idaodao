"""真实双 Coordinator 技能提交与有鱼准入事件回归；只用临时存档。"""
from pathlib import Path
import concurrent.futures,copy,select,struct,sys,threading,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import test_player_combat_session as fixture
from native_local_server import LocalServer
from native_items import NormalItem
from fashion_youyu_effects import SOLO,JOIN,quote
import fashion_youyu_protocol as duet_wire
from static.learning.test_skill_books import use as use_book

SHANGSHAN=18110001


def submit(owner,callback):
    future=concurrent.futures.Future();owner.inbox.put((callback,future));return future


def send_packets(owner,packets):
    received=[]
    for packet in packets or():
        LocalServer._send_response(None,owner.server,packet,owner.replay)
        if select.select([owner.client],[],[],.005)[0]:
            raw=owner.receive()
            if raw!=bytes(packet):raise AssertionError('真实socket与技能输出字节不同')
            received.append(raw)
    return received


def request(owner,spell,flow,target=0):
    return fixture.skill_request(spell,flow,target,actor=owner.role['actor_id'],direction=0.)


class YouyuCoordinatorConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.PlayerCombatSessionTests();self.addCleanup(self.f.doCleanups);self.f.setUp()
        self.a,self.b=self.f.a,self.f.b;self.manager=self.f.casts.transactions

    def assert_guard(self,owner,flow):
        def current():
            return owner.e.last_result,owner.e.state['career_semantics']['0']['statuses']['shangshan_guard']
        result,guard=owner.call(current)
        self.assertTrue(result['accepted'],result);self.assertEqual(result['spell'],SHANGSHAN)
        self.assertEqual(result['flow'],flow);self.assertEqual(guard['source'],SHANGSHAN)
        self.assertGreater(guard['until'],self.f.now)

    def while_store_paused(self,work,*,flow):
        entered=threading.Event();release=threading.Event();observed={};original=self.a.store._commit
        other=None
        def writer(draft):
            observed['lock_owned']=self.f.registry.lock._is_owned()
            observed['depth']=self.manager.ordinary_depth[self.a.c.team.lease.token]
            observed['thread']=threading.get_ident();entered.set()
            if not release.wait(10):raise AssertionError('A真实Store没有收到释放事件')
            return original(draft)
        with patch.object(self.a.store,'_commit',writer):
            first=submit(self.a,work)
            try:
                if not entered.wait(5):
                    if first.done():first.result()
                    self.fail('A原技能没有进入真实Store提交')
                self.assertFalse(observed['lock_owned']);self.assertGreater(observed['depth'],0)
                self.assertEqual(observed['thread'],self.a.thread.ident)
                other=submit(self.b,lambda:send_packets(self.b,self.b.replay.respond(request(self.b,SHANGSHAN,flow))))
                packets=other.result(timeout=5)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in packets))
                self.assert_guard(self.b,flow)
                self.assertFalse(first.done(),'A须仍停在真实Store，才能证明B独立完成')
                self.assertIn(self.a.c.team.lease.token,self.manager.ordinary_depth)
            finally:
                release.set();first.result(timeout=10)
                if other is not None:other.result(timeout=10)
        self.assertEqual(self.manager.ordinary_depth,{})
        self.assertEqual(self.manager.reply_busy,set())
        return first.result()

    def test_real_request_store_wait_does_not_block_other_original_skill_and_socket(self):
        packets=self.while_store_paused(
            lambda:send_packets(self.a,self.a.replay.respond(request(self.a,SHANGSHAN,71))),flow=72)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in packets))
        self.assert_guard(self.a,71)
        for owner in(self.a,self.b):
            commits=owner.call(lambda owner=owner:[v for name,v in owner.events if name=='career_world_entry_cost_committed'])
            self.assertEqual(sum(v['spell']==SHANGSHAN for v in commits),1)

    def test_real_default_store_wait_does_not_block_other_original_skill_and_socket(self):
        self.a.dispatch(request(self.a,SHANGSHAN,71));self.assert_guard(self.a,71)
        before=self.a.call(lambda:set(self.a.c.world_mobs.state['receipts']))
        packets=self.while_store_paused(lambda:send_packets(self.a,self.a.c.iter_replies()),flow=72)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in packets))
        self.assert_guard(self.a,71)
        after=self.a.call(lambda:set(self.a.c.world_mobs.state['receipts']))
        self.assertGreater(len(after),len(before))
        self.assertTrue(self.a.call(lambda:any(p.get('done')for p in self.a.e.issued.values()if p['kind']=='default')))

    def learn_youyu(self,owner):
        def seed():
            draft=copy.deepcopy(owner.store.state)
            draft.items=[NormalItem(2020049,draft.next_guid,1,0,flags=1)];draft.next_guid+=1
            owner.store._commit(draft);owner.c.active[2]._restore()
        owner.call(seed)
        packets=owner.dispatch(use_book(actor=owner.role['actor_id']))
        status=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3e81)
        self.assertEqual(struct.unpack_from('>i',status,13)[0],0)
        self.assertIn(2020049,owner.call(lambda:owner.store.state.skill_books['literal']['items']))

    def prepared_join_to_a(self):
        for owner in(self.a,self.b):self.learn_youyu(owner)
        self.a.dispatch(request(self.a,SOLO,60));self.f.flush(3)
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']))
        self.assertIn('401273',self.a.call(lambda:self.a.e.state['buffs'][str(self.a.e.actor)]))
        opaque=0x123456789abcdef0
        self.b.request(duet_wire.INVITE,duet_wire.payload(duet_wire.INVITE,opaque,self.a.role['actor_id'],JOIN))
        self.f.flush(2)
        self.a.request(duet_wire.ANSWER,duet_wire.payload(duet_wire.ANSWER,opaque,self.b.role['actor_id'],JOIN,0))
        self.f.flush(2)
        def effects():
            b=self.b.c.fashion_youyu;a=self.a.c.fashion_youyu
            self.f.peers.approval(b.tx.lease,self.a.role['actor_id'])
            return quote(self.f.casts.snapshots[b.tx.lease.token],self.f.casts.snapshots[a.tx.lease.token],entry=self.b.e)
        return self.b.call(effects)

    def admission_window(self,effects,work,callback_name):
        owner=self.a.c.fashion_youyu;original=owner.dispatch
        entered=threading.Event();release=threading.Event();observed={}
        raw=request(self.b,JOIN,73,self.a.role['actor_id'])
        def dispatch(callback,*args):
            if callback.__name__!=callback_name:return original(callback,*args)
            observed['lock_owned']=self.f.registry.lock._is_owned()
            observed['depth']=self.manager.ordinary_depth[owner.tx.lease.token]
            observed['reply_busy']=owner.tx.lease.token in self.manager.reply_busy
            observed['queued']=len(self.a.c._youyu_requests)
            entered.set()
            if not release.wait(10):raise AssertionError('准入窗口没有收到释放事件')
            packets=original(callback,*args);observed['callback_completed']=True
            return packets
        with patch.object(owner,'dispatch',dispatch):
            pending=submit(self.a,work)
            try:
                if not entered.wait(5):
                    if pending.done():pending.result()
                    self.fail('普通技能未进入Coordinator准入后的dispatch窗口')
                self.assertFalse(observed['lock_owned']);self.assertGreater(observed['depth'],0)
                self.assertFalse(observed['reply_busy'],'此窗口由普通执行占用独立保护')
                with self.assertRaisesRegex(ValueError,'ordinary'):
                    self.b.call(lambda:self.b.c.fashion_youyu.tx.start(effects))
                self.assertEqual(self.manager.reserved,{})
                self.assertEqual(self.b.dispatch(raw),[])
                self.assertEqual(self.b.call(lambda:self.b.c.fashion_youyu._deferred_cast),raw)
                self.assertIsNone(self.b.call(lambda:self.b.c.fashion_youyu.tx.active))
                self.assertEqual(self.manager.reserved,{})
                self.assertFalse(pending.done())
            finally:
                release.set();packets=pending.result(timeout=10)
        self.assertTrue(observed['callback_completed'])
        self.assertEqual(observed['queued'],0)
        self.assertEqual(self.manager.ordinary_depth,{})
        self.assertEqual(self.manager.reserved,{})
        return packets

    def test_admission_to_dispatch_gap_keeps_real_join_reserved_out_until_skill_finishes(self):
        effects=self.prepared_join_to_a()
        packets=self.admission_window(effects,
            lambda:send_packets(self.a,self.a.replay.respond(request(self.a,SHANGSHAN,71))),'_complete_request')
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in packets))
        self.assert_guard(self.a,71)

    def test_deferred_request_keeps_admission_after_dequeue_and_completes_once(self):
        effects=self.prepared_join_to_a()
        # 原1CA技能查询产生真实187回复；未发送期间，普通172沿正式入口入队。
        held=self.a.call(lambda:self.a.replay.respond(self.a.raw(0x1ca)))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x187 for p in held))
        raw=request(self.a,SHANGSHAN,71)
        self.assertEqual(self.a.dispatch(raw),[])
        self.assertEqual(self.a.call(lambda:list(self.a.c._youyu_requests)),[(0x172,raw)])
        self.a.call(lambda:send_packets(self.a,held))
        packets=self.admission_window(effects,lambda:send_packets(self.a,self.a.c.iter_replies()),'_complete_request')
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in packets))
        self.assert_guard(self.a,71)
        self.assertEqual(self.a.call(lambda:list(self.a.c._youyu_requests)),[])
        self.assertEqual(self.a.call(lambda:sum(name=='career_world_entry_cost_committed'and v['spell']==SHANGSHAN
            for name,v in self.a.events)),1)

    def test_scene_control_dispatch_holds_admission_against_real_join(self):
        effects=self.prepared_join_to_a()
        self.admission_window(effects,lambda:send_packets(self.a,self.a.c.iter_replies()),'_scene_control_replies')
        self.assertTrue(self.a.call(lambda:self.a.c.scene_ready))


if __name__=='__main__':unittest.main()
