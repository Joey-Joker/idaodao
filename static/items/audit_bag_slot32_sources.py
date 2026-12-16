"""Retained wire inspection only; never updates any inventory or client."""
from pathlib import Path
import collections,hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from build_create_role_probe import records_from_file
from lingshi_protocol import read_item

def item(raw,pos):
    if len(raw)-pos<40:raise ValueError('Short generic item')
    kind=raw[pos];tid=int.from_bytes(raw[pos+2:pos+6],'big');guid=int.from_bytes(raw[pos+6:pos+14],'big')
    start=pos;pos+=39
    if kind==0:pos+=1
    elif kind==2:
        if raw[pos+2] not in (0,1):raise ValueError('Unsupported normal extension')
        pos+=24
    elif kind==1:
        # Only the current offline builder's proved empty affix codecs/ext0/5.
        ext=raw[pos+27]
        if ext not in (0,5):raise ValueError('Unsupported equipment extension '+str(ext))
        if ext==5:
            _,end=read_item(raw,pos+28);extra=end-(pos+28)
        else:extra=0
        pos+=36+extra
    else:raise ValueError('Unsupported generic kind '+str(kind))
    if pos>len(raw):raise ValueError('Truncated generic union')
    return {'item_kind':kind,'template_id':tid,'guid':guid,'wire_bytes':pos-start},pos

def decode(raw):
    mid=int.from_bytes(raw[4:8],'big')
    if int.from_bytes(raw[:4],'big')!=len(raw):raise ValueError('Packet length')
    if mid==0x6f5:
        if len(raw)!=452:raise ValueError('Capacity packet size')
        values=struct.unpack_from('>110i',raw,12)
        return {'mid':hex(mid),'current_bag':values[2],'max_bag':values[57]}
    if mid not in (0x5fb,0x3e82):return None
    count=int.from_bytes(raw[12:16] if mid==0x5fb else raw[13:17],'big');pos=16 if mid==0x5fb else 17
    rows=[]
    for _ in range(count):
        if mid==0x5fb:container,slot=struct.unpack_from('>Bh',raw,pos)
        else:slot,container=struct.unpack_from('>HB',raw,pos)
        pos+=3;entry,pos=item(raw,pos);entry.update(container=container,slot=slot);rows.append(entry)
    if pos!=len(raw):raise ValueError('Trailing item bytes '+str(len(raw)-pos))
    return {'mid':hex(mid),'record_count':count,'records':rows}

def audit(path):
    path=Path(path);records=[];errors=[];sorts=[];error_packets=[]
    for i,line in enumerate(path.read_text(encoding='utf-8').splitlines()):
        event=json.loads(line);mid=event.get('mid');kind=event.get('kind')
        if kind in ('response','scheduled_response') and mid in (0x5fb,0x3e82,0x6f5):
            try:
                decoded=decode(bytes.fromhex(event['hex']));decoded.update(line=i+1,time=event.get('time'));records.append(decoded)
            except Exception as e:errors.append({'line':i+1,'mid':hex(mid),'error':str(e),'packet_length':event.get('length')})
        if kind=='request' and mid==0x3e80:
            raw=bytes.fromhex(event['hex'])
            if len(raw)>28 and raw[28]==5:sorts.append({'line':i+1,'time':event.get('time'),'hex':raw.hex()})
        if kind=='response' and mid==0x3e81:
            raw=bytes.fromhex(event['hex'])
            if len(raw)>=25 and int.from_bytes(raw[13:17],'big',signed=True)==-117003:error_packets.append({'line':i+1,'time':event.get('time'),'action':raw[12]})
    suspicious=[{'line':p['line'],'mid':p['mid'],'record':r} for p in records for r in p.get('records',[]) if r['container']==2 and r['slot']>=32]
    allslots=[r['slot'] for p in records for r in p.get('records',[]) if r['container']==2]
    return {'source':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'packet_counts':dict(collections.Counter(p['mid'] for p in records)),
        'capacities':[r for r in records if r['mid']=='0x6f5'],'max_transmitted_bag_slot':max(allslots,default=None),
        'outside_strict32_records':suspicious,'parse_errors':errors,'sort_request_count_in_retained_first32':len(sorts),'sort_requests':sorts[:5],
        'invalid_slot_responses':error_packets,'initial_packets':records[:8]}

def main():
    files=[ROOT/'offline_sessions'/name for name in ('901d5889866e4e82bcf4c179baa03193.server.jsonl','a45b9cc1a19c4abcb881eeae4737bc1d.server.jsonl')]
    report=[audit(p) for p in files]
    (HERE/'bag_slot32_wire_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{k:v for k,v in r.items() if k not in ('initial_packets','sort_requests','invalid_slot_responses')}|{'invalid_slot_response_count':len(r['invalid_slot_responses'])} for r in report],ensure_ascii=False,indent=2))
if __name__=='__main__':main()
