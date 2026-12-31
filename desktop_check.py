"""Read-only Windows desktop checks for the RC2 local build."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tomllib
import uuid
from urllib.parse import urlsplit, unquote
from install import read, require, safe, sha

BROWSER = 'browserJsExecutionPolicy'
PREFIX = 'BROWSER_JS_EXECUTION_POLICY_'
PRESET = 'AGENT_PERMISSION_PRESET_'
POLICIES = ('permissionPreset', 'autoExecutionPolicy', 'artifactReviewMode', BROWSER,
            'enableTerminalSandbox', 'sandboxMode', 'nonWorkspaceFileAccessPolicy', 'fileAccessPolicy')


def obj(file, code):
    require(file.is_file(), code + '_MISSING')
    try:
        value = json.loads(read(file).decode('utf-8-sig'))
    except ValueError:
        raise ValueError(code + '_INVALID') from None
    require(isinstance(value, dict), code + '_INVALID')
    return value


def local_path(uri):
    u = urlsplit(uri)
    require(u.scheme == 'file' and u.netloc in ('', 'localhost') and not u.query and not u.fragment,
            'ANTIGRAVITY_FOLDER_URI_INVALID')
    raw = unquote(u.path, errors='strict')
    require(re.match(r'^/[A-Za-z]:/', raw), 'ANTIGRAVITY_FOLDER_URI_INVALID')
    return Path(raw[1:])


def match(home, project):
    safe(project, True)
    codex = home/'.codex'
    state = obj(codex/'.codex-global-state.json', 'CODEX_STATE')
    saved = state.get('local-projects', {})
    require(isinstance(saved, dict), 'CODEX_STATE_INVALID')
    matches = []
    for item in saved.values():
        roots = item.get('rootPaths', [])
        if not isinstance(roots, list):
            continue
        if any(isinstance(r, str) and Path(r) == project for r in roots):
            require(len([r for r in roots if isinstance(r,str) and Path(r)==project])==1, 'CODEX_PROJECT_AMBIGUOUS')
            require(Path(roots[0]) == project, 'CODEX_PROJECT_NOT_PRIMARY')
            matches.append(item)
    require(matches, 'CODEX_PROJECT_MISSING: Add the same local folder in Codex Desktop.')
    require(len(matches) == 1, 'CODEX_PROJECT_AMBIGUOUS')
    config = codex/'config.toml'
    if config.exists():
        for name, data in tomllib.loads(read(config).decode('utf-8-sig')).get('projects', {}).items():
            if Path(name) in (project, *project.parents):
                require(data.get('trust_level', 'trusted') == 'trusted', 'CODEX_TRUST_REVIEW_REQUIRED')
    root = home/'.gemini/config'
    folder = root/'projects'
    found = []
    if folder.exists():
        safe(folder, True)
        for file in folder.glob('*.json'):
            try:
                uid = str(uuid.UUID(file.stem))
            except ValueError:
                continue
            item = obj(file, 'ANTIGRAVITY_PROJECT')
            if 'sidecar' in item or item.get('id') != uid:
                continue
            resources = item.get('projectResources', {}).get('resources', [])
            paths = []
            for res in resources:
                if not isinstance(res,dict) or ('folderUri' in res)==('gitFolder' in res):
                    paths.append(None)
                    continue
                uri = res.get('folderUri') or res.get('gitFolder', {}).get('folderUri')
                try:
                    paths.append(local_path(uri) if uri else None)
                except ValueError:
                    paths.append(None)
            if project in paths:
                require(paths[0] == project and len(set(paths)) == len(paths) and None not in paths,
                        'ANTIGRAVITY_PROJECT_NOT_PRIMARY')
                found.append((file, item))
    require(found, 'ANTIGRAVITY_PROJECT_MISSING: New Project > Add Folder > Create using the same folder.')
    require(len(found) == 1, 'ANTIGRAVITY_PROJECT_AMBIGUOUS')
    return found[0]


def settings(global_config, project):
    s, p = global_config.get('userSettings', {}), project.get('settings', {})
    w = project.get('permissionGrants', {})
    require(s.get('permissionGrantsV2Migrated') is True and w.get('v2Migrated', True) is True,
            'PERMISSION_MIGRATION_UNSUPPORTED')
    def value(key, fallback=None):
        return p.get(key, s.get(fallback or key))
    preset = value('permissionPreset')
    browser = value(BROWSER)
    grants = [s.get('globalPermissionGrants', {}), w.get('permissionGrants', {})]
    require(all(isinstance(g,dict) and set(g) <= {'allow','ask','deny'} and
                all(isinstance(v,list) and all(isinstance(t,str) and t.strip() for t in v)
                    for v in g.values()) for g in grants), 'TOOL_GRANTS_UNSUPPORTED')
    require(set(w) <= {'permissionGrants','v2Migrated'}, 'PROJECT_GRANTS_UNSUPPORTED')
    counts = {k: sum(len(g.get(k, [])) for g in grants) for k in ('allow', 'ask', 'deny')}
    print('project: exact desktop match | preset:', 'Turbo' if preset == PRESET+'TURBO' else 'other/default',
          '| browser:', 'project' if BROWSER in p else 'global' if BROWSER in s else 'absent',
          '| tool rules:', counts)
    if preset != PRESET+'TURBO' or counts['ask'] or counts['deny']:
        print('Native approval may be required. Existing Ask/Deny rules preserved.')
    if (s.get('sandboxEnabledAtV2Migration') is True and w.get('v2Migrated') is True
            and not any(k in s or k in p for k in POLICIES)):
        return 'migrated-defaults'
    require(browser is not None, 'BROWSER_POLICY_MISSING: set a project policy with owner consent (see LOCAL.md).')
    require(browser in [PREFIX+x for x in ('DISABLED','ALWAYS_ASK','MODEL_DECIDES','TURBO')],
            'BROWSER_POLICY_UNSUPPORTED')
    require(preset is None or preset in [PRESET+x for x in ('TURBO','REQUEST_REVIEW','DEFAULT','AUTO')],
            'PERMISSION_PRESET_UNSUPPORTED')
    require(value('autoExecutionPolicy') in ['CASCADE_COMMANDS_AUTO_EXECUTION_'+x
            for x in ('EAGER','OFF','AUTO','PROCEED_IN_SANDBOX')], 'EXECUTION_POLICY_UNSUPPORTED')
    require(isinstance(value('sandboxMode','enableTerminalSandbox'), bool), 'SANDBOX_SETTING_UNSUPPORTED')
    require(value('fileAccessPolicy','nonWorkspaceFileAccessPolicy') in
            ['AGENT_SETTING_POLICY_'+x for x in ('ALLOW','ASK','DENY')], 'FILE_POLICY_UNSUPPORTED')
    artifact = value('artifactReviewMode')
    require((artifact is None and preset is not None) or artifact in
            ['ARTIFACT_REVIEW_MODE_'+x for x in ('ALWAYS','TURBO','AUTO')], 'ARTIFACT_POLICY_UNSUPPORTED')
    return 'explicit'


def check_cli(src):
    platform = src/'platform.mjs'
    require(sha(read(platform)) == '4af2583d7511ba931e7605a4d1587e83b9d80a3e0a40f0eef45c584e9ac9d66a',
            'UNKNOWN_PLATFORM_MODULE')
    js = """import {pathToFileURL} from 'node:url';
    const {resolveCodexBin}=await import(pathToFileURL(process.argv[1]));
    console.log(resolveCodexBin(process.env.CODEX_EXE))"""
    result = subprocess.run(['node','--input-type=module','-e',js,platform],
                            capture_output=True, timeout=20, check=True)
    exe = Path(result.stdout.decode().strip())
    require(exe.is_absolute() and exe.suffix.lower()=='.exe', 'NATIVE_CODEX_EXE_REQUIRED')
    def version(cmd):
        r = subprocess.run([cmd, '--version'], capture_output=True, timeout=20)
        m = re.search(rb'codex-cli ([\w.+-]+)',r.stdout)
        return m[1].decode() if not r.returncode and m else 'unknown'
    selected = version(exe)
    shim = shutil.which('codex.cmd')
    path_version = 'not found'
    if shim:
        manifest = Path(shim).parent/'node_modules/@openai/codex/package.json'
        if manifest.is_file():
            try:
                candidate = json.loads(read(manifest))['version']
                if isinstance(candidate, str) and re.fullmatch(r'[\w.+-]+',candidate):
                    path_version = candidate
            except (OSError,ValueError,KeyError,TypeError):
                path_version = 'unknown'
    print('Codex native CLI:', selected, '| npm shim:', path_version)
    if path_version not in (selected, 'not found', 'unknown'):
        print('CLI_VERSION_DIFFERENCE: use the selected native executable, not the PATH shim.')
    require(selected != 'unknown', 'CODEX_NATIVE_VERSION_UNKNOWN')
    login = subprocess.run([exe,'login','status'], capture_output=True, timeout=20)
    require(login.returncode == 0, 'CODEX_NATIVE_LOGIN_OR_CONFIG_FAILED')
    print('Native CLI login check passed. Use this executable for registration diagnostics.')


def preflight(home, project, src):
    file, data = match(home, project)
    check_cli(src)
    print('permission branch:', settings(obj(home/'.gemini/config/config.json','SETTINGS'), data))
    return file
