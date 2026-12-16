"""洞见原配方与 NativeIdentity 单 Store 事务；仅使用临时角色档。"""
import copy,json,re,struct,sys,tempfile,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_identity import Identity
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from native_items import NormalItem,response,build_update
from identity_craft_catalog import catalog
from identity_crafting import initial_state,quote_craft

ACTOR=281475032260659
RECIPES=(30001,30003,30004,30005,30006,30007,30008)


def request(body,flow=1):
    return struct.pack('>IIQQI',28+len(body),0x45cf,flow,ACTOR,0x45cf)+body


class DongjianTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies=MallCatalog().policies

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'role.json'
        self.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.mall=SimpleNamespace(actor=ACTOR,store=self.store,_restore=lambda:None,money=lambda:response(99,bytes(4)))
        self.mall.snapshot_packets=lambda:[build_update(self.mall.store.state.items)]
        self.c=SimpleNamespace(active=[None,None,self.mall],role={'career':5,'level':130,'model':'00000000'},session_nonce='dongjian-test',scene_ready=True)
        self.events=[]
        self.identity=Identity(self.c,lambda *a,**k:self.events.append((a,k)),clock=lambda:1000,rng=SimpleNamespace(randrange=lambda maximum:0))

    def seed(self,rid=30001,*,bound=False,money=None,fill=False):
        rows=catalog().material_requirements(rid);cost=int(catalog().raw_recipe(rid)['nMoneyCost'])
        p=copy.deepcopy(self.store.state)
        p.items=[NormalItem(r['template_id'],200+i,r['amount']*2,i,flags=int(bound))for i,r in enumerate(rows)]
        if fill:
            p.items.extend(NormalItem(520051,1000+i,1,i)for i in range(len(rows),p.bag_slots))
        p.wallets['silver']=cost*2 if money is None else money
        p.wallets['bound_silver']=999999999
        self.store._commit(p)
        body=struct.pack('>ii',rid,len(rows))+b''.join(struct.pack('>iii',1,i,r['amount'])for i,r in enumerate(rows))+struct.pack('>ii',0,int(bound))
        return rows,request(body,rid)

    def ack(self,packets):
        return next(p for p in packets if int.from_bytes(p[4:8],'big')==0x45d0)

    def test_all_seven_quotes_use_original_cost_weights_and_real_products(self):
        c=catalog();st=initial_state()
        self.assertEqual({int(k)for k,r in c.data['recipes'].items()if r['raw']['enSkillType']=='CRAFT_DONGJIAN'},set(RECIPES))
        for rid in RECIPES:
            with self.subTest(recipe=rid):
                row=c.raw_recipe(rid);materials=c.material_requirements(rid)
                self.assertEqual(row['nMoneyType'],'0');self.assertEqual(row['bNeedLearn'],'FALSE')
                inv=[dict(container=2,slot=i,template_id=r['template_id'],amount=r['amount']*2,uid=i+100,flags=0)for i,r in enumerate(materials)]
                cmd=dict(action='manufacture',mid=0x45cf,recipe_id=rid,materials=[dict(bag_type=1,bag_slot=i,item_num=r['amount'])for i,r in enumerate(materials)],catalyst_type=0,use_bound=0)
                products=c.products(rid);total=sum(r['weight']for r in products)
                for ticket in (0,total-1):
                    q=quote_craft(st,cmd,inv,ticket=ticket,currencies={0:int(row['nMoneyCost'])})
                    self.assertEqual(q['money_costs'],[dict(money_type=0,amount=int(row['nMoneyCost']))])
                    self.assertIn(q['grants'][0]['template_id'],[p['template_id']for p in products])
                    self.assertNotIn(q['grants'][0]['template_id'],(450051001,450051002,450051003))
                    self.assertEqual(q['proficiency_gain'],0)
        self.assertEqual(sum(r['weight']for r in c.products(30001)),6000)
        self.assertEqual([r['weight']for r in c.products(30001)],[890]*6+[100]*6+[10]*6)

    def test_original_display_groups_map_to_the_eighteen_actual_fragments(self):
        p=ROOT/'static/identity/resource_tables/Anonymous.XinfaCanpianManuFactureTable_1449504743.xml'
        tree=ET.fromstring(re.sub(r'\s+\[[^\]]+\]="[^"]*"','',p.read_text(encoding='utf8')))
        rows={int(e.attrib['nGroupID']):[int(v.attrib['v'])for v in e.findall('./nItemIDArray/nItemIDArray')]for e in tree.iter('m_Cfg')if 'nGroupID'in e.attrib}
        for tier in range(1,4):
            self.assertEqual(rows[450051000+tier],[450020000+1000*tier+i for i in range(1,7)])
        self.assertEqual(set(sum((rows[k]for k in (450051001,450051002,450051003)),[])),{r['template_id']for r in catalog().products(30001)})

    def test_all_seven_native_manufactures_debit_materials_and_silver_in_one_store(self):
        for rid in RECIPES:
            with self.subTest(recipe=rid):
                rows,raw=self.seed(rid);before=copy.deepcopy(self.store.state)
                packets=self.identity.handle_request(0x45cf,raw)
                self.assertEqual(self.ack(packets)[-4:],bytes(4))
                after=self.store.state;cost=int(catalog().raw_recipe(rid)['nMoneyCost'])
                self.assertEqual(after.wallets['silver'],before.wallets['silver']-cost)
                self.assertEqual(after.wallets['bound_silver'],before.wallets['bound_silver'])
                for row in rows:self.assertEqual(sum(i.count for i in after.items if i.template_id==row['template_id']),row['amount'])
                awarded=[i for i in after.items if i.template_id==catalog().products(rid)[0]['template_id']]
                self.assertEqual(len(awarded),1);self.assertEqual(awarded[0].count,1)
                self.assertEqual(after.identity['vitality'],before.identity['vitality'])
                self.assertEqual(after.identity['craft']['completed'][str(rid)],1)

    def test_repeat_request_and_reload_do_not_debit_or_reroll(self):
        _,raw=self.seed();self.identity.handle_request(0x45cf,raw)
        saved=self.path.read_bytes();state=copy.deepcopy(self.store.state)
        self.identity.handle_request(0x45cf,raw)
        self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(self.store.state,state)
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,state)
        self.mall.store=loaded
        again=Identity(self.c,lambda *a,**k:None,clock=lambda:1000,rng=SimpleNamespace(randrange=lambda maximum:maximum-1))
        again.handle_request(0x45cf,raw)
        self.assertEqual(loaded.state,state);self.assertEqual(self.path.read_bytes(),saved)

    def test_disk_failure_no_cost_reward_receipt_and_retry_once(self):
        _,raw=self.seed();before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.identity.handle_request(0x45cf,raw)
        self.assertEqual(self.store.state,before);self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.ack(self.identity.handle_request(0x45cf,raw))[-4:],bytes(4))
        self.assertEqual(self.store.state.identity['craft']['completed']['30001'],1)

    def test_full_bag_rejects_without_partial_debits_or_receipt(self):
        _,raw=self.seed(fill=True);before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        packets=self.identity.handle_request(0x45cf,raw)
        self.assertNotEqual(self.ack(packets)[-4:],bytes(4))
        self.assertEqual(self.store.state,before);self.assertEqual(self.path.read_bytes(),saved)

    def test_silver_shortage_does_not_spend_bound_silver_or_materials(self):
        _,raw=self.seed(money=199999);before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        self.assertNotEqual(self.ack(self.identity.handle_request(0x45cf,raw))[-4:],bytes(4))
        self.assertEqual(self.store.state,before);self.assertEqual(self.path.read_bytes(),saved)

    def test_bound_material_opt_in_and_product_binding(self):
        _,raw=self.seed(bound=True);before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        denied=raw[:-4]+bytes(4)
        self.assertNotEqual(self.ack(self.identity.handle_request(0x45cf,denied))[-4:],bytes(4))
        self.assertEqual(self.store.state,before);self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.ack(self.identity.handle_request(0x45cf,raw))[-4:],bytes(4))
        self.assertEqual(next(i for i in self.store.state.items if i.template_id==450021001).flags,1)

    def test_native_reward_contains_original_fragment_payload(self):
        _,raw=self.seed();self.identity.handle_request(0x45cf,raw)
        item=next(i for i in self.store.state.items if i.template_id==450021001)
        self.assertEqual(item.subtype,13,'洞见产物必须有原stXinfa_canpian实例，不能作为subtype0空壳发出')


if __name__=='__main__':unittest.main()
