"""原恢复器和真实临时Store产生的资源凭据：连续链、失败、篡改和缺口。"""
import copy,unittest
from unittest.mock import patch
from static.combat import test_native_power4 as fixture
from native_mana_restore import ManaRestore
from native_resource_tick_receipt import matches


class ResourceTickReceiptTests(unittest.TestCase):
    setUpClass=classmethod(fixture.Power4Tests.setUpClass.__func__)
    setUp=fixture.Power4Tests.setUp
    ticker=fixture.Power4Tests.ticker

    def test_original_mixed_mp_and_xp_commits_form_complete_chain(self):
        xp=self.ticker();self.profile['fight'][83]=10;self.profile['fight'][87]=1000
        mp=ManaRestore(self.store,self.effect,lambda:self.profile,lambda:self.active,lambda *_:False,
                       lambda *a,**k:None,clock=self.clock)
        xp.poll();mp.poll();before=copy.deepcopy(self.store.state);powers=dict(self.effect.powers)
        self.clock.add(1);xp.poll();mp.poll()
        halfway=copy.deepcopy(self.store.state);halfway_powers=dict(self.effect.powers)
        self.clock.add(1);xp.poll();mp.poll()
        self.assertTrue(matches(self.store,before,halfway,powers,halfway_powers))
        self.assertTrue(matches(self.store,before,self.store.state,powers,self.effect.powers))
        self.assertEqual(self.store.state.powers[4],(2,1000));self.assertEqual(self.store.state.powers[1],(37,100))
        self.assertEqual(len(self.store._resource_tick_receipts),4)

    def test_failed_store_has_no_receipt_or_rebase_authority(self):
        xp=self.ticker();xp.poll();before=copy.deepcopy(self.store.state);powers=dict(self.effect.powers)
        self.clock.add(1)
        with patch.object(self.store,'_commit',side_effect=OSError('resource write failure')):
            with self.assertRaises(OSError):xp.poll()
        self.assertFalse(matches(self.store,before,self.store.state,powers,self.effect.powers))
        self.assertFalse(getattr(self.store,'_resource_tick_receipts',()))

    def test_unobserved_store_or_live_power_change_cannot_bridge_chain(self):
        xp=self.ticker();xp.poll();before=copy.deepcopy(self.store.state);powers=dict(self.effect.powers)
        draft=copy.deepcopy(self.store.state);draft.powers[4]=(9,1000);self.store._commit(draft)
        self.effect.powers[4]=(9,1000);self.clock.add(1);xp.poll()
        self.assertFalse(matches(self.store,before,self.store.state,powers,self.effect.powers))
        origin=copy.deepcopy(self.store.state);previous=dict(self.effect.powers)
        self.clock.add(1);xp.poll();self.effect.powers[9]=(14,200)
        self.assertFalse(matches(self.store,origin,self.store.state,previous,self.effect.powers))

    def test_changed_receipt_and_maximum_change_are_not_regular_restoration(self):
        xp=self.ticker();xp.poll();before=copy.deepcopy(self.store.state);powers=dict(self.effect.powers)
        self.clock.add(1);xp.poll();receipt=self.store._resource_tick_receipts[-1]
        receipt.after.powers[4]=(99,1000)
        with self.assertRaisesRegex(ValueError,'凭据已改变'):
            matches(self.store,before,self.store.state,powers,self.effect.powers)
        count=len(self.store._resource_tick_receipts);self.profile['fight'][64]=2000
        self.clock.add(.5);xp.poll()
        self.assertEqual(len(self.store._resource_tick_receipts),count)


if __name__=='__main__':unittest.main()
