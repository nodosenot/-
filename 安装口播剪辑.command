#!/bin/zsh
set -eu
cd "${0:A:h}"
/usr/bin/python3 -B - <<'PY'
from datetime import datetime
from pathlib import Path
import shutil, tempfile
src = Path.cwd()/'spoken-edit'
parent = Path.home()/'.agents'/'skills'
live = parent/'spoken-edit'
if not all((src/p).is_file() for p in ('SKILL.md','scripts/studio.py','scripts/exchange.py','assets/desk.js','references/exchange.md')):
    raise SystemExit('请将安装程序和完整的 spoken-edit 目录放在一起。')
if live.is_symlink() or (live.exists() and (not (live/'SKILL.md').is_file() or 'name: spoken-edit' not in (live/'SKILL.md').read_text().splitlines())):
    raise SystemExit('检测到符号链接或无法识别的已有安装，已保持原状。')
parent.mkdir(exist_ok=True,parents=True)
with tempfile.TemporaryDirectory(dir=parent) as temp:
    staged=Path(temp)/'spoken-edit'
    shutil.copytree(src,staged,ignore=shutil.ignore_patterns('.git','__pycache__','.DS_Store','*.pyc'))
    for path in staged.rglob('*.py'):
        compile(path.read_bytes(),str(path),'exec')
    backup=None
    if live.exists():
        backup=parent.parent/'skill-backups'/('spoken-edit-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        backup.parent.mkdir(parents=True,exist_ok=True)
        live.rename(backup)
        print('旧版备份',backup)
    try:
        staged.rename(live)
    except BaseException:
        if backup and not live.exists():
            backup.rename(live)
        raise
print('已安装口播剪辑 1.1',live)
PY
