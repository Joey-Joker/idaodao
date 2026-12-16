"""固定五组全阶镇派被动及四阶会伤下限文本，RPM only，不执行说明脚本。"""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as owned

GROUPS=(202207030,202207050,202207060,202207070,202207080,20269571)
CATALOG=CORE/'static/zhenpai/catalog.json'


def capture(rd,base,proof,exe_hash,request):
    from static.learning.resource_reader import resource_context
    before=resource_context(rd,base);q=lambda address:struct.unpack('<Q',rd(address,8))[0]
    definitions=json.loads(CATALOG.read_bytes())['rows'];wanted={int(k):v for k,v in definitions.items()if v['group_at8']in GROUPS}
    def text(pointer):
        if not pointer:return ''
        raw=b''
        for offset in range(0,16384,32):
            part=rd(pointer+offset,32);raw+=part
            if b'\0'in part:return raw.split(b'\0',1)[0].decode('utf8')
        raise ValueError('固定镇派文本长度超过16KiB')
    rows=[]
    for sid,old in sorted(wanted.items()):
        head=before['buckets']+(sid%before['bucket_count'])*8;original_head=q(head);node=original_head;seen=set();definition=None
        while node:
            if node in seen or len(seen)>=128:raise ValueError('固定技能原hash链边界')
            seen.add(node);raw=rd(node,24);key,pointer,node=struct.unpack('<I4xQQ',raw)
            if key==sid:definition=pointer;break
        if not definition:raise ValueError('固定原镇派技能缺失 '+str(sid))
        raw=rd(definition,0x238)
        if struct.unpack_from('<I',raw,8)[0]!=old['group_at8']or raw[0x28]!=old['byte_at28']:
            raise ValueError('原镇派技能身份不一致')
        rows.append(dict(id=sid,group=old['group_at8'],rank=old['byte_at28'],
            texts={label:text(struct.unpack_from('<Q',raw,off)[0])for label,off in(('tips_function',0x1a8),('tips_decorative',0x1b0),('name',0x1b8))}))
        if rd(definition,0x238)!=raw or q(head)!=original_head:raise ValueError('读取期间原镇派资源发生变化')
    if resource_context(rd,base)!=before:raise ValueError('读取期间技能资源上下文变化')
    return dict(conditions=dict(capture_complete=True,groups=GROUPS,rows=rows))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--session',required=True);args=ap.parse_args()
    namespace=dict(owned.run.__globals__,capture=capture,load_request=lambda:{},
        source_hashes=lambda request:{p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in(Path(__file__),CATALOG)})
    result=types.FunctionType(owned.run.__code__,namespace)(args.session)
    dest=Path(__file__).with_name(args.session+'_passive_text.json')
    if dest.exists():raise FileExistsError('固定镇派文本本会话已采集')
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(dest)


if __name__=='__main__':main()
