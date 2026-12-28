"""Tests the agent's gate and retry logic with fake tools. Does NOT run a chip flow."""
import os, subprocess, sys, tempfile
from pathlib import Path
here = Path(__file__).parent.resolve()

def run(mode):
    d = Path(tempfile.mkdtemp())
    (d/"iverilog").write_text("#!/bin/sh\nexit 0\n")
    (d/"vvp").write_text("#!/bin/sh\necho TEST PASSED\n")
    (d/"make").write_text(f"""#!{sys.executable}
import sys, pathlib
a = dict(x.split('=',1) for x in sys.argv if '=' in x); out = pathlib.Path(a['WORK_HOME']); s = sys.argv[-1]
cfg = pathlib.Path(a['DESIGN_CONFIG']).read_text()
if s == 'route':
    bad = {mode!r} == 'never' or ({mode!r} == 'retry' and '150' not in cfg)
    (out/'5.json').write_text('{{"detailedroute__route__drc_errors": %d}}' % (3 if bad else 0))
if s == 'finish':
    (out/'6.json').write_text('{{"finish__timing__setup__ws": 1.0, "finish__timing__hold__ws": 0.1}}')
    (out/'6_final.gds').write_text('x')
if s == 'drc': (out/'6_drc_count.rpt').write_text('0\\n')
""")
    for f in d.iterdir(): f.chmod(0o755)
    env = {**os.environ, "PATH": f"{d}:{os.environ['PATH']}"}; env.pop("LLM_CMD", None)
    return subprocess.run([sys.executable, str(here/"agent.py")], cwd=d, env=env, capture_output=True, text=True)

clean, retry, never = run("clean"), run("retry"), run("never")
assert clean.returncode == 0 and "try 2" not in clean.stdout, clean.stdout
assert retry.returncode == 0 and "try 2" in retry.stdout, retry.stdout
assert never.returncode != 0 and "DONE" not in never.stdout, never.stdout
print("3/3 logic tests passed (fake tools)")
