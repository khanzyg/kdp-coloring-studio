"""Bind bridge policy to the default local council runner's model prompts."""
from __future__ import annotations

from pathlib import Path
import runpy
import sys

import office_job_policy
from office_loop_runner import DEFAULT_RUNNER, load_runner


INCOMPATIBLE_RUNNER = 78


def main(argv: list[str]) -> int:
    try:
        runner_file = Path(argv[0]).resolve(strict=True)
    except (IndexError, OSError, RuntimeError):
        print("브리지 회의 러너를 찾지 못했습니다.", file=sys.stderr)
        return INCOMPATIBLE_RUNNER
    sys.path.insert(0, str(runner_file.parent))
    try:
        return run_with_policy(runner_file, argv[1:])
    finally:
        sys.path.pop(0)


def run_with_policy(runner_file: Path, argv: list[str]) -> int:
    try:
        if runner_file == DEFAULT_RUNNER.resolve():
            runner = vars(load_runner())
        else:
            runner = runpy.run_path(str(runner_file), run_name="_office_council_runner")
    except (OSError, ImportError, AttributeError, IndexError, KeyError, RuntimeError,
            SyntaxError, TypeError, ValueError):
        print("브리지 정책과 공용 프리셋을 연결할 회의 러너를 읽을 수 없습니다.", file=sys.stderr)
        return INCOMPATIBLE_RUNNER
    meeting = runner.get("Meeting")
    original_prompt = getattr(meeting, "prompt", None)
    run = runner.get("main")
    if not callable(original_prompt) or not callable(run):
        print("브리지 정책을 연결할 회의 러너의 Meeting.prompt 또는 main을 찾지 못했습니다.",
              file=sys.stderr)
        return INCOMPATIBLE_RUNNER

    def prompt(self, turn, broadcast):
        return (office_job_policy.instructions(write=self.args.tools_profile == "write")
                + "\n\n" + original_prompt(self, turn, broadcast))

    meeting.prompt = prompt
    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
