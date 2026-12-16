"""离线解释原2C53216质量匹配循环；不执行整个原manager/排序器。"""
from pathlib import Path
from collections import Counter
import itertools,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
import langwen_advanced as a,native_langwen as b


class OriginalChartCore(unittest.TestCase):
    def test_all_13_slots_quality_combinations_up_to_five(self):
        charts=sorted(a.tables()['charts'],key=lambda r:-int(r['nPriority']))
        template=CPU(b'');base=OUTPUT+0x10000;qual=OUTPUT+0x20000
        for i,row in enumerate(charts):
            p=base+i*0x60;q=qual+i*0x20
            qs=[int(x.rsplit('_',1)[1])-1 for x in row['eQuality'].split(';')]
            template.write(p,int(row['nChartId']),4);template.write(p+0x18,int(row['eEquipPos']),4)
            template.write(p+0x20,q,8);template.write(p+0x28,q+len(qs)*4,8)
            for k,v in enumerate(qs):template.write(q+4*k,v,4)
        fixtures=[int(r['nId'])for r in b.catalog()['items'].values()if r['nLevel']=='1'and b.catalog()['groups'][int(r['nGroupId'])]['nTypeId']=='1'][:5]
        combinations=[x for n in range(1,6)for x in itertools.combinations_with_replacement((2,3,4),n)]
        cases=0
        for slot in range(13):
            for qualities in combinations:
                cpu=CPU(b'');cpu.mem=template.mem.copy();counts=Counter(qualities)
                cpu.put('rdi',base);cpu.put('rcx',base+len(charts)*0x60);cpu.put('r12d',counts[2]);cpu.put('r13d',counts[3])
                sp=cpu.get('rsp');cpu.write(sp+0x60,counts[4],4);cpu.write(sp+0x68,base+len(charts)*0x60,8);cpu.write(sp+0x70,slot,4)
                cpu.run(0x2c53216);pointer=cpu.get('rax')
                result=a.resonance(slot,list(enumerate(fixtures[:len(qualities)])),dict(zip(fixtures,qualities)))
                if pointer:
                    original=charts[(pointer-base)//0x60]
                    self.assertIsNotNone(result)
                    self.assertEqual(result['chart']['nChartId'],original['nChartId'])
                else:self.assertIsNone(result)
                cases+=1
        self.assertEqual(cases,715)

if __name__=='__main__':unittest.main()
