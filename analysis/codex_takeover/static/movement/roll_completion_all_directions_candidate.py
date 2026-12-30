"""Isolated extension of the already committed roll-completion contract.

No production import/hot reload,cast,packet,resource or persistence action.
The exact same commit/generation/flow/scope guards apply to all8 source roots.
"""
from contextlib import contextmanager
from unittest.mock import patch

ROOTS=frozenset((1107001,1107002,1107003,1107004,1107005,1107006,1107007,1107008))


@contextmanager
def installed():
    with patch('native_roll_completion.ROLLS',ROOTS):yield
