"""核对全地图覆盖、实机资源路由和原生解码器接受的同步格式。"""
import json,struct,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
sys.path.insert(0,str(HERE/'mall'))
from native_map_exploration import catalog,initial,SEA_MAP
from native_travel_catalog import tables,route
from emulate_empty_actor import CPU,OUTPUT

class MapExplorationTests(unittest.TestCase):
    def test_complete_map_coverage_and_padding(self):
        maps=[];packets=initial()
        self.assertEqual(len(packets),13)
        for packet in packets[:-1]:
            self.assertEqual(struct.unpack_from('>III',packet),(1550,0x4722,0x4722))
            count=struct.unpack_from('>H',packet,12)[0]
            self.assertTrue(1<=count<=128)
            for index in range(count):
                offset=14+index*12
                maps.append(struct.unpack_from('>i',packet,offset)[0])
                self.assertEqual(packet[offset+4:offset+12],b'\xff'*8)
            self.assertEqual(packet[14+count*12:],bytes((128-count)*12))
        self.assertEqual(maps,sorted(set(catalog()['map_ids'])-{SEA_MAP}))
        self.assertEqual(len(maps),1486)
        sea=packets[-1]
        self.assertEqual(struct.unpack_from('>IIIii',sea),(4132,0x7532,0x7532,1,SEA_MAP))
        self.assertEqual(sea[20:4116],b'\x01'*4096)
        self.assertEqual(sea[4116:],bytes(16))

    def test_every_runtime_point_routes_to_original_destination(self):
        runtime=json.loads((HERE/'travel/map_unlock_runtime.json').read_text(encoding='utf8'))
        self.assertEqual(catalog()['map_ids'],sorted(runtime['map_ids']))
        points,_=tables()
        self.assertEqual(set(points),{row[0] for row in runtime['points']})
        self.assertEqual(len(points),264)
        for row in runtime['points']:
            point=route(row[0])
            self.assertEqual((point['transfer_id'],point['cost']),(row[1],row[3]))
            self.assertIn(point['location']['map_id'],catalog()['map_ids'])
        for point_id,transfer_id,x,y,z in ((263,1165,213289,321555,12555),(264,1166,271001,319785,14708)):
            point=route(point_id);loc=point['location']
            self.assertEqual((point['transfer_id'],point['cost'],loc['map_id'],loc['x'],loc['y'],loc['z']),
                             (transfer_id,0,10097,x,y,z))

    def test_actual_native_decoders_accept_generated_packets(self):
        for packet in initial():
            mid=int.from_bytes(packet[4:8],'big');body=packet[12:]
            decoder=0x3938540 if mid==0x4722 else 0x3ab28a0
            cpu=CPU(body)
            self.assertEqual(cpu.run(decoder),(0,len(body)))
            if mid==0x4722:
                count=int.from_bytes(body[:2],'big')
                self.assertEqual(cpu.read(OUTPUT,2),count)
                for index in (0,count-1):
                    offset=2+index*12
                    self.assertEqual(cpu.read(OUTPUT+offset,4),int.from_bytes(body[offset:offset+4],'big'))
                    self.assertEqual(cpu.read(OUTPUT+offset+4,8),2**64-1)
            else:
                self.assertEqual(cpu.read(OUTPUT+4,4),SEA_MAP)
                self.assertEqual(cpu.read(OUTPUT+8,4096),int.from_bytes(b'\x01'*4096,'little'))
                self.assertEqual(cpu.read(OUTPUT+4104,16),0)
        for decoder,body in ((0x3938540,initial()[-2][12:]),(0x3ab28a0,initial()[-1][12:])):
            for size in (0,1,2,7,len(body)-1):
                self.assertNotEqual(CPU(body[:size]).run(decoder)[0],0)

if __name__=='__main__':unittest.main()
