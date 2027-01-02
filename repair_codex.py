"""Minimal Codex config.toml MCP recovery core: classify, render, and atomic replace."""
import ctypes
from ctypes import wintypes as w
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import tomllib
from install import read, require, safe

SERVERS = ('antigravity-bridge', 'codex-native-relay')
ALLOWED_KEYS = {'command', 'args', 'env', 'env_vars'}
BARE_KEY = re.compile(r'^[A-Za-z0-9_-]+$')


def _parse(raw):
    require(isinstance(raw, (bytes, bytearray)), 'CONFIG_BYTES_REQUIRED')
    try:
        text = bytes(raw).decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError('CONFIG_INVALID_UTF8') from None
    require(bool(text.strip()), 'CONFIG_EMPTY')
    try:
        doc = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        raise ValueError('CONFIG_INVALID_TOML') from None
    require(isinstance(doc, dict), 'CONFIG_INVALID_TOML')
    return doc


def classify(raw: bytes) -> str:
    doc = _parse(raw)
    servers = doc.get('mcp_servers', {})
    require(isinstance(servers, dict), 'MCP_SERVERS_NOT_TABLE')
    present = []
    for name in SERVERS:
        if name in servers:
            require(isinstance(servers[name], dict), f'MCP_SERVER_NOT_TABLE:{name}')
            present.append(name)
    for name in present:
        entry = servers[name]
        if entry.get('enabled') is False or entry.get('disabled') is True or 'disabled_reason' in entry:
            return 'disabled'
    if not present:
        return 'missing'
    return 'present' if len(present) == len(SERVERS) else 'partial'


def _toml_str(value: str) -> str:
    require(isinstance(value, str) and '\x00' not in value, 'INVALID_STRING')
    esc = {'\\': '\\\\', '"': '\\"', '\b': '\\b', '\t': '\\t', '\n': '\\n', '\f': '\\f', '\r': '\\r'}
    return '"' + ''.join(esc[c] if c in esc else f'\\u{ord(c):04x}' if ord(c) < 0x20 or ord(c) == 0x7F else c
                          for c in value) + '"'


def _validate_entry(name: str, spec: dict) -> dict:
    require(isinstance(spec, dict) and set(spec) <= ALLOWED_KEYS and 'command' in spec, f'INVALID_ENTRY:{name}')
    cmd = spec['command']
    require(isinstance(cmd, str) and bool(cmd) and '\r' not in cmd and '\n' not in cmd and '\x00' not in cmd,
            f'INVALID_COMMAND:{name}')
    clean = {'command': cmd}
    for key in ('args', 'env_vars'):
        if key in spec:
            items = spec[key]
            require(isinstance(items, list) and all(isinstance(x, str) and (key == 'args' or x) for x in items),
                    f'INVALID_{key.upper()}:{name}')
            clean[key] = list(items)
    if 'env' in spec:
        env = spec['env']
        require(isinstance(env, dict) and all(isinstance(k, str) and k and isinstance(v, str) for k, v in env.items()),
                f'INVALID_ENV:{name}')
        clean['env'] = dict(env)
    return clean


def render(raw: bytes, entries: dict) -> bytes:
    require(classify(raw) == 'missing', 'REPAIR_REQUIRES_MISSING')
    require(isinstance(entries, dict) and set(entries) == set(SERVERS), 'INVALID_ENTRIES')
    cleaned = {name: _validate_entry(name, entries[name]) for name in SERVERS}
    nl = '\r\n' if b'\r\n' in raw else '\n'
    blocks = []
    for name in SERVERS:
        spec = cleaned[name]
        lines = [f'[mcp_servers.{name}]', f'command = {_toml_str(spec["command"])}']
        for key in ('args', 'env_vars'):
            if key in spec:
                lines.append(f'{key} = [' + ', '.join(_toml_str(x) for x in spec[key]) + ']')
        if 'env' in spec:
            lines += ['', f'[mcp_servers.{name}.env]'] + [
                f'{k if BARE_KEY.fullmatch(k) else _toml_str(k)} = {_toml_str(v)}'
                for k, v in sorted(spec['env'].items())]
        blocks.append(nl.join(lines))
    raw_b = bytes(raw)
    sep = (b'' if raw_b.endswith((b'\r\n\r\n', b'\n\n'))
           else nl.encode('ascii') if raw_b.endswith((b'\r\n', b'\n')) else (nl * 2).encode('ascii'))
    out = raw_b + sep + (nl * 2).join(blocks).encode('utf-8') + nl.encode('ascii')
    old_doc, new_doc = _parse(raw_b), _parse(out)
    require({k: v for k, v in new_doc.items() if k != 'mcp_servers'} ==
            {k: v for k, v in old_doc.items() if k != 'mcp_servers'}, 'RENDER_DIFF_TOPLEVEL')
    old_s, new_s = old_doc.get('mcp_servers', {}), new_doc.get('mcp_servers', {})
    require({k: v for k, v in new_s.items() if k not in SERVERS} == old_s, 'RENDER_DIFF_SERVERS')
    require(all(new_s.get(name) == cleaned[name] for name in SERVERS) and classify(out) == 'present',
            'RENDER_VERIFY_FAILED')
    return out


def _identity(target: Path):
    st = safe(target).lstat()
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def _copy_acl(src: Path, dst: Path):
    shutil.copymode(src, dst)
    if sys.platform != 'win32': return
    adv, k32 = ctypes.windll.advapi32, ctypes.windll.kernel32
    dacl, sd, ctrl, rev = ctypes.c_void_p(), ctypes.c_void_p(), w.WORD(), w.DWORD()
    adv.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD] + [ctypes.POINTER(ctypes.c_void_p)] * 5
    adv.GetSecurityDescriptorControl.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.WORD), ctypes.POINTER(w.DWORD)]
    adv.SetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD] + [ctypes.c_void_p] * 4
    adv.GetNamedSecurityInfoW.restype = adv.SetNamedSecurityInfoW.restype = w.DWORD
    adv.GetSecurityDescriptorControl.restype, k32.LocalFree.argtypes = w.BOOL, [ctypes.c_void_p]
    k32.LocalFree.restype = ctypes.c_void_p
    status = adv.GetNamedSecurityInfoW(str(src), 1, 4, None, None, ctypes.byref(dacl), None, ctypes.byref(sd))
    require(status == 0, 'ACL_READ_FAILED')
    try:
        require(dacl.value and adv.GetSecurityDescriptorControl(sd, ctypes.byref(ctrl), ctypes.byref(rev)),
                'ACL_CONTROL_FAILED')
        flags = 4 | (0x80000000 if ctrl.value & 0x1000 else 0x20000000)
        require(adv.SetNamedSecurityInfoW(str(dst), 1, flags, None, None, dacl, None) == 0, 'ACL_COPY_FAILED')
    finally:
        k32.LocalFree(sd)


def replace_config(path: Path, before: bytes, after: bytes, recheck):
    require(isinstance(path, Path) and isinstance(before, (bytes, bytearray))
            and isinstance(after, (bytes, bytearray)) and callable(recheck), 'INVALID_ARGUMENTS')
    before, after = bytes(before), bytes(after)
    safe(path.parent, True)
    ident = _identity(path)
    require(not (getattr(path.stat(), 'st_file_attributes', 0) & 1), 'CONFIG_READ_ONLY')
    require(read(path) == before, 'CONFIG_CHANGED')
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f'.{path.name}.tmp-', delete=False) as f:
            tmp = Path(f.name)
            _copy_acl(path, tmp)
            f.write(after)
            f.flush()
            os.fsync(f.fileno())
        require(read(tmp) == after, 'STAGING_FAILED')
        require(_identity(path) == ident and read(path) == before, 'CONFIG_CHANGED')
        recheck()
        require(_identity(path) == ident and read(path) == before, 'CONFIG_CHANGED')
        require(read(tmp) == after, 'STAGING_CHANGED')
        os.replace(tmp, path)
        require(read(path) == after, 'CONFIG_VERIFY_FAILED')
    finally:
        if tmp is not None: tmp.unlink(missing_ok=True)
