"""Offline V8 installation, Windows Python 3.9+. Only accepts known file pairs."""
import argparse,hashlib,json,os,stat,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
# Each tuple contains the accepted base and the desired installed digest.
BRIDGE = 'antigravity-bridge.mjs'
TARGET = 'antigravity-outbound-targets.mjs'
SUPERVISOR = 'mcp-supervisor.mjs'
BASE = {
    BRIDGE: '3b5f60794a55edf5a141fd32eabb7f6bc79c70f0f01a73b78ab397cd6d3b40c5',
    TARGET: '6fe48344e2695608b4105571639627d0a900b163db866660c020e369e5390d89',
    SUPERVISOR: '2be5c3f805deb7ea77a752f0b7d8f10165f8bdb5355ad3a293fd5615a9599638',
}
V7_TARGET = '9c37b8b008a2bebb047dd246fa7b237ead492adbd6a1f341b6591fd3ffbd2e80'
PRE_RENAME_BRIDGE = '2610116c5d000ae246bcb45d33748965576db717cf0a298be1dcc3c115281bd8'
BUILD = {
    BRIDGE: '1741add9e8a6231f15f48d71ef5a890a7120a842827b3c3bf8de662d2b8f82bf',
    TARGET: '7de05ad01d47303adad3352d9a44e974c8782b3ede33693f3f6a450358ec13d3',
    SUPERVISOR: '09af3d1e263381026c60c8f18086cd4d75d1902f4ca4bafeb561fec1afafc844',
}

def version(digests):
    if digests == {k:BASE[k] for k in digests}: return '3.2.5'
    if digests[BRIDGE] not in (PRE_RENAME_BRIDGE,BUILD[BRIDGE]): return None
    if digests[BRIDGE]==PRE_RENAME_BRIDGE and digests[TARGET] == V7_TARGET and digests.get(SUPERVISOR,BASE[SUPERVISOR]) == BASE[SUPERVISOR]: return 'v7-mcp07'
    if digests[TARGET] == BUILD[TARGET]:
        if digests[BRIDGE]==PRE_RENAME_BRIDGE:
            return 'v8-pre-rename' if digests.get(SUPERVISOR,BASE[SUPERVISOR]) in (BASE[SUPERVISOR],BUILD[SUPERVISOR]) else None
        if SUPERVISOR not in digests: return 'v8-core'
        if digests[SUPERVISOR] == BUILD[SUPERVISOR]: return 'v8-diagnostics'
        if digests[SUPERVISOR] == BASE[SUPERVISOR]: return 'v8-core'
    return None

def require(condition,message):
    if not condition: raise ValueError(message)
def safe(p,directory=False):
    require(p.is_absolute() and '..' not in p.parts,'absolute paths required')
    for part in (p,*p.parents):
        st=part.lstat()
        require(not stat.S_ISLNK(st.st_mode) and not getattr(st,'st_file_attributes',0)&1024,'link/reparse point refused')
        if part!=p or directory: require(stat.S_ISDIR(st.st_mode),'directory expected')
        else: require(stat.S_ISREG(st.st_mode) and st.st_nlink==1,'regular unique file required')
    return p
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return safe(p).read_bytes()
def write_new(p,data):
    with p.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    require(read(p)==data,'backup verification failed')
def install(args):
    root=safe(args.install,True)
    pkg=root/'node_modules/@minhspark/codex-mcp-bridge'
    src=pkg/'src'
    meta=json.loads(read(pkg/'package.json'))
    require((meta['name'],meta['version'])==('@minhspark/codex-mcp-bridge','3.2.5'),'unexpected package')
    FILES=[BRIDGE,TARGET]+([SUPERVISOR] if args.diagnostics else [])
    old={k:read(src/k) for k in FILES}
    build={k:read(HERE/k) for k in FILES}
    before={k:sha(old[k]) for k in FILES}
    current=version(before)
    require(current, 'unknown or mixed version, preserve local changes')
    require(all(sha(build[k])==BUILD[k] for k in FILES),'bundle digest mismatch')
    print(json.dumps({'before':current,'action':args.action,'changed':[k for k in FILES if before[k]!=BUILD[k]]}))
    if args.action=='check':
        require(old==build,'V8 not fully installed')
        return
    if args.action=='plan':return
    backup=args.backup
    require(backup is not None and backup.is_absolute(),'provide absolute --backup outside installation')
    require(not backup.is_relative_to(root) and not backup.is_relative_to(HERE),'backup must be separate')
    if args.action=='apply':
        if old==build:return
        safe(backup.parent,True)
        backup.mkdir()
        safe(backup,True)
        for k,data in old.items():write_new(backup/k,data)
        write_new(backup/'target.json',json.dumps({'install':str(root),'before':before,'after':{k:BUILD[k] for k in FILES}}).encode())
        desired=build
    else:
        meta=json.loads(read(backup/'target.json'))
        require(meta['install']==str(root) and meta['after']==before and old==build,'unexpected version or wrong target')
        desired={k:read(backup/k) for k in FILES}
        digests={k:sha(desired[k]) for k in FILES}
        require(digests==meta['before'] and version(digests),'invalid backup')
    staged={}
    changed=[]
    try:
        for k in FILES:
            if old[k]==desired[k]:continue
            with tempfile.NamedTemporaryFile(dir=src.parent,delete=False) as f:
                staged[k]=Path(f.name)
                f.write(desired[k])
                f.flush()
                os.fsync(f.fileno())
            require(read(staged[k])==desired[k],'staging failed')
        for k,p in staged.items():
            require(read(src/k)==old[k],'target changed')
            os.replace(p,src/k)
            changed.append(k)
        require(all(read(src/k)==desired[k] for k in FILES),'post-write verification failed')
    except Exception:
        for k in reversed(changed):
            if read(src/k)!=desired[k]:continue
            with tempfile.NamedTemporaryFile(dir=src.parent,delete=False) as f:
                f.write(old[k])
                temp=Path(f.name)
            os.replace(temp,src/k)
        raise
    finally:
        for p in staged.values():p.unlink(missing_ok=True)
    print(json.dumps({'verified':changed,'build':version({k:sha(desired[k]) for k in FILES})}))
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=['check','plan','apply','rollback'])
    cli.add_argument('--install',required=True,type=Path)
    cli.add_argument('--backup',type=Path)
    cli.add_argument('--diagnostics',action='store_true',help='Also install supervisor instrumentation for next service startup')
    try:install(cli.parse_args())
    except (OSError,KeyError,ValueError) as e:sys.exit(str(e))
