from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct

import pefile

ROOT = Path(__file__).resolve().parents[2]
PE_PATH = ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'
EXPECTED = 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
with PE_PATH.open('rb') as stream:
    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
if digest != EXPECTED:
    raise ValueError('Original PE identity differs from the parent identity record')
pe = pefile.PE(str(PE_PATH), fast_load=True)
base = pe.OPTIONAL_HEADER.ImageBase
if base != 0x400000:
    raise ValueError('Unexpected image base for the historical addresses')
pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
imports = []
for descriptor in pe.DIRECTORY_ENTRY_IMPORT:
    for item in descriptor.imports:
        if item.address == 0x4EB2550:
            imports.append(dict(iat_va=hex(item.address),
                                dll=descriptor.dll.decode('ascii'),
                                name=item.name.decode('ascii') if item.name else None,
                                ordinal=item.ordinal))
exception = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXCEPTION']]
entries = pe.get_data(exception.VirtualAddress, exception.Size)
if len(entries) != exception.Size or len(entries) % 12:
    raise ValueError('Incomplete or malformed PE exception directory')
selected = {hex(a): [] for a in (0x2BEDB10, 0x2BEE490, 0x40AF4E0)}
for begin, end, unwind in struct.iter_unpack('<III', entries):
    for address, records in selected.items():
        if base + begin <= int(address, 16) < base + end:
            records.append(dict(begin_va=hex(base + begin),
                                end_va_exclusive=hex(base + end),
                                unwind_va=hex(base + unwind)))
literals = []
for instruction, address in ((0x2BEDB4F, 0x2BEDB56 + 0x2A9F4C2),
                             (0x2BEDC59, 0x2BEDC60 + 0x2A9F380)):
    data = pe.get_data(address - base, 0x40)
    if len(data) != 0x40:
        raise ValueError('Incomplete selected literal window')
    text = data.split(b'\0', 1)[0]
    literals.append(dict(referencing_instruction=hex(instruction), va=hex(address),
                         source_offset=pe.get_offset_from_rva(address - base),
                         window_bytes=0x40, window_sha256=hashlib.sha256(data).hexdigest(),
                         bytes_hex=data.hex(), nul_terminated=b'\0' in data,
                         ascii_text=text.decode('ascii', errors='backslashreplace')))
record = dict(recorded_at=datetime.now().astimezone().isoformat(),
              authority='Read-only original PE import/unwind metadata and two selected literal windows',
              pefile_version=pefile.__version__, source=str(PE_PATH), sha256=digest,
              image_base=hex(base), selected_imports=imports,
              exception_directory=dict(rva=hex(exception.VirtualAddress), size=exception.Size),
              selected_runtime_functions=selected, selected_literals=literals,
              limitation='PE metadata is not complete code-body evidence or runtime IAT observation; no target execution.')
target = Path(__file__).with_suffix('.json')
if target.exists():
    raise FileExistsError('Do not overwrite phase11 callee metadata')
target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record, ensure_ascii=False))
