from pathlib import Path
from datetime import datetime,timedelta
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_purchase_store import PurchaseStore,Offer,PurchaseError
from native_mall_catalog import MallCatalog
from native_mall import Mall as NativeMall
from native_membership import Membership
from native_monthly_welfare import MonthlyWelfare
import membership_protocol as member
import monthly_welfare_protocol as monthly
import welfare_state
import membership_state
ACTOR=0x10000034fa033
def request(mid,seq=1,arg=None,actor=ACTOR):
    if arg is None:body=struct.pack('>Q',actor)
    elif mid==member.LEVEL_REQ:body=struct.pack('>i',arg)
    else:body=bytes([arg])
    return struct.pack('>IIIIQI',28+len(body),mid,0,seq,actor,mid)+body
class Mall:
    consume=NativeMall.consume
    def __init__(self,store):self.store=store;self.actor=store.actor
    def snapshot_packets(self):return[]
    def money(self):return b'money'
    def _restore(self):pass
class BenefitsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'role.json'
        self.store=PurchaseStore(self.path,ACTOR,self.policies,initial_wallets={'points':3000000,'bound_points':100})
        self.mall=Mall(self.store);self.now=datetime(2026,11,11,12,tzinfo=welfare_state.ZONE)
        self.member=Membership(self.mall,'a'*32,lambda*a,**k:None,clock=lambda:self.now.timestamp())
        self.monthly=MonthlyWelfare(self.mall,'a'*32,lambda*a,**k:None,clock=lambda:self.now.timestamp())
    def tearDown(self):self.tmp.cleanup()
    def spend(self,amount,key='purchase',currency='points'):
        self.store.purchase(Offer('actual.mall',1002371,1,currency,amount,flags=1),1,key)
    def claim_member(self,mid,arg=None,seq=1):return self.member.handle_request(mid,request(mid,seq,arg))
    def claim_monthly(self,kind,seq=1):return self.monthly.handle_request(monthly.CLAIM_REQ,request(monthly.CLAIM_REQ,seq,kind))
    def test_spending_thresholds_and_level_awards(self):
        self.spend(100,'bound','bound_points');self.assertEqual(self.member.experience(),0)
        for i,threshold in enumerate(self.member.config['level_exp']):
            self.spend(threshold-self.member.experience(),'buy'+str(i));self.assertEqual(self.member.grade(),i+1)
            self.assertEqual(list(self.member.info(self.store.state.membership)[41:46]),[2]*i+[1]+[0]*(4-i))
            self.claim_member(member.LEVEL_REQ,i,i+1)
            self.assertEqual(list(self.member.info(self.store.state.membership)[41:46]),[2]*(i+1)+[0]*(4-i))
            self.assertEqual(sum(x.count for x in self.store.state.items if x.template_id==1002372+i),1)
        self.assertEqual(self.store.state.membership['levels'],list(range(5)))
        before=self.path.read_bytes();self.claim_member(member.LEVEL_REQ,4,99);self.assertEqual(before,self.path.read_bytes())
    def test_unclaimed_lower_grade_buttons_use_native_three_state_contract(self):
        self.spend(200000);packet=self.member.initial()
        self.assertEqual(list(packet[41:46]),[1,1,0,0,0])
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3cc4330),(0,len(packet)-12))
        self.assertEqual([cpu.read(OUTPUT+0x1d+i,1)for i in range(5)],[1,1,0,0,0])
        self.claim_member(member.LEVEL_REQ,0,91)
        self.assertEqual(list(self.member.info(self.store.state.membership)[41:46]),[2,1,0,0,0])
        loaded=PurchaseStore(self.path,ACTOR,self.policies)
        service=Membership(Mall(loaded),'reloaded',lambda*a,**k:None,clock=lambda:self.now.timestamp())
        self.assertEqual(list(service.initial()[41:46]),[2,1,0,0,0])
    def test_daily_replay_backlog_reload_and_foreign_actor(self):
        self.spend(200000);self.member.initial();self.claim_member(member.DAILY_REQ)
        count=lambda:sum(x.count for x in self.store.state.items if x.template_id==1002371)
        self.assertEqual(count(),3)
        before=self.path.read_bytes();self.claim_member(member.DAILY_REQ);self.claim_member(member.DAILY_REQ,seq=2)
        self.assertEqual(before,self.path.read_bytes())
        self.now+=timedelta(days=10);self.claim_member(member.DAILY_REQ,seq=3);self.assertEqual(count(),9)
        self.claim_member(member.HIDE_REQ,1,4);self.assertTrue(self.store.state.membership['hidden'])
        loaded=PurchaseStore(self.path,ACTOR,self.policies);self.assertEqual(loaded.state.membership,self.store.state.membership)
        before=self.path.read_bytes();self.member.handle_request(member.DAILY_REQ,request(member.DAILY_REQ,5,actor=ACTOR+1));self.assertEqual(before,self.path.read_bytes())
    def test_monthly_first_once_natural_month_retry_reload(self):
        self.claim_monthly(0);self.claim_monthly(1,2)
        self.assertEqual(self.store.state.wallets['bound_points'],1400)
        before=self.path.read_bytes();self.claim_monthly(0);self.claim_monthly(1,2);self.claim_monthly(0,3);self.claim_monthly(1,4)
        self.assertEqual(before,self.path.read_bytes())
        self.now=datetime(2026,12,1,tzinfo=welfare_state.ZONE);self.claim_monthly(1,5)
        self.assertEqual(self.store.state.wallets['bound_points'],1700)
        loaded=PurchaseStore(self.path,ACTOR,self.policies);self.assertEqual(loaded.state.monthly_welfare,self.store.state.monthly_welfare)
    def test_save_failure_does_not_claim_or_credit(self):
        self.spend(50000);self.member.initial();before=self.path.read_bytes();state=copy.deepcopy(self.store.state)
        with patch.object(self.store,'_commit',side_effect=OSError('disk failed')):
            self.claim_member(member.DAILY_REQ);self.claim_monthly(0)
        self.assertEqual(state,self.store.state);self.assertEqual(before,self.path.read_bytes())
    def test_protocol_shapes_and_strings(self):
        packet=self.monthly.initial();self.assertEqual(struct.unpack_from('>II',packet)[:2],(len(packet),monthly.STATUS_RSP))
        off=12;self.assertEqual(struct.unpack_from('>iB',packet,off),(0,1));off+=5
        n=struct.unpack_from('>I',packet,off)[0];self.assertEqual(packet[off+4:off+4+n],b'\0');off+=4+n+16
        n=struct.unpack_from('>I',packet,off)[0];self.assertEqual(off+4+n,len(packet));json.loads(packet[off+4:-1])
        self.assertEqual(len(self.member.initial()),53)
        self.assertEqual(len(member.level(0)),20);self.assertEqual(len(monthly.claim(0)),17)
    def test_expense_record_commits_with_real_spending_and_replay(self):
        self.store.wall_clock=lambda:self.now.timestamp();self.member.initial();self.spend(50000)
        before=self.path.read_bytes();self.spend(50000);self.assertEqual(before,self.path.read_bytes())
        self.assertEqual(self.store.state.membership['exp_records'],[dict(time=int(self.now.timestamp()),amount=50000)])
        reply=self.claim_member(member.HISTORY_REQ);self.assertEqual(struct.unpack_from('>iiii',reply[0],12),(1,int(self.now.timestamp()),50000,0))
        self.spend(100,'binding','bound_points');self.assertEqual(self.store.state.membership['recorded_exp'],50000)
        saved=self.path.read_bytes();state=copy.deepcopy(self.store.state)
        with patch.object(self.store,'_commit',side_effect=OSError('disk failed')):
            with self.assertRaises(OSError):self.spend(50000,'failed')
        self.assertEqual(state,self.store.state);self.assertEqual(saved,self.path.read_bytes())
    def test_version34_history_migration_retains_actual_amount_and_other_state(self):
        self.spend(50000);doc=json.loads(self.path.read_bytes());doc['version']=34;del doc['gift_cooldowns'];del doc['world_experience']
        del doc['cultivation']['affix']
        del doc['membership']['recorded_exp'];del doc['membership']['exp_records'];self.path.write_text(json.dumps(doc),encoding='utf8')
        original=self.path.read_bytes();loaded=PurchaseStore(self.path,ACTOR,self.policies);self.assertEqual(original,self.path.read_bytes())
        service=Membership(Mall(loaded),'b'*32,lambda*a,**k:None,clock=lambda:self.now.timestamp());service.initial()
        self.assertEqual(loaded.state.membership['recorded_exp'],50000);self.assertEqual(loaded.state.membership['exp_records'],[dict(time=int(self.now.timestamp()),amount=50000)])
        self.assertEqual(loaded.state.monthly_welfare,self.store.state.monthly_welfare)
    def test_history_native_500_row_limit_and_signed_amount_chunks(self):
        p=membership_state.initial()
        for n in range(1,502):membership_state.record(p,n,1)
        membership_state.validate(p);self.assertEqual(len(p['exp_records']),500);self.assertEqual(p['exp_records'][0]['amount'],2)
        self.assertEqual(len(member.history(p['exp_records'])),16+500*12)
        packet=member.history([dict(time=1,amount=2**31+4)]);self.assertEqual(struct.unpack_from('>i',packet,12)[0],2)
        self.assertEqual(struct.unpack_from('>iii',packet,16),(1,2**31-1,0));self.assertEqual(struct.unpack_from('>iii',packet,28),(1,5,0))
if __name__=='__main__':unittest.main()
