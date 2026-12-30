"""Shared byte-range lock for the owned game and offline GM writes."""
from contextlib import contextmanager
from pathlib import Path
import msvcrt

@contextmanager
def offline_lock(root):
    folder=Path(root)/'offline_sessions';folder.mkdir(exist_ok=True)
    stream=(folder/'session.lock').open('a+b')
    try:
        try:
            stream.seek(0)
            if not stream.read(1):stream.write(b'0');stream.flush()
            stream.seek(0);msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            yield False;return
        try:yield True
        finally:stream.seek(0);msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
    finally:stream.close()
