"""Small Windows environment for tests that replace the user profile."""
import os
from pathlib import Path


def isolated_env(local):
    # Store Python can otherwise create a literal %SystemDrive% tree in cwd.
    env = {k: os.environ[k] for k in ('SystemRoot', 'PATH', 'PATHEXT')}
    env['SystemDrive'] = os.environ.get('SystemDrive') or Path(env['SystemRoot']).drive
    env['LOCALAPPDATA'] = str(local)
    return env
