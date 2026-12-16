"""Offline Tengxin planning and exchange and checkout tests with temporary roles."""
import copy,json,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from xinfa_tengxin import quote,config,POLICY
import xinfa_catalog as catalog
from xinfa_nodes import selected_topology,topology
from jingmai_catalog import node_tables
from xinfa_tengxin_protocol import decode_request

class TengxinTests(unittest.TestCase):
    def role(self):return dict(level=150,quest_states={'61951':4},xinfa_seed=b'original-candidates-local-seed'*2)
    def state(self):
        row=dict(id=501,cycle=9,level=0,exp=0)
        tid=selected_topology(row);levels=node_tables()[0]
        row['node_levels']={f'{tid}:{n}':max(level for group,level in levels if group==catalog.integer(p,'m_nAcupointGroup'))
                            for (t,n),p in topology().items() if t==tid}
        return {'bag':{'2':row}}
    def request(self,count=1):return dict(mid=0x456c,position=2,item_id=151102,count=count)
    def test_exact_original_gates(self):
        self.assertEqual(config()['values']['GetTengxinConditionLevel'],150)
        self.assertEqual(config()['values']['GetTengxinConditionQuestId'],61951)
        for role in [dict(level=130),dict(level=150),dict(level=150,quest_states={'61951':3})]:
            state=self.state();before=copy.deepcopy(state)
            with self.assertRaises(ValueError):quote(role,state,self.request(),0)
            self.assertEqual(state,before)
    def test_repeatable_original_candidate_output_and_cost(self):
        state=self.state();before=copy.deepcopy(state);req=self.request(5)
        plan=quote(self.role(),state,req,0);same=quote(self.role(),state,req,99)
        self.assertEqual(plan,same);self.assertEqual(state,before)
        self.assertEqual(plan['materials'],[{'template_id':151102,'count':5}])
        self.assertEqual(plan['progress']['milestones']['1']['total_count'],5)
        self.assertEqual(len(plan['progress']['new_bag']),5)
        ids=set()
        for row in plan['progress']['new_bag'].values():
            self.assertEqual(row['cycle'],1);self.assertEqual(row['bitmap'],[0]*17)
            self.assertEqual(row['local_roll_policy'],POLICY)
            self.assertEqual(row['id'],1010);self.assertIn(row['cw_efficiency'][0],(1,2,3))
            self.assertEqual(catalog.definition(row['cw_ids'][0])['m_nQuality'],'ITEM_QUALITY_3')
            self.assertTrue(any(catalog.integer(r,'m_nNingxinQualityGroup')==row['nx_quality_group'] and
                                catalog.integer(r,'m_nAddAttrID')==row['nx_attrs'][0] for r in catalog.rows('XinFa2NingxinAttrPoolTable')))
            ids.add(row['instance_uid'])
        self.assertEqual(len(ids),5);json.dumps(plan['progress'])
    def test_pity_uses_original_threshold(self):
        state=self.state();state['milestones']={'1':dict(group_id=1,total_count=499,claimed=0,cw_pity=[dict(efficiency=2,progress=79),dict(efficiency=3,progress=499)],nx_pity=[])}
        result=quote(self.role(),state,self.request(),0)
        self.assertEqual(result['progress']['new_bag']['0']['cw_efficiency'],[3])
        self.assertEqual([r['progress'] for r in result['progress']['milestones']['1']['cw_pity']],[0,0])
    def test_unpaid_bad_inputs_reject(self):
        for mutate in ['seed','notfull','count','scroll']:
            role=self.role();state=self.state();req=self.request()
            if mutate=='seed':role.pop('xinfa_seed')
            if mutate=='notfull':state['bag']['2']['node_levels']={}
            if mutate=='count':req['count']=6
            if mutate=='scroll':req['item_id']=151202
            before=copy.deepcopy(state)
            with self.assertRaises(ValueError):quote(role,state,req,0)
            self.assertEqual(state,before)
    def test_original_request(self):
        body=struct.pack('>Hii',2,151102,5);actor=123
        packet=struct.pack('>IIQQI',28+len(body),0x456c,0,actor,0x456c)+body
        self.assertEqual(decode_request(packet,actor),self.request(5))


    def test_original_scroll_combine_is_atomic_and_survives_relogin(self):
        from unittest.mock import patch

        from native_purchase_store import Offer
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.test_career_session_integration import CareerSessionTests, op
        from static.test_native_gifts import error as gift_error, request as use

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        actor = role['actor_id']

        def enter():
            s = case.fresh()
            case.login(s)
            case.select(s, role)
            return s, s.active[2].store

        def request(tick, template, count):
            body = struct.pack('>ii', template, count)
            return struct.pack('>IIQQI', 28+len(body), 0x457e, tick, actor, 0x457e)+body

        def check_reply(packets, template, count, error=0):
            reply = next(packet for packet in packets if op(packet)==0x457f)
            cpu = CPU(reply[12:])
            self.assertEqual(cpu.run(0x38ff400), (0,12))
            self.assertEqual(struct.unpack_from('>iii', reply, 12), (error,template,count))

        def stock(tid):
            return sum(item.count for item in store.state.items if item.template_id==tid)

        session, store = enter()
        original = copy.deepcopy(store.state)
        draft = copy.deepcopy(original)
        for tid, count in ((151103,205), (20261102,20)):
            store._deliver(draft, Offer('fixture.old.yanxin.fragments',tid,count,'points',0,1), 1)
        store._commit(draft)
        session.active[2]._restore()

        clock = [100.]
        session.gifts.clock = lambda: clock[0]
        for tick in range(100,120):
            clock[0] += 1.
            pack = next(item for item in store.state.items if item.template_id==20261102)
            self.assertEqual(gift_error(session.handle_request(0x3e80,use(tick,pack.position,actor))),0)
        self.assertEqual((stock(20261102),stock(151203)), (0,100))

        bad = ((151104,1), (151103,1), (151102,0), (151202,-1), (151202,2), (151202,2**31-1))
        for tick, (template, count) in enumerate(bad, 200):
            saved = store.path.read_bytes()
            check_reply(session.handle_request(0x457e, request(tick,template,count)),template,0,-120008)
            self.assertEqual(store.path.read_bytes(), saved)

        cases = ((151102,151103,2,5), (151202,151203,1,0))
        for tick, (template, fragment, count, remainder) in enumerate(cases, 300):
            packet = request(tick,template,count)
            native = CPU(packet[28:])
            self.assertEqual(native.run(0x38f3320), (0,8))
            self.assertEqual((native.read(OUTPUT,4),native.read(OUTPUT+4,4)), (template,count))
            saved = store.path.read_bytes()
            before = (stock(template),stock(fragment))
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated combine write failure')) as write:
                check_reply(session.handle_request(0x457e, packet),template,0,-120008)
            write.assert_called_once()
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertEqual((stock(template),stock(fragment)),before)
            check_reply(session.handle_request(0x457e, packet),template,count)
            self.assertEqual((stock(template),stock(fragment)),(count,remainder))
            self.assertTrue(all(item.flags==1 for item in store.state.items if item.template_id==template))
            saved = store.path.read_bytes()
            check_reply(session.handle_request(0x457e, packet),template,count)
            self.assertEqual(store.path.read_bytes(), saved)

        session, store = enter()
        self.assertEqual([stock(tid) for tid in (151102,151103,151202,151203)], [2,5,1,0])
        self.assertEqual(store.state.wallets, original.wallets)
        self.assertEqual(store.state.cultivation, original.cultivation)
        saved = store.path.read_bytes()
        for template in (151102,151202):
            body = struct.pack('>Hii',0,template,1)
            packet = struct.pack('>IIQQI',28+len(body),0x456c,400+template,actor,0x456c)+body
            packets = session.handle_request(0x456c,packet)
            reply = next(packet for packet in packets if op(packet)==0x456d)
            self.assertEqual(struct.unpack_from('>i',reply,12)[0],-120008)
            self.assertEqual(CPU(reply[12:]).run(0x3985f80),(0,len(reply)-12))
            self.assertEqual(store.path.read_bytes(),saved)

    def test_mall_yanxin_gifts_keep_original_level_and_price_gates(self):
        from native_mall_catalog import MallCatalog,CatalogError
        cat=MallCatalog()
        for cid,currency,template in ((11608,0,2491891),(11609,1,2491892)):
            row=dict(commodity_id=cid,count=1,price=36800,price_type=currency)
            offers=cat.quote(row,level=150)
            self.assertEqual([(offer.template_id,quantity)for offer,quantity in offers],[(template,1)])
            with self.assertRaises(CatalogError):cat.quote(row,level=149)
            with self.assertRaisesRegex(CatalogError,'price_mismatch'):cat.quote(dict(row,price=1),level=150)

    def test_held_yanxin_gifts_still_open_through_original_rewards(self):
        from native_purchase_store import Offer
        from native_role_store import save_roles
        from static.test_career_session_integration import CareerSessionTests
        from static.test_native_gifts import error, request

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        store = session.active[2].store
        draft = copy.deepcopy(store.state)
        for template, count in ((2491891,2),(2491892,1)):
            store._deliver(draft, Offer('fixture.held.yanxin.gift',template,count,'points',0,1), 1)
        store._commit(draft)
        session.active[2]._restore()

        tick = 600
        session.gifts.clock = lambda: float(tick)

        def use(template):
            nonlocal tick
            tick += 1
            item = next(i for i in store.state.items if i.template_id==template)
            packet = request(tick,item.position,role['actor_id'])
            self.assertEqual(error(session.handle_request(0x3e80,packet)),0)

        for ticket in (8999,9000):
            def pick(stop):
                self.assertEqual(stop,10000)
                return ticket
            session.gifts.randbelow = pick
            use(2491891)
        use(2491892)
        use(18042014)
        use(20261102)
        contents = {151102:1,151202:2,151301:96,151302:16,1001887:10,151203:5}
        for template, count in contents.items():
            items = [i for i in store.state.items if i.template_id==template]
            self.assertEqual(sum(i.count for i in items),count)
            self.assertTrue(all(i.flags==1 for i in items))
        self.assertFalse(any(item.template_id in (2491891,2491892,18042014,20261102) for item in store.state.items))

if __name__=='__main__':unittest.main()
