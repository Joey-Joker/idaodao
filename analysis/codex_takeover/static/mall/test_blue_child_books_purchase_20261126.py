"""Five original Qingmei book shelves; CareerSession purchases use system-temp roles."""
from pathlib import Path
import os,sys,tempfile
ROOT=Path(__file__).resolve().parents[2]
TEMP=Path(tempfile.gettempdir()).resolve()
LABEL=sys.argv[sys.argv.index('--label')+1] if '--label' in sys.argv else 'run'
if not LABEL.replace('_','').isalnum():raise ValueError('invalid run label')
OUTPUT=Path(__file__).with_name('blue_child_books_purchase_20261126_'+LABEL+'.json')
WRITES=set()
def temp_role_guard(event,args):
    def check(path):
        if isinstance(path,(str,bytes,os.PathLike)):
            p=Path(os.fsdecode(path)).resolve()
            if not(p.is_relative_to(TEMP) or p==OUTPUT.resolve()):raise PermissionError('test write outside temp/output: '+str(p))
            WRITES.add(str(p))
    if event=='open':
        p,mode,flags=args
        if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):check(p)
    elif event in ('os.remove','os.rmdir','os.mkdir','os.chmod','os.utime'):check(args[0])
    elif event in ('os.rename','os.replace'):check(args[0]);check(args[1])
sys.addaudithook(temp_role_guard)
sys.path.insert(0,str(ROOT))
from copy import deepcopy
from dataclasses import asdict
import hashlib,io,json,struct,time,datetime,unittest
from unittest.mock import patch
from static import test_career_session_integration as roles
from native_role_store import save_roles
from native_purchase_store import PurchaseStore,Offer
import native_purchase_store as saves
from npc_protocol import build_npc_shop_buy_response
SHELVES=dict(zip(range(8598,8603),range(1083201,1083206)))
EVIDENCE=dict(catalog=[],purchases=[],replays=[],refusals=[],stale_replays=[],cold_relogin=[])

def identities():
    files=['native_market.py','native_mall.py','native_mall_catalog.py','native_purchase_store.py','native_inventory_store.py','native_items.py','native_children.py','career_session.py','market_protocol.py','npc_protocol.py','static/test_career_session_integration.py','static/mall/catalog.json','static/mall/item_catalog.json','static/market/market_catalog.json','static/mall/16079b4879dd456ebe217b76df95fbab_qingmei_market_item_policies.json','static/mall/test_blue_child_books_purchase_20261126.py']
    return {f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest()for f in files}

class BlueBookPurchaseTests(unittest.TestCase):
    def start(self,level=31,tokens=10000,opened=True):
        fixture=roles.CareerSessionTests();fixture.setUp();self.addCleanup(fixture.tearDown)
        role=dict(fixture.session.roles.roles[0],career=5,level=level)
        save_roles(fixture.root/'offline_roles.json',[role])
        session=fixture.fresh();self.addCleanup(session.close)
        fixture.login(session);fixture.select(session,role)
        mall=session.active[2];store=mall.store
        proposed=deepcopy(store.state);proposed.wallets['qingmei_tokens']=tokens;store._commit(proposed);mall._restore()
        self.assertFalse(store.state.children['children'])
        if opened:self.open(session)
        return fixture,role,session,mall,store
    def packet(self,session,action,shelf=0,count=1,sequence=1):
        body=struct.pack('>BQI',1,0,6001)if action==1 else struct.pack('>BQIiI',2,0,6001,shelf,count)
        return struct.pack('>IIQQI',28+len(body),0x37de,sequence,session.role['actor_id'],0x37de)+body
    def open(self,session):
        packets=session.handle_request(0x37de,self.packet(session,1))
        opened,=[p for p in packets if roles.op(p)==0x37dd and p[12]==1]
        self.assertEqual(int.from_bytes(opened[25:29],'big',signed=True),0)
        self.assertTrue(set(SHELVES)<={s.shelf_id for s in session.market.stocks(6001)})
    def error(self,packets):
        p,=[p for p in packets if roles.op(p)==0x37dd and p[12]==2]
        return int.from_bytes(p[-4:],'big',signed=True)
    def freeze(self,session):
        mall=session.active[2];store=mall.store
        return deepcopy(store.state),store.path.read_bytes(),deepcopy(mall.items.bag.items),deepcopy(session.profile)
    def assert_unchanged(self,session,before):self.assertEqual(self.freeze(session),before)
    def paid_all(self,session):
        mall=session.active[2];store=mall.store;requests=[]
        for shelf,tid in SHELVES.items():
            before=store.state.wallets['qingmei_tokens'];request=self.packet(session,2,shelf,sequence=shelf)
            packets=session.handle_request(0x37de,request);self.assertEqual(self.error(packets),0)
            self.assertEqual(store.state.wallets['qingmei_tokens'],before-1000)
            book,=[x for x in store.state.items if x.template_id==tid]
            self.assertEqual((book.count,book.flags&1),(1,1))
            token='market:'+session.market.nonce+':'+hashlib.sha256(request).hexdigest()
            line,=store._receipt_lines(store.state.receipts[token])
            self.assertEqual((line['product_id'],line['template_id'],line['pack_count'],line['quantity'],line['currency'],line['unit_price'],line['purchase_limit']),(f'market.shelf.{shelf}',tid,1,1,'qingmei_tokens',1000,1))
            self.assertIn(build_npc_shop_buy_response(0,6001,shelf,1,stock=0,error=0,allow_global=True),packets)
            EVIDENCE['purchases'].append(dict(shelf=shelf,item=tid,balance_before=before,balance_after=store.state.wallets['qingmei_tokens'],receipt_token=token,receipt_line=line,opcodes=[hex(roles.op(p))for p in packets]))
            requests.append((shelf,tid,request,token))
        return requests
    def test_original_catalog_route_prices_and_limits(self):
        catalog=json.loads((ROOT/'static/mall/catalog.json').read_bytes());market=json.loads((ROOT/'static/market/market_catalog.json').read_bytes())
        self.assertFalse([p for p in catalog['products']if any(i['template_id']in SHELVES.values()for i in p['items'])])
        found={r['shelf_id']:r['item_id']for r in market['shelves'].values()if r['item_id']in SHELVES.values()};self.assertEqual(found,SHELVES)
        for sid,tid in SHELVES.items():
            row=market['shelves'][str(sid)];src=row['source']
            self.assertEqual((row['shop_ids'],row['quantity_per_unit'],src['bound'],src['personal_limit'],src['refresh_mode'],src['refresh_parameter']),([6001],1,1,1,0,''))
            self.assertEqual(src['buy_condition'],'if CheckActorMinLevel(31) then return true else LuaSendNotice("31级以上才能购买") return false end')
            self.assertEqual([(c['money_type'],c['cost_param1'])for c in row['costs']if c['money_type']],[(25,1000)])
            EVIDENCE['catalog'].append(dict(shop=6001,shelf=sid,item=tid,name=row['item_name'],source=src))
    def test_five_purchases_exact_replay_limits_and_cold_relogin(self):
        fixture,role,session,mall,store=self.start(tokens=5000)
        requests=self.paid_all(session);before=self.freeze(session)
        with patch.object(store,'purchase_cart',wraps=store.purchase_cart)as purchase:
            for shelf,tid,request,token in requests:
                with self.subTest(stage='paid_replay',item=tid):
                    packets=session.handle_request(0x37de,request)
                    self.assertEqual(self.error(packets),0);self.assert_unchanged(session,before)
                    self.assertTrue(all(p in packets for p in mall.snapshot_packets()))
                    self.assertIn(mall.money(),packets)
                    limits,=[p for p in packets if roles.op(p)==0x37dd and p[12]==7]
                    row_count,=struct.unpack_from('>i',limits,13)
                    self.assertEqual(len(limits),17+20*row_count)
                    rows=[struct.unpack_from('>iIiii',limits,17+20*i)for i in range(row_count)]
                    by_shelf={row[0]:row[1:]for row in rows}
                    self.assertEqual(len(by_shelf),row_count)
                    for sid in SHELVES:self.assertEqual(by_shelf[sid][:2],(1,0))
                    EVIDENCE['replays'].append(dict(shelf=shelf,item=tid,result=0,state_disk_bag_profile_unchanged=True,receipt_token=token))
            purchase.assert_not_called()
        # Add enough funds so the fresh click reaches the permanent-limit check.
        proposed=deepcopy(store.state);proposed.wallets['qingmei_tokens']=10000;store._commit(proposed);mall._restore()
        before=self.freeze(session)
        for shelf,tid in SHELVES.items():
            packets=session.handle_request(0x37de,self.packet(session,2,shelf,sequence=shelf+100))
            self.assertNotEqual(self.error(packets),0);self.assert_unchanged(session,before)
            EVIDENCE['refusals'].append(dict(stage='permanent_limit_new_request',shelf=shelf,item=tid,result=self.error(packets)))
        cold=fixture.fresh();self.addCleanup(cold.close);fixture.login(cold);fixture.select(cold,role);self.open(cold)
        self.assertEqual(cold.active[2].store.state.items,store.state.items)
        self.assertEqual(cold.active[2].store.state.wallets,store.state.wallets)
        limits={x['shelf_id']:x for x in cold.market.limit_rows()}
        before=self.freeze(cold)
        for shelf,tid in SHELVES.items():
            self.assertEqual((limits[shelf]['bought'],limits[shelf]['refresh']),(1,0))
            packets=cold.handle_request(0x37de,self.packet(cold,2,shelf,sequence=shelf+200))
            self.assertEqual(self.error(packets),-1);self.assert_unchanged(cold,before)
            EVIDENCE['cold_relogin'].append(dict(shelf=shelf,item=tid,bought=1,refresh=0,result=-1,persisted_items_wallets_equal=True,state_disk_bag_profile_unchanged=True))
    def test_level30_unopened_insufficient_and_quantity_conditions(self):
        _,_,session,mall,store=self.start(level=30,tokens=10000)
        before=self.freeze(session)
        for shelf,tid in SHELVES.items():
            packets=session.handle_request(0x37de,self.packet(session,2,shelf,sequence=shelf))
            self.assertNotEqual(self.error(packets),0);self.assert_unchanged(session,before)
            EVIDENCE['refusals'].append(dict(stage='level30',shelf=shelf,item=tid,result=self.error(packets)))
        _,_,session,mall,store=self.start(level=31,tokens=999,opened=False)
        before=self.freeze(session)
        for shelf,tid in SHELVES.items():
            packets=session.handle_request(0x37de,self.packet(session,2,shelf,sequence=shelf))
            self.assertNotEqual(self.error(packets),0);self.assert_unchanged(session,before)
            EVIDENCE['refusals'].append(dict(stage='not_open',shelf=shelf,item=tid,result=self.error(packets)))
        self.open(session)
        for shelf,tid in SHELVES.items():
            packets=session.handle_request(0x37de,self.packet(session,2,shelf,sequence=shelf+10))
            self.assertNotEqual(self.error(packets),0);self.assert_unchanged(session,before)
            EVIDENCE['refusals'].append(dict(stage='balance999',shelf=shelf,item=tid,result=self.error(packets)))
        proposed=deepcopy(store.state);proposed.wallets['qingmei_tokens']=10000;store._commit(proposed);mall._restore();before=self.freeze(session)
        for shelf,tid in SHELVES.items():
            packets=session.handle_request(0x37de,self.packet(session,2,shelf,count=2,sequence=shelf+20))
            self.assertNotEqual(self.error(packets),0);self.assert_unchanged(session,before)
            EVIDENCE['refusals'].append(dict(stage='count2_exceeds_permanent_limit',shelf=shelf,item=tid,result=self.error(packets)))
    def test_paid_replays_reject_stale_session_after_external_commit(self):
        _,_,session,mall,store=self.start(tokens=10000)
        requests=self.paid_all(session)
        external=PurchaseStore(store.path,store.actor,store.policies)
        proposed=deepcopy(external.state);proposed.wallets['qingmei_tokens']+=17
        external._deliver(proposed,Offer('fixture.external.reward',1001305,1,'points',0,0),1);external._commit(proposed)
        disk=store.path.read_bytes();disk_sha=hashlib.sha256(disk).hexdigest()
        self.assertNotEqual(disk_sha,store.persisted_sha256)
        for shelf,tid,request,token in requests:
            with self.subTest(item=tid):
                packets=session.handle_request(0x37de,request);result=self.error(packets)
                EVIDENCE['stale_replays'].append(dict(shelf=shelf,item=tid,result=result,opcodes=[hex(roles.op(p))for p in packets],disk_sha256=disk_sha,old_memory_wallet=store.state.wallets['qingmei_tokens'],external_wallet=external.state.wallets['qingmei_tokens'],external_bonus_item=1001305,disk_unchanged=store.path.read_bytes()==disk))
                self.assertEqual(store.path.read_bytes(),disk)
                self.assertEqual(result,-1,'stale paid replay must not acknowledge old bag/wallet')
                self.assertFalse(any(roles.op(p)in(0x3e82,0x6cd)for p in packets))

if __name__=='__main__':
    names=[x for x in sys.argv[1:]if x.startswith('test_')]
    before=identities();start=time.monotonic();began=datetime.datetime.now().astimezone().isoformat()
    suite=unittest.TestSuite(BlueBookPurchaseTests(n)for n in names)if names else unittest.defaultTestLoader.loadTestsFromTestCase(BlueBookPurchaseTests)
    output=io.StringIO();result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite);after=identities()
    report=dict(schema='blue-child-books-direct-purchase-run-20261126-v1',label=LABEL,started_at=began,finished_at=datetime.datetime.now().astimezone().isoformat(),store_version=saves.VERSION,tests_run=result.testsRun,success=result.wasSuccessful(),elapsed_seconds=round(time.monotonic()-start,3),source_hashes_before=before,source_hashes_after=after,sources_stable=before==after,failures=[dict(test=str(t),traceback=x)for t,x in result.failures],errors=[dict(test=str(t),traceback=x)for t,x in result.errors],evidence=EVIDENCE,role_writes_system_temp_only=True,write_destinations=sorted(WRITES),scope='仅五本蓝书直接商店购买；未重复学习/100条库/pending材料专项。',test_output=output.getvalue())
    assert not OUTPUT.exists();OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(output.getvalue());print('REPORT_JSON='+str(OUTPUT));print(json.dumps(dict(success=report['success'],sources_stable=report['sources_stable'],errors=len(result.errors),failures=len(result.failures),report_sha256=hashlib.sha256(OUTPUT.read_bytes()).hexdigest()),ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful()and before==after else 1)
