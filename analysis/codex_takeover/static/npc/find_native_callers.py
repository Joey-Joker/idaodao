"""Read-only direct E8 references in the historical text capture."""
import sys,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m

def callers(target):
    found=[]
    for region in m.MAP['regions']:
        blob=m.DUMP[region['off']:region['off']+region['size']]
        cursor=0
        while (at:=blob.find(b'\xe8',cursor))>=0:
            cursor=at+1
            if at+5<=len(blob) and region['va']+at+5+struct.unpack_from('<i',blob,at+1)[0]==target:
                found.append(region['va']+at)
    return found

if __name__=='__main__':
    for target in map(lambda v:int(v,0),sys.argv[1:]):
        print(hex(target),[hex(a) for a in callers(target)])
