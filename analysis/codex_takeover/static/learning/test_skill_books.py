"""Actual two-book uses, one durable writer, recovery and original gates."""
from pathlib import Path
from contextlib import ExitStack
import copy,json,struct,sys,tempfile,unittest
from types import SimpleNamespace
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_items import NormalItem,Inventory
from native_item_effects import ItemEffects
from native_mall_catalog import MallCatalog
from native_mall import Mall
from native_purchase_store import Offer,PurchaseStore
from native_skill_books import SkillBooks,rules
from native_growth_profile import compose_profile
from career_profiles import load_profiles
from skill_protocol import decode_learn_all
from skill_book_state import SPECIAL

ACTOR=281475032260659


def use(position=0,flow=1,*,actor=ACTOR,batch=0,action=3):
    body=bytes([action])+struct.pack('>BHB',2,position,0)+bytes(4)+struct.pack('>HHHi',batch,0,0,3)
    return struct.pack('>IIQQI',28+len(body),0x3e80,flow,actor,0x3e80)+body


class BookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog();cls.profiles=load_profiles(130)
    def case(self,career=5,level=130):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        effect=ItemEffects(ACTOR,powers={0:(100,280),1:(100,500)})
        items=SimpleNamespace(actor=ACTOR,bag=Inventory([
            NormalItem(2490080,88,1,0,flags=1),NormalItem(2490080,89,1,1),
            NormalItem(20160002,90,3,2)],(),effect),equipment=(),
            save_path=Path(temp.name)/'bag.json',transfers=SimpleNamespace(stack_limits={}))
        mall=Mall(items,'book-test',lambda *a,**k:None,catalog=self.catalog)
        base=copy.deepcopy(self.profiles[career]);base['level']=level
        current=[compose_profile(base,mall.store.state)];calls=[]
        def publish(profile):current[0]=profile;calls.append(profile);return []
        handler=SkillBooks(mall,dict(actor_id=ACTOR,career=career,level=level),'book-test',lambda *a,**k:None,
            prepare_profile=lambda state:compose_profile(base,state),post_commit=publish,profile_provider=lambda:current[0])
        return SimpleNamespace(mall=mall,base=base,current=current,handler=handler,calls=calls)
    def error(self,packets):return struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3e81),13)[0]
    def test_clicked_book_one_commit_187_and_durable_reload_no_hidden_grants(self):
        c=self.case();before=copy.deepcopy(c.mall.store.state)
        with patch.object(c.mall.store,'_commit',wraps=c.mall.store._commit)as writer:
            result=c.handler.handle_request(0x3e80,use());self.assertEqual(writer.call_count,1)
        self.assertEqual(self.error(result),0)
        actor,entries=decode_learn_all(next(p for p in result if int.from_bytes(p[4:8],'big')==0x187))
        self.assertEqual(actor,ACTOR);self.assertTrue({1200000,1109460}<={s.skill_id for s in entries})
        self.assertNotIn(1106530,{s.skill_id for s in entries})
        self.assertEqual({i.guid for i in c.mall.store.state.items},{89,90})
        for name in before.__dict__:
            if name not in('items','skill_books'):self.assertEqual(getattr(before,name),getattr(c.mall.store.state,name),name)
        disk=c.mall.store.path.read_bytes();c.handler.handle_request(0x3e80,use())
        self.assertEqual(c.mall.store.path.read_bytes(),disk);self.assertEqual(len(c.calls),1)
        denied=c.handler.handle_request(0x3e80,use(1,2));self.assertNotEqual(self.error(denied),0)
        self.assertEqual(c.mall.store.path.read_bytes(),disk)
        loaded=PurchaseStore(c.mall.store.path,ACTOR,self.catalog.policies)
        restored=compose_profile(c.base,loaded.state)
        self.assertTrue({1200000,1109460}<=set(restored['skills']))
        loaded.commit_inventory(loaded.state.items,loaded.state.powers,loaded.state.ready_at)
        self.assertEqual(loaded.state.skill_books,c.mall.store.state.skill_books)
    def test_old_stack_book_supported_careers_only_and_no_batch_grant(self):
        c=self.case();result=c.handler.handle_request(0x3e80,use(2));self.assertEqual(self.error(result),0)
        self.assertEqual(next(i.count for i in c.mall.store.state.items if i.guid==90),2)
        self.assertTrue({1200000,1109460}<=set(c.current[0]['skills']))
        c=self.case(career=10);before=copy.deepcopy(c.mall.store.state)
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,use(2))),0)
        self.assertEqual(c.mall.store.state,before);self.assertFalse(c.mall.store.path.exists())
        c=self.case();before=copy.deepcopy(c.mall.store.state)
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,use(2,batch=2))),0)
        self.assertEqual(c.mall.store.state,before)
    def test_level50_and_all_source_qualified_career_pairs(self):
        c=self.case(level=49);before=copy.deepcopy(c.mall.store.state)
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,use())),0);self.assertEqual(c.mall.store.state,before)
        for career in range(14):
            with self.subTest(career=career):
                c=self.case(career=career,level=50);result=c.handler.handle_request(0x3e80,use())
                self.assertEqual(self.error(result),0);self.assertEqual(c.mall.store.state.skill_books['unlocks'],[1200000,SPECIAL[career]])
                self.assertNotIn(1106530,c.current[0]['skills'])
    def test_writer_and_preparation_failure_no_consumption_or_learning_publish(self):
        for kind in('writer','profile'):
            c=self.case();before=copy.deepcopy(c.mall.store.state);live=copy.deepcopy(c.current[0])
            target=patch.object(c.mall.store,'_commit',side_effect=OSError('test write failure'))if kind=='writer'else patch.object(c.handler,'prepare_profile',side_effect=ValueError('test profile failure'))
            with target:
                if kind=='writer':
                    with self.assertRaises(OSError):c.handler.handle_request(0x3e80,use())
                else:self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,use())),0)
            self.assertEqual(c.mall.store.state,before);self.assertEqual(c.current[0],live);self.assertEqual(c.calls,[])
            self.assertEqual(set(c.mall.items.bag.items),{(2,0),(2,1),(2,2)})
            self.assertFalse(c.mall.store.path.exists())
    def test_schema19_migration_readonly_and_reject_foreign_unlocks(self):
        c=self.case();c.mall.persist();current=json.loads(c.mall.store.path.read_bytes())
        doc={key:current[key]for key in('schema','version','actor_id','bag_slots','saved_at','items','powers',
            'cooldowns','wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active',
            'gm_history','shenbing','shenbing_history','cultivation','cultivation_history','travel','identity',
            'installed_bags','bag_expansion_history')}
        doc['version']=19
        doc['cultivation']={key:doc['cultivation'][key]for key in('xinfa','jingmai','lingshi','jingwei','longzhu','knack','equipment','fusion')}
        legacy=c.mall.store.path.with_name('schema19.json')
        raw=json.dumps(doc,ensure_ascii=False).encode('utf8');legacy.write_bytes(raw)
        loaded=PurchaseStore(legacy,ACTOR,self.catalog.policies);self.assertEqual(loaded.state.skill_books,{})
        self.assertEqual(legacy.read_bytes(),raw)
        self.assertEqual(c.handler.handle_request(0x3e80,use(actor=ACTOR+1)),[])
        self.assertFalse(c.mall.store.state.skill_books)
        c.handler.handle_request(0x3e80,use());foreign=copy.deepcopy(c.mall.store.state)
        base=copy.deepcopy(self.profiles[1])
        with self.assertRaisesRegex(ValueError,'Foreign career'):compose_profile(base,foreign)
        forged=copy.deepcopy(foreign);forged.skill_books['unlocks'].append(1106530)
        with self.assertRaises(ValueError):c.mall.store._validate(forged)
    def test_unrelated_item_request_passes_through(self):
        c=self.case();self.assertIsNone(c.handler.handle_request(0x172,b''))
        self.assertIsNone(c.handler.handle_request(0x3e80,use(3)))
        self.assertEqual(set(rules()),{2490080,20160002})
    def test_older_session_cannot_overwrite_a_newer_purchase(self):
        c=self.case();c.mall.persist()
        store=c.mall.store
        latest=PurchaseStore(store.path,ACTOR,self.catalog.policies)
        latest.purchase(Offer('new.order',1000929,1,'points',1,1),1,'new-order')
        saved=latest.path.read_bytes();before=copy.deepcopy(store.state)
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,use())),0)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(store.state,before)
        self.assertFalse(c.calls)
        self.assertEqual(PurchaseStore(store.path,ACTOR,self.catalog.policies).state,latest.state)
    def test_real_coordinator_dispatch_and_profile_publication_then_reload(self):
        from static import test_career_session_integration as fixture
        from static.test_native_mall import request as checkout
        from native_role_store import save_roles
        for product,currency,wallet,career in ((1322,0,'points',5),(1323,1,'bound_points',13)):
            with self.subTest(product=product,career=career), ExitStack() as cleanup:
                f=fixture.CareerSessionTests();f.setUp()
                cleanup.callback(f.tearDown)
                role=dict(f.session.roles.roles[0],career=career,level=130);actor=role['actor_id']
                save_roles(f.root/'offline_roles.json',[role]);c=f.fresh()
                cleanup.callback(c.close)
                f.login(c);f.select(c,role)
                mall=c.active[2];state=copy.deepcopy(mall.store.state)
                state.wallets[wallet]=10000
                mall.store._commit(state);mall._restore()
                price=2280
                reply=c.handle_request(0x3a6b,checkout([(product,1,price,currency)],tick=10,actor=actor))
                ack=next(p for p in reply if int.from_bytes(p[4:8],'big')==0x3a6c)
                self.assertEqual(int.from_bytes(ack[12:16],'big',signed=True),0)
                self.assertEqual(mall.store.state.wallets[wallet],10000-price)
                book=next(i for i in mall.store.state.items if i.template_id==2490080)
                self.assertEqual((book.count,book.flags),(1,currency))
                learned=c.handle_request(0x3e80,use(book.position,actor=actor,flow=11))
                self.assertEqual(self.error(learned),0)
                self.assertFalse(any(i.guid==book.guid for i in mall.store.state.items))
                self.assertTrue({1200000,SPECIAL[career]}<=set(c.profile['skills']))
                self.assertTrue(c.active[0].entry_skills.handles(1200000))
                self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x187 for p in learned),1)
                c2=f.fresh();cleanup.callback(c2.close);f.login(c2);f.select(c2,role)
                self.assertTrue({1200000,SPECIAL[career]}<=set(c2.profile['skills']))
                self.assertTrue(c2.active[0].entry_skills.handles(1200000))
    def test_after_commit_publication_failure_replay_recovers_without_second_debit(self):
        c=self.case();original=c.handler.post_commit
        with patch.object(c.handler,'post_commit',side_effect=RuntimeError('synthetic publish failure')):
            with self.assertRaises(RuntimeError):c.handler.handle_request(0x3e80,use())
        self.assertTrue(c.mall.store.state.skill_books);saved=c.mall.store.path.read_bytes()
        self.assertNotIn(1109460,c.current[0]['skills'])
        result=c.handler.handle_request(0x3e80,use())
        self.assertEqual(self.error(result),0);self.assertEqual(c.mall.store.path.read_bytes(),saved)
        self.assertTrue({1200000,1109460}<=set(c.current[0]['skills']))


if __name__=='__main__':unittest.main()
