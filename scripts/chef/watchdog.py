"""시도별 진척, 정체 재확인, 제한 시간과 승계 조건을 판정한다."""

from dataclasses import dataclass
from pathlib import Path

from .dag import Plan, validate_plan


@dataclass
class Signals:
    """같은 시계를 사용하는 실행기의 마지막 활동 시각과 시도 정보."""

    last_output_at: float | None = None
    file_activity_at: float | None = None
    pid_alive: bool = True
    started_at: float = 0
    last_checkpoint_at: float | None = None
    attempt_no: int = 1
    quota_hit: bool = False


@dataclass
class WatchState:
    """재시도 이력과 현재 무진척 구간의 알림 이력을 보관한다."""

    retried: bool | None = None
    backups_exhausted: bool = False
    noticed_at: float | None = None
    warned_at: float | None = None


@dataclass(frozen=True)
class Action:
    """엔진에서 한 번 수행할 동작과 원인."""

    kind: str = "none"
    reason: str = ""


def _progress(signals):
    """프로세스 생존과 구분해 출력이나 파일이 바뀐 시점을 찾는다."""
    return max(t for t in (signals.started_at, signals.last_output_at, signals.file_activity_at)
               if t is not None)


def decide(watch: WatchState, signals: Signals, now: float, cfg) -> Action:
    """입력을 바꾸거나 현재 시각을 조회하지 않고 다음 한 동작을 정한다."""
    limits = cfg.get("watchdog")
    elapsed = now - signals.started_at
    progress = _progress(signals)
    idle = now - progress

    def advance(kind, reason):
        """실행 중인 마지막 시도는 끝까지 허용하고 다음 시도만 제한한다."""
        if signals.attempt_no >= limits["max_attempts_per_task"]:
            return Action("needs_human", "attempts_exhausted")
        if kind == "succession" and watch.backups_exhausted:
            return Action("needs_human", "backups_exhausted")
        return Action(kind, reason)

    if signals.quota_hit:
        return advance("succession", "quota")
    if elapsed >= limits["attempt_cap_s"]:
        return advance("continue_after_cap", "attempt_cap")
    if elapsed >= limits["checkpoint_after_s"] and (
            signals.last_checkpoint_at is None or signals.last_checkpoint_at <= signals.started_at):
        return Action("checkpoint", "checkpoint_due")
    if idle >= limits["stall_after_s"]:
        reason = "no_progress" if signals.pid_alive else "process_exited"
        if watch.warned_at is None or watch.warned_at < progress:
            return Action("stall_warn", reason)
        if now - watch.warned_at >= limits["recheck_s"]:
            retried = signals.attempt_no > 1 if watch.retried is None else watch.retried
            return advance("succession" if retried else "retry", reason)
    elif idle >= limits["notice_after_s"] and (
            watch.noticed_at is None or watch.noticed_at < progress):
        return Action("notice", "quiet")
    return Action()


def tick(watch: WatchState, signals: Signals, now: float, cfg) -> Action:
    """엔진의 주기적 호출마다 판정한 알림과 체크포인트 시각을 반영한다."""
    action = decide(watch, signals, now, cfg)
    if action.kind == "notice":
        watch.noticed_at = now
    elif action.kind == "stall_warn":
        watch.warned_at = now
    elif action.kind == "checkpoint":
        signals.last_checkpoint_at = now
    elif action.kind == "retry":
        watch.retried = True
    return action


def scope_snapshot(cwd, write_scope):
    """링크를 따라가지 않고 쓰기 범위 파일의 수정 시각과 크기를 수집한다."""
    root = Path(cwd).resolve()
    snapshot = {}
    for name in write_scope:
        target = root / name
        try:
            if not target.is_relative_to(root) or target.resolve() != target:
                continue
            paths = target.rglob("*") if target.is_dir() else (target,)
        except (OSError, RuntimeError):
            continue
        for path in paths:
            try:
                if path.resolve() == path and path.is_file():
                    stat = path.stat()
                    snapshot[str(path.relative_to(root))] = (stat.st_mtime_ns, stat.st_size)
            except (OSError, RuntimeError):
                continue  # 파일 교체 중 사라진 경로는 다음 주기에 다시 확인한다.
    return snapshot


def handoff_packet(reason, plan, task, changed_files, last_checkpoint) -> dict:
    """검증된 명세의 지문과 재개할 작업의 맥락을 다음 담당에게 전달한다."""
    data = {} if isinstance(plan, Plan) else plan
    parsed = plan if isinstance(plan, Plan) else validate_plan(data)
    return {
        "reason": reason,
        "spec_sha256": parsed.spec_hash(),
        "decisions": task.get("decisions", data.get("decisions", [])),
        "changed_files": list(changed_files),
        "remaining": task.get("remaining", task.get("done_criteria", [])),
        "forbidden": task.get("forbidden", data.get("forbidden", [])),
        "last_checkpoint": last_checkpoint,
    }
