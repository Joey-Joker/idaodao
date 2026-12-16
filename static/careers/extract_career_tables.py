"""Read bounded character XML tables from existing table dump."""
from pathlib import Path
import mmap, re, json

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / 'server_build/out/tablebin_decomp.bin'
NAMES = ['PlayerAvatarCreateTable', 'PlayerAvatarComposeConfigTable',
         'Data.ClientTable.PlayerAvatarComposeConfig',
         'Data.ClientTable.CharacterTable.CharacterTable',
         'Data.Table.RandomNameTable.CreateSelectCharacterConfig',
         'Data.ClientTable.ManBodyBuildInfoTable',
         'Data.ClientTable.CharacterTable.CharacterTable0']

if __name__ == '__main__':
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for name in NAMES:
            offset = data.find(('ObjName="' + name + '"').encode())
            start = max(data.rfind(b'<NewObj', max(0, offset-2000), offset), data.rfind(b'<[NewObj]', max(0, offset-2000), offset))
            close = b'</[NewObj]>' if data[start:start+9] == b'<[NewObj]' else b'</NewObj>'
            end = data.find(close, offset)
            if offset < 0 or start < 0 or end < 0 or end-start > 50000000:
                print(name, 'unavailable', offset, start, end)
                continue
            out = HERE / (name.split('.')[-1] + '.xml')
            out.write_bytes(data[start:end+len(close)])
            print(name, hex(offset), end+len(close)-start, out.name)
        for key in (b'"6201001"', b'"6101001"'):
            at=data.find(key)
            print(key,at,repr(data[max(0,at-100):at+400]))
            start=max(data.rfind(b'<NewObj',0,at),data.rfind(b'<[NewObj]',0,at))
            end=data.find(b'</NewObj>',at)
            print('enclosing',start,end,repr(data[start:start+180]))
            if 0<=start<at<end and end-start<20000000:
                (HERE/'StarterEquipmentConfig.xml').write_bytes(data[start:end+9])

