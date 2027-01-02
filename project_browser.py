"""Owner-authorized, reversible project-only fix. No tool grants or global edits."""
import argparse
import json
import os
from pathlib import Path
import sys
import uuid

from desktop_check import BROWSER, PREFIX, match, settings
from setup import report_location, verify, project_path, private_backup, read, safe, write_new, require

DISABLED = PREFIX + 'DISABLED'


def change(home, local, project, restore=None):
    file, data = match(home, project)
    require(len(data['projectResources']['resources']) == 1, 'SHARED_MULTI_FOLDER_PROJECT')
    current = read(file)
    require(json.loads(current) == data, 'PROJECT_CHANGED')
    original = data.get('settings', {})
    require(isinstance(original, dict), 'UNSUPPORTED_PROJECT_SETTINGS')
    config = home/'.gemini/config/config.json'
    global_before = read(config)
    global_data = json.loads(global_before)
    if restore:
        safe(restore, True)
        require(restore.parent == local and restore.name.startswith('bridge-backup-'), 'INVALID_BACKUP')
        before, after = read(restore/'project.original'), read(restore/'project.updated')
        require(current == after, 'PROJECT_CHANGED_SINCE_FIX: preserve later changes')
        expected = json.loads(before)
        require(BROWSER not in expected.get('settings', {}), 'UNEXPECTED_BACKUP')
        expected.setdefault('settings', {})[BROWSER] = DISABLED
        require(expected == data, 'BACKUP_SCOPE_MISMATCH')
        target = before
    else:
        if original.get(BROWSER) == DISABLED:
            settings(global_data, data)
            print('Already disabled in this project. No write.')
            return
        require(BROWSER not in original and BROWSER not in global_data['userSettings'],
                'EXISTING_BROWSER_POLICY: no override')
        data.setdefault('settings', {})[BROWSER] = DISABLED
        settings(global_data, data)
        target = (json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode()
    backup = private_backup(local)
    report_location('Backup', backup)
    write_new(backup/'project.original', current)
    write_new(backup/'project.updated', target)
    tmp = file.with_suffix('.tmp-' + uuid.uuid4().hex)
    write_new(tmp, target)
    try:
        require(match(home, project)[0] == file and read(config) == global_before and read(file) == current,
                'PROJECT_OR_SETTINGS_CHANGED')
        os.replace(tmp, file)
    finally:
        if tmp.exists() and read(tmp) == target:
            tmp.unlink()
    require(read(file) == target, 'READBACK_FAILED: inspect backup before retry')
    print('Project browser setting restored.' if restore else 'Project browser JS disabled. Verify native sender.')


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--project', type=Path, required=True)
    group = args.add_mutually_exclusive_group(required=True)
    group.add_argument('--disable', action='store_true')
    group.add_argument('--restore', type=Path)
    a = args.parse_args()
    try:
        verify()
        home = Path.home()
        change(home, Path(os.environ['LOCALAPPDATA']), project_path(a.project, home), a.restore)
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as exc:
        sys.exit(str(exc) if type(exc) is ValueError else type(exc).__name__)
