"""按原stSkillElement哈希字段序解析已保存SkillLogical缓存，不访问客户端。"""
from pathlib import Path
import hashlib,json,struct

HERE=Path(__file__).resolve().parent
SCHEMA=HERE/'skill_element_binary_field_order_v2_20261112.json'
SCHEMA_SHA='988cad9ce97980aa9ab6a4588270ad1c13dc14b319fc9ea7432d362a1ff41bff'
SOURCE=HERE/'youyu_source_Data_Table_SkillLogical_SkillLogical_Fashion.decrypted.bin'
SOURCE_SHA='33f19886b9f416269e69661447a586b55b68fbd13cbadaae2299a9aa6aa69fed'
CLONES=('m_eCooperatorType','m_eCdCheckType','m_eSkillShowType','m_vSkillHideTips','m_eNormalAttackSkillType')


def schema():
    raw=SCHEMA.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SCHEMA_SHA:raise ValueError('Original SkillElement schema changed')
    return json.loads(raw)['rows']


class Reader:
    def __init__(self,raw,offset=0):self.raw=raw;self.offset=offset;self.spans={}

    def take(self,n):
        if not 0<=n<=len(self.raw)-self.offset:raise ValueError('SkillLogical source read bounds at '+str(self.offset))
        start=self.offset;self.offset+=n;return self.raw[start:self.offset]

    def scalar(self,code):return struct.unpack('<'+code,self.take(struct.calcsize('<'+code)))[0]

    def string(self):
        tag=self.scalar('B')
        extra=3-(tag>>6)
        size=(tag&63)+(int.from_bytes(self.take(extra),'little')<<6)
        return self.take(size).decode('utf-8')

    def prefix(self,name):
        actual=self.take(self.scalar('B')).decode('ascii')
        if actual!=name:raise ValueError('Original class prefix mismatch: '+actual)

    def count(self,expected):
        n=self.scalar('H')
        if n!=expected:raise ValueError('SkillLogical record fields '+str(n)+' expected '+str(expected)+' at '+str(self.offset-2))

    def vector(self,read):
        n=self.scalar('I')
        if n>4096:raise ValueError('SkillLogical vector bounds at '+str(self.offset-4))
        return [read()for _ in range(n)]

    def cell(self):
        self.count(3);name=self.string();word=self.scalar('I')
        def argument():
            self.count(2);return dict(flag=self.scalar('I'),value=self.string())
        return dict(operation_name=name,word8=word,arguments=self.vector(argument))

    def frame(self):
        self.count(2)
        return dict(conditions=self.vector(self.cell),operations=self.vector(self.cell))

    def expression(self):
        kind=self.string()
        if kind=='None':return None
        if kind!='EmbeddedObj':raise ValueError('Original QS object kind '+kind)
        name=self.string()
        if name!='QSCompiledExpression':raise ValueError('Original QS class '+name)
        self.prefix(name);self.prefix(name);self.count(1)
        frames=self.vector(self.frame)
        self.prefix('GameObj');self.count(2)
        parent=self.string()
        if parent!='None':raise ValueError('Original retained QS parent '+parent)
        flags=self.scalar('I')
        return dict(frames=frames,source_flags=flags)

    def value(self,field):
        name=field['field'];ctor=field.get('underlying_constructor',field['constructor'])
        if ctor=='0x70c770':return self.expression()
        # 原模板70C610经70F540克隆，70F360固定读4B；包括名称以m_v开头的HideTips。
        if name in CLONES:return self.scalar('i')
        if ctor in('0x6dadf0',None):raise ValueError('Missing original field codec for '+name)
        scalars={'0x70bb60':'f','0x70be90':'B','0x70bf50':'i','0x70c1c0':'B','0x70c2a0':'I','0x70c610':'i'}
        if ctor in scalars:return self.scalar(scalars[ctor])
        if ctor in('0x70c440','0x70c4e0'):return self.string()
        if ctor in('0x76bac0','0x76aa70'):
            code='f'if ctor=='0x76aa70'else'i'
            return self.vector(lambda:self.scalar(code))
        raise ValueError('Unknown SkillLogical field codec '+name+':'+ctor)

    def record(self,fields):
        start=self.offset;self.count(len(fields));out={}
        for field in fields:
            at=self.offset;name=field['field']
            try:out[name]=self.value(field)
            except (ValueError,UnicodeDecodeError)as error:
                raise ValueError(name+' ordinal'+str(field['ordinal'])+' at '+str(at)+': '+str(error))from error
            self.spans[name]=(at,self.offset)
        return dict(fields=out,offset=start,length=self.offset-start,sha256=hashlib.sha256(self.raw[start:self.offset]).hexdigest(),spans=dict(self.spans))


def entry_row(fields):
    """将原表字段投影为现有时装Entry使用的逻辑字段。"""
    get = fields.__getitem__
    words = [0] * 32
    words[0], words[2], words[10], words[21] = map(get, ('m_nSkillID', 'm_nLevelGroup', 'm_nLevel', 'm_eCastType'))
    words[11:15] = [get(f'm_nCategory{i}') for i in range(1, 5)]
    words[23] = struct.unpack('<I', struct.pack('<f', get('m_fCastLength')))[0]
    selection = dict(zip(('cooperatorType', 'refPoint', 'method', 'connectivity', 'modelType', 'range',
                          'identity', 'distanceMin', 'distanceMax'),
                         map(get, ('m_eCooperatorType', 'm_eSelectRefPoint', 'm_eSelectMethod',
                                   'm_eSelectConnectivity', 'm_eSelectModelType', 'm_fSelectRange',
                                   'm_eSelectIdentity', 'm_nNeedsDistanceMin', 'm_nNeedsDistanceMax')), strict=True))
    functions = {name: dict(null=value is None, frames=[] if value is None else value['frames'])
                 for name, value in fields.items() if name.endswith('Func')}
    return dict(id=get('m_nSkillID'), group_at8=get('m_nLevelGroup'), byte_at28=get('m_nLevel'), words=words,
                additional_categories=get('m_nCategoryArray'), costMP=get('m_nCostMP'),
                cdLength=get('m_fCDLength'), behaviorID=get('m_nBehaviorID'),
                subSkills=dict(values=get('m_kSubSkillsArray')), selection=selection,
                functions=functions, literal_book_source=True)


def parse(raw):
    reader=Reader(raw);reader.prefix('stSkillLogicalTable');reader.prefix('stSkillLogicalTable');reader.count(1)
    count=reader.scalar('I');fields=schema();records=[]
    if count!=1587:raise ValueError('Original retained SkillLogical row count changed')
    for index in range(count):
        row=reader.record(fields);records.append(row)
    footer_start=reader.offset
    reader.prefix('QSSplitTableBase');reader.count(1)
    if reader.scalar('I')!=0:raise ValueError('Original retained split-table empty field changed')
    reader.prefix('GameObj');reader.count(2)
    name=reader.string();flags=reader.scalar('I')
    if name!='Data.Table.SkillLogical.SkillLogical_Fashion'or flags!=0x400 or reader.offset!=len(raw):
        raise ValueError('Original retained SkillLogical footer changed')
    return dict(rows=records,footer=dict(offset=footer_start,bytes=reader.offset-footer_start,name=name,raw_u32=flags),bytes=reader.offset)


def main():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Original SkillLogical carrier changed')
    data=parse(raw)
    print(json.dumps(dict(records=len(data['rows']),bytes=data['bytes'],footer=data['footer'])))


if __name__=='__main__':main()
