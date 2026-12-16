from pathlib import Path
p=Path('analysis/codex_takeover/jingwei_protocol.py');s=p.read_text(encoding='utf8')
s=s.replace('def decode_request(mid,inner,actor):','''def read_text(raw,offset=0):
    if len(raw)-offset<4:raise ValueError('short chess scheme name')
    n=struct.unpack_from('>i',raw,offset)[0]
    if not 1<=n<=32 or len(raw)-offset-4<n:raise ValueError('chess scheme name length')
    value=raw[offset+4:offset+4+n]
    if value[-1:]!=b'\\0' or b'\\0' in value[:-1]:raise ValueError('chess scheme name terminator')
    try:name=value[:-1].decode('utf-8')
    except UnicodeDecodeError as error:raise ValueError('chess scheme name encoding') from error
    return name,offset+4+n

def decode_request(mid,inner,actor):''')
s=s.replace("0x19fb:1,0x19fd:2,","0x19fb:1,0x19fd:2,0x19ff:8,")
s=s.replace("    if mid not in sizes:return None",'''    if mid in (0x8a1b,0x8a1d):
        offset=4 if mid==0x8a1d else 0
        if len(body)<offset:raise ValueError('short chess scheme request')
        name,end=read_text(body,offset)
        if end!=len(body):raise ValueError('trailing chess scheme request')
        row={'mid':mid,'name':name}
        if offset:row['index']=struct.unpack_from('>i',body)[0]
        return row
    if mid not in sizes:return None''');p.write_text(s,encoding='utf8')
