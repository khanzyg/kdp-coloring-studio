"""출력 없는 프로세스와 진척 중인 시도를 가짜 시계로 구분한다."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chef.config import ChefConfig
from chef.watchdog import Signals, WatchState, decide, handoff_packet, scope_snapshot, tick


class WatchdogTests(unittest.TestCase):
    """대기, 경고, 재시도, 승계, 중단 경계 시각을 고정한다."""

    def setUp(self):
        """서로 다른 시도의 신호를 섞지 않는다."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = ChefConfig.load(self.root)
        self.watch = WatchState()
        self.signals = Signals()

    def at(self, now):
        """한 주기를 진행하고 동작 이름을 돌려준다."""
        return tick(self.watch, self.signals, now, self.cfg).kind

    def test_pid_only_then_retry_and_succession(self):
        """프로세스가 살아 있어도 파일과 출력이 멎으면 경고 후 한 번만 재시도한다."""
        self.assertTrue(self.signals.pid_alive)
        self.assertEqual([self.at(t) for t in (119, 120, 125, 180, 224, 225)],
                         ["none", "notice", "none", "stall_warn", "none", "retry"])
        self.signals = Signals(started_at=230, attempt_no=2, pid_alive=False)
        self.assertEqual(self.at(410), "stall_warn")
        self.assertEqual(self.at(455), "succession")
        self.signals = Signals(started_at=460, attempt_no=3)
        self.assertEqual(self.at(640), "stall_warn")
        self.assertEqual(self.at(685), "needs_human")

    def test_progress_resets_warning(self):
        """재확인 전 파일 또는 출력이 바뀌면 알림을 새로 시작한다."""
        self.assertEqual(self.at(180), "stall_warn")
        self.signals.file_activity_at = 181
        self.assertEqual(self.at(225), "none")
        self.assertEqual(self.at(301), "notice")
        self.signals.last_output_at = 350
        self.assertEqual(self.at(361), "none")
        self.assertEqual(self.at(530), "stall_warn")
        self.assertEqual(self.at(575), "retry")

    def test_quota_and_exhaustion(self):
        """한도 도달은 즉시 승계하며 예비나 시도 횟수가 없으면 사람이 판단한다."""
        self.signals.quota_hit = True
        self.assertEqual(self.at(0), "succession")
        self.watch.backups_exhausted = True
        self.assertEqual(self.at(1), "needs_human")
        self.watch.backups_exhausted = False
        self.signals.attempt_no = 3
        self.assertEqual(self.at(2), "needs_human")

    def test_checkpoint_cap_and_purity(self):
        """진척이 있어도 시도 상한을 지키고 순수 함수는 상태를 변경하지 않는다."""
        self.signals.last_output_at = 838
        before = deepcopy((self.watch, self.signals))
        self.assertEqual(decide(self.watch, self.signals, 840, self.cfg).kind, "checkpoint")
        self.assertEqual(before, (self.watch, self.signals))
        self.assertEqual([self.at(t) for t in (839, 840, 845, 900)],
                         ["none", "checkpoint", "none", "continue_after_cap"])
        self.signals.attempt_no = 3
        self.assertEqual(self.at(900), "needs_human")

    def test_scope_snapshot(self):
        """범위 안 파일의 크기·시각 변경과 삭제를 감지한다."""
        folder = self.root / "out"
        folder.mkdir()
        file = folder / "file"
        file.write_bytes(b"0")
        first = scope_snapshot(self.root, ["out"])
        (self.root / "else").touch()
        self.assertEqual(first, scope_snapshot(self.root, ["out"]))
        file.write_bytes(b"01")
        self.assertNotEqual(first, scope_snapshot(self.root, ["out"]))
        file.unlink()
        self.assertEqual(scope_snapshot(self.root, ["out"]), {})

    def test_handoff(self):
        """현재 명세와 남은 일, 마지막 체크포인트가 승계 패킷에 남는다."""
        task = dict(task_id="a", title="작업", assignee=dict(agent="a", model="m"),
                    input=dict(spec="입력", refs=[]), depends_on=[], write_scope=["out"],
                    outputs=["out/a"], done_criteria=["시험"], timeout_s=10, max_attempts=3,
                    phone_ai=False)
        plan = dict(version=1, goal="목표", chef=dict(primary="a", backups=[]), tasks=[task],
                    acceptance=["시험"], decisions=["유지"], forbidden=["발행"])
        packet = handoff_packet("quota", plan, task, ["out/a"], {"step": 2})
        self.assertRegex(packet.pop("spec_sha256"), "^[0-9a-f]{64}$")
        self.assertEqual(packet, dict(reason="quota", decisions=["유지"], forbidden=["발행"],
                                      changed_files=["out/a"], remaining=["시험"],
                                      last_checkpoint={"step": 2}))


if __name__ == "__main__":
    unittest.main()
