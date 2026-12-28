#!/usr/bin/env python3
"""RTL-to-GDS agent, v0. Stages are gated; fixes come from a fixed list; every
attempt runs in its own folder, so a bad attempt never touches an earlier one.
Optional model: set LLM_CMD to a command that reads a prompt on stdin and prints
one action name. Without it, actions are tried in order (the no-AI baseline)."""
import argparse, json, os, re, shlex, subprocess, sys, time
from pathlib import Path

STAGES = ["synth", "floorplan", "place", "cts", "route", "finish", "drc"]
# The only changes the agent may make. It cannot edit RTL, tests or the clock.
ACTIONS = {
    "bigger_die":      {"DIE_AREA": "0 0 150 150", "CORE_AREA": "10 10 140 140"},
    "lower_density":   {"PLACE_DENSITY": "0.40"},
    "repair_all_tns":  {"TNS_END_PERCENT": "100"},
    "optimise_timing": {"ABC_AREA": "0"},
}

def sh(cmd, log):
    with open(log, "a") as f:
        f.write(f"\n$ {shlex.join(cmd)}\n"); f.flush()
        try:
            return subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=3600).returncode
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            f.write(f"{type(e).__name__}: {e}\n"); return 127

def simulate(design, out):
    log = out / "sim.log"; log.write_text("")
    exe = out / "sim.vvp"
    if sh(["iverilog", "-g2012", "-o", str(exe), str(design/"counter.v"), str(design/"tb.v")], log): return False
    return sh(["vvp", str(exe)], log) == 0 and "TEST PASSED" in log.read_text()

def write_config(design, out, knobs):
    cfg = {"DESIGN_NAME": "counter", "PLATFORM": "sky130hd",
           "VERILOG_FILES": str(design/"counter.v"), "SDC_FILE": str(design/"constraint.sdc"),
           "DIE_AREA": "0 0 100 100", "CORE_AREA": "10 10 90 90", **knobs}
    path = out / "config.mk"
    path.write_text("".join(f"export {k} = {v}\n" for k, v in cfg.items()))
    return path

def metric(out, name):
    for f in out.rglob("*.json"):
        try: data = json.loads(f.read_text())
        except ValueError: continue
        if isinstance(data, dict) and name in data: return float(data[name])
    return None

def check(stage, out):
    """Return None if the gate passes, else the reason. Missing evidence fails."""
    if stage == "route":
        v = metric(out, "detailedroute__route__drc_errors")
        return None if v == 0 else f"routing violations: {v}"
    if stage == "finish":
        for kind in ("setup", "hold"):
            v = metric(out, f"finish__timing__{kind}__ws")
            if v is None or v < 0: return f"{kind} worst slack: {v}"
        if not list(out.rglob("6_final.gds")): return "no GDS file"
    if stage == "drc":
        rpt = list(out.rglob("6_drc_count.rpt"))
        if not rpt or rpt[0].read_text().strip() != "0": return "layout DRC not clean or not run"
    return None

def attempt(flow, design, out, knobs):
    cfg = write_config(design, out, knobs)
    for stage in STAGES:
        log = out / f"{stage}.log"
        code = sh(["make", "-C", str(flow), f"DESIGN_CONFIG={cfg}", f"WORK_HOME={out}", stage], log)
        why = f"make exited with {code}" if code else check(stage, out)
        print(f"  {stage:10} {'FAIL: ' + why if why else 'pass'}", flush=True)
        if why: return stage, why, log.read_text(errors="replace")[-3000:]
    return None

def choose(untried, stage, why, tail):
    llm = os.environ.get("LLM_CMD")
    if not llm: return untried[0], "fixed order"
    prompt = (f"Stage {stage} failed: {why}\nLog tail:\n{tail}\n"
              f"Allowed actions: {', '.join(untried)}\nReply with: ACTION - one line cause.")
    try:
        reply = subprocess.run(shlex.split(llm), input=prompt, capture_output=True, text=True, timeout=300).stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        reply = str(e)
    for a in untried:
        if re.match(rf"\W*{a}\b", reply): return a, reply
    return untried[0], f"model reply unusable, used fixed order: {reply[:200]}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flow", default="/OpenROAD-flow-scripts/flow")
    ap.add_argument("--design", default=str(Path(__file__).parent / "counter"))
    ap.add_argument("--max-tries", type=int, default=4)
    a = ap.parse_args()
    design = Path(a.design).resolve()
    run = Path("runs").resolve() / time.strftime("%Y%m%d-%H%M%S"); run.mkdir(parents=True)
    print("simulation", flush=True)
    if not simulate(design, run):
        sys.exit(f"STOP: simulation failed or did not run. See {run/'sim.log'}")
    print("  pass")
    knobs, untried, history = {}, list(ACTIONS), []
    for n in range(1, a.max_tries + 1):
        out = run / f"try{n}"; out.mkdir()
        print(f"try {n}: {knobs or 'default settings'}", flush=True)
        fail = attempt(Path(a.flow), design, out, knobs)
        history.append({"try": n, "knobs": dict(knobs), "failed": fail[:2] if fail else None})
        (run / "history.json").write_text(json.dumps(history, indent=2))
        if not fail:
            print(f"DONE: GDS is under {out}"); return
        if not untried: break
        action, reason = choose(untried, *fail)
        untried.remove(action); knobs.update(ACTIONS[action])
        history[-1].update(next_action=action, reason=reason)
        (run / "history.json").write_text(json.dumps(history, indent=2))
        print(f"  next: {action} ({reason[:100]})")
    sys.exit(f"STOP: no passing run. See {run/'history.json'}")

if __name__ == "__main__":
    main()
