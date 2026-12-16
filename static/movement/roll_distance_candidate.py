"""Uninstalled6m Common-roll variant explicitly requested for longer dodges.

This is an offline distance policy,not a recovered original server value.
The four unrelated career fallback moves retain300cm. Native behavior,
collision,full terrain validation,source gates and costs remain unchanged.
"""
from contextlib import contextmanager
from unittest.mock import patch

DISTANCE=600
POLICY='offline-user-requested-common-roll600-ground-v1'


@contextmanager
def installed():
    import native_entry_motion as motion
    original=motion.prepare
    def prepare(r,packet,phase,context):
        if phase.get('root')not in motion.ROLLS:return original(r,packet,phase,context)
        with patch.object(motion,'DISTANCE',DISTANCE),patch.object(motion,'POLICY',POLICY):
            return original(r,packet,phase,context)
    with patch.object(motion,'prepare',side_effect=prepare):yield
