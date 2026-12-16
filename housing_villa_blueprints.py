"""离线蓝图文件与原分享码查询入口；应用时复用别业方案事务。"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from housing_villa_protocol import body
from skill_protocol import response

SAVE_VERSION = 278
QUERY, QUERY_REPLY = 0x72FD, 0x72FE
PTYPE = 2
MAX_BLUEPRINTS = 100  # 原728A第三数组的容量。
MAX_FILE_BYTES = 32 * 1024 * 1024
SCHEMA = 'tianya-offline-villa-blueprint-v1'
LIBRARY = Path(__file__).resolve().parents[2] / '别业蓝图'
CODE = re.compile(r'BY[0-9a-f]{48}')
ALIAS_SCHEMA = 'tianya-offline-villa-blueprint-share-code-v1'
MAX_SHARE_CODE_BYTES = 63


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf8')


def package(author, record):
    from housing_villa_schemes import validate

    if type(author) is not int or not 1 <= author < 2**64:
        raise ValueError('蓝图作者编号无效')
    validate(dict(slots={'0': record}, receipts={}))
    source = dict(schema=SCHEMA, author=author, record=deepcopy(record))
    digest = sha256(encoded(source)).hexdigest()
    return dict(source, code='BY'+digest[:48], pid=int(digest[:15], 16)+1)


def validate_entry(value):
    if type(value) is not dict or value.keys() != {'schema', 'author', 'record', 'code', 'pid'}:
        raise ValueError('不是支持的离线别业蓝图文件')
    expected = package(value['author'], value['record'])
    if type(value['pid']) is not int or value != expected:
        raise ValueError('蓝图内容与分享码或编号不一致')


def share_code_bytes(code):
    if type(code) is not str or not code:
        raise ValueError('蓝图分享码无效')
    try:
        raw = code.encode('ascii')
    except UnicodeEncodeError as error:
        raise ValueError('蓝图分享码必须是ASCII文本') from error
    if len(raw) > MAX_SHARE_CODE_BYTES or b'\0' in raw:
        raise ValueError('蓝图分享码长度无效')
    return raw


def share_code_alias_path(code, library=None):
    raw = share_code_bytes(code)
    directory = LIBRARY if library is None else Path(library)
    return directory / (sha256(b'villa-share-code\0'+raw).hexdigest()+'.link.json')


def validate_entries(entries):
    if type(entries) is not dict or len(entries) > MAX_BLUEPRINTS:
        raise ValueError('已导入蓝图数量无效')
    for pid, value in entries.items():
        if (type(pid) is not str or not pid.isascii() or not pid.isdecimal()
                or str(int(pid)) != pid or not 1 <= int(pid) < 2**64
                or type(value) is not dict or value.keys() != {'author', 'code'}
                or type(value['author']) is not int or not 1 <= value['author'] < 2**64
                or type(value['code']) is not str or CODE.fullmatch(value['code']) is None):
            raise ValueError('蓝图存档引用无效')


def read_file(path):
    with Path(path).open('rb') as stream:
        raw = stream.read(MAX_FILE_BYTES+1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError('蓝图文件超过32MB')
    value = json.loads(raw)
    validate_entry(value)
    return value


def bind_share_code(code, value, *, library=None):
    from native_purchase_store import _replace_purchase_bytes, purchase_save_guard

    share_code_bytes(code)
    validate_entry(value)
    directory = LIBRARY if library is None else Path(library)
    blueprint_path = directory / (value['code']+'.json')
    if read_file(blueprint_path) != value:
        raise ValueError('请先导入与分享码对应的蓝图文件')
    alias = dict(schema=ALIAS_SCHEMA, share_code=code, blueprint_code=value['code'])
    target = share_code_alias_path(code, directory)
    raw = encoded(alias)
    with purchase_save_guard:
        if target.exists():
            if json.loads(target.read_bytes()) != alias:
                raise ValueError('该分享码已绑定其他蓝图')
        else:
            _replace_purchase_bytes(target, raw)
    return target


def resolve_code(code, *, library=None):
    share_code_bytes(code)
    directory = LIBRARY if library is None else Path(library)
    if CODE.fullmatch(code):
        blueprint_code = code
    else:
        alias = json.loads(share_code_alias_path(code, directory).read_bytes())
        if (type(alias) is not dict or alias.keys() != {'schema', 'share_code', 'blueprint_code'}
                or alias['schema'] != ALIAS_SCHEMA or alias['share_code'] != code
                or type(alias['blueprint_code']) is not str
                or CODE.fullmatch(alias['blueprint_code']) is None):
            raise ValueError('蓝图分享码绑定文件无效')
        blueprint_code = alias['blueprint_code']
    value = read_file(directory / (blueprint_code+'.json'))
    if value['code'] != blueprint_code:
        raise ValueError('蓝图文件名与分享码不一致')
    return value


def install(value, *, library=None, share_code=None):
    from native_purchase_store import _replace_purchase_bytes, purchase_save_guard

    validate_entry(value)
    if share_code is not None:
        share_code_bytes(share_code)
    raw = encoded(value)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError('蓝图文件超过32MB')
    directory = LIBRARY if library is None else Path(library)
    target = directory / (value['code']+'.json')
    with purchase_save_guard:
        if target.exists():
            if read_file(target) != value:
                raise ValueError('蓝图分享码冲突')
        else:
            directory.mkdir(parents=True, exist_ok=True)
            _replace_purchase_bytes(target, raw)
    if share_code is not None:
        bind_share_code(share_code, value, library=directory)
    return target


def entry(state, pid, access):
    from native_purchase_store import PurchaseError

    reference = state.villa_schemes.get('blueprints', {}).get(str(pid))
    if reference is None:
        raise PurchaseError('蓝图尚未导入或分享码不匹配，请先提取蓝图。')
    try:
        value = resolve_code(access.decode('ascii'))
    except (OSError, ValueError, UnicodeDecodeError) as error:
        raise PurchaseError('蓝图文件缺失或损坏，请重新导入蓝图。') from error
    if (value['pid'] != pid or value['author'] != reference['author']
            or value['code'] != reference['code']):
        raise PurchaseError('蓝图文件与角色档登记信息不一致。')
    return value


def handle(housing, mid, packet):
    from housing_villa_schemes import DETAIL, DETAIL_REPLY, detail

    if mid not in (QUERY, DETAIL):
        return None
    store = housing.store
    try:
        payload = body(mid, store.actor, packet)
        if mid == QUERY:
            if len(payload) < 5:
                return []
            size, = struct.unpack_from('>I', payload)
            if not 1 <= size <= 64 or len(payload) != size+4 or payload[-1] or b'\0' in payload[4:-1]:
                return []
            code = payload[4:-1].decode('ascii')
        else:
            if len(payload) < 8:
                return []
            ptype, count = struct.unpack_from('>ii', payload)
            if ptype != PTYPE:
                return None
            if not 1 <= count <= 10 or len(payload) != 8+count*8:
                return []
            pids = struct.unpack_from(f'>{count}Q', payload, 8)
    except (ValueError, UnicodeDecodeError):
        return []

    from housing_villa_auction import SAVE_FAILED
    from housing_template_books import snapshot
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from native_system_chat import build_system_chat

    def failure(message):
        if mid == QUERY:
            reply = response(QUERY_REPLY, struct.pack('>iQQ', SAVE_FAILED, 0, 0))
        else:
            empty = bytes(36)+struct.pack('>I', 1)+b'\0'+bytes(12)
            reply = response(DETAIL_REPLY, struct.pack('>ii', SAVE_FAILED, PTYPE)+empty)
        return [reply, build_system_chat(message, server_time=int(store.wall_clock()))]

    with transaction_lock(store), purchase_save_guard:
        try:
            store.assert_current_save()
            entries = store.state.villa_schemes.get('blueprints', {})
            if mid == DETAIL:
                replies = []
                for pid in pids:
                    if pid == 0:
                        continue
                    reference = entries.get(str(pid))
                    if reference is None:
                        replies.extend(failure('该蓝图尚未导入。'))
                        continue
                    try:
                        value = read_file(LIBRARY / (reference['code']+'.json'))
                        if value['pid'] != pid or value['author'] != reference['author']:
                            raise ValueError('蓝图文件与角色档登记信息不一致')
                    except (OSError, ValueError) as error:
                        replies.extend(failure('蓝图文件缺失或损坏，请重新导入蓝图。'))
                        continue
                    replies.append(detail(value['author'], pid, value['record'], ptype=PTYPE))
                return replies
            try:
                value = resolve_code(code)
            except FileNotFoundError:
                return failure('本机蓝图库中没有该分享码，请先导入蓝图文件并绑定分享码。')
            registered_pid = value['pid']
            reference = entries.get(str(registered_pid))
            changed = reference is None
            if changed:
                if len(entries) >= MAX_BLUEPRINTS:
                    return failure('已导入蓝图达到100套上限。')
                reference = dict(code=value['code'], author=value['author'])
                draft = deepcopy(store.state)
                if not draft.villa_schemes:
                    draft.villa_schemes = dict(slots={}, receipts={})
                draft.villa_schemes.setdefault('blueprints', {})[str(value['pid'])] = reference
                store._commit(draft)
            else:
                if (reference != dict(code=value['code'], author=value['author'])
                        or value['pid'] != registered_pid):
                    raise ValueError('蓝图文件与角色档登记信息不一致')
            reply = response(QUERY_REPLY, struct.pack('>iQQ', 0, value['pid'], value['author']))
            return [reply, snapshot(store.state), detail(value['author'], value['pid'], value['record'], ptype=PTYPE)]
        except (PurchaseError, OSError, ValueError) as error:
            return failure(str(error))


def main():
    import argparse

    parser = argparse.ArgumentParser(description='导入离线别业蓝图，或从角色已保存方案导出蓝图。')
    commands = parser.add_subparsers(dest='command', required=True)
    importer = commands.add_parser('import', help='将蓝图文件登记到本机蓝图库')
    importer.add_argument('file', type=Path)
    importer.add_argument('--share-code', help='将游戏分享码绑定到该本地蓝图文件')
    exporter = commands.add_parser('export', help='从离线角色存档导出一套已保存方案')
    exporter.add_argument('save', type=Path)
    exporter.add_argument('slot', type=int, choices=range(1, 10))
    exporter.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'import':
            value = read_file(args.file)
            target = install(value, share_code=args.share_code)
        else:
            with args.save.open('rb') as stream:
                raw = stream.read(MAX_FILE_BYTES+1)
            if len(raw) > MAX_FILE_BYTES:
                raise ValueError('角色存档超过32MB')
            save = json.loads(raw)
            if save.get('schema') != 'tianya-offline-purchases':
                raise ValueError('请选择离线角色的inventory存档')
            record = save.get('villa_schemes', {}).get('slots', {}).get(str(args.slot-1))
            if record is None:
                raise ValueError('该方案槽位尚未保存')
            value = package(save['actor_id'], record)
            if len(encoded(value)) > MAX_FILE_BYTES:
                raise ValueError('蓝图文件超过32MB')
            with args.output.open('xb') as stream:
                stream.write(encoded(value))
            target = args.output
        print('蓝图文件：'+str(target.resolve()))
        if args.command == 'import' and args.share_code is not None:
            print('已绑定游戏分享码：'+args.share_code)
        print('离线分享码：'+value['code'])
        print('导入后在游戏蓝图面板输入已绑定的分享码提取，再选择目标土地应用；应用照常消耗家具材料。')
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, '蓝图处理失败：'+str(error)+'\n')


if __name__ == '__main__':
    main()
