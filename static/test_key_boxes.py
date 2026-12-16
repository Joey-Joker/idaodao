"""原9种钥匙盒/18掉落分支的原子事务、绑定及共享周限40。"""
from collections import Counter
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,json,struct,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from key_box_catalog import load_catalog,compile_key_box
from key_box_protocol import decode_request,result
from native_key_boxes import KeyBoxes
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from identity_vitality_items import period_keys

ROOT=Path(__file__).resolve().parents[1];ACTOR=281475032260659
NOW=int(datetime(2026,11,10,12,tzinfo=timezone(timedelta(hours=8))).timestamp())


def request(box_pos=7,count=1,key=180960,bound=0,tick=1,actor=ACTOR):
    body=struct.pack('>BiiiB',2,box_pos,count,key,bound)
    return struct.pack('>IIIIQI',28+len(body),0x7d97,0,tick,actor,0x7d97)+body


def query():return struct.pack('>IIIIQI',29,0x54d9,0,1,ACTOR,0x54d9)+b'\0'
def error(packets):return struct.unpack_from('>i',packets[-1],12)[0]


class KeyBoxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=MallCatalog();cls.rules=load_catalog()
        from gift_catalog import load_catalog as gifts
        cls.gifts=gifts()
        cls.audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.now=[NOW];self.events=[]
    def attach(self,tid=1001638,count=1,key=180960,key_count=None,bound=0,box_bound=1,name='role'):
        items=[NormalItem(tid,5,count,7,flags=box_bound),NormalItem(key,6,count if key_count is None else key_count,8,flags=bound)]
        owner=NS(actor=ACTOR,save_path=self.root/(name+'.json'),bag=NS(items={(i.container,i.position):i for i in items},
            effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
        mall=Mall(owner,'key-test',lambda *a,**kw:None,catalog=self.catalog)
        h=KeyBoxes(mall,dict(actor_id=ACTOR,level=200),'key-test',lambda kind,**kw:self.events.append((kind,kw)),
                   catalog=self.rules,clock=lambda:self.now[0])
        return mall,h
    def test_original_wire_fields_and_response_echo(self):
        packet=request(bound=1)
        self.assertEqual(packet[28:].hex(),'0200000007000000010002c2e001')
        command=decode_request(packet,ACTOR)
        self.assertEqual(command,dict(container=2,position=7,count=1,key_id=180960,bound=1))
        self.assertEqual(result(command).hex(),'0000001e00007d9800007d98000000000200000007000000010002c2e001')
        for bad in(packet[:-1],packet+b'\0',request(bound=2),request(actor=ACTOR+1)):
            with self.assertRaises(ValueError):decode_request(bad,ACTOR)
    def test_all_nine_original_boxes_two_keys_and_configured_amount_weights(self):
        self.assertEqual(self.rules['unsupported'],{})
        self.assertEqual(set(map(int,self.rules['items'])),set(range(1001638,1001647)))
        for key,row in self.rules['items'].items():
            self.assertEqual([k['template_id']for k in row['keys']],[180960,180965])
            self.assertEqual(row['count_limit_id'],27);self.assertEqual(row['count_limit']['week_limit'],40)
            self.assertEqual(row['count_limit']['day_limit'],-1)
            for branch in row['keys']:
                self.assertEqual(branch['cost'],1);self.assertEqual(branch['total_weight'],100)
                self.assertEqual([c['weight']for c in branch['choices']],[79,14,5,2])
                amounts=[3,6,12,24]if int(key)<=1001639 else[2,4,8,16]if int(key)<=1001643 else[1,2,4,8]
                self.assertEqual([c['count']for c in branch['choices']],amounts)
    def test_every_pool_interval_both_ends_both_key_bindings_commit_reload_and_retry(self):
        for tid,row in self.rules['items'].items():
            for key in row['keys']:
                for bound in(0,1):
                    start=0
                    for index,choice in enumerate(key['choices']):
                        for ticket in(start,start+choice['weight']-1):
                            with self.subTest(box=tid,key=key['template_id'],bound=bound,ticket=ticket):
                                name=f'{tid}-{key["template_id"]}-{bound}-{index}-{ticket}'
                                mall,h=self.attach(int(tid),key=key['template_id'],bound=bound,box_bound=1-bound,name=name)
                                calls=[]
                                def choose(total):calls.append(total);return ticket
                                h.randbelow=choose;packet=request(key=key['template_id'],bound=bound)
                                response=h.handle_request(0x7d97,packet);self.assertEqual(error(response),0);self.assertEqual(calls,[100])
                                expected_flag=int(bool(bound)or self.audit['item_policies'][str(choice['template_id'])]['binding']==2)
                                self.assertEqual([(i.template_id,i.count,i.flags)for i in mall.store.state.items],[(choice['template_id'],choice['count'],expected_flag)])
                                state=mall.store.state.identity['activities']['vitality_items'];self.assertEqual(state['counts']['27']['week_count'],1)
                                count_wire=next(p for p in response if int.from_bytes(p[4:8],'big')==0x54da)
                                self.assertEqual(struct.unpack_from('>iIIHHHi',count_wire,12),(1,27,NOW,1,1,0,0))
                                loaded,h2=self.attach(int(tid),key=key['template_id'],bound=bound,name=name)
                                self.assertEqual(loaded.store.state,mall.store.state);saved=loaded.store.path.read_bytes()
                                h2.randbelow=lambda n:self.fail('retry may not draw or consume again')
                                self.assertEqual(error(h2.handle_request(0x7d97,packet)),0)
                                self.assertEqual(loaded.store.path.read_bytes(),saved)
                        start+=choice['weight']
    def test_aggregated_key_stacks_keep_other_binding_and_batch_rewards_exact(self):
        mall,h=self.attach(count=3,key_count=1,bound=1)
        mall.items.bag.items[(2,9)]=NormalItem(180960,7,2,9,flags=1)
        mall.items.bag.items[(2,10)]=NormalItem(180960,8,99,10,flags=0);mall.persist()
        tickets=iter((0,79,98));h.randbelow=lambda n:next(tickets)
        self.assertEqual(error(h.handle_request(0x7d97,request(count=3,bound=1))),0)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==432130101),3+6+24)
        self.assertEqual([(i.count,i.flags)for i in mall.store.state.items if i.template_id==180960],[(99,0)])
        self.assertEqual(mall.store.state.identity['activities']['vitality_items']['counts']['27']['week_count'],3)
    def test_weekly_limit_is_shared_across_boxes_keys_and_restart_then_resets_monday(self):
        mall,h=self.attach(count=40,key_count=40);h.randbelow=lambda n:0
        self.assertEqual(error(h.handle_request(0x7d97,request(count=39))),0)
        mall.items.bag.items[(2,12)]=NormalItem(1001639,77,2,12)
        mall.items.bag.items[(2,13)]=NormalItem(180965,78,2,13);mall.persist()
        self.assertEqual(error(h.handle_request(0x7d97,request(box_pos=12,key=180965,tick=2))),0)
        loaded,h2=self.attach();h2.randbelow=lambda n:0;saved=loaded.store.path.read_bytes()
        self.assertLess(error(h2.handle_request(0x7d97,request(box_pos=12,key=180965,tick=3))),0)
        self.assertEqual(loaded.store.path.read_bytes(),saved)
        self.assertEqual(loaded.store.state.identity['activities']['vitality_items']['counts']['27']['week_count'],40)
        limit=self.rules['items']['1001638']['count_limit'];self.now[0]=int(period_keys(NOW,limit)['week'])+7*86400
        self.assertEqual(error(h2.handle_request(0x7d97,request(box_pos=12,key=180965,tick=4))),0)
        self.assertEqual(loaded.store.state.identity['activities']['vitality_items']['counts']['27']['week_count'],1)
        saved=loaded.store.path.read_bytes();self.now[0]-=1
        self.assertLess(error(h2.handle_request(0x7d97,request(tick=5))),0);self.assertEqual(loaded.store.path.read_bytes(),saved)
        packet=h2.handle_request(0x54d9,query())[0];self.assertEqual(int.from_bytes(packet[4:8],'big'),0x54da)
    def test_insufficient_wrong_key_binding_level_and_bad_counts_preserve_everything(self):
        mall,h=self.attach(count=4,key_count=3,bound=1);mall.persist();saved=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        h.randbelow=lambda n:self.fail('rejected input must not draw')
        for packet in(request(count=4,bound=1),request(bound=0),request(key=180965,bound=1),
                      request(count=0,bound=1),request(count=-1,bound=1),request(count=5,bound=1)):
            with self.subTest(packet=packet.hex()):
                self.assertLess(error(h.handle_request(0x7d97,packet)),0)
                self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
        h.role=dict(h.role,level=80)
        self.assertLess(error(h.handle_request(0x7d97,request(bound=1))),0);self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_full_bag_and_disk_error_roll_back_box_key_and_shared_counter(self):
        mall,h=self.attach(count=2,key_count=2);h.randbelow=lambda n:0
        for pos in range(32):
            if pos not in(7,8):mall.items.bag.items[(2,pos)]=NormalItem(2002018,100+pos,9999,pos)
        mall.persist();saved=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        self.assertLess(error(h.handle_request(0x7d97,request())),0)
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
        mall,h=self.attach(name='disk');h.randbelow=lambda n:0;mall.persist();saved=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            self.assertLess(error(h.handle_request(0x7d97,request())),0)
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
        self.assertFalse(any(k=='key_box_opened'for k,e in self.events))
    def test_original_special_drop_additional_script_and_expiry_are_rejected(self):
        box=self.audit['key_boxes'][0]
        for field,offset,value in(('probability',0x28,0.5),):
            audit=copy.deepcopy(self.audit);pool=next(p for p in audit['npc_drop_client']['matches']if p['id']==9985)
            raw=bytearray.fromhex(pool['raw_hex']);struct.pack_into('<f',raw,offset,value);pool['raw_hex']=raw.hex()
            with self.assertRaises(ValueError):compile_key_box(box,self.rows,self.catalog.items,audit)
        audit=copy.deepcopy(self.audit);pool=next(p for p in audit['npc_drop_client']['matches']if p['id']==9985)
        node=pool['parcels'][0]['item_groups'][0]['items'][0];raw=bytearray.fromhex(node['raw_hex']);struct.pack_into('<i',raw,0x40,1);node['raw_hex']=raw.hex()
        with self.assertRaises(ValueError):compile_key_box(box,self.rows,self.catalog.items,audit)
        audit=copy.deepcopy(self.audit);audit['item_policies']['180960']['expire_duration']=60
        with self.assertRaises(ValueError):compile_key_box(box,self.rows,self.catalog.items,audit)
        rows=copy.deepcopy(self.rows);rows['1001638']['other_effect']='evil()'
        with self.assertRaises(ValueError):compile_key_box(box,rows,self.catalog.items,self.audit)
    def test_transfer_wrapper_can_open_then_original_langwen_can_mount(self):
        from native_gifts import Gifts
        import native_langwen as langwen
        import longzhu_protocol as lp
        resources=langwen.catalog()
        for tid,row in self.rules['items'].items():
            for key in(180960,180965):
                with self.subTest(box=tid,key=key):
                    mall,h=self.attach(int(tid),key=key,name=f'consumer-{tid}-{key}');h.randbelow=lambda n:0
                    self.assertEqual(error(h.handle_request(0x7d97,request(key=key))),0)
                    if key==180965:
                        wrapper=mall.store.state.items[0]
                        gifts=Gifts(mall,dict(actor_id=ACTOR,career=5,level=200),'test',lambda *a,**kw:None,catalog=self.gifts)
                        body=struct.pack('>BBHBIHHHi',3,2,wrapper.position,0,0,1,0,0,77)
                        packet=struct.pack('>IIIIQI',28+len(body),0x3e80,0,1,ACTOR,0x3e80)+body
                        self.assertEqual(struct.unpack_from('>i',gifts.handle_request(0x3e80,packet)[-1],13)[0],0)
                    rune_id=row['keys'][0]['choices'][0]['template_id']
                    rune=next(i for i in mall.store.state.items if i.template_id==rune_id)
                    item=resources['items'][rune_id];kind=resources['groups'][int(item['nGroupId'])]['nTypeId']
                    slot,position=next(k for k,r in resources['sockets'].items()if kind in r['nAllowLangwenTypeId'].split(';'))
                    role=dict(actor_id=ACTOR,career=5,level=200,inventory=[asdict(i)for i in mall.store.state.items])
                    progress=lp.read_slot_info(lp.slot_info([dict(jinggong_level=0,zhuomo_level=0,teji_id=0,fumo=[])for _ in range(13)])[12:])
                    progress=langwen.quote(role,progress,dict(action='langwen_unlock',slot=slot,position=position),NOW)['progress']
                    quote=langwen.quote(role,progress,dict(action='langwen_operation',operations=[dict(type=0,slot=slot,position=position,id=rune_id,source_id=0)],
                        costs=[dict(position=rune.position,count=1,in_bag=1)]),NOW)
                    self.assertEqual(quote['consumes'],[dict(guid=rune.guid,count=1)])
                    self.assertEqual(quote['progress']['slots'][slot]['langwen'],[[position,rune_id]])

    def test_coordinator_routes_original_key_box_opcode_to_shared_store(self):
        sys.path.insert(0,str(ROOT/'static'))
        from test_career_session_integration import CareerSessionTests
        from gm_core import execute
        from native_role_store import save_roles
        case=CareerSessionTests();case.setUp()
        try:
            role=dict(case.session.roles.roles[0],level=130)
            save_roles(case.root/'offline_roles.json',[role])
            case.select(case.session,role)
            self.assertEqual(case.session.key_boxes.role['level'],130)
            mall=case.session.active[2]
            execute(mall,dict(action='grant',template_id=1001638,count=1,bound=1),'c'*32)
            execute(mall,dict(action='grant',template_id=180960,count=1,bound=1),'d'*32)
            box=next(i for i in mall.store.state.items if i.template_id==1001638)
            case.session.key_boxes.randbelow=lambda n:0
            reply=case.session.handle_request(0x7d97,request(box_pos=box.position,bound=1,actor=role['actor_id']))
            self.assertEqual(error(reply),0,case.events[-2:])
            self.assertTrue(any(i.template_id==432130101 and i.count==3 for i in mall.store.state.items))
            self.assertFalse(any(i.template_id in(1001638,180960)for i in mall.store.state.items))
            self.assertEqual(mall.store.state.identity['activities']['vitality_items']['counts']['27']['week_count'],1)
        finally:case.tearDown()

    def test_complete_reported_role_copy_keeps_bags_equipment_and_all_other_progress(self):
        from identity_vitality_items import validate_state
        target=self.root/'full-role.mall.json'
        target.write_bytes((ROOT/'static/items/reported_discard_input_20261111.json').read_bytes())
        mall,h=self.attach(name='full-role');proposed=copy.deepcopy(mall.store.state)
        occupied={(i.container,i.position)for i in proposed.items}
        slots=[i for i in range(proposed.bag_slots)if(2,i)not in occupied]
        self.assertGreaterEqual(len(slots),2)
        proposed.items.extend([NormalItem(1001638,proposed.next_guid,1,slots[0],flags=1),
            NormalItem(180960,proposed.next_guid+1,1,slots[1],flags=1)])
        proposed.next_guid+=2;mall.store._commit(proposed);mall._restore()
        before=copy.deepcopy(mall.store.state)
        clock_state=validate_state(before.identity['activities'].get('vitality_items',{}))
        self.now[0]=max(NOW,(clock_state['last_ms']+999)//1000)
        h.randbelow=lambda n:0
        self.assertEqual(error(h.handle_request(0x7d97,request(box_pos=slots[0],bound=1))),0)
        after=copy.deepcopy(mall.store.state)
        self.assertEqual(after.bag_slots,104)
        self.assertEqual(after.installed_bags,before.installed_bags)
        rune_before=sum(i.count for i in before.items if type(i)is NormalItem and i.template_id==432130101)
        self.assertEqual(sum(i.count for i in after.items if type(i)is NormalItem and i.template_id==432130101),rune_before+3)
        self.assertTrue(all(k in after.receipts and after.receipts[k]==v for k,v in before.receipts.items()))
        self.assertEqual(len(after.receipts),len(before.receipts)+1)
        # Only the tested inventory/receipt allocation and shared item-count
        # section may change; retain the copied role's complete other progress.
        after.items=before.items;after.next_guid=before.next_guid;after.receipts=before.receipts
        if 'vitality_items'in before.identity['activities']:
            after.identity['activities']['vitality_items']=before.identity['activities']['vitality_items']
        else:after.identity['activities'].pop('vitality_items')
        self.assertEqual(after,before)


if __name__=='__main__':unittest.main()
