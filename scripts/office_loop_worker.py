"""Bind bridge policy to the default local council runner's model prompts."""
from __future__ import annotations

from pathlib import Path
import runpy
import sys

import office_job_policy


INCOMPATIBLE_RUNNER = 78


def main(argv: list[str]) -> int:
    runner_file = Path(argv[0]).resolve(strict=True)
    sys.path.insert(0, str(runner_file.parent))
    runner = runpy.run_path(str(runner_file), run_name="_office_council_runner")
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
    return run(argv[1:])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
