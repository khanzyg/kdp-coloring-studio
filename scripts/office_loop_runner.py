"""Pin the bridge's Codex model in the sequential runner child only."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import local_council

DEFAULT_RUNNER = Path.home() / ".agents/skills/council-loop/scripts/council_runner.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("_office_council_runner", DEFAULT_RUNNER)
    if not spec or not spec.loader:
        raise RuntimeError("순차 회의 러너를 찾지 못했습니다.")
    runner = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = runner
    # Match the installed script's import root for its sibling modules.
    sys.path.insert(0, str(DEFAULT_RUNNER.parent))
    try:
        spec.loader.exec_module(runner)
    finally:
        sys.path.pop(0)
    # Preserve the runner's security flags. Fail closed if its contract changes.
    command = list(runner._PINNED_CLI["codex"])
    effort = [i for i, arg in enumerate(command) if arg.startswith("model_reasoning_effort=")]
    if (command[:2] != ["codex", "exec"] or command.count("--model") != 1
            or len(effort) != 1 or command[effort[0] - 1] != "-c"
            or command[command.index("--sandbox") + 1] != "read-only"):
        raise RuntimeError("순차 회의 코덱스 실행 설정을 확인할 수 없습니다.")
    preset = local_council.CLI_PRESETS["codex"]
    command[command.index("--model") + 1] = preset["model_id"]
    command[effort[0]] = next(arg for arg in preset["cmd"] if arg.startswith("model_reasoning_effort="))
    runner._PINNED_CLI["codex"] = command
    runner._CLI_MODELS["codex"] = preset["model_id"]
    if not callable(runner._runtime_worker) or not isinstance(runner._WORKER_CODE, str):
        raise RuntimeError("순차 회의 제공자 작업자 설정을 확인할 수 없습니다.")
    # The installed runner loads a fresh module in every provider subprocess.
    # Bootstrap that module here too, retaining its process and transport logic.
    scripts_dir = str(Path(__file__).resolve().parent)
    runner._WORKER_CODE = (
        f"import sys; sys.path.insert(0, {scripts_dir!r}); "
        "from office_loop_runner import run_provider; raise SystemExit(run_provider())"
    )
    return runner


def run_provider():
    sys.path.insert(0, str(DEFAULT_RUNNER.parent))
    try:
        return load_runner()._runtime_worker()
    finally:
        sys.path.pop(0)


if __name__ == "__main__":
    raise SystemExit(load_runner().main())
