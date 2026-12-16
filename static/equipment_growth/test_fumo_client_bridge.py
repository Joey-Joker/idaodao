from pathlib import Path
import copy,json,struct,subprocess,sys,tempfile,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static'));sys.path.insert(0,str(ROOT/'static/mall'))
import fumo_protocol as f
import longzhu_protocol as p
import native_fumo_client_bridge as bridge
import current_listen_static as native
from emulate_empty_actor import CPU,OUTPUT

GUARDS=[(0x3ad7130,24),(0x3c1c694,5),(0x29cafd0,24),(0x1c4d490,32),(0x1c4da80,24),(0x1c1149c,17)]

def fixture():
    rows=[[0,1,1],[1,2,3]];full=f.full_info_pod(rows,2)
    cpu=CPU(struct.pack('>I',0x4354)+f.full_info(rows,2)[12:])
    if cpu.run(0x3c1ea60)!=(0,len(f.full_info(rows,2))-8):raise AssertionError('Original fullInfo decoder')
    if cpu.bytes(OUTPUT+4,0x38a)!=full:raise AssertionError('Original fullInfo POD')
    slots=[{}for _ in range(13)]
    slots[0]['fumo']=[[dict(level=1,sets=[[5,21319,10,21331,2]],spares=[[5,21340]])]]
    slots[1]['fumo']=[[],[dict(level=3,sets=[[100,11101,105,11102,7],[90,11103,0,0,0]],spares=[]),dict(level=2,sets=[[60,12101,0,0,0]],spares=[[50,12102]])]]
    packet=p.slot_info(slots);cpu=CPU(struct.pack('>I',0x1998)+packet[12:])
    if cpu.run(0x3b823f0)!=(0,len(packet)-8):raise AssertionError('Original shared slot decoder')
    tagged=cpu.bytes(OUTPUT,4+1+13*0x4dc);expected=bytearray(b'\x0d')
    for row in slots:
        domains=copy.deepcopy(row.get('fumo',[]))
        while len(domains)<2:domains.append([])
        for domain in domains:
            while len(domain)<2:domain.append(dict(level=0,sets=[],spares=[]))
        expected+=f.fumo_pod(domains)
    return dict(full=full.hex(),tagged=tagged.hex(),expected_slots=expected.hex(),
        guards=[dict(va=va,bytes=native.rd(va,size).hex())for va,size in GUARDS])

class FumoClientBridgeTests(unittest.TestCase):
    def test_pure_node_and_actual_adapter_fake_memory(self):
        with tempfile.TemporaryDirectory()as directory:
            path=Path(directory)/'original_cpu_pod.json';path.write_text(json.dumps(fixture()),encoding='utf8')
            result=subprocess.run(['node',str(Path(__file__).with_suffix('.js')),str(path)],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('Fake Frida adapter passed',result.stdout)
    def test_build_hook_reads_only_its_owned_source(self):
        source=bridge.build_hook()
        self.assertEqual(source,(ROOT/'native_fumo_client_bridge.js').read_text(encoding='utf8'))
        self.assertNotIn('recv(',source)
        self.assertNotIn('eval(',source)
        self.assertEqual(source.count('new NativeFunction('),1)
    def test_original_full_info_direct_callsite_and_original_setter_abi(self):
        callers=[]
        for region in native.MAP['regions']:
            code=native.DUMP[region['off']:region['off']+region['size']];start=0
            while (offset:=code.find(b'\xe8',start))>=0:
                start=offset+1
                if offset+5>len(code):continue
                address=region['va']+offset
                if address+5+struct.unpack_from('<i',code,offset+1)[0]==0x3ad7130:callers.append(address)
        self.assertEqual(callers,[0x3c1c694])
        self.assertEqual(native.rd(0x1c4d4bc,6).hex(),'4c8bea4c8bf9') # R13=arg1, R15=this。
        self.assertEqual(native.rd(0x29cafdf,4).hex(),'488d5904') # args0 is tagged; +4 payload。
        self.assertEqual(native.rd(0x3ad713e,3).hex(),'488bf9') # decoder args0 is destination。

if __name__=='__main__':unittest.main()
