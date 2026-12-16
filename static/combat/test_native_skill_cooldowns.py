"""Original4269 decoder and actual1A35800 CD-key lookup CPU fixtures."""
from pathlib import Path
import hashlib,json,struct,sys,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parents[1]))
sys.path.insert(0,str(HERE.parent/'mall'))
from emulate_empty_actor import CPU,OUTPUT,instruction
from native_skill_cooldowns import build_skill_cooldown,binding,BINDINGS_PATH
from cooldown_protocol import decode_cooldown,CooldownRow
from skill_cd_binding_reader import read_skill_cd_bindings
from test_dungeon_skill_reader import FakeMemory

BINDING={'id':17100101,'cd_id':17100001,'native_cd_ms':5000}


class LookupCPU(CPU):
    """Tiny extension for original pure lookup div/mulss, no native execution."""
    def bytes(self,address,size):
        if address==0x6ee5058 and size==8:return struct.pack('<Q',OUTPUT+0x1000)
        return super().bytes(address,size)
    def run_lookup(self):
        pc=0x1a35800
        for _ in range(200):
            ins=instruction(pc);pc+=ins.size;ops=ins.operands;s=ins.mnemonic
            if s in ('mov','movzx','movss'):
                self.store(ops[0],ins,self.value(ops[1],ins))
            elif s=='lea':self.store(ops[0],ins,self.addr(ops[1],ins))
            elif s=='xor':
                v=self.value(ops[0],ins)^self.value(ops[1],ins)
                self.store(ops[0],ins,v);self.flags(v,0,ops[0].size*8,result=v)
            elif s=='cmp':self.flags(self.value(ops[0],ins),self.value(ops[1],ins),ops[0].size*8)
            elif s=='test':
                v=self.value(ops[0],ins)&self.value(ops[1],ins)
                self.flags(v,0,ops[0].size*8,result=v)
            elif s=='div':
                bits=ops[0].size*8
                dividend=(self.get('rdx')<<bits)|self.get('rax')
                q,r=divmod(dividend,self.value(ops[0],ins))
                self.put('rax',q);self.put('rdx',r)
            elif s=='mulss':
                f=lambda v:struct.unpack('<f',struct.pack('<I',v&0xffffffff))[0]
                value=f(self.value(ops[0],ins))*f(self.value(ops[1],ins))
                self.store(ops[0],ins,struct.unpack('<I',struct.pack('<f',value))[0])
            elif s=='jmp':pc=self.value(ops[0],ins)
            elif s in ('je','jne'):
                if self.cond(s[1:]):pc=self.value(ops[0],ins)
            elif s=='nop':pass
            elif s=='ret':return self.get('al')
            else:raise ValueError(('unsupported bounded lookup instruction',hex(ins.address),s))
        raise ValueError('original lookup instruction bound')


def lookup_fixture(cache_key):
    cpu=LookupCPU(b'')
    world=OUTPUT+0x1000;table=OUTPUT+0x4000;cd=OUTPUT+0x8000
    for addr,value,size in [(world+0x22a8,table,8),(table+8,OUTPUT+0x6000,8),(table+0x10,1,4),
        (OUTPUT+0x6000,OUTPUT+0x7000,8),(OUTPUT+0x6008,OUTPUT+0xd000,8),
        (OUTPUT+0x7000,17100101,4),(OUTPUT+0x700c,17100001,4),
        (cd+0x28,OUTPUT+0x9000,8),(cd+0x30,1,4),(OUTPUT+0x9000,OUTPUT+0xa000,8),
        (OUTPUT+0x9008,OUTPUT+0xd000,8),(OUTPUT+0xa000,cache_key,4),
        (OUTPUT+0xa004,0x459c4000,4),(OUTPUT+0xa008,0x44bb8000,4), #5000/1500ms
        (OUTPUT+0xa00c,1,1)]:cpu.write(addr,value,size)
    cpu.put('rcx',cd);cpu.put('rdx',17100101)
    cpu.put('r8',OUTPUT+0xf000);cpu.put('r9',OUTPUT+0xf010)
    return cpu


class SkillCooldownTests(unittest.TestCase):
    def test_manual_dedicated_groups_decode_as_original_type0(self):
        from types import SimpleNamespace
        from native_career_manual_groups import cooldown_packets
        for career,root,group,total in ((0,18103001,43,20000),(3,13101001,33,20000),
                (10,11112000,81,20000),(10,11118001,80,18000),(11,11141026,74,20000)):
            e=SimpleNamespace(profile={'id':career,'_description_semantics_enabled':True})
            for remaining in (0,12000):
                with self.subTest(root=root,remaining=remaining):
                    p,=cooldown_packets(e,root,remaining)
                    expected=[0,group,remaining,total if remaining else 0]
                    self.assertEqual(decode_cooldown(p)[1],[CooldownRow(*expected)])
                    cpu=CPU(p[12:]);self.assertEqual(cpu.run(0x3be7fb0),(0,len(p)-12))
                    self.assertEqual([cpu.read(OUTPUT+4+i*4,4)for i in range(4)],expected)

    def test_type1_uses_captured_parent_cd_not_spell_or_group(self):
        p=build_skill_cooldown(BINDING,remaining_ms=3500)
        self.assertEqual(decode_cooldown(p),(None,[CooldownRow(1,17100001,3500,5000)]))
        cpu=CPU(p[12:]);self.assertEqual(cpu.run(0x3be7fb0),(0,len(p)-12))
        self.assertEqual([cpu.read(OUTPUT+4+i*4,4) for i in range(4)],
                         [1,17100001,3500,5000])
        for n in range(len(p)-12):
            self.assertNotEqual(CPU(p[12:12+n]).run(0x3be7fb0)[0],0)

    def test_actual_native_lookup_translates_child_and_scales_ms(self):
        cpu=lookup_fixture(17100001)
        self.assertEqual(cpu.run_lookup(),1)
        f=lambda p:struct.unpack('<f',cpu.bytes(p,4))[0]
        self.assertAlmostEqual(f(OUTPUT+0xf000),5,places=5)
        self.assertAlmostEqual(f(OUTPUT+0xf010),1.5,places=5)
        wrong=lookup_fixture(17100101)
        self.assertEqual(wrong.run_lookup(),0)
        self.assertEqual(wrong.read(OUTPUT+0xf000,4),0)

    def test_exact_binding_reader_parent_vector_and_missing(self):
        m=FakeMemory();base=0x400000;cache=0x200000;node=0x210000
        m.put(base+0x6ae5058,struct.pack('<Q',0x100000))
        m.put(0x1022a8,struct.pack('<Q',cache))
        m.put(cache+8,struct.pack('<QI',0x220000,1))
        m.put(0x220000,struct.pack('<QQ',node,0x230000))
        raw=bytearray(0x30)
        struct.pack_into('<I',raw,0,17100101)
        struct.pack_into('<ii',raw,8,5000,17100001)
        struct.pack_into('<QQ',raw,0x10,0x240000,0x24000c)
        m.put(node,raw);m.put(0x240000,struct.pack('<iff',9,1500.,1.0))
        result=read_skill_cd_bindings(m.rd,base,[17100101,17100201])
        self.assertEqual(result['missing'],[17100201])
        self.assertEqual(result['rows'][0]['cd_id'],17100001)
        self.assertEqual(result['rows'][0]['groups'],[{'id':9,'duration_ms':1500.,'factor':1.0}])

    def test_partial_clear_and_invalid_bindings(self):
        p=build_skill_cooldown(BINDING,total_ms=0,remaining_ms=0)
        self.assertEqual(decode_cooldown(p)[1],[CooldownRow(1,17100001,0,0)])
        for binding in ({},dict(BINDING,cd_id=0),dict(BINDING,id=True),dict(BINDING,native_cd_ms=-1)):
            with self.assertRaises(ValueError):build_skill_cooldown(binding)
        for kwargs in ({'remaining_ms':5001},{'remaining_ms':True},{'total_ms':2**32}):
            with self.assertRaises(ValueError):build_skill_cooldown(BINDING,**kwargs)

    def test_real_capture_all14_and_source_identity(self):
        data=json.loads(BINDINGS_PATH.read_text(encoding='utf8'))
        self.assertEqual(len(data['rows']),213)
        self.assertEqual(sorted(c['career'] for c in data['coverage']),list(range(14)))
        self.assertEqual(data['missing_required'],[])
        self.assertEqual(data['FullSkill_duration_mismatches'],[])
        src=HERE.parents[1]/data['source']['path'];raw=src.read_bytes()
        self.assertEqual(len(raw),data['source']['length'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(),data['source']['sha256'])
        self.assertEqual(data['source']['session'],'207350d315ae404bace9b0ee609b514d')

    def test_real_wudu2_3_aliases_detached_and_unknown(self):
        for sid,cd in ((17105001,6000),(17106001,10000),(17107001,18000)):
            row=binding(sid)
            self.assertEqual((row['cd_id'],row['native_cd_ms']),(sid,cd))
            p=build_skill_cooldown(row,remaining_ms=cd//2,total_ms=cd)
            self.assertEqual(decode_cooldown(p)[1],[CooldownRow(1,sid,cd//2,cd)])
        for sid,key in ((17100101,17100001),(18101101,18101001),
                        (15306101,15306001),(13118101,118001),(15303101,15303101)):
            self.assertEqual(binding(sid)['cd_id'],key)
        row=binding(17105001);row['cd_id']=99
        self.assertEqual(binding(17105001)['cd_id'],17105001)
        self.assertIsNone(binding(17106501)) # unrequested effect leaf, never guessed
        self.assertEqual(decode_cooldown(build_skill_cooldown(binding(17105001),
            total_ms=5000,remaining_ms=5000))[1],[CooldownRow(1,17105001,5000,5000)])


if __name__=='__main__':unittest.main()
