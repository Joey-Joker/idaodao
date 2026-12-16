"""Recover the Tianji sale window and merchandise from the installed tables."""
from hashlib import sha256
import json
import mmap
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

from compression import zstd
from decode_common_reward_ptt_20261112 import Reader, SOURCE, path_hash

HERE = Path(__file__).resolve().parent
XML_SOURCE = HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
TABLES = {
    'TianjiSeasonTable': ('i32','qstring','qstring'),
    'TianjiCfgTable': ('i32','i32','i32','i32','i32','vector','i32'),
}


def main():
    tables, sources = {}, {}
    with SOURCE.open('rb') as packed, XML_SOURCE.open('rb') as extracted, \
         mmap.mmap(extracted.fileno(),0,access=mmap.ACCESS_READ) as xml:
        assert packed.read(4)==b'SFC\x1a'
        version,count=struct.unpack('<II',packed.read(8))
        assert version==4
        index=dict(struct.iter_unpack('<QI',packed.read(12*count)))
        for name,kinds in TABLES.items():
            internal=f'Cache/Data/Table/Tianji/{name}.bin'
            offset=index[path_hash(internal)]
            packed.seek(offset)
            size,=struct.unpack('<I',packed.read(4))
            raw=zstd.ZstdDecompressor().decompress(packed.read(size),max_length=4096)
            reader=Reader(raw)
            assert reader.qname()==reader.qname()==name and reader.number('<H')==1
            rows=[]
            for _ in range(reader.number('<I')):
                assert reader.number('<H')==len(kinds)
                rows.append([reader.field(kind) for kind in kinds])
            assert reader.qname()=='GameObj' and reader.number('<H')==2
            assert reader.field('qstring')==f'DATA.TABLE.Tianji.{name}'
            assert reader.number('<I')==0x400 and reader.pos==len(raw)
            hit=xml.find(f'ObjName="Data.Table.Tianji.{name}"'.encode())
            assert hit>=0
            begin=xml.rfind(b'<NewObj',0,hit);end=xml.find(b'</NewObj>',hit)+9
            copy=xml[begin:end]
            node=ET.fromstring(copy.replace(b'[XlsProp]',b'XlsProp'))
            attrs=[row.attrib for row in node.findall(f'{name}/mItems/mItems')]
            tables[name]=(rows,attrs)
            sources[name]=dict(offset=offset,path=internal,rows=len(rows),fields=len(kinds),
                packed_table_sha256=sha256(raw).hexdigest(),extracted_xml_offset=begin,
                extracted_xml_sha256=sha256(copy).hexdigest())

    rows,attrs=tables['TianjiSeasonTable']
    seasons=[dict(id=season,opens_at=start,ends_at=end) for season,start,end in rows]
    assert seasons==[dict(id=int(row['iSeasonID']),opens_at=row['szStartTime'],ends_at=row['szEndTime']) for row in attrs]
    ((season,level,free_drop,exchange,_,products,recycle),),(cfg,)=tables['TianjiCfgTable']
    assert (season,level,free_drop,exchange,products,recycle)==(int(cfg['iSeasonID']),int(cfg['iLimitActorLevel']),
        int(cfg['iFreeGiftDropID']),int(cfg['iClueExchangeShopID']),list(map(int,cfg['iCommodityPurchase'].split(';'))),int(cfg['iClueRecycleID']))
    assert season==1005 and products==[10960,10961,10962,9998]
    result=dict(schema='mall-tianji-sale-v1',season=season,level=level,products=products,seasons=seasons,
                free_gift_drop=free_drop,clue_exchange=exchange,clue_recycle=recycle,sources=sources)
    (HERE/'tianji_season_sale_20261118.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(f'Checked {len(seasons)} seasons and {len(products)} commodity IDs against installed binary and XML.')


if __name__=='__main__':main()
