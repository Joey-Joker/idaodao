"""玩家事务序列化：精确保留旧签名次序和可变数据校验。"""
from pathlib import Path
import itertools,math,random,unittest
import native_player_combat_transfer as transfer

BASE=Path(__file__).parent/'player_stamp_sort_20261117/native_player_combat_transfer.before.py'
scope={};exec(compile(BASE.read_bytes(),str(BASE),'exec'),scope)
original=scope['_plain']


class PlayerStampSortTests(unittest.TestCase):
    def test_key_prefix_order_and_recursive_signature_exactly_match_previous(self):
        alphabet=['a','1','0',"'",'"','\\',',','(',')',' ','\n','\x00','中','😀']
        keys=[''.join(s)for n in range(4)for s in itertools.product(alphabet,repeat=n)]
        keys.extend([*range(-1100,1101),10**100,-10**100])
        value={k:{'long':list(range(30)),'nested':{'leaf':str(i)}}for i,k in enumerate(keys)}
        self.assertEqual(transfer._plain(value),original(value))
        self.assertEqual(transfer._stamp(value),scope['_stamp'](value))
        rng=random.Random(18109001)
        for _ in range(100):
            chosen=rng.sample(keys,30)
            payload={k:[None,True,False,-0.,b'bytes',{'inner':rng.random()},(1,'value')]for k in chosen}
            self.assertEqual(transfer._plain(payload),original(payload))
            self.assertEqual(transfer._stamp(payload),scope['_stamp'](payload))

    def test_invalid_nested_values_and_keys_still_reject(self):
        for value in (math.inf,-math.inf,math.nan,object(),{True:1},{1.:1},{b'x':1},{(1,):1},set(),bytearray(b'x')):
            with self.subTest(value=type(value).__name__):
                for plain in(original,transfer._plain):
                    with self.assertRaises(ValueError):plain({'nested':[{'leaf':value}]})

    def test_request_and_ack_changes_are_recomputed_on_every_check(self):
        binding=transfer.Binding(1,'lease','nonce',(1,10011,'scene',0),123,'binding')
        request=transfer.Request('request','phase',binding,binding,{'nested':{'power':3,'other':5}},100.,102.)
        job=transfer._Job(request,transfer._request_signature(request),'snapshot')
        job.ack=transfer.Ack(True,{'plan':{'damage':10}})
        job.ack_signature=transfer._stamp(vars(job.ack))
        manager=transfer.Transfers.__new__(transfer.Transfers);manager.jobs={request.token:job}
        manager._check(job)
        request.payload['nested']['power']=4
        with self.assertRaisesRegex(ValueError,'请求凭据'):manager._check(job)
        request.payload['nested']['power']=3;manager._check(job)
        request.payload['nested']['power']=object()
        with self.assertRaisesRegex(ValueError,'只接受独立数据'):manager._check(job)
        request.payload['nested']['power']=3;manager._check(job)
        power=request.payload['nested'].pop('power')
        request.payload['nested']['power']=power
        manager._check(job)
        self.assertEqual(job.request_fingerprint,transfer._request_fingerprint(request))
        job.ack.value['plan']['damage']=11
        with self.assertRaisesRegex(ValueError,'回执'):manager._check(job)
        job.ack.value['plan']['damage']=10;manager._check(job)

    def test_binary_request_rejects_equal_content_with_unowned_buffer_type(self):
        binding=transfer.Binding(1,'lease','nonce',(1,10011,'scene',0),123,'binding')
        request=transfer.Request('request','phase',binding,binding,{'nested':[b'binary']},100.,102.)
        job=transfer._Job(request,transfer._request_signature(request),'snapshot')
        manager=transfer.Transfers.__new__(transfer.Transfers);manager.jobs={request.token:job}
        manager._check(job)
        request.payload['nested'][0]=bytearray(b'binary')
        with self.assertRaisesRegex(ValueError,'只接受独立数据'):manager._check(job)


if __name__=='__main__':unittest.main()
