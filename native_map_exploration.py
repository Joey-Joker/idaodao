"""原生陆地区域和航海格子同步。"""
import json,struct
from functools import lru_cache
from pathlib import Path
from static.travel.travel_protocol import response

SEA_MAP=10052
# SparseMapTable, MainMapID 10052. Each port is a 2-by-2 island slot.
PORT_CELLS = {1: (14, 56), 2: (6, 52), 3: (6, 44), 4: (12, 38)}

@lru_cache(maxsize=1)
def catalog():
    return json.loads((Path(__file__).resolve().parent/'static/travel/map_unlock_catalog.json').read_text(encoding='utf8'))

def sea_sync(ports=None, *, update=False):
    if ports is None:
        grid = b'\x01' * 4096
    else:
        grid = bytearray(4096)
        # The original island availability check visits y * 64 + x.
        for port in ports:
            x, y = PORT_CELLS[port]
            for row in (y, y + 1):
                offset = row * 64 + x
                grid[offset:offset + 2] = b'\x01\x01'
    return response(0x7533 if update else 0x7532, struct.pack('>ii', 1, SEA_MAP) + grid + bytes(16))


@lru_cache(maxsize=3)
def initial(ports=None):
    maps=[map_id for map_id in catalog()['map_ids'] if map_id!=SEA_MAP]
    packets=[]
    for start in range(0,len(maps),128):
        batch=maps[start:start+128]
        body=struct.pack('>H',len(batch))+b''.join(struct.pack('>i',map_id)+b'\xff'*8 for map_id in batch)
        packets.append(response(0x4722,body+bytes((128-len(batch))*12)))
    packets.append(sea_sync(ports))
    return tuple(packets)
