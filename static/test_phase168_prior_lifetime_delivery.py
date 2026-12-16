"""本批期限实际影响的三个旧来源，验证六种奖励交付及冷回执。"""
from copy import deepcopy
from unittest.mock import Mock,patch
import unittest
from static import test_phase168_batch as batch
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

class PriorLifetimeDelivery(unittest.TestCase):
    setUp=batch.BatchRules.setUp
    connect=batch.BatchRules.connect
    setUpClass=classmethod(batch.BatchRules.setUpClass.__func__)

    def test_three_prior_sources_all_six_exact_lifetimes_and_cold_receipts(self):
        affected=batch.read(batch.OUT/"prior_delivery_lifetime_intersections.json")
        self.assertEqual(affected,{"1001141":["6007970"],"1001172":["6041016"],"1002392":["9554016","9554017","9554018","9554019"]})
        seen=set();cases=0
        for key,targets in affected.items():
            full=self.rules["items"][key];candidates=full.get("level_variants",[dict(min_level=max(1,full["min_level"]),max_level=200,rule=full)])
            for vi,v in enumerate(candidates):
                level=max(1,full["min_level"],v["min_level"])
                if level>min(v["max_level"],200):continue
                row=v["rule"];options=[(None,0)]
                options.extend(((pi,gi),ci)for pi,p in enumerate(row.get("cached_pools",[]))for gi,g in enumerate(p["groups"])for ci in range(len(g["choices"])))
                for oi,(selected,index)in enumerate(options):
                    grants,wallets,tickets,_,_=batch.common.plan(row,selected=selected,index=index)
                    present={str(g["template_id"])for g in grants}&set(targets)
                    if not present:continue
                    for flags in(0,1):
                        label=f"prior-{key}-{vi}-{oi}-{flags}"
                        m,g,_=self.connect(int(key),flags=flags,level=level,label=label)
                        raw=request(slot=7,actor=m.actor,indices=(),amounts=());g.randbelow=Mock(side_effect=tickets)
                        want=batch.expected_gift(m,g,row,m.store.state.items[0],raw,1,grants,wallets)
                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                        for item in m.store.state.items:
                            if str(item.template_id)not in present:continue
                            p=self.baseline["new_lifetimes"][str(item.template_id)]
                            self.assertEqual((item.expire_time,item.expire_duration),(0,2592000)if p["expire_type"]==3 else(int(self.wall[0])+172800,0))
                            seen.add(str(item.template_id))
                        saved=m.store.path.read_bytes();cold,h,_=self.connect(int(key),flags=flags,level=level,label=label)
                        want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                        with patch.object(h,"randbelow",side_effect=AssertionError("prior cold redrew")):
                            self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);cases+=1
        self.assertEqual(seen,{v for values in affected.values()for v in values});self.assertGreaterEqual(cases,12)
