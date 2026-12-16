"""原解码→GeGoodsData复制→既有背包缓存刷新，区分两处风水字段。"""
from hashlib import sha256
import json
from pathlib import Path
import struct

from native_items import NormalItem, item_wire
from static import current_listen_static as native
from static.mall.emulate_empty_actor import CPU, OUTPUT, STACK
from static.mall.inspect_villa_attachment_frame_20261202 import put_bytes
from static.mall.inspect_villa_intersection_output_20261202 import interpreted


HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_bag_base_fs_contract_20261203.json'
PREVIOUS = HERE/'villa_bag_source_contract_20261130.json'


def probe(base_fs, extension=None, *, count=2):
    item = NormalItem(183001, 77, count, 0, flags=1, furniture_fs=base_fs,
        subtype=14 if extension is not None else 0,
        villa_furniture={'fs_value': extension} if extension is not None else None)
    wire = item_wire(item)[39:]
    cpu = CPU(wire)
    if cpu.run(0x392B0E0) != (0, len(wire)):
        raise ValueError('original normal-union decoder rejected fixture')
    decoded = cpu.bytes(OUTPUT, 0x344)
    record, goods, manager, node, context, inventory, table, item_row, vtable, selected, key = (
        OUTPUT+x for x in (0x2000,0x3000,0x10000,0x11000,0x12000,0x15000,0x17000,0x18000,0x19000,0x1A000,0x1B000))
    put_bytes(cpu, record+0x47, decoded)
    cpu.write(record+0x42, 0x12345678, 4)
    def execute(address, rcx, rdx=0, r8=0, fixtures=None):
        cpu.put('rsp', STACK+0x80000)
        cpu.write(STACK+0x80000, 0, 8)
        cpu.reg.update(rcx=rcx, rdx=rdx, r8=r8)
        start = cpu.steps
        interpreted(cpu, address, {} if fixtures is None else fixtures)
        if cpu.get('rsp') != STACK+0x80008:
            raise ValueError('original function stack did not return')
        return cpu.steps-start
    copy_steps = execute(0x2476340, goods, record)
    if cpu.bytes(goods+0x78, 0x344) != decoded or cpu.read(goods+0x70,4) != 0x12345678:
        raise ValueError('original goods-data copy changed the decoded union')
    cpu.write(goods, vtable, 8)
    cpu.write(vtable+0x60, 0x24764C0, 8)
    cpu.write(goods+0x14, 51, 4)
    cpu.write(goods+0x20, item.template_id, 4)
    cpu.write(goods+0x38, 1, 1)
    header = manager+0x58
    cpu.write(header, node, 8)
    cpu.write(header+8, node, 8)
    cpu.write(header+0x10, node, 8)
    cpu.write(header+0x20, 1, 4)
    cpu.write(node+0x10, header, 8)
    cpu.write(node+0x20, 51, 4)
    put_bytes(cpu, node+0x28, bytes([0xA5])*0x28)
    cpu.write(context+0x128, inventory, 8)
    cpu.write(context+0x230, item_row, 8)
    cpu.write(item_row, item.template_id, 4)
    cpu.write(table, 151, 4)
    cpu.write(table+0xC, item.template_id, 4)
    original_bytes = cpu.bytes
    def read_bytes(address, size):
        if address == 0x6EE5058 and size == 8:
            return struct.pack('<Q', context)
        return original_bytes(address,size)
    cpu.bytes = read_bytes
    lookups = []
    def slot():
        index = cpu.get('edx')
        lookups.append(index)
        cpu.put('rax', goods if index == 51 else 0)
    fixtures = {0x2748824: lambda: cpu.put('rax', inventory),
        0x2748856: lambda: cpu.put('eax', 1), 0x27488A7: slot,
        0x27488D0: lambda: cpu.put('rax', item_row)}
    cache_steps = execute(0x27487D0, manager, table, fixtures=fixtures)
    if lookups != list(range(51,515)):
        raise ValueError('original inventory loop did not enumerate all 464 slots')
    execute(0x2748EB0, manager, 51, selected)
    logical, fs, source_key, quantity = struct.unpack('<4i', cpu.bytes(selected,16))
    if (logical,fs,source_key,quantity) != (151,extension or 0,51,count):
        raise ValueError(('original cache output differs',logical,fs,source_key,quantity))
    cpu.write(key, 51, 4)
    cpu.write(key+4, 1, 4)
    execute(0x274A090,key,fixtures={0x274A0B5: lambda: cpu.put('rax',manager)})
    if cpu.get('eax') != 151:
        raise ValueError('original source key did not select cached furniture')
    execute(0x274A0E0,key,fixtures={0x274A10A: lambda: cpu.put('rax',goods)})
    if cpu.get('eax') != count:
        raise ValueError('original source quantity did not read the goods count')
    return dict(base_fs=base_fs,subtype=item.subtype,extension=extension,count=count,wire=wire.hex(),
        decoded_base_fs=struct.unpack('<i',cpu.bytes(goods+0x88,4))[0],
        decoded_extension=struct.unpack('<i',cpu.bytes(goods+0x90,4))[0],
        cache=dict(logical_template=logical,fengshui=fs,source_key=source_key,count=quantity),
        copy_steps=copy_steps,cache_steps=cache_steps,steps=cpu.steps,slot_lookups=len(lookups))


if __name__ == '__main__':
    previous=json.loads(PREVIOUS.read_bytes())
    for function in previous['functions']:
        start,end=int(function['start'],16),int(function['end'],16)
        if sha256(native.rd(start,end-start)).hexdigest()!=function['sha256']:
            raise ValueError('retained function bytes changed')
    cases=[probe(base,extension,count=count) for base in (-2**31,0,70,2**31-1)
           for extension in (None,0,90) for count in (1,3)]
    sources=[Path(__file__),PREVIOUS,HERE/'emulate_empty_actor.py',
             HERE/'inspect_villa_intersection_output_20261202.py',
             HERE/'inspect_villa_attachment_frame_20261202.py',
             HERE.parent/'current_listen_static.py',
             *(HERE.parent.parent/name for name in ('native_items.py','housing_villa_item.py',
                'housing_villa_catalog.py'))]
    report=dict(schema='villa-bag-base-fs-contract-v1',as_of='2026-12-03',
        target=dict(path=str(native.EXE_PATH),sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest()),
        historical_dump=dict(path=str(native.DUMP_PATH),sha256=sha256(native.DUMP).hexdigest()),
        sources=[dict(path=str(p.resolve()),sha256=sha256(p.read_bytes()).hexdigest()) for p in sources],
        cases=cases,case_count=len(cases),observations=[
            '非零/极值基部iFurniture_fs经原解码和GeGoodsData复制保留于+88；subtype14扩展位于+90。',
            '原464槽扫描和既有节点刷新仍选择该物品；cache风水来自+90，源模板/数量getter分别返回151和原堆叠数。',
            '基部值不同不改变本路径选择/风水输出；不能把基部值当subtype14扩展，也不应丢弃原物品基部值。'],
        explicit_boundaries=[
            '历史保存指令有界解释执行，非当前实机字节等同性/Flash/GPU验收。',
            'union尾部零初始化、既有单节点缓存树、物品表/对象身份、原singleton和inventory lookup是fixture。',
            '完整原464槽循环、缓存已有节点写入、原复制和getter执行；未覆盖首次插入/资源表构造。',
            '本路径不读取基部字段，不证明所有别业消费者均忽略它；仅为保留原字段的来源支持提供证据。'],
        scope=dict(game_started=False,production_changed=False,production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes())!=json.loads(json.dumps(report)):
        raise ValueError('base-fs contract readback mismatch')
    print(json.dumps(dict(path=str(REPORT),cases=len(cases),max_steps=max(c['steps'] for c in cases)),ensure_ascii=False))
