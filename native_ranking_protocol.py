"""排行榜条目的原生榜型联合编码，字段证据见 static/protocol/ranking_entry_*。"""
import struct


MONEY_BOARDS = frozenset((49, 50, 51, 52, *range(90, 105), 106, 236))
TOWER_BOARDS = frozenset((*range(122, 146), 207, 208, 216, 217))
SCORE_BOARDS = frozenset((53, 61, 62, 63, 64, 65, 77, 78, *range(80, 84), 88, 158, 159,
                          160, 162, *range(176, 200), 203, 204, 213, 214, 218))


def encode_entry(board, subject_id, score, metadata):
    if board in (35, 149):
        # 完整角色简表、nLast_rank、iDuanwei/iScore；必需空CString。
        return struct.pack('>QI', subject_id, 1) + b'\0' + bytes(23)
    if board in (108, 109, 110, 111, 200):
        return struct.pack('>QHi', subject_id, 0, 0)
    if board in (116, 117):
        # stUnion、nLast_rank、u64尾字段；不能把角色编号写成联盟编号。
        return struct.pack('>QI', 0, 1) + b'\0' + bytes(20)
    if board == 201:
        return struct.pack('>QHiiii', subject_id, 0, 0, 0, 0, 0)
    if board in MONEY_BOARDS:
        return struct.pack('>QHQ', subject_id, 0, score)
    if board in TOWER_BOARDS:
        return struct.pack('>QHhhi', subject_id, 0, score, metadata['career'], metadata.get('duration', 0))
    if board == 151:
        # 尚无完整挑战结算记录时只会用于未上榜的空个人条目。
        return struct.pack('>QHiHii', subject_id, 0, 0, 0, 0, 0)
    if board == 209:
        return struct.pack('>QHHii', subject_id, 0, score, 0, 0)
    if board in (39, 150, 153):
        return struct.pack('>QHii', subject_id, 0, 0, score)
    if board in (112, 113):
        if 'family' not in metadata:
            # 空榜不把角色编号写成帮派编号。
            return struct.pack('>QI', 0, 1) + b'\0' + bytes(21)
        family = metadata['family']
        if subject_id != family['id']:
            raise ValueError('排行榜主体与帮派编号不符')
        name = family['name'].encode('utf-8')
        if len(name) > 31 or b'\0' in name:
            raise ValueError('帮派名称超出原生CString容量或包含NUL')
        # 0x3a19280 -> 0x39b2eb0: stFamily、nLast_rank；0x3a1ea5f: u64成绩。
        return (struct.pack('>QI', subject_id, len(name) + 1) + name + b'\0'
                + struct.pack('>hQBhQ', family['level'], family['leader'], family['alliance'],
                              metadata.get('last_rank', 0), score))
    if board == 146:
        return struct.pack('>QH', subject_id, 0)
    if board in SCORE_BOARDS:
        return struct.pack('>QHi', subject_id, 0, score)
    raise ValueError(f'尚未定义榜型 {board} 的条目编码')
