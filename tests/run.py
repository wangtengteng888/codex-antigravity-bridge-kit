"""Run the Windows regression suite in a disposable npm installation."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TARGET = 'antigravity-outbound-targets.mjs'
EXPECTED_V7 = '9c37b8b008a2bebb047dd246fa7b237ead492adbd6a1f341b6591fd3ffbd2e80'


def v7_fixture(src, destination):
    """Rebuild the two historical observation changes from the shipped code."""
    destination.mkdir()
    previous = (ROOT / 'antigravity-bridge.mjs').read_bytes().replace(b'import os from "node:os";\n', b'')
    previous = previous[:previous.index(b'// Project membership')] + previous[previous.index(b'async function identifySender'):]
    previous = (previous[:previous.index(b'    if (context.status !== "verified") {')] +
                b'    if (context.status !== "verified") throw new Error(context.reason ?? "Unverified Codex sender");\n' +
                previous[previous.index(b'    const current = readCodexAccountContext();'):])
    previous = previous.replace(b'    if (process.platform === "win32") await checkProjectBinding(context);\n',b'')
    if hashlib.sha256(previous).hexdigest()!='2610116c5d000ae246bcb45d33748965576db717cf0a298be1dcc3c115281bd8':
        raise ValueError('Unexpected historical bridge fixture')
    (destination / 'antigravity-bridge.mjs').write_bytes(previous)
    original = (src / TARGET).read_bytes()
    current = (ROOT / TARGET).read_bytes()
    for begin, end in [(b'  async function codexRecipient(', b'  function claudeRecipient('),
                       (b'  async function read({ target', b'  async function close()')]:
        original = (original[:original.index(begin)] +
                    current[current.index(begin):current.index(end, current.index(begin))] +
                    original[original.index(end, original.index(begin)):])
    if hashlib.sha256(original).hexdigest() != EXPECTED_V7:
        raise ValueError('V7 fixture digest mismatch')
    (destination / TARGET).write_bytes(original)


def main():
    if sys.platform != 'win32' or not __debug__:
        sys.exit('Use Windows and Python without -O.')
    npm = shutil.which('npm.cmd')
    node = shutil.which('node')
    if not npm or not node:
        sys.exit('Install Node.js 24 and npm first.')
    with tempfile.TemporaryDirectory(prefix='bridge-kit-tests-') as tmp:
        base = Path(tmp)
        for name in ('package.json', 'package-lock.json'):
            shutil.copyfile(HERE / 'upstream' / name, base / name)
        subprocess.run([npm, 'ci', '--ignore-scripts', '--no-audit', '--no-fund'],
                       cwd=base, check=True)
        pkg = base / 'node_modules' / '@minhspark' / 'codex-mcp-bridge'
        meta = json.loads((pkg / 'package.json').read_bytes())
        if (meta['name'], meta['version']) != ('@minhspark/codex-mcp-bridge', '3.2.5'):
            sys.exit('Unexpected fixture version')
        src = pkg / 'src'
        v7_fixture(src, base / 'v7')
        env = dict(os.environ, BRIDGE_SRC=str(src), UPSTREAM_SRC=str(src),
                   SUPERVISOR_BASE=str(src), V7_MODULES=str(base / 'v7'))
        env.pop('TEST_BASELINE', None)
        subprocess.run([sys.executable, '-B', HERE / 'desktop_test.py'], cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, '-B', HERE / 'rc3_test.py'], cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, '-B', HERE / 'recovery_test.py'], cwd=ROOT, env=env, check=True)
        suites = sorted(HERE.glob('*.test.mjs')) + sorted(HERE.glob('*.test.cjs'))
        subprocess.run([node, '--test', *suites], cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, '-B', HERE / 'install_test.py'],
                       cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, '-B', HERE / 'setup_test.py'],
                       cwd=ROOT, env=env, check=True)


if __name__ == '__main__':
    main()
