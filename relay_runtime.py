"""Retarget a missing, versioned Windows Codex Node without re-registering MCP."""
import json
import os
from pathlib import Path
import re
import subprocess
import tomllib

from install import read, require, safe, sha, write_new
from repair_codex import SERVERS, _toml_str, replace_config


def managed(path, local):
    base = local/'OpenAI/Codex/runtimes/cua_node'
    return (path.parent.parent.parent == base and path.name.lower() == 'node.exe'
            and path.parent.name.lower() == 'bin'
            and re.fullmatch('[0-9a-f]{16}', path.parent.parent.name) is not None)


def candidate(local):
    path = Path(os.getenv('CODEX_MCP_NODE_PATH', ''))
    require(managed(path,local), 'CURRENT_CODEX_NODE_REQUIRED: run inside Codex Desktop')
    safe(path)
    digest = sha(read(path))
    cmd = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    check = """$ErrorActionPreference='Stop'
$s=Get-AuthenticodeSignature -LiteralPath $env:CODEX_MCP_NODE_PATH
if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch '^CN="OpenAI OpCo, LLC",') { exit 1 }
"""
    result = subprocess.run([cmd,'-NoProfile','-NonInteractive','-Command',check],
                            env=dict(os.environ,PSModulePath=str(cmd.parent/'Modules')),
                            capture_output=True,timeout=30)
    require(result.returncode == 0 and sha(read(path)) == digest, 'UNVERIFIED_CODEX_NODE')
    return path, digest


def retarget(raw, new):
    text = raw.decode('utf-8-sig')
    doc = tomllib.loads(text)
    entry = doc['mcp_servers'][SERVERS[1]]
    old = entry['command']
    pattern = re.compile(r'(?m)^(\[mcp_servers\.codex-native-relay\][ \t]*\r?\n[ \t]*command[ \t]*=[ \t]*)'
                         + re.escape(_toml_str(old)) + r'(?=[ \t]*(?:#[^\r\n]*)?\r?$)')
    value, count = pattern.subn(lambda m: m[1]+_toml_str(str(new)),text)
    entry['command'] = str(new)
    require(count == 1 and tomllib.loads(value) == doc, 'CUSTOM_RELAY_FORMAT')
    return raw[:len(raw)-len(text.encode())]+value.encode()


def repair(args, files, root, project, ops, before, context, anchor, blocked):
    import recovery
    src = ops.package(root)/'src'
    path, local = files['codex'],root.parent
    undo = args.action=='undo-runtime'
    current = before
    if undo:
        source = safe(args.backup,True)
        require(source.parent==local and source.name.startswith('bridge-backup-'),'INVALID_BACKUP')
        before = read(source/'config.before')
    servers = tomllib.loads(before.decode('utf-8-sig'))['mcp_servers']
    old = Path(servers[SERVERS[1]]['command'])
    require(managed(old,local), 'CUSTOM_RELAY_RUNTIME')
    if old.is_file():
        require(not undo,'UNDO_CONFLICT')
        safe(old)
        print('RELAY_RUNTIME_PRESENT: no change')
        return
    require(not os.path.lexists(old),'UNEXPECTED_RELAY_PATH')
    new, digest = candidate(local)
    after = retarget(before,new)
    require(ops.inspect(files,root,codex_bytes=after)=='registered','REGISTRATION_MISMATCH')
    entries = recovery.entries_for(tomllib.loads(after.decode('utf-8-sig'))['mcp_servers'],src,files['policy'])
    saved = read(anchor) if anchor.exists() else None
    record = json.loads(saved) if saved else {}
    meta = json.loads(read(source/'runtime.json')) if undo else {}
    salt = record.get('salt',meta.get('salt',os.urandom(16).hex()))
    require(re.fullmatch('[a-f0-9]{32}',salt),'INVALID_SALT')
    owner = recovery.principal(src,salt)
    if undo:
        require(after==current and meta==dict(before=sha(before),after=sha(current),owner=owner,salt=salt),
                'UNDO_CONFLICT: preserve later edits')
    if saved is not None:
        require(record.get('owner')==owner,'PROFILE_CHANGED')
        expected = record['entries']
        require(Path(expected[SERVERS[1]]['command'])==old,'BASELINE_RUNTIME_MISMATCH')
        expected[SERVERS[1]]['command'] = str(new)
        require(entries==expected,'REGISTRATION_CHANGED')
    if undo:
        before,after = current,before
    print('RELAY_RUNTIME_ROLLBACK' if undo else 'RELAY_RUNTIME_MISSING: change codex-native-relay.command only')
    if args.action=='plan':
        return
    seen = recovery.idle(path.parent.parent,args.confirm_idle)
    def stable():
        require(not os.path.lexists(blocked) and not os.path.lexists(old),'RECOVERY_STATE_CHANGED')
        require(recovery.current_baseline(anchor.parent)==anchor and
                (read(anchor) if anchor.exists() else None)==saved,'RECOVERY_STATE_CHANGED')
        require(recovery.guard(project,files,root,src,ops)==context,'DESKTOP_OR_POLICY_CHANGED')
        require(recovery.principal(src,salt)==owner and candidate(local)==(new,digest),'PROFILE_CHANGED')
        require(recovery.idle(path.parent.parent,args.confirm_idle)<=seen,'NEW_DELIVERY')
    backup = ops.private_backup(local)
    ops.report_location('Backup', backup)
    write_new(backup/'config.before',before)
    write_new(backup/'runtime.json',json.dumps(dict(before=sha(before),after=sha(after),owner=owner,salt=salt)).encode())
    replace_config(path,before,after,stable)
    print('RUNTIME_UNDONE' if undo else 'RELAY_RETARGETED: verify native readiness before refresh or remember.')
