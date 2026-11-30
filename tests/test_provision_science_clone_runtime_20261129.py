"""Offline provisioning boundaries, #220/#228/#206, 2026-11-29 UTC.

The explicit legacy selector is only for retained pre-fix negative controls.
Normal collection always tests the successor. No actual reviewer or provider.
"""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parents[1]
LEGACY = os.environ.get("EDGEMECH_PROVISIONING_REGRESSION_LEGACY") == "1"


def load_script(name):
    source = ROOT / "scripts/adhoc" / name
    # Opt-in retained negative control only; normal tests always use the current helper.
    prefix = os.environ.get("EDGEMECH_PROVISIONING_REVIEW_PREFIX_SOURCE")
    if name == "provision_science_clone_runtime_20261129.py" and prefix:
        source = Path(prefix)
        expected = "ae564945b4a99134c4f31c1ae77932bd4a767120a85710c4d55287301d1f473e"
        if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise ValueError("Retained pre-fix helper hash differs")
    spec = importlib.util.spec_from_file_location(
        name.removesuffix(".py"), source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# TASK50-EXECUTABLE-SOURCE-MEMBERSHIP-001 and COORD-PROVISION-READBACK-BOUND-003.
# These behavioral regressions also run unchanged against the retained pre-fix helper.
@pytest.mark.parametrize("scope", ["scripts", "src"])
@pytest.mark.parametrize("name", ["extensionless-tool", "tool.unrecognized"])
@pytest.mark.parametrize("phase", ["before_reservation", "after_checkout"])
def test_review_regression_executable_mode_membership(case, monkeypatch, scope, name, phase):
    def contaminate(root):
        path = root / scope / ".temp" / name
        fixture_file(path, b"#!/bin/sh\nexit 0\n")
        path.chmod(0o700)

    if phase == "before_reservation":
        contaminate(case.source)
    else:
        run = case.h.run_step

        def changed(plan, step, **kwargs):
            result = run(plan, step, **kwargs)
            if step["name"] == "checkout":
                contaminate(case.destination)
            return result

        monkeypatch.setattr(case.h, "run_step", changed)
    with pytest.raises(ValueError, match="Protected source membership"):
        case.h.apply(case.args)
    if phase == "before_reservation":
        assert not case.destination.exists() and not case.attempt.exists()
        assert case.controls["leases"] == 0 and case.controls["steps"] == []
    else:
        assert case.controls["steps"] == ["clone", "fetch", "checkout"]
        assert not (case.destination / ".venv").exists()
        assert not case.controls["held"]
        assert (case.attempt / "failure.json").is_file()


@pytest.mark.parametrize("scope", ["scripts", "src"])
@pytest.mark.parametrize("name", ["extensionless-tool", "tool.unrecognized"])
def test_review_regression_tracked_executable_positive_control(case, scope, name):
    path = case.source / scope / name
    fixture_file(path, b"#!/bin/sh\nexit 0\n")
    path.chmod(0o755)
    fixture_git(case.source, "add", str(path.relative_to(case.source)))
    fixture_git(case.source, "-c", "user.name=Fixture", "-c",
                "user.email=fixture@example.invalid", "commit", "-qm", "Tracked executable")
    case.data["revision"] = fixture_git(case.source, "rev-parse", "HEAD")
    case.data["tree"] = fixture_git(case.source, "rev-parse", "HEAD^{tree}")
    update_request(case)
    plan = case.h.prepare(case.args)
    entry = plan["files"][str(path.relative_to(case.source))]
    assert entry["git_mode"] == "100755" and entry["sha256"] == sha(path)
    assert not case.destination.exists() and not case.attempt.exists()


def test_review_regression_growing_stream_is_not_chased(behavior, monkeypatch):
    from contextlib import contextmanager

    _, h, _, tmp_path = behavior
    path = tmp_path / "growing-stream"
    path.write_bytes(b"seed")
    real_handle = h.files._read_handle
    calls = []

    @contextmanager
    def growing_handle(target):
        with real_handle(target) as stream:
            class Growing:
                def fileno(self):
                    return stream.fileno()

                def read(self, size=-1):
                    calls.append(size)
                    # Bound this negative control even if pre-fix code follows growth forever.
                    assert len(calls) <= 3, "readback chased an ever-growing stream"
                    with path.open("ab") as writer:
                        writer.write(b"more")
                    return stream.read(size)

            yield Growing()

    monkeypatch.setattr(h.files, "_read_handle", growing_handle)
    with pytest.raises(ValueError, match="Stream (changed|grew)|Census input changed while reading"):
        h.stream_pin(path)
    assert len(calls) <= 1
    assert path.read_bytes() == b"seedmore"  # Retained; no truncation/cleanup.


def test_review_regression_stream_readback_has_its_own_deadline(behavior, monkeypatch):
    _, h, _, tmp_path = behavior
    path = tmp_path / "stream"
    path.write_bytes(b"seed")
    ticks = []

    def clock():
        ticks.append(None)
        return 0 if len(ticks) == 1 else 31

    monkeypatch.setattr(h.time, "monotonic", clock)
    with pytest.raises(ValueError, match="Stream readback deadline"):
        h.stream_pin(path)
    assert path.read_bytes() == b"seed"


def test_review_regression_oversized_stream_is_retained_without_unbounded_hashing(behavior):
    _, h, _, tmp_path = behavior
    path = tmp_path / "oversized-stream"
    with path.open("wb") as stream:
        stream.truncate(128 * 1024 * 1024 + 1)  # Sparse fixture; never allocate a huge body.
    with pytest.raises(ValueError, match="Stream exceeds bounded size"):
        h.stream_pin(path)
    assert path.stat().st_size == 128 * 1024 * 1024 + 1


@pytest.mark.parametrize("outcome", ["success", "nonzero", "timeout"])
def test_review_regression_unverified_stream_keeps_step_receipt(behavior, monkeypatch, outcome):
    _, h, plan, _ = behavior
    real_pin = h.stream_pin

    def unverified(path):
        if path.name == "stdout":
            raise ValueError("synthetic changing stream")
        return real_pin(path)

    monkeypatch.setattr(h, "stream_pin", unverified)
    monkeypatch.setattr(h, "group_alive", lambda _: False)
    code = {"success": "print('retained')",
            "nonzero": "import sys; print('retained'); sys.exit(7)",
            "timeout": "import time; print('retained', flush=True); time.sleep(20)"}[outcome]
    step = {"name": "readback-failure", "argv": [sys.executable, "-c", code],
            "cwd": plan["destination"], "timeout_seconds": 0.15 if outcome == "timeout" else 3}
    with pytest.raises(RuntimeError):
        h.run_step(plan, step)
    folder = Path(plan["attempt"]) / "steps/readback-failure"
    receipt = json.loads((folder / "receipt.json").read_text())
    assert receipt["stdout"] == {"path": str(folder / "stdout"),
                                 "observation": "unverified", "error_type": "ValueError"}
    assert receipt["stderr"]["sha256"] == sha(folder / "stderr")
    assert receipt["readback_error_types"] == {"stdout": "ValueError"}
    if outcome == "timeout":
        assert receipt["termination"] == "timeout"
        assert receipt["exit_code"] != 0  # Unknown/null remains distinct from successful exit.
    else:
        assert receipt["termination"] == "stream_readback_failed"
        assert receipt["exit_code"] == (0 if outcome == "success" else 7)
    assert b"retained" in (folder / "stdout").read_bytes()



@pytest.fixture
def behavior(tmp_path, monkeypatch):
    legacy = load_script("provision_reviewer_clone_20261117.py") if LEGACY else None
    successor = None if LEGACY else load_script("provision_science_clone_runtime_20261129.py")
    attempt = tmp_path / "attempt"
    attempt.mkdir(mode=0o700)
    for name in ("tmp", "cache", "home", "steps"):
        (attempt / name).mkdir(mode=0o700)
    (attempt / "cache/uv").mkdir(mode=0o700)
    root = tmp_path / "clone"
    root.mkdir(mode=0o700)
    plan = {"destination": str(root), "attempt": str(attempt),
            "tools": {"python": {"path": sys.executable},
                      "git": {"path": "/usr/bin/git"}},
            "timeouts": {"total": 10, "output_bytes": 1024 * 1024}}
    monkeypatch.setenv("TMPDIR", str(attempt / "tmp"))
    monkeypatch.setenv("UV_CACHE_DIR", str(attempt / "cache" / "uv"))
    return legacy, successor, plan, tmp_path


def run_behavior(behavior, code):
    legacy, successor, plan, _ = behavior
    command = [sys.executable, "-B", "-c", code]
    if legacy:
        try:
            out = legacy.run_command(command, Path(plan["destination"]))
        except RuntimeError as error:
            return {"stdout": "", "stderr": str(error)}
        return {"stdout": out, "stderr": ""}
    step = {"name": "synthetic", "argv": command, "cwd": plan["destination"],
            "timeout_seconds": 5}
    try:
        successor.run_step(plan, step)
    except RuntimeError:
        pass
    folder = Path(plan["attempt"]) / "steps" / "synthetic"
    return {name: (folder / name).read_text() for name in ("stdout", "stderr")}


def test_regression_durable_cache_reaches_child(behavior):
    legacy, successor, plan, _ = behavior
    observed = legacy.environment(Path(plan["destination"])) if legacy else (
        successor.child_environment(plan))
    assert observed.get("UV_CACHE_DIR") == str(Path(plan["attempt"]) / "cache" / "uv")


def test_regression_successful_stderr_is_retained(behavior):
    observed = run_behavior(
        behavior, "import sys; print('retained stdout'); print('retained stderr', file=sys.stderr)")
    assert "retained stdout" in observed["stdout"]
    assert "retained stderr" in observed["stderr"]


def test_regression_complete_failed_stream_is_retained(behavior):
    observed = run_behavior(
        behavior, "import sys; print('failure stdout'); "
        "sys.stderr.write('BEGIN-FAILURE\\n' + 'x' * 9000 + '\\nEND-FAILURE\\n'); sys.exit(7)")
    assert "BEGIN-FAILURE" in observed["stderr"]
    assert "END-FAILURE" in observed["stderr"]
    assert "failure stdout" in observed["stdout"]


def test_regression_expected_tool_hash_is_enforced(behavior):
    legacy, successor, plan, tmp_path = behavior
    executable = Path(sys.executable).resolve()
    expected = {"path": str(executable), "resolved": str(executable), "sha256": "0" * 64}
    with pytest.raises(ValueError, match="hash"):
        if legacy:
            legacy.plan(SimpleNamespace(
                destination=tmp_path / "fresh", revision="a" * 40,
                uv=executable, python=executable, expected_python_sha256=expected["sha256"]))
        else:
            successor.executable(expected)



def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pin_tool(path):
    path = Path(path).absolute()
    return {"path": str(path), "resolved": str(path.resolve()), "sha256": sha(path)}


@pytest.mark.parametrize("wrong_hash", [False, True])
def test_tool_size_regression_large_native_executable(tmp_path, wrong_hash):
    """A real-sized sparse stand-in is streamed, never executed or read at once."""
    h = load_script("provision_science_clone_runtime_20261129.py")
    path = tmp_path / "large-native-tool"
    with path.open("wb") as stream:
        stream.truncate(272 * 1024 * 1024)
    path.chmod(0o700)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for raw in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(raw)
    binding = {"path": str(path), "resolved": str(path.resolve()),
               "sha256": "0" * 64 if wrong_hash else digest.hexdigest()}
    if wrong_hash:
        with pytest.raises(ValueError, match="Tool hash differs"):
            h.executable(binding)
    else:
        assert h.executable(binding) == binding
    assert path.stat().st_size == 272 * 1024 * 1024


def test_tool_size_regression_oversize_refused_before_read(tmp_path, monkeypatch):
    h = load_script("provision_science_clone_runtime_20261129.py")
    path = tmp_path / "oversize-tool"
    with path.open("wb") as stream:
        stream.truncate(512 * 1024 * 1024 + 1)
    path.chmod(0o700)

    def forbidden_read(*args):
        pytest.fail("Oversize tool must be refused before opening its content")

    monkeypatch.setattr(h.files, "_read_handle", forbidden_read)
    with pytest.raises(ValueError, match="Tool exceeds bounded size"):
        h.executable({"path": str(path), "resolved": str(path.resolve()), "sha256": "0" * 64})
    assert path.stat().st_size == 512 * 1024 * 1024 + 1


def fixture_git(root, *args):
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-C", str(root), *args],
        env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"},
        stderr=subprocess.PIPE).decode().strip()


def fixture_file(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_bytes(raw)


def update_request(case):
    raw = (json.dumps(case.data, sort_keys=True) + "\n").encode()
    case.args.request.write_bytes(raw)
    case.args.request_sha256 = hashlib.sha256(raw).hexdigest()


def synthetic_probe(helper, plan):
    env = helper.child_environment(plan)
    safe = {key: env[key] for key in ("PATH", "PYTHONPATH", "VIRTUAL_ENV")}
    safe["PYTHONPATH"] = "<WORKDIR>/src"
    root = Path(plan["destination"])
    runtime = {
        "git_head": plan["revision"], "helper_sha256": plan["launcher_sha256"],
        "codex_path": plan["tools"]["codex"]["path"],
        "codex_sha256": plan["tools"]["codex"]["sha256"], "host": helper.socket.gethostname(),
        "python_executable": str(root / ".venv/bin/python"), "python_prefix": str(root / ".venv"),
        "python_version": sys.version, "python_sha256": plan["tools"]["python"]["sha256"],
        "lock_sha256": plan["files"]["uv.lock"]["sha256"],
        "distributions_sha256": "d" * 64,
        "environment_sha256": hashlib.sha256(json.dumps(safe, sort_keys=True).encode()).hexdigest(),
        "repository_identity": "CultureBotAI/EdgeMech", "repository_origin": helper.ORIGIN}
    environment = {
        "host": runtime["host"], "python_executable": runtime["python_executable"],
        "python_prefix": runtime["python_prefix"], "python_version": sys.version.split()[0],
        "python_base_executable": plan["tools"]["python"]["resolved"],
        "lock_sha256": runtime["lock_sha256"],
        "contracts": {"verified": True, "claw_commit": plan["contract_commit"],
                      "files": plan["contract_files"]}}
    return {"schema": helper.RESULT, "scope": "setup_measurement_only_not_scientific_readiness",
            "runtime": runtime, "environment": environment, "scientific_authorization": False,
            "authorizes_reviewer_launch": False, "production_coverage": 0}


@pytest.fixture
def case(tmp_path, monkeypatch):
    import shutil
    from contextlib import contextmanager

    h = load_script("provision_science_clone_runtime_20261129.py")
    owner = tmp_path / "owner"
    owner.mkdir(mode=0o700)
    fixture_file(owner / ".gitignore", b".temp/\n")
    fixture_file(owner / "owner.txt", b"original owner\n")
    fixture_git(owner, "init", "-q")
    fixture_git(owner, "add", ".")
    fixture_git(owner, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "-qm", "Synthetic owner")
    fixture_git(owner, "remote", "add", "origin", h.ORIGIN)
    private = owner / ".temp"
    private.mkdir(mode=0o700)
    source = private / "source"
    source.mkdir(mode=0o700)
    keys = h.runtime_keys((ROOT / h.LAUNCHER).read_bytes())
    tracked = {
        ".gitignore": b".temp/\n.venv/\n__pycache__/\n",
        h.PROBE: b"# synthetic maintained probe source\n",
        h.LAUNCHER: ("RUNTIME_KEYS = " + repr(tuple(keys)) + "\n").encode(),
        "src/edgemech/__init__.py": b"# synthetic package\n",
        "src/edgemech/contract-pins.json": json.dumps({
            "commit": "a" * 40, "packages": {"fixture": {"contract.py": "b" * 64}}}).encode(),
        "pyproject.toml": b"[project]\nname='synthetic'\nversion='0.0.0'\n",
        "uv.lock": b"version = 1\n",
        "reviews/structured/example/review.yaml": b"synthetic: true\n",
        "reviews/structured/example/review.md": b"Synthetic canonical pair\n"}
    for name, raw in tracked.items():
        fixture_file(source / name, raw)
    fixture_git(source, "init", "-q")
    fixture_git(source, "add", ".")
    fixture_git(source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "-qm", "Synthetic frozen source")
    fixture_git(source, "remote", "add", "origin", h.ORIGIN)
    tools = {"git": pin_tool(shutil.which("git")), "python": pin_tool(sys.executable)}
    for key in ("uv", "codex"):
        path = tmp_path / key
        path.write_text("#!/bin/sh\nexit 91\n")
        path.chmod(0o700)
        tools[key] = pin_tool(path)
    claw = private / "claw"
    claw.mkdir(mode=0o700)
    workspace = claw / "workspace"
    workspace.mkdir(mode=0o700)
    configuration = {"claw": str(claw), "workspace": str(workspace), "canonical_head": "c" * 40}
    monkeypatch.setattr(h, "configured", lambda _: dict(configuration))
    args = SimpleNamespace(owned_root=owner, claw=claw, request=private / "request.json",
                           request_sha256=None)
    data = {
        "schema": h.SCHEMA, "owner": h.owner_state(owner, tools["git"]["path"]),
        "source": ".temp/source", "destination": ".temp/clone", "attempt": ".temp/attempt",
        "revision": fixture_git(source, "rev-parse", "HEAD"),
        "tree": fixture_git(source, "rev-parse", "HEAD^{tree}"),
        "tools": tools, "timeouts": {"metadata": 30, "network": 30, "install": 30,
                                   "probe": 30, "total": 120, "output_bytes": 1024 * 1024},
        "producer_sha256": sha(h.HELPER), "transport_sha256": sha(h.TRANSPORT),
        "probe_sha256": sha(source / h.PROBE), "launcher_sha256": sha(source / h.LAUNCHER)}
    controls = {"held": False, "leases": 0, "steps": [], "lease_refusal": None,
                "owner_change_on_lease": None, "install_failure": False,
                "bad_probe": False, "alter_stream": False, "alter_tool": False}
    real_run = h.run_step

    @contextmanager
    def lease(plan):
        controls["leases"] += 1
        if controls["lease_refusal"] == controls["leases"]:
            raise RuntimeError("synthetic lease refusal")
        controls["held"] = True
        try:
            if controls["owner_change_on_lease"] == controls["leases"]:
                (owner / "owner.txt").write_text("concurrent owner state")
            yield
        finally:
            controls["held"] = False

    def run(plan, step, *, deadline=None):
        name = step["name"]
        controls["steps"].append(name)
        assert controls["held"] is (name == "checkout"), "lease spans network/install/probe"
        actual = dict(step)
        root = Path(plan["destination"])
        if name == "clone":
            actual["argv"] = [tools["git"]["path"], "clone", "--no-checkout", "--no-hardlinks",
                              str(source), str(root)]
        elif name == "fetch":
            actual["argv"] = [tools["git"]["path"], "-C", str(root), "fetch", "--no-tags",
                              str(source), plan["revision"]]
        elif name == "sync":
            actual["argv"] = [sys.executable, "-B", "-c",
                              "import os,sys; from pathlib import Path; "
                              "p=Path(sys.argv[1]); (p/'bin').mkdir(parents=True); "
                              "os.symlink(sys.argv[2],p/'bin/python'); "
                              "(p/'retained-partial-install').write_text('synthetic'); "
                              "print('synthetic sync stdout'); print('synthetic sync stderr',"
                              "file=sys.stderr); sys.exit(int(sys.argv[3]))",
                              str(root / ".venv"), tools["python"]["resolved"],
                              "7" if controls["install_failure"] else "0"]
        elif name == "pip-check":
            actual["argv"] = [sys.executable, "-B", "-c", "print('synthetic pip check')"]
        elif name == "probe":
            probe = synthetic_probe(h, plan)
            if controls["bad_probe"]:
                probe["runtime"]["git_head"] = "0" * 40
            actual["argv"] = [sys.executable, "-B", "-c", "import sys; print(sys.argv[1])",
                              json.dumps(probe)]
        result = real_run(plan, actual, deadline=deadline)
        if name == "clone":
            fixture_git(root, "remote", "set-url", "origin", h.ORIGIN)
            if controls["alter_tool"]:
                uv = Path(tools["uv"]["path"])
                uv.write_text("#!/bin/sh\nexit 92\n")
        if name == "probe" and controls["alter_stream"]:
            path = Path(plan["attempt"]) / "steps/checkout/stdout"
            path.chmod(0o600)
            path.write_text("later changed stream")
        return result

    monkeypatch.setattr(h, "metadata_lease", lease)
    monkeypatch.setattr(h, "run_step", run)
    value = SimpleNamespace(h=h, args=args, data=data, owner=owner, source=source,
                            destination=private / "clone", attempt=private / "attempt",
                            controls=controls, real_run=real_run, configuration=configuration)
    update_request(value)
    return value


def test_plan_is_read_only_and_binds_complete_native_contract(case):
    plan = case.h.prepare(case.args)
    assert not case.destination.exists() and not case.attempt.exists()
    assert case.controls["steps"] == [] and case.controls["leases"] == 0
    assert len(plan["runtime_keys"]) == 14
    assert len(plan["commands"]) == 6
    assert all(step["timeout_seconds"] > 0 for step in plan["commands"])
    assert not plan["scientific_authorization"] and not plan["authorizes_reviewer_launch"]
    assert plan["environment"]["UV_CACHE_DIR"] == str(case.attempt / "cache/uv")
    assert "--cache-dir" in plan["commands"][3]["argv"]


def test_complete_synthetic_setup_preserves_canonical_and_private_evidence(case):
    result = case.h.apply(case.args)
    assert result["status"] == "setup_measured_not_scientific_ready"
    assert len(result["steps"]) == 6 and len(result["probe"]["runtime"]) == 14
    assert case.controls["leases"] == 2 and not case.controls["held"]
    assert not result["scientific_authorization"] and result["production_coverage"] == 0
    assert not result["authorizes_reviewer_launch"]
    for name in ("review.yaml", "review.md"):
        relative = Path("reviews/structured/example") / name
        assert (case.source / relative).read_bytes() == (case.destination / relative).read_bytes()
    for step in case.controls["steps"]:
        folder = case.attempt / "steps" / step
        receipt = json.loads((folder / "receipt.json").read_text())
        assert receipt["exit_code"] == 0
        for stream in ("stdout", "stderr"):
            assert sha(folder / stream) == receipt[stream]["sha256"]
            assert (folder / stream).stat().st_mode & 0o777 == 0o400
    assert "synthetic sync stderr" in (case.attempt / "steps/sync/stderr").read_text()
    before = (case.attempt / "completion.json").read_bytes()
    with pytest.raises(ValueError, match="Occupied"):
        case.h.apply(case.args)
    assert (case.attempt / "completion.json").read_bytes() == before


@pytest.mark.parametrize("which", [1, 2])
def test_lease_refusal_stops_the_downstream_mutation(case, which):
    case.controls["lease_refusal"] = which
    with pytest.raises(RuntimeError, match="lease refusal"):
        case.h.apply(case.args)
    assert not case.controls["held"]
    if which == 1:
        assert not case.attempt.exists() and not case.destination.exists()
        assert case.controls["steps"] == []
    else:
        assert case.controls["steps"] == ["clone", "fetch"]
        assert (case.attempt / "failure.json").exists()
        assert not (case.destination / ".venv").exists()


@pytest.mark.parametrize("which", [1, 2])
def test_owner_change_inside_lease_stops_the_mutation(case, which):
    case.controls["owner_change_on_lease"] = which
    with pytest.raises(ValueError, match="Owner state"):
        case.h.apply(case.args)
    assert not case.controls["held"]
    assert "sync" not in case.controls["steps"]
    if which == 1:
        assert not case.attempt.exists() and not case.destination.exists()
    else:
        assert case.controls["steps"] == ["clone", "fetch"]


def test_failed_install_retains_steps_and_releases_context(case):
    case.controls["install_failure"] = True
    with pytest.raises(RuntimeError, match="sync"):
        case.h.apply(case.args)
    assert not case.controls["held"]
    assert (case.destination / ".venv/retained-partial-install").read_text() == "synthetic"
    folder = case.attempt / "steps/sync"
    receipt = json.loads((folder / "receipt.json").read_text())
    assert receipt["exit_code"] == 7
    assert "sync stdout" in (folder / "stdout").read_text()
    assert "sync stderr" in (folder / "stderr").read_text()
    original = (case.attempt / "failure.json").read_bytes()
    with pytest.raises(ValueError, match="Occupied"):
        case.h.apply(case.args)
    assert (case.attempt / "failure.json").read_bytes() == original


@pytest.mark.parametrize("field", ["revision", "tree", "producer_sha256", "transport_sha256",
                                   "probe_sha256", "launcher_sha256"])
def test_wrong_source_or_producer_pin_refuses_before_mutation(case, field):
    case.data[field] = "0" * len(case.data[field])
    update_request(case)
    with pytest.raises(ValueError):
        case.h.apply(case.args)
    assert not case.destination.exists() and not case.attempt.exists()


@pytest.mark.parametrize("kind", ["source_edit", "canonical_edit", "hidden_index",
                                  "ignored_execution", "ignored_canonical", "source_symlink",
                                  "source_fifo", "wrong_origin"])
def test_checkout_protection_is_ignored_inclusive(case, kind):
    if kind == "source_edit":
        (case.source / "src/edgemech/__init__.py").write_text("changed")
    elif kind == "canonical_edit":
        (case.source / "reviews/structured/example/review.md").write_text("changed")
    elif kind == "hidden_index":
        fixture_git(case.source, "update-index", "--assume-unchanged", "uv.lock")
    elif kind == "ignored_execution":
        fixture_file(case.source / "scripts/.temp/extra.py", b"hidden executable")
    elif kind == "ignored_canonical":
        fixture_file(case.source / "reviews/structured/.temp/extra.txt", b"hidden review")
    elif kind == "source_symlink":
        (case.source / "scripts/.temp").symlink_to(case.owner, target_is_directory=True)
    elif kind == "source_fifo":
        (case.source / "scripts/.temp").mkdir(mode=0o700)
        os.mkfifo(case.source / "scripts/.temp/pipe.py")
    else:
        fixture_git(case.source, "remote", "set-url", "origin", "https://example.invalid/other.git")
    with pytest.raises(ValueError):
        case.h.prepare(case.args)
    assert not case.destination.exists() and not case.attempt.exists()


@pytest.mark.parametrize("field,value", [
    ("source", "../source"), ("destination", "/outside"), ("attempt", ".temp/../escape"),
    ("destination", ".temp/source/nested"), ("attempt", ".temp/clone/nested"),
    ("destination", ".temp/attempt"), ("attempt", ".temp/source"),
    ("destination", "reviews/structured/new")])
def test_paths_cannot_escape_or_overlap(case, field, value):
    case.data[field] = value
    update_request(case)
    with pytest.raises((ValueError, FileNotFoundError)):
        case.h.prepare(case.args)
    assert not case.destination.exists() and not case.attempt.exists()


@pytest.mark.parametrize("location,kind", [
    ("destination", "directory"), ("destination", "symlink"), ("destination", "fifo"),
    ("attempt", "directory"), ("attempt", "symlink"), ("attempt", "fifo")])
def test_occupied_outputs_are_never_reused(case, location, kind):
    path = getattr(case, location)
    if kind == "directory":
        path.mkdir(mode=0o700)
        (path / "retained").write_text("original")
    elif kind == "symlink":
        path.symlink_to(case.owner / "not-created")
    else:
        os.mkfifo(path)
    with pytest.raises(ValueError):
        case.h.apply(case.args)
    assert os.path.lexists(path) and case.controls["steps"] == []


@pytest.mark.parametrize("kind", ["duplicate", "extra_field", "unknown_schema", "wrong_hash",
                                  "request_fifo", "request_symlink"])
def test_request_shape_and_nonregular_input_refuse(case, kind):
    if kind == "duplicate":
        raw = case.args.request.read_bytes().replace(b'"schema":', b'"schema": "duplicate", "schema":')
        case.args.request.write_bytes(raw)
        case.args.request_sha256 = hashlib.sha256(raw).hexdigest()
    elif kind == "extra_field":
        case.data["unexpected"] = {}
        update_request(case)
    elif kind == "unknown_schema":
        case.data["schema"] = "unknown"
        update_request(case)
    elif kind == "wrong_hash":
        case.args.request_sha256 = "0" * 64
    else:
        case.args.request.unlink()
        if kind == "request_fifo":
            os.mkfifo(case.args.request)
        else:
            case.args.request.symlink_to(case.owner / "owner.txt")
    with pytest.raises(ValueError):
        case.h.prepare(case.args)
    assert case.controls["steps"] == [] and not case.attempt.exists()


@pytest.mark.parametrize("tool,field", [
    ("git", "sha256"), ("uv", "sha256"), ("python", "sha256"), ("codex", "sha256"),
    ("git", "resolved"), ("python", "resolved")])
def test_expected_tools_are_enforced_before_mutation(case, tool, field):
    case.data["tools"][tool][field] = "0" * 64 if field == "sha256" else str(case.owner)
    update_request(case)
    with pytest.raises(ValueError):
        case.h.apply(case.args)
    assert not case.attempt.exists() and not case.destination.exists()


def test_tool_change_between_steps_stops_the_next_step(case):
    case.controls["alter_tool"] = True
    with pytest.raises(ValueError, match="Tool hash"):
        case.h.apply(case.args)
    assert case.controls["steps"] == ["clone"]
    assert (case.attempt / "failure.json").exists()



def test_child_environment_is_closed_and_private(behavior, monkeypatch):
    _, h, plan, _ = behavior
    if h is None:
        pytest.skip("successor-only environment boundary")
    monkeypatch.setenv("CBORG_API_KEY", "test-only-secret")
    monkeypatch.setenv("PYTHONHOME", "/outside")
    monkeypatch.setenv("UV_CACHE_DIR", "/outside")
    monkeypatch.setenv("HOME", "/outside")
    observed = h.child_environment(plan)
    assert "CBORG_API_KEY" not in observed and "PYTHONHOME" not in observed
    assert "test-only-secret" not in json.dumps(observed)
    for key in ("TMPDIR", "TMP", "TEMP", "HOME", "XDG_CACHE_HOME", "UV_CACHE_DIR"):
        assert Path(observed[key]).is_relative_to(Path(plan["attempt"]))


@pytest.mark.parametrize("name", ["tmp", "cache/uv", "home", "steps"])
def test_private_child_directories_cannot_be_redirected(behavior, name):
    _, h, plan, tmp_path = behavior
    if h is None:
        pytest.skip("successor-only path boundary")
    path = Path(plan["attempt"]) / name
    path.rmdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "sentinel"
    sentinel.write_text("retained")
    path.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        h.run_step(plan, {"name": "synthetic", "argv": [sys.executable, "-c", "pass"],
                          "cwd": plan["destination"], "timeout_seconds": 1})
    assert sentinel.read_text() == "retained"
    assert not (outside / "synthetic").exists()


def test_timeout_retains_actual_exit_and_streams(behavior):
    _, h, plan, _ = behavior
    if h is None:
        pytest.skip("successor-only deadline boundary")
    step = {"name": "timeout", "argv": [sys.executable, "-u", "-c",
            "import time; print('started'); time.sleep(20)"],
            "cwd": plan["destination"], "timeout_seconds": 0.15}
    with pytest.raises(RuntimeError):
        h.run_step(plan, step)
    folder = Path(plan["attempt"]) / "steps/timeout"
    receipt = json.loads((folder / "receipt.json").read_text())
    assert receipt["termination"] == "timeout" and receipt["exit_code"] != 0
    assert receipt["elapsed_seconds"] < 5
    assert "started" in (folder / "stdout").read_text()


def test_output_limit_retains_complete_emitted_bytes(behavior):
    _, h, plan, _ = behavior
    if h is None:
        pytest.skip("successor-only output boundary")
    plan["timeouts"]["output_bytes"] = 1024
    step = {"name": "output-limit", "argv": [sys.executable, "-c", "print('x' * 8192)"],
            "cwd": plan["destination"], "timeout_seconds": 3}
    with pytest.raises(RuntimeError):
        h.run_step(plan, step)
    folder = Path(plan["attempt"]) / "steps/output-limit"
    receipt = json.loads((folder / "receipt.json").read_text())
    assert receipt["termination"] == "output_limit"
    assert (folder / "stdout").read_bytes() == b"x" * 8192 + b"\n"
    assert receipt["stdout"]["bytes"] == 8193


def test_cancellation_retains_receipt_and_stops_child(behavior, monkeypatch):
    _, h, plan, _ = behavior
    if h is None:
        pytest.skip("successor-only cancellation boundary")

    def cancelled(_):
        raise KeyboardInterrupt("synthetic cancellation")

    monkeypatch.setattr(h.time, "sleep", cancelled)
    step = {"name": "cancel", "argv": [sys.executable, "-c", "import time; time.sleep(20)"],
            "cwd": plan["destination"], "timeout_seconds": 3}
    with pytest.raises(KeyboardInterrupt):
        h.run_step(plan, step)
    receipt = json.loads((Path(plan["attempt"]) / "steps/cancel/receipt.json").read_text())
    assert receipt["termination"] == "cancelled"
    assert receipt["error_type"] == "KeyboardInterrupt"
    assert receipt["exit_code"] is not None
    with pytest.raises(ProcessLookupError):
        os.kill(receipt["pid"], 0)


def test_descendant_cannot_outlive_successful_parent(behavior):
    _, h, plan, _ = behavior
    if h is None:
        pytest.skip("successor-only process-group boundary")
    step = {"name": "descendant", "argv": [sys.executable, "-c",
            "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
            "'import time; time.sleep(20)']); print('parent finished')"],
            "cwd": plan["destination"], "timeout_seconds": 3}
    with pytest.raises(RuntimeError):
        h.run_step(plan, step)
    receipt = json.loads((Path(plan["attempt"]) / "steps/descendant/receipt.json").read_text())
    assert receipt["termination"] in {"descendants_outlived_parent", "process_group_unobservable"}
    if receipt["termination"] == "process_group_unobservable":
        assert receipt["group_observation"] == "permission_denied"
        assert receipt["cleanup_confirmed"] is False
    assert "parent finished" in (Path(plan["attempt"]) / "steps/descendant/stdout").read_text()


def test_unobservable_group_is_never_reported_as_absent(behavior, monkeypatch):
    _, h, plan, _ = behavior
    if h is None:
        pytest.skip("successor-only process-group observation")
    monkeypatch.setattr(h, "group_alive", lambda _: None)
    step = {"name": "unobservable", "argv": [sys.executable, "-c", "print('finished')"],
            "cwd": plan["destination"], "timeout_seconds": 3}
    with pytest.raises(RuntimeError):
        h.run_step(plan, step)
    receipt = json.loads((Path(plan["attempt"]) / "steps/unobservable/receipt.json").read_text())
    assert receipt["exit_code"] == 0  # Measured parent exit, never the unknown group state.
    assert receipt["termination"] == "process_group_unobservable"
    assert receipt["cleanup_confirmed"] is False


def test_unconfirmed_cleanup_stays_explicitly_unknown(behavior, monkeypatch):
    _, h, plan, _ = behavior
    if h is None:
        pytest.skip("successor-only cleanup boundary")
    original_popen, original_stop = h.subprocess.Popen, h.stop_process
    captured = []

    def popen(*args, **kwargs):
        child = original_popen(*args, **kwargs)
        captured.append(child)
        return child

    def cancelled(_):
        raise KeyboardInterrupt("synthetic cancellation")

    def failed_cleanup(_):
        raise OSError("synthetic unconfirmed cleanup")

    monkeypatch.setattr(h.subprocess, "Popen", popen)
    monkeypatch.setattr(h.time, "sleep", cancelled)
    monkeypatch.setattr(h, "stop_process", failed_cleanup)
    step = {"name": "cleanup-unknown", "argv": [sys.executable, "-c",
            "import time; time.sleep(20)"], "cwd": plan["destination"], "timeout_seconds": 3}
    try:
        with pytest.raises(KeyboardInterrupt):
            h.run_step(plan, step)
        receipt = json.loads((Path(plan["attempt"])
                              / "steps/cleanup-unknown/receipt.json").read_text())
        assert receipt["exit_code"] is None and receipt["cleanup_confirmed"] is False
        assert receipt["cleanup_error_type"] == "OSError"
    finally:
        for child in captured:
            original_stop(child)  # Fixture-owned child; do not rewrite its earlier unknown receipt.


@pytest.mark.parametrize("fault", ["before_link", "after_link", "after_readback"])
def test_completion_publication_failure_is_preserved_and_never_retried(case, monkeypatch, fault):
    publish, link, flush = case.h.files.publish, case.h.files.os.link, case.h.files.flush_directory
    control = {"after_link": False}

    def changed_link(source, target, **kwargs):
        if Path(target).name == "completion.json":
            if fault == "before_link":
                raise OSError("synthetic before publication")
            result = link(source, target, **kwargs)
            control["after_link"] = fault == "after_link"
            return result
        return link(source, target, **kwargs)

    def changed_flush(path):
        if control["after_link"]:
            control["after_link"] = False
            raise OSError("synthetic directory flush after link")
        return flush(path)

    def changed_publish(path, value):
        publish(path, value)
        if path.name == "completion.json" and fault == "after_readback":
            raise OSError("synthetic post-readback failure")

    monkeypatch.setattr(case.h.files.os, "link", changed_link)
    monkeypatch.setattr(case.h.files, "flush_directory", changed_flush)
    monkeypatch.setattr(case.h.files, "publish", changed_publish)
    with pytest.raises(OSError, match="synthetic"):
        case.h.apply(case.args)
    complete = case.attempt / "completion.json"
    failure = json.loads((case.attempt / "failure.json").read_text())
    assert failure["completion_marker_may_exist"] is (fault != "before_link")
    assert complete.exists() is (fault != "before_link")
    retained = {path.name: path.read_bytes() for path in case.attempt.iterdir() if path.is_file()}
    with pytest.raises(ValueError, match="Occupied"):
        case.h.apply(case.args)
    assert {path.name: path.read_bytes() for path in case.attempt.iterdir()
            if path.is_file()} == retained


def test_concurrent_attempt_allows_only_one_writer(case, monkeypatch):
    import threading

    entered, release = threading.Event(), threading.Event()
    runner = case.h.run_step
    result = []

    def paused(plan, step, **kwargs):
        if step["name"] == "clone":
            entered.set()
            assert release.wait(5)
        return runner(plan, step, **kwargs)

    def first():
        try:
            result.append(case.h.apply(case.args))
        except BaseException as error:
            result.append(error)

    monkeypatch.setattr(case.h, "run_step", paused)
    thread = threading.Thread(target=first)
    thread.start()
    try:
        assert entered.wait(5)
        original = (case.attempt / "plan.json").read_bytes()
        with pytest.raises(ValueError, match="Occupied"):
            case.h.apply(case.args)
        assert (case.attempt / "plan.json").read_bytes() == original
    finally:
        release.set()
        thread.join(20)
    assert not thread.is_alive()
    assert len(result) == 1 and isinstance(result[0], dict), repr(result)
    assert case.controls["steps"].count("clone") == 1


def test_child_environment_survives_tool_mapping_serialization(case):
    plan = case.h.prepare(case.args)
    plan["tools"] = {key: plan["tools"][key] for key in ("git", "uv", "python", "codex")}
    original = case.h.child_environment(plan)
    persisted = case.h.files.document(case.h.encoded(plan))
    assert list(persisted["tools"]) != list(plan["tools"])
    assert case.h.child_environment(persisted) == original
    persisted["tools"] = dict(reversed(list(persisted["tools"].items())))
    assert case.h.child_environment(persisted) == original


def test_probe_binding_survives_sorted_plan_serialization(case):
    plan = case.h.prepare(case.args)
    plan["tools"] = {key: plan["tools"][key] for key in ("git", "uv", "python", "codex")}
    measured_before_serialization = synthetic_probe(case.h, plan)
    persisted = case.h.files.document(case.h.encoded(plan))
    assert case.h.validate_probe_result(persisted, measured_before_serialization) == (
        measured_before_serialization)


def test_serialized_probe_still_rejects_changed_path_digest(case):
    plan = case.h.files.document(case.h.encoded(case.h.prepare(case.args)))
    probe = synthetic_probe(case.h, plan)
    safe = {key: case.h.child_environment(plan)[key]
            for key in ("PATH", "PYTHONPATH", "VIRTUAL_ENV")}
    safe["PYTHONPATH"] = "<WORKDIR>/src"
    safe["PATH"] += os.pathsep + "/unexpected-tool-directory"
    probe["runtime"]["environment_sha256"] = hashlib.sha256(
        json.dumps(safe, sort_keys=True).encode()).hexdigest()
    with pytest.raises(ValueError, match="runtime differs"):
        case.h.validate_probe_result(plan, probe)


@pytest.mark.parametrize("field", [
    "git_head", "helper_sha256", "codex_path", "codex_sha256", "host", "python_executable",
    "python_prefix", "python_version", "python_sha256", "lock_sha256",
    "environment_sha256", "repository_identity", "repository_origin"])
def test_parent_validates_measured_runtime_against_exact_plan(case, field):
    plan = case.h.prepare(case.args)
    probe = synthetic_probe(case.h, plan)
    probe["runtime"][field] = "wrong"
    with pytest.raises(ValueError):
        case.h.validate_probe_result(plan, probe)


@pytest.mark.parametrize("fault", ["extra_key", "missing_key", "nonstring_runtime",
                                   "scientific", "coverage", "contracts", "wrong_base_python"])
def test_probe_envelope_and_classification_are_strict(case, fault):
    plan = case.h.prepare(case.args)
    probe = synthetic_probe(case.h, plan)
    if fault == "extra_key":
        probe["unexpected"] = "prose"
    elif fault == "missing_key":
        probe["runtime"].pop("distributions_sha256")
    elif fault == "nonstring_runtime":
        probe["runtime"]["distributions_sha256"] = {"prose": "not a hash"}
    elif fault == "scientific":
        probe["scientific_authorization"] = True
    elif fault == "coverage":
        probe["production_coverage"] = False
    elif fault == "contracts":
        probe["environment"]["contracts"]["verified"] = False
    else:
        probe["environment"]["python_base_executable"] = str(case.owner)
    with pytest.raises(ValueError):
        case.h.validate_probe_result(plan, probe)


def test_actual_probe_rejects_coordinator_interpreter(case):
    plan = case.h.prepare(case.args)
    path = case.owner / ".temp/probe-plan.json"
    path.write_bytes(case.h.encoded(plan))
    case.destination.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="outside clone venv"):
        case.h.inspect_plan(path, sha(path))


def test_duplicate_probe_plan_keys_refuse_before_import(case):
    plan = case.h.prepare(case.args)
    raw = case.h.encoded(plan).replace(b'"schema":', b'"schema": "duplicate", "schema":')
    path = case.owner / ".temp/probe-plan.json"
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="Duplicate"):
        case.h.inspect_plan(path, sha(path))


def test_real_metadata_context_releases_on_exception(case):
    from plugins.lock_manager import LockManager

    # Restore the actual context manager from a fresh module. No real repository mutation.
    actual = load_script("provision_science_clone_runtime_20261129.py")
    plan = {"configuration": case.configuration, "timeouts": {"metadata": 10}}
    with pytest.raises(RuntimeError, match="injected"):
        with actual.metadata_lease(plan):
            with pytest.raises(RuntimeError, match="Failed to acquire"):
                with LockManager().lock("edgemech", "synthetic-competing", timeout=10):
                    pytest.fail("held lease was bypassed")
            raise RuntimeError("injected")
    with actual.metadata_lease(plan):
        pass


def test_real_metadata_context_refuses_existing_lease(case, monkeypatch):
    from plugins.lock_manager import LockManager

    actual = load_script("provision_science_clone_runtime_20261129.py")
    monkeypatch.setenv("OPENCLAW_ORCHESTRATION_ROOT", case.configuration["claw"])
    monkeypatch.setenv("OPENCLAW_WORKSPACE", case.configuration["workspace"])
    plan = {"configuration": case.configuration, "timeouts": {"metadata": 10}}
    with LockManager().lock("edgemech", "synthetic-existing", timeout=10):
        with pytest.raises(RuntimeError, match="Failed to acquire"):
            with actual.metadata_lease(plan):
                pytest.fail("refused metadata lease entered")



@pytest.mark.parametrize("key", ["metadata", "network", "install", "probe", "total", "output_bytes"])
@pytest.mark.parametrize("value", [0, -1, True, 999999999])
def test_time_and_output_bounds_are_required(case, key, value):
    case.data["timeouts"][key] = value
    update_request(case)
    with pytest.raises(ValueError, match="limits"):
        case.h.prepare(case.args)
    assert not case.attempt.exists()


@pytest.mark.parametrize("fault", ["bad_probe", "alter_stream"])
def test_changed_probe_or_persisted_step_cannot_publish_completion(case, fault):
    case.controls[fault] = True
    with pytest.raises(ValueError):
        case.h.apply(case.args)
    assert not (case.attempt / "completion.json").exists()
    assert (case.attempt / "failure.json").exists()
