"""Synthetic supplied-RPM tests only; never discovers or opens a process."""
from pathlib import Path
import hashlib,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_escort_supply_reader import read_escort_supplies,ITEM_IDS,DEFAULT_BYTE_LIMIT

class Memory:
    def __init__(self,shop_count=4):
        self.base=0x400000;self.world=0x10000000;self.normal_table=0x10100000;self.shop_table=0x10200000
        self.normal_begin=0x11000000;self.shop_begin=0x12000000;self.heap=0x15000000;self.regions={};self.calls=[]
        self.put(0x6ee5058,struct.pack('<Q',self.world))
        self.put(self.world+0x230,struct.pack('<Q',self.normal_table));self.put(self.world+0x558,struct.pack('<Q',self.shop_table))
        self.normal=bytearray(0x6e8*3)
        for index,tid in enumerate((999,2100103,10301022)):
            off=index*0x6e8;struct.pack_into('<I',self.normal,off,tid)
            if tid==999:struct.pack_into('<Q',self.normal,off+8,0xffffffffffffffff);continue
            for field,text in((8,'高级百业令'if tid==2100103 else'高级镖旗'),(0x4d0,'原始来源说明，不推断产出'),(0xd8,'OriginalAction('+str(tid)+')'),(0xc0,'')):
                struct.pack_into('<Q',self.normal,off+field,self.string(text))
            struct.pack_into('<iii',self.normal,off+0x280,9999,0,0)
            struct.pack_into('<i',self.normal,off+0xf0,0)
        self.shops=bytearray(shop_count*0x2a0)
        for index in range(shop_count):
            raw=self.shops;off=index*0x2a0;struct.pack_into('<II',raw,off,100+index,999)
            for s in(0x130,0x140,0x158,0x250,0x260,0x270,0x280):raw[off+s+15]=15
        self.shelf(0,2225,10301022,7,40,[])
        self.shelf(shop_count-1,4156,10301022,19,80,[4063])
        self.flush()
    def put(self,p,raw):self.regions[p]=bytes(raw)
    def string(self,text):
        p=self.heap;self.heap+=0x1000;raw=text.encode();self.put(p,raw+bytes(32));return p
    def array(self,values,fmt='i'):
        if not values:return(0,0,0)
        p=self.heap;self.heap+=0x1000;raw=struct.pack('<'+str(len(values))+fmt,*values);self.put(p,raw);return p,p+len(raw),p+len(raw)
    def shelf(self,index,sid,tid,money,amount,shops):
        off=index*0x2a0;struct.pack_into('<II',self.shops,off,sid,tid);struct.pack_into('<ii',self.shops,off+0x10,money,amount)
        if money==7:struct.pack_into('<QQQ',self.shops,off+0x38,*self.array([2100103]))
        struct.pack_into('<QQQ',self.shops,off+0x208,*self.array(shops))
        struct.pack_into('<i',self.shops,off+0x1bc,1)
        self.shops[off+0x120]=1
        name='高级镖旗'.encode();self.shops[off+0x250:off+0x250+len(name)]=name;self.shops[off+0x25f]=15-len(name)
        struct.pack_into('<i',self.shops,off+0x190,7 if money==19 else 0)
        struct.pack_into('<i',self.shops,off+0x150,3 if money==19 else 0)
        p='1-00:01'.encode();self.shops[off+0x158:off+0x158+len(p)]=p;self.shops[off+0x167]=15-len(p)
    def flush(self):
        self.put(self.normal_begin,self.normal);self.put(self.shop_begin,self.shops)
        self.put(self.normal_table+0x78,struct.pack('<QQQ',self.normal_begin,self.normal_begin+len(self.normal),self.normal_begin+len(self.normal)))
        self.put(self.shop_table+0x78,struct.pack('<QQQ',self.shop_begin,self.shop_begin+len(self.shops),self.shop_begin+len(self.shops)))
    def rd(self,p,n):
        self.calls.append((p,n))
        for begin,raw in self.regions.items():
            if begin<=p and p+n<=begin+len(raw):return raw[p-begin:p-begin+n]
        raise ValueError('unmapped synthetic resource')

class EscortReader(unittest.TestCase):
    def test_exact_two_normal_explain_and_scripts_are_retained_not_executed(self):
        f=Memory();out=read_escort_supplies(f.rd,f.base)
        self.assertEqual(out['requested'],list(ITEM_IDS));self.assertEqual(out['normal_items']['missing'],[])
        rows=out['normal_items']['rows'];self.assertEqual([r['template_id']for r in rows],list(ITEM_IDS))
        self.assertEqual(rows[0]['name'],'高级百业令');self.assertEqual(rows[0]['explain'],'原始来源说明，不推断产出')
        self.assertEqual(rows[0]['other_effect'],'OriginalAction(2100103)');self.assertEqual(rows[0]['raw_sha256'],hashlib.sha256(f.normal[0x6e8:0xdd0]).hexdigest())
        self.assertTrue(out['read_only']);self.assertFalse(out['currency_conversion_inferred']);self.assertLess(out['bytes_read'],DEFAULT_BYTE_LIMIT)
    def test_cost19_remains19_and_item7_param_is_original高级令(self):
        f=Memory();out=read_escort_supplies(f.rd,f.base);rows=[r['source']for r in out['shelves']['rows']]
        self.assertEqual([(r['shelf_id'],r['costs'][0]['money_type'],r['costs'][0]['cost_param1'])for r in rows],[(2225,7,40),(4156,19,80)])
        self.assertEqual(rows[0]['costs'][0]['cost_param2'],[2100103]);self.assertEqual(rows[1]['shop_ids'],[4063])
        self.assertEqual(rows[1]['personal_limit'],7);self.assertEqual(rows[1]['refresh_parameter'],'1-00:01')
        self.assertNotIn('silver',rows[1]);self.assertEqual(rows[1]['refresh_mode'],3)
    def test_complete14343_scan_includes_last_unbound_token_shelf_and_ignores_foreign(self):
        f=Memory(14343);f.shelf(14342,7777,2100103,1,12345,[]);f.flush();out=read_escort_supplies(f.rd,f.base)
        self.assertEqual(out['shelves']['total'],14343);self.assertTrue(out['shelves']['complete_target_scan'])
        self.assertEqual(out['shelves']['missing'],[]);last=out['shelves']['rows'][-1]
        self.assertEqual((last['index'],last['source']['item_id'],last['source']['shop_ids']),(14342,2100103,[]))
        self.assertEqual(last['source']['costs'][0]['cost_param1'],12345) # Synthetic, not an original price.
        self.assertTrue(all(n<=65536 for p,n in f.calls))
    def test_missing_shelves_does_not_invent_missing_item_or_price(self):
        f=Memory();out=read_escort_supplies(f.rd,f.base)
        self.assertEqual(out['shelves']['missing'],[2100103]);self.assertEqual(out['normal_items']['missing'],[])
        self.assertIsNone(out['shelves']['rows'][0]['source']['buy_condition'])
        self.assertEqual(out['normal_items']['rows'][0]['use_condition'],'')
    def test_address_budget_table_and_short_read_boundaries(self):
        f=Memory()
        for kwargs in(dict(byte_limit=4096),dict(byte_limit=True),dict(byte_limit=257*1024*1024)):
            with self.assertRaises(ValueError):read_escort_supplies(f.rd,f.base,**kwargs)
        with self.assertRaises(ValueError):read_escort_supplies(lambda p,n:b'',f.base)
        for field,value in((8,f.normal_begin+len(f.normal)-1),(16,f.normal_begin)):
            f=Memory();header=bytearray(f.regions[f.normal_table+0x78]);struct.pack_into('<Q',header,field,value);f.put(f.normal_table+0x78,header)
            with self.assertRaises(ValueError):read_escort_supplies(f.rd,f.base)
    def test_bad_heap_vector_sso_and_text_are_rejected(self):
        f=Memory();struct.pack_into('<QQQ',f.shops,0x208,0x15000000,0x15000003,0x15000004);f.flush()
        with self.assertRaisesRegex(ValueError,'vector bound'):read_escort_supplies(f.rd,f.base)
        f=Memory();f.shops[0x25f]=16;f.flush()
        with self.assertRaisesRegex(ValueError,'SSO bound'):read_escort_supplies(f.rd,f.base)
        f=Memory();p=struct.unpack_from('<Q',f.normal,0x6e8+0x4d0)[0];f.put(p,b'X'*8192)
        with self.assertRaisesRegex(ValueError,'string bound'):read_escort_supplies(f.rd,f.base)
    def test_original_world_manager_and_headers_must_stay_stable(self):
        for changed in('world','manager','header'):
            f=Memory();counts={};rd=f.rd
            def unstable(p,n):
                counts[p]=counts.get(p,0)+1
                if changed=='world'and p==0x6ee5058 and counts[p]>1:return struct.pack('<Q',f.world+0x1000)
                if changed=='manager'and p==f.world+0x230 and counts[p]>1:return struct.pack('<Q',f.normal_table+0x1000)
                if changed=='header'and p==f.shop_table+0x78 and counts[p]>1:return bytes(24)
                return rd(p,n)
            with self.assertRaisesRegex(ValueError,'changed'):read_escort_supplies(unstable,f.base)
    def test_duplicate_exact_resource_ids_reject_without_dropping_rows(self):
        f=Memory();struct.pack_into('<I',f.normal,0x6e8*2,2100103);f.flush()
        with self.assertRaisesRegex(ValueError,'duplicate normal'):read_escort_supplies(f.rd,f.base)
        f=Memory();struct.pack_into('<I',f.shops,0x2a0*3,2225);f.flush()
        with self.assertRaisesRegex(ValueError,'duplicate shelf'):read_escort_supplies(f.rd,f.base)

if __name__=='__main__':unittest.main()
