"""Four local lottery purchases, native draws and cold login on a temporary role."""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from static import test_career_session_integration as flow
from static import test_native_mall as mall_wire
from native_role_store import save_roles
from fitting_lottery_protocol import DRAW_REQ,DRAW_RSP


def request(actor,activity,config,sequence):
    return struct.pack('>IIIIQIiii',40,DRAW_REQ,0,sequence,actor,DRAW_REQ,activity,config,0)


class LotterySessionTests(unittest.TestCase):
    def test_four_purchases_draw_replay_and_cold_login(self):
        base=flow.CareerSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role=dict(base.session.roles.roles[0],career=5,level=160)
        save_roles(base.root/'offline_roles.json',[role])
        session=base.fresh()
        base.login(session)
        base.select(session,role)
        self.addCleanup(session.close)
        mall=session.active[2]
        store=mall.store
        self.assertTrue(store.path.is_relative_to(base.root))
        stamp=1795857600
        store.wall_clock=session.fitting_lottery.clock=lambda:stamp
        deterministic=lambda n:n-1 if n==10000 else 0
        session.fitting_lottery.randbelow=deterministic
        actor=role['actor_id']

        def draw(activity,config,sequence):
            raw=request(actor,activity,config,sequence)
            replies=session.handle_request(DRAW_REQ,raw)
            packet=next(p for p in replies if flow.op(p)==DRAW_RSP)
            self.assertEqual(struct.unpack_from('>i',packet,12),(0,))
            return raw,replies

        # Consume the original daily free single before verifying paid-ticket use.
        draw(15,29,920)
        amount=lambda tid:sum(i.count for i in store.state.items if i.template_id==tid)
        for index,(sku,tid,price,currency,activity,config)in enumerate((
            (9804,3000392,600,1,15,29),(9807,3000392,600,0,15,29),
            (10508,3000511,980,0,14,27),(10506,3000511,1280,0,14,27))):
            with self.subTest(product=sku):
                wallet='bound_points' if currency else 'points'
                balance=store.state.wallets[wallet]
                old=amount(tid)
                purchase=mall_wire.request([(sku,1,price,currency)],tick=921+index*2,actor=actor)
                replies=session.handle_request(0x3a6b,purchase)
                packet=next(p for p in replies if flow.op(p)==0x3a6c)
                self.assertEqual(struct.unpack_from('>i',packet,12),(0,))
                self.assertEqual(store.state.wallets[wallet],balance-price)
                self.assertEqual(amount(tid),old+1)
                palettes=len(store.state.fashion_palettes)
                raw,replies=draw(activity,config,922+index*2)
                self.assertEqual(amount(tid),old)
                if activity==14:
                    self.assertEqual(len(store.state.fashion_palettes),palettes+1)
                    self.assertIn(0x490,[flow.op(p)for p in replies])
                saved=store.path.read_bytes()
                session.fitting_lottery.randbelow=lambda n:self.fail('exact replay drew again')
                replay=session.handle_request(DRAW_REQ,raw)
                self.assertIn(next(p for p in replies if flow.op(p)==DRAW_RSP),replay)
                replay=session.handle_request(0x3a6b,purchase)
                self.assertEqual(struct.unpack_from('>i',next(p for p in replay if flow.op(p)==0x3a6c),12),(0,))
                self.assertEqual(store.path.read_bytes(),saved)
                session.fitting_lottery.randbelow=deterministic
        self.assertEqual(amount(1001913),2)
        expected=deepcopy(store.state)
        session.close()
        cold=base.fresh()
        base.login(cold)
        base.select(cold,role)
        self.addCleanup(cold.close)
        restored=cold.active[2].store.state
        self.assertEqual(restored.fitting_lottery,expected.fitting_lottery)
        self.assertEqual(restored.fashion_palettes,expected.fashion_palettes)
        self.assertEqual(restored.wallets,expected.wallets)
        self.assertEqual(restored.receipts,expected.receipts)
        self.assertEqual(sorted(restored.items,key=lambda i:i.guid),sorted(expected.items,key=lambda i:i.guid))


if __name__=='__main__':unittest.main()
