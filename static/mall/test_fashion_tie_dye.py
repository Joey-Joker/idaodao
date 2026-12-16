"""Original wardrobe pattern dye transactions on temporary roles."""

from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from fashion_dye_protocol import EMPTY_TIE_DYE,TIE_UNIT,encode_tie_records
from fashion_protocol import build_set_wire,decode_set_wire
from native_role_store import save_roles
from native_fashion_tie_dye import catalog
from role_appearance_protocol import decode_avatar,encode_avatar
from role_fashion_projection import project_role_fashion
from static import test_career_session_integration as roles
from static import test_native_gifts as gifts_wire
from static import test_native_mall as mall_wire
from static.mall.emulate_empty_actor import CPU,OUTPUT
from static.test_native_fashion_advance import collect,seed,stock,wardrobe_request


def pattern(pattern_id,method=0):
    return TIE_UNIT.pack(1,pattern_id,method,1,50,60,10,80,80,50,100,0)


class TieDyeTests(unittest.TestCase):
    def setUp(self):
        self.case=roles.CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.role=dict(self.case.session.roles.roles[0],career=5,level=150)
        self.actor=self.role['actor_id']
        save_roles(self.case.root/'offline_roles.json',[self.role])
        self.enter()

    def enter(self):
        self.session=self.case.fresh()
        self.case.login(self.session)
        self.case.select(self.session,self.role)
        self.store=self.session.active[2].store

    def buy(self,count):
        before=self.store.state.wallets['points']
        req=mall_wire.request([(9809,count,count*800,0),(10963,1,600,0)],actor=self.actor)
        ack=next(p for p in self.session.handle_request(0x3a6b,req) if roles.op(p)==0x3a6c)
        self.assertEqual(struct.unpack_from('>i',ack,12),(0,))
        self.assertEqual(stock(self.store,3000414),count)
        self.assertEqual(self.store.state.wallets['points'],before-count*800-600)

    def equip(self):
        item=next(i for i in self.store.state.items if i.template_id==8108297)
        self.assertEqual(collect(self.session.handle_request,self.actor,item,410)[:3],(0,1,5188))
        ids=[0]*35;ids[2]=5188
        packet=wardrobe_request(self.actor,2,b'\x01'+build_set_wire(ids,name='染纹验证')+bytes(4),411)
        reply=next(p for p in self.session.handle_request(0x48a,packet) if roles.op(p)==0x48b)
        self.assertEqual(struct.unpack_from('>i',reply,12),(0,))

    def request(self,tick,wire,fid=5188,restore=0,group=799):
        body=struct.pack('>iiiBB',1,fid,group,restore,1)+wire+struct.pack('>i',tick+100)
        return wardrobe_request(self.actor,11,body,tick)

    def apply(self,packet,error=0):
        replies=self.session.handle_request(0x48a,packet)
        ack=next(p for p in replies if roles.op(p)==0x48b)
        self.assertEqual(struct.unpack_from('>iBii',ack,12),(error,11,error,struct.unpack_from('>i',packet,len(packet)-4)[0]))
        return replies

    def test_mall_material_applies_original_patterns_and_persists_both_slots(self):
        self.buy(25)
        self.equip()
        query=roles.partner_request(0xc93,self.actor,b'\0')
        reply=next(p for p in self.session.handle_request(0xc93,query) if roles.op(p)==0xc94)
        self.assertEqual(struct.unpack('>10i',reply[12:]),(9,1001,1002,1006,1007,1012,1015,1017,1018,1031))
        local=pattern(1001)+bytes(TIE_UNIT.size)
        layered=pattern(1001)+pattern(1002,1)
        first=self.request(412,local)
        decoded=CPU(first[28:])
        self.assertEqual(decoded.run(0x3af99c0),(0,len(first)-28))
        self.assertEqual(decoded.read(OUTPUT,1),11)
        for seq,wire,left,index in ((412,local,20,1),(413,layered,0,2)):
            packet=self.request(seq,wire)
            replies=self.apply(packet)
            wardrobe=next(p for p in replies if roles.op(p)==0x48c)
            ack=next(p for p in replies if roles.op(p)==0x48b)
            self.assertEqual(CPU(ack[12:]).run(0x3afa730),(0,13))
            self.assertEqual(stock(self.store,3000414),left)
            records=self.store.state.fashion_tie_dyes
            payload=encode_tie_records(records)
            self.assertIn(payload,wardrobe)
            native_record=CPU(payload[4:])
            self.assertEqual(native_record.run(0x392e700),(0,len(payload)-4))
            self.assertEqual(native_record.read(OUTPUT,4),5188)
            self.assertEqual(decode_set_wire(bytes.fromhex(self.store.state.fashion_sets[1]))['tie_dye'][2],index)
            self.assertEqual(records[5188]['saved'][index-1],wire.hex())
            projection=project_role_fashion(self.store.state)
            self.assertEqual(projection['equip_tie_dyes'],[(18,1,wire)])
            avatar=encode_avatar(projection['equipment'],dyes=projection['equip_dyes'],tie_dyes=projection['equip_tie_dyes'])
            self.assertEqual(CPU(avatar).run(0x392fad0),(0,len(avatar)))
            self.assertEqual(decode_avatar(avatar)['tie_dyes'],[(18,1,wire)])
        self.enter()
        self.assertEqual(project_role_fashion(self.store.state)['equip_tie_dyes'],[(18,1,layered)])
        self.assertEqual(stock(self.store,3000414),0)
        saved=self.store.path.read_bytes()
        self.apply(first)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.apply(self.request(414,local))
        self.assertEqual(project_role_fashion(self.store.state)['equip_tie_dyes'],[(18,1,local)])
        self.apply(self.request(415,EMPTY_TIE_DYE,restore=1))
        self.assertEqual(project_role_fashion(self.store.state)['equip_tie_dyes'],[])
        self.assertEqual(stock(self.store,3000414),0)

    def test_tie_dye_denial_and_save_failure_keep_stock_and_wardrobe(self):
        self.buy(5)
        self.equip()
        state=deepcopy(self.store.state)
        prior=self.store.path.read_bytes()
        local=pattern(1001)+bytes(TIE_UNIT.size)
        for seq,wire,fid,group in ((421,pattern(1001,1)+bytes(TIE_UNIT.size),5188,799),
                                   (422,pattern(1003)+bytes(TIE_UNIT.size),5188,799),
                                   (423,local,4699,516),(425,local,5188,516)):
            self.apply(self.request(seq,wire,fid,group=group),error=-120008)
            self.assertEqual(self.store.path.read_bytes(),prior)
            self.assertEqual(self.store.state,state)
        paid=self.request(424,local)
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('test write denial')):
            self.apply(paid,error=-120008)
        self.assertEqual(self.store.path.read_bytes(),prior)
        self.assertEqual(self.store.state,state)
        self.apply(paid)
        self.assertEqual(stock(self.store,3000414),0)

    def test_unlocks_original_pattern_items_once_and_marks_collection_for_dye(self):
        self.buy(5)
        self.equip()
        mall=self.session.active[2]
        seed(mall,3000406,2)
        seed(mall,3000737,1)
        item=next(i for i in self.store.state.items if i.template_id==3000406)
        req=gifts_wire.request(433,item.position,self.actor)
        saved=self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('test unlock write denial')):
            io_failed = self.session.handle_request(0x3e80,req)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.store.path.read_bytes(),saved)
        replies=self.session.handle_request(0x3e80,req)
        self.assertEqual(gifts_wire.error(replies),0)
        self.assertEqual(stock(self.store,3000406),1)
        self.assertEqual(self.store.state.fashion_tie_patterns,[1003])
        sync=next(p for p in replies if roles.op(p)==0xc94)
        self.assertEqual(struct.unpack('>11i',sync[12:])[:4],(10,1001,1002,1003))
        saved=self.store.path.read_bytes()
        self.assertEqual(gifts_wire.error(self.session.handle_request(0x3e80,req)),0)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.session.gifts.clock=lambda:self.store.state.gift_ready_at[3000406]+1
        self.assertLess(gifts_wire.error(self.session.handle_request(0x3e80,
            gifts_wire.request(434,item.position,self.actor))),0)
        auto=next(i for i in self.store.state.items if i.template_id==3000737)
        self.assertLess(gifts_wire.error(self.session.handle_request(0x3e80,
            gifts_wire.request(435,auto.position,self.actor))),0)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.enter()
        self.assertEqual(self.store.state.fashion_tie_patterns,[1003])
        limits=catalog()['patterns']['1003']['limits']
        defaults=[limits[k][2] for k in ('WholeScale','HorScale','VerScale','Rotation','Density')]
        wire=TIE_UNIT.pack(1,1003,0,1,50,50,*defaults,0)+bytes(TIE_UNIT.size)
        self.apply(self.request(436,wire))
        self.assertEqual(stock(self.store,3000414),0)
        self.assertEqual(project_role_fashion(self.store.state)['equip_tie_dyes'],[(18,1,wire)])
