"""Interactive WRDS download using the unchanged Wee Kiat data acquisition code.

Run locally in PowerShell; enter credentials only at the WRDS terminal prompts.
No passwords or API keys are written by this wrapper or sent to chat.
"""
from pathlib import Path
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    env=os.environ.copy()
    env['PYTHONPATH']=str(ROOT/'src')
    env.setdefault('OPENBLAS_NUM_THREADS','1')
    env.setdefault('OMP_NUM_THREADS','1')
    result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'scripts/00_download.py'),'pull'],
                           cwd=ROOT,env=env)
    if result.returncode:
        return result.returncode
    return subprocess.run([sys.executable,'-X','utf8',str(ROOT/'extensions/run.py'),'--all'],
                          cwd=ROOT,env=env).returncode


if __name__=='__main__':
    raise SystemExit(main())
