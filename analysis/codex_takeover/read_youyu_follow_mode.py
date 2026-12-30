"""一次性只读owned会话的有鱼Follow dispatcher模式；不调用native或读取角色存档。"""
from pathlib import Path
import argparse,hashlib,json,struct,time,types
import read_entry_buff_conditions as owned_reader

HERE=Path(__file__).resolve().parent
PLAN=HERE/'static/mall/fashion_resources/youyu_follow_mode_minimum_read_plan_20261112.json'
PLAN_SHA='fc55df0d7cf048115c4d854a64946ea693ed7e14e6c653d42b534a2f7e9e9659'
MAX_BYTES=100000
MAX_ROWS=4096
MAX_SECONDS=2.


def load_request():
    raw=PLAN.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PLAN_SHA:raise ValueError('Pinned Youyu follow mode read plan changed')
    return json.loads(raw)


def source_hashes(request):
    names=('read_youyu_follow_mode.py','read_entry_buff_conditions.py','read_tiger_tail_skill_conditions.py',
        'read_panel_attributes.py','offline_prototype.py','static/combat/entry_buff_condition_reader.py',
        'static/combat/gaibang_skill_lookup_native.json',str(PLAN.relative_to(HERE)).replace('\\','/'))
    return {name:hashlib.sha256((HERE/name).read_bytes()).hexdigest()for name in names}


class Unknown(ValueError):pass


class Reads:
    def __init__(self,rd):
        self.rd=rd;self.started=time.monotonic();self.bytes=0;self.calls=0

    def check(self):
        if time.monotonic()-self.started>MAX_SECONDS:raise Unknown('local_2_second_budget')

    def __call__(self,address,size):
        self.check()
        if(type(address)is not int or not 0x10000<=address<0x800000000000
           or type(size)is not int or size<=0 or address+size>0x800000000000):
            raise Unknown('read_address_or_size')
        if self.bytes+size>MAX_BYTES:raise Unknown('local_100000_byte_budget')
        self.bytes+=size;self.calls+=1
        try:raw=self.rd(address,size)
        except Exception as error:raise Unknown('rpm_error:'+repr(error))from error
        self.check()
        if type(raw)is not bytes or len(raw)!=size:raise Unknown('partial_rpm_read')
        return raw


def capture(rd,base,proof,exe_hash,request):
    # The shared runner's legacy lookup proof is not consumed: only this plan's
    # two dispatcher spans and fixed globals/referenced ACL bytes are read.
    if request!=load_request():raise ValueError('Exact pinned follow mode request required')
    reads=Reads(rd);guards=[];before={};after={}
    data=dict(schema='original-youyu-follow-dispatcher-mode-v1',read_only=True,known=False,mode=None,
        new_mode=None,stable=False,capture_complete=False,reason=None,
        local_max_bytes=MAX_BYTES,local_max_rows=MAX_ROWS,local_max_seconds=MAX_SECONDS)
    try:
        if exe_hash!=request['module']['expected_original_exe_sha256']:raise Unknown('exact_exe_sha256_required')
        if type(base)is not int or not 0x10000<=base<0x800000000000:raise Unknown('module_base')
        def guard_pass():
            result=[];guards.append(result)
            for guard in request['exact_native_code_guards']:
                raw=reads(base+int(guard['module_rva'],16),guard['bytes'])
                observed=dict(va=guard['va'],address=hex(base+int(guard['module_rva'],16)),
                    bytes=len(raw),hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest())
                result.append(observed)
                if raw.hex()!=guard['hex']or observed['sha256']!=guard['sha256']:
                    raise Unknown('native_code_guard_mismatch:'+guard['va'])
        guard_pass()
        fields=request['fixed_fields'];pointer_at=base+int(fields['acl_global']['module_rva'],16)
        cache_at=base+int(fields['cache']['module_rva'],16)
        def globals_now():
            return dict(acl=struct.unpack('<Q',reads(pointer_at,8))[0],cache=reads(cache_at,1)[0])
        before=globals_now();acl=before['acl'];triples=[];prefixes=[]
        if acl:
            before['vtable_hex']=reads(acl,8).hex()
            if int.from_bytes(bytes.fromhex(before['vtable_hex']),'little')!=base+int(fields['acl_vtable']['module_rva'],16):
                raise Unknown('acl_vtable')
            vector=fields['vector'];stride=vector['stride_bytes']
            before['header_hex']=reads(acl+int(vector['begin_offset'],16),24).hex()
            begin,end,capacity=struct.unpack('<QQQ',bytes.fromhex(before['header_hex']))
            before.update(begin=begin,end=end,capacity=capacity)
            if begin==0:
                if end or capacity:raise Unknown('vector_null_header')
            elif(not 0x10000<=begin<=end<=capacity<0x800000000000
                 or(end-begin)%stride or(capacity-begin)%stride):raise Unknown('vector_header')
            count=(end-begin)//stride;before['row_count']=count
            if count>MAX_ROWS:raise Unknown('local_4096_row_budget')
            for index in range(count):
                raw=reads(begin+index*stride,12);prefixes.append(raw);triples.append(struct.unpack('<iii',raw))
            before['row_prefixes']=[dict(address=hex(begin+i*stride),hex=raw.hex(),triple=list(triples[i]))for i,raw in enumerate(prefixes)]
            before['prefix_sha256']=hashlib.sha256(b''.join(prefixes)).hexdigest()
        after=globals_now()
        if after!=dict(acl=before['acl'],cache=before['cache']):raise Unknown('changed_acl_global_or_cache')
        if acl:
            after['vtable_hex']=reads(acl,8).hex()
            after['header_hex']=reads(acl+int(vector['begin_offset'],16),24).hex()
            if any(after[key]!=before[key]for key in('vtable_hex','header_hex')):raise Unknown('changed_acl_header_or_vtable')
            repeated=[]
            for index,original in enumerate(prefixes):
                raw=reads(begin+index*stride,12);repeated.append(raw)
                if raw!=original:raise Unknown('changed_acl_row_prefix:'+str(index))
            after['prefix_sha256']=hashlib.sha256(b''.join(repeated)).hexdigest()
        guard_pass();reads.check()
        selected=any(row==(1,187,17)for row in triples)if acl else before['cache']!=0
        data.update(known=True,mode='new'if selected else'old',new_mode=selected,stable=True,capture_complete=True,
            reason='nonnull_current_acl_scan'if acl else'null_acl_cache_byte',
            cache_authoritative=not bool(acl),match_indices=[i for i,row in enumerate(triples)if row==(1,187,17)])
    except Unknown as error:data['reason']=str(error)
    data.update(before=before,after=after,read_bytes=reads.bytes,read_calls=reads.calls,
        read_elapsed_seconds=time.monotonic()-reads.started)
    return dict(conditions=data,native_mode_code_guards=guards)


def run(token):
    namespace=dict(owned_reader.run.__globals__,load_request=load_request,source_hashes=source_hashes,capture=capture,
        MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS)
    runner=types.FunctionType(owned_reader.run.__code__,namespace)
    result=runner(token);result['schema']='owned-youyu-follow-dispatcher-mode-v1'
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    args=parser.parse_args(argv);owned_reader.validate_session(args.session)
    out=HERE/'static/mall/fashion_resources'/(args.session+'_youyu_follow_mode.json');error=out.with_suffix('.error.json')
    if out.exists()or error.exists():raise FileExistsError('This session follow mode capture already exists')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf-8')as stream:
            json.dump(dict(session=args.session,read_only=True,known=False,mode=None,error=repr(exc)),stream,ensure_ascii=False,indent=2)
        raise
    with out.open('x',encoding='utf-8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(out)


if __name__=='__main__':main()
