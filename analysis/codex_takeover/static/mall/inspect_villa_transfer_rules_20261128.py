"""提取本地原始别业转让配置与界面说明，保留字节范围。"""
from hashlib import sha256
import json
import mmap
from pathlib import Path
import re
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
OUTPUT = Path(__file__).with_name('villa_transfer_rules_20261128.json')


def inspect():
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        start = data.find(b'<VillaTransferTable>')
        assert start >= 0
        end = data.find(b'</VillaTransferTable>', start) + len(b'</VillaTransferTable>')
        raw = data[start:end]
        node = ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', raw))
        row, = [dict(row.attrib) for row in node.iter() if 'iTransferPriceMinRate' in row.attrib]
        table = dict(offset=start, length=len(raw), sha256=sha256(raw).hexdigest(), rows=[row])
        strings = []
        for key in (b'HOME_LAND_AUCTION_TRANSFER_RULE_VALUE',
                    b'HOME_LAND_AUCTION_COWORK_FILTER_BTN_TIPS'):
            at = data.find(key, 13400000, 13440000)
            assert at >= 0, key
            text_start = data.find(b'<Font', at, at+200)
            text_end = data.find(b'\x02\x00', text_start, text_start+10000)
            assert text_start > at and text_end > text_start, key
            text = data[text_start:text_end]
            strings.append(dict(key=key.decode(), offset=text_start, length=len(text),
                                sha256=sha256(text).hexdigest(), text=text.decode('utf-8')))
        errors = []
        for match in re.finditer(rb'dwGameStringIDName="(XYERR_VILLA_TRANSFER_[^"]+)" nErrorCode="(-?[0-9]+)"',
                                 data[15750000:15755000]):
            errors.append(dict(name=match[1].decode(), code=int(match[2]),
                               offset=15750000+match.start()))
        schemas = []
        for key in ('iTransferPriceMinRate', 'iTransferPriceMaxRate', 'iTransferInterval',
                    'ullTransferFee', 'iTransferTaxRatio', 'iTransferTaxMin', 'iTransferMaxDays'):
            token = ('mName="'+key+'"').encode()
            at = data.find(token)
            if at >= 0:
                line_start = data.rfind(b'<', max(0, at-100), at)
                line_end = data.find(b'/>', at, at+1000)+2
                schemas.append(dict(offset=line_start, xml=data[line_start:line_end].decode('utf-8')))
    report = dict(schema='villa-transfer-rules-20261128-v1', source=str(SOURCE),
                  source_bytes=SOURCE.stat().st_size, VillaTransferTable=table,
                  localization=strings, errors=errors, columns=schemas,
                  scope='Existing decompressed artifact only; no client or official server execution.',
                  unresolved=['Tax rounding below one copper.',
                              'Exact cooldown trigger: successful sale versus listing.',
                              'Furniture ownership when a populated land is transferred.'])
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(table=table, errors=errors, columns=schemas), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    inspect()
