"""Where submitted C programs are compiled and run.

Locally the server runs GCC itself (backend/execution.py). On Vercel the server has no
compiler, and running untrusted code inside the web server would be unsafe, so each
evaluation gets its own throwaway Vercel Sandbox (a separate micro-VM, no network) that
runs the same execution.py there and is destroyed afterwards.

    CODELENS_EXECUTOR=sandbox   force the sandbox (default on Vercel)
    CODELENS_EXECUTOR=local     force local GCC
    CODELENS_SANDBOX_SNAPSHOT   optional snapshot id of a sandbox that already has GCC
                                installed (see docs/vercel_deployment.md); without it
                                the default image is used and GCC is installed if missing
"""
import json
import os

from backend import execution

HERE = os.path.dirname(os.path.abspath(__file__))
SANDBOX_TIMEOUT_S = 240      # whole sandbox session (compile + every test), well under the function limit


def mode():
    m = os.environ.get("CODELENS_EXECUTOR", "").lower()
    if m in ("local", "sandbox"):
        return m
    return "sandbox" if os.environ.get("VERCEL") else "local"


def gcc_version():
    if mode() == "sandbox":
        return "GCC in Vercel Sandbox"
    return execution.gcc_version()


def evaluate(code, tests, timeout=2.0):
    if mode() == "sandbox":
        return evaluate_in_sandbox(code, tests, timeout)
    return execution.evaluate(code, tests, timeout)


# The program run inside the sandbox: execution.py itself plus a few lines that read the job
# from stdin and print the result as JSON on the last line.
_MAIN = '''
if __name__ == "__main__":
    import json as _json, sys as _sys
    _job = _json.load(_sys.stdin)
    print("@@RESULT@@" + _json.dumps(evaluate(_job["code"], _job["tests"], _job["timeout"])))
'''
_ENSURE_GCC = "command -v gcc >/dev/null 2>&1 || (apt-get update -qq && apt-get install -y -qq gcc libc6-dev >/dev/null 2>&1)"


def _runner_source():
    with open(os.path.join(HERE, "execution.py"), encoding="utf-8") as f:
        return f.read() + _MAIN


def evaluate_in_sandbox(code, tests, timeout=2.0):
    from vercel.sandbox.sync import NetworkPolicy, SnapshotSource, create_sandbox   # only needed on Vercel

    tests = [{"test_id": t["test_id"], "input_data": t["input_data"], "expected_output": t["expected_output"]} for t in tests]
    job = json.dumps({"code": code, "tests": tests, "timeout": timeout}).encode("utf-8")
    snapshot = os.environ.get("CODELENS_SANDBOX_SNAPSHOT")
    options = {"execution_time_limit": SANDBOX_TIMEOUT_S, "persistent": False}
    if snapshot:   # GCC already installed: no network at all
        options.update(source=SnapshotSource(snapshot_id=snapshot), network_policy=NetworkPolicy.deny_all())
    with create_sandbox(**options) as sbx:
        if not snapshot:
            sbx.run_command("bash", ["-c", _ENSURE_GCC], sudo=True, capture_output=True)
            # GCC is installed; cut the network before the student's program runs.
            sbx.session().update_network_policy(NetworkPolicy.deny_all())
        done = sbx.run_command("python3", ["-c", _runner_source()], input=job, capture_output=True)
    out = (done.stdout or b"").decode("utf-8", "replace")
    for line in reversed(out.splitlines()):
        if line.startswith("@@RESULT@@"):
            return json.loads(line[len("@@RESULT@@"):])
    err = (done.stderr or b"").decode("utf-8", "replace")[-1500:]
    raise RuntimeError("The sandbox did not return a result (exit code %s): %s" % (done.returncode, err))
