"""Explicit recovery for the two default Codex endpoints. Never register other services."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tomllib
import uuid

from install import HERE, read, safe, sha, require, write_new
from repair_codex import SERVERS, classify, render, replace_config

POLICY = 'CODEX_BRIDGE_PROJECT_POLICY'
PIPE = 'CODEX_APP_TOOLS_PIPE_PATH'
PINS = {
    'codex-account-context.mjs': '7e92b5cc0584b6180b933e4bd1b3371a29181de9cf1bf28609cdd3f6faedf9c4',
    'platform.mjs': '4af2583d7511ba931e7605a4d1587e83b9d80a3e0a40f0eef45c584e9ac9d66a',
    'file-identity.mjs': '063592bd76dbb2424b8c6ffcbf1f81625eb926f4744ec02256aa0f2e5e5943c5',
    'native-relay-companion.mjs': 'af097111b428e06c82cf3dac8210660534b2b453c5844cdbf42dc081e2d245e5',
    'antigravity-outbound-bridge.mjs': '7b60536e96b88784abf6b5f89a15fde16a33f7a3868ede63f5b471b4685f8b38',
    'antigravity-sidecar.mjs': '04030279371343872fbe661f5623ed5b58c711327acdc7feccc7d86c26c06822',
}


def digest(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=True).encode())


def principal(src, salt):
    # The upstream module handles login evidence. Never return or store raw account data.
    js = """
      import {pathToFileURL} from 'node:url'
      import {createHash} from 'node:crypto'
      const {readCodexAccountContext} = await import(pathToFileURL(process.argv[1]))
      const ctx = readCodexAccountContext()
      if (ctx.status !== 'verified' || !ctx.fingerprint) process.exit(2)
      console.log(createHash('sha256').update(process.argv[2]+ctx.fingerprint).digest('hex'))
    """
    result = subprocess.run(['node','--input-type=module','-e',js,src/'codex-account-context.mjs',salt],
                            capture_output=True, timeout=20)
    require(result.returncode == 0 and re.fullmatch(rb'[0-9a-f]{64}',result.stdout.strip()),
            'ACCOUNT_UNVERIFIED: same account could not be established')
    system = Path(os.environ['SystemRoot'])/'System32'
    user = subprocess.check_output([system/'whoami.exe','/user','/fo','csv','/nh'],timeout=10)
    sid = user.strip().split(b',')[-1].strip(b'"')
    require(sid.startswith(b'S-1-'), 'WINDOWS_USER_UNVERIFIED')
    return sha(sid + result.stdout.strip())


def entries_for(servers, src, policy):
    require(set(SERVERS) <= servers.keys(), 'BOTH_ENDPOINTS_REQUIRED')
    result = {}
    for name, role in zip(SERVERS, ('antigravity-bridge.mjs','native-relay-companion.mjs')):
        item = servers[name]
        relay = name == SERVERS[1]
        require(set(item) <= {'command','args','env','env_vars','enabled','tools','tool_timeout_sec'}
                and item.get('enabled',True) is True, 'CUSTOM_REGISTRATION')
        cmd = Path(item['command'])
        args = item['args']
        require(cmd.is_absolute() and cmd.name.lower() in ('node.exe','cua_node.exe','mcp-supervisor.exe'),
                'CUSTOM_EXECUTABLE')
        safe(cmd)
        managed = [str(src/'mcp-supervisor.mjs'),role]
        if cmd.name.lower() == 'mcp-supervisor.exe':
            require(len(args)==3 and args[:2]==managed and Path(args[2]).name.lower() in ('node.exe','cua_node.exe'),
                    'CUSTOM_LAUNCHER')
            safe(Path(args[2]))
        else:
            require(args==managed or args==[str(src/role)], 'CUSTOM_ARGUMENTS')
        expected = {POLICY:str(policy)}
        if not relay:
            expected['ANTIGRAVITY_BRIDGE_CALLER']='codex'
        require(item.get('env',{}) == expected or (relay and not item.get('env')), 'CUSTOM_ENVIRONMENT')
        require(item.get('env_vars',[]) == ([PIPE] if relay else []), 'CUSTOM_PASSTHROUGH')
        tools = item.get('tools',{})
        require(isinstance(tools,dict) and all(v=={'approval_mode':'approve'} for v in tools.values()),
                'CUSTOM_TOOL_RESTRICTION: preserve explicitly')
        result[name] = {'command':str(cmd),'args':args,'env':expected}
        if relay:
            result[name]['env_vars']=[PIPE]
    return result


def binding(files, src, entries, salt):
    commands = [p for item in entries.values() for p in [item['command'], *item['args'][2:]]]
    relay = json.loads(read(files['relay']))
    require(relay.get('desktopTasks') is True and str(uuid.UUID(relay['relayThreadId'])) == relay['relayThreadId'],
            'RELAY_NOT_READY')
    return digest([principal(src,salt),str(files['codex']),str(src),entries,
                   [sha(read(Path(p))) for p in commands],sha(read(files['relay'])),
                   sha(read(files['sidecar'])),json.loads(read(files['mcp']))['mcpServers']['agent-bridge'],
                   sha(read(src/'mcp-supervisor.mjs'))])


def guard(project, files, root, src, ops):
    require(root.is_dir(), 'CORE_MISSING')
    agent = json.loads(read(files['mcp']))['mcpServers']['agent-bridge']
    sidecar = json.loads(read(files['settings']))['sidecars']['codex-bridge']
    for item in (agent,sidecar,json.loads(read(files['sidecar']))):
        require(item.get('enabled',True) is True and not item.get('disabled') and 'disabled_reason' not in item,
                'COMPANION_DISABLED')
    for name, expected in PINS.items():
        require(sha(read(src/name)) == expected, 'CORE_MODULE_CHANGED')
    ops.command([sys.executable,'-B',HERE/'install.py','check','--install',root])
    ops.authorized(files['policy'],root,project)
    matched = ops.preflight(files['codex'].parent.parent,project,src)
    return [sha(read(p)) for p in (files['policy'],files['settings'],matched,files['mcp'],files['relay'],files['sidecar'])]


def idle(home, confirmed=False):
    accepted = []
    for folder in ('desktop-deliveries','outbound-deliveries'):
        location = home/'.codex/antigravity-bridge'/folder
        if not location.exists():
            continue
        require(not any(safe(location,True).glob('*.tmp')), 'DELIVERY_WRITE_IN_PROGRESS')
        for file in location.glob('*.json'):
            if re.fullmatch(r'[0-9a-fA-F-]{36}',file.stem):
                record = json.loads(read(file))
                status = record.get('status')
                if status == 'accepted' and record.get('finishedAt'):
                    accepted.append(sha(file.name.encode()))
                else:
                    require(status in ('reply_received','failed','cancelled','canceled'),
                            'DELIVERY_UNRESOLVED: check original request before repair')
    if accepted:
        print('Accepted receipts with no final reply:', len(accepted))
        require(confirmed, 'VERIFY_IDLE: check outstanding tasks and approvals before --confirm-idle')
    return set(accepted)


def write_baseline(directory, ops, document):
    if not directory.exists():
        ops.private_backup(directory.parent, name=directory.name)
    safe(directory, True)
    target = directory/'registration.json'
    payload = json.dumps(document, ensure_ascii=True, indent=2).encode()
    write_new(target, payload)
    ops.report_location("Recovery directory", directory)


def current_baseline(directory):
    """Validate the entire local chain. Never skip a missing or torn generation."""
    anchor = directory/'registration.json'
    if not directory.exists():
        return anchor
    safe(directory,True)
    generations = sorted(p for p in directory.iterdir() if p.name.lower().startswith('registration-'))
    for index, item in enumerate(generations,1):
        require(item.name==f'registration-{index:08d}.json','BASELINE_SEQUENCE_INVALID')
        doc = json.loads(read(item))
        require(isinstance(doc,dict),'BASELINE_GENERATION_INVALID')
        checksum = doc.pop('checksum',None)
        require(checksum==digest(doc) and
                doc.get('previous')==sha(read(anchor)), 'BASELINE_GENERATION_INVALID')
        anchor = item
    return anchor


def encrypted_file(path):
    return bool(getattr(path.stat(),'st_file_attributes',0) & stat.FILE_ATTRIBUTE_ENCRYPTED)


def publish_baseline(anchor, old, document, stable):
    directory = anchor.parent
    encrypted = encrypted_file(anchor)
    if anchor.name=='registration.json' and not encrypted:
        write_new(directory/('previous-'+uuid.uuid4().hex+'.json'), old)
        replace_config(anchor,old,json.dumps(document,indent=2).encode(),stable)
        return
    # Some encrypted Windows directories reject even same-directory rename.
    # Publish by exclusive creation. The original and its ACL stay untouched.
    if encrypted:
        require(encrypted_file(directory),'BASELINE_DIRECTORY_ENCRYPTION_REQUIRED')
    index = 1 if anchor.name=='registration.json' else int(anchor.stem.split('-')[1])+1
    target = directory/f'registration-{index:08d}.json'
    record = dict(document,previous=sha(old))
    record['checksum'] = digest(record)
    stable()
    require(current_baseline(directory)==anchor and read(anchor)==old,'RECOVERY_STATE_CHANGED')
    write_new(target,json.dumps(record,indent=2).encode())
    require(not encrypted or encrypted_file(target),'BASELINE_ENCRYPTION_CHANGED')
    require(current_baseline(directory)==target,'RECOVERY_STATE_CHANGED')


def run(args, files, root, project, ops):
    local, path = root.parent, files['codex']
    directory = local/'bridge-kit-recovery-v1'
    blocked = directory/'uninstalled'
    action = args.action
    if directory.exists():
        safe(directory, True)
    if action == 'block-repair':
        if not directory.exists():
            ops.private_backup(local, name=directory.name)
        if not blocked.exists():
            write_new(blocked,b'Registration recovery disabled by owner.\n')
        ops.report_location("Recovery directory", directory)
        print('REPAIR_BLOCKED: no services were removed.')
        return
    require(not os.path.lexists(blocked), 'REPAIR_BLOCKED: owner opted out')
    anchor = current_baseline(directory)
    require(not any(k in os.environ for k in ('CODEX_PROFILE','CODEX_NATIVE_RELAY_SOCKET','CODEX_ACCOUNT_NAME',
                                             'CODEX_BRIDGE_DESKTOP_TASKS','CLAUDE_DESKTOP_USER_DATA')),
            'CUSTOM_PROFILE')
    require(path.exists(), 'CONFIG_FILE_MISSING: full configuration recovery is outside this operation')
    before = read(path)
    state = classify(before)
    print('Codex bridge registrations:', state)
    require(state in ('present','missing'), 'PARTIAL_OR_DISABLED: preserve intentional changes')
    doc = tomllib.loads(before.decode('utf-8-sig'))
    require('profile' not in doc and 'profiles' not in doc, 'CUSTOM_PROFILE')
    servers = doc.get('mcp_servers',{})
    require(not any(k.startswith(tuple(n+'-' for n in SERVERS)) for k in servers), 'ALTERNATE_ENDPOINTS')
    src = ops.package(root)/'src'
    require(root.exists(), 'CORE_MISSING')
    require(all(files[k].exists() for k in ('mcp','sidecar','relay','settings','policy')),
            'COMPANION_OR_POLICY_MISSING')
    context = guard(project, files, root, src, ops)
    if args.repair_runtime or action=='undo-runtime':
        require(state=='present' and 'CODEX_NATIVE_RELAY_NODE' not in os.environ, 'DEFAULT_RELAY_REQUIRED')
        require(ops.inspect(files,root)=='registered','REGISTRATION_MISMATCH')
        from relay_runtime import repair
        return repair(args,files,root,project,ops,before,context,anchor,blocked)
    if state == 'present':
        require(ops.inspect(files,root)=='registered','REGISTRATION_MISMATCH')
        from relay_runtime import managed
        cmd = Path(servers[SERVERS[1]]['command'])
        require(not managed(cmd,local) or cmd.is_file(),
                'RELAY_RUNTIME_MISSING: inspect plan --repair-runtime')
        present = entries_for(servers,src,files['policy'])
    if action == 'refresh':
        require(state == 'present' and anchor.exists(), 'EXISTING_HEALTHY_PROFILE_REQUIRED')
        old = read(anchor)
        previous = json.loads(old)
        salt = previous['salt']
        require(re.fullmatch('[a-f0-9]{32}',salt) and principal(src,salt)==previous['owner'],
                'PROFILE_CHANGED: cannot refresh another account')
        token = binding(files,src,present,salt)
        document = dict(salt=salt,owner=previous['owner'],binding=token,entries=present)
        def stable():
            require(current_baseline(directory)==anchor and read(anchor)==old,'RECOVERY_STATE_CHANGED')
            require(not os.path.lexists(blocked) and read(path)==before and
                    principal(src,salt)==previous['owner'] and binding(files,src,present,salt)==token,
                    'PROFILE_CHANGED')
        stable()
        if any(previous.get(k)!=v for k,v in document.items()):
            publish_baseline(anchor,old,document,stable)
        ops.report_location("Recovery directory", directory)
        print('BASELINE_REFRESHED: desktop configuration unchanged.')
        return
    if not anchor.exists():
        if action == 'diagnose' and state == 'present':
            print('REGISTERED_ON_DISK: no recovery baseline. Use remember while both endpoints are healthy.')
            return
        require(action=='remember' and state=='present','NO_VERIFIED_BASELINE: do not copy another profile')
        salt = uuid.uuid4().hex
        owner = principal(src,salt)
        token = binding(files,src,present,salt)
        require(read(path)==before and not os.path.lexists(blocked) and owner==principal(src,salt),'CONFIG_CHANGED')
        write_baseline(directory,ops,dict(salt=salt,owner=owner,binding=token,entries=present))
        print('BASELINE_RECORDED: local launch data only. Tool approvals excluded.')
        return
    saved = read(anchor)
    record = json.loads(saved)
    if action=='diagnose' and state=='present' and present!=record['entries']:
        raise ValueError('REGISTRATION_CHANGED: check native readiness and refresh the baseline')
    if state=='missing' and not Path(record['entries'][SERVERS[1]]['command']).is_file():
        raise ValueError('CODEX_PAIR_AND_RUNTIME_MISSING: restore the current profile registration before --repair-runtime. No automatic rebinding.')
    entries = entries_for(record['entries'],src,files['policy'])
    require(re.fullmatch('[a-f0-9]{32}',record['salt']), 'INVALID_BASELINE')

    def check_binding():
        require(not os.path.lexists(blocked) and current_baseline(directory)==anchor
                and read(anchor)==saved, 'RECOVERY_STATE_CHANGED')
        require(binding(files,src,entries,record['salt'])==record['binding'],
                'IDENTITY_OR_INSTALLATION_CHANGED: do not reuse registrations across accounts or runtimes')

    check_binding()
    undo = action=='undo-repair'
    if state == 'present':
        require(present==entries,'REGISTRATION_CHANGED')
        if not undo:
            print('REGISTERED_ON_DISK: no write. Check native runtime and tool availability separately.')
            return
        source = args.backup
        safe(source, True)
        require(source.parent==local and source.name.startswith('bridge-backup-'), 'INVALID_BACKUP')
        after = read(source/'config.before')
        meta = json.loads(read(source/'repair.json'))
        require(meta == dict(before=sha(after),after=sha(before),binding=record['binding'])
                and render(after,entries)==before, 'UNDO_CONFLICT: preserve later edits')
    else:
        require(action not in ('remember','undo-repair'),'HEALTHY_REGISTRATION_REQUIRED')
        after = render(before,entries)
        require(ops.inspect(files,root,codex_bytes=after)=='registered','REGISTRATION_MISMATCH')
        if action == 'diagnose':
            raise ValueError('CODEX_PAIR_MISSING: inspect plan --repair-codex')
        print('Plan: add antigravity-bridge and codex-native-relay only. Native approvals apply.')
        if action=='plan':
            idle(path.parent.parent,True)
            return

    seen = idle(path.parent.parent, args.confirm_idle)
    def recheck():
        require(guard(project,files,root,src,ops)==context, 'DESKTOP_OR_POLICY_CHANGED')
        check_binding()
        require(idle(path.parent.parent,args.confirm_idle) <= seen, 'NEW_DELIVERY')
    backup = ops.private_backup(local)
    ops.report_location('Backup', backup)
    write_new(backup/'config.before',before)
    write_new(backup/'repair.json',json.dumps(dict(before=sha(before),after=sha(after),
                                                   binding=record['binding'])).encode())
    replace_config(path,before,after,recheck)
    try:
        check_binding()
        require(read(path)==after,'CONFIG_CHANGED')
        if not undo:
            require(ops.inspect(files,root)=='registered','POSTCHECK_FAILED')
    except Exception:
        # Never roll back over a concurrent edit.
        if read(path)==after:
            replace_config(path,after,before,lambda: None)
        raise
    print('UNDONE' if undo else 'REPAIRED_ON_DISK', 'Check live services after safe reload.')
