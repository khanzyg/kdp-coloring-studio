"""셰프 분배명세 1판을 검증하고 작업 순서와 경로 소유자를 조회한다."""

import hashlib
import json
import re
from copy import deepcopy
from graphlib import CycleError, TopologicalSorter
from pathlib import PureWindowsPath

from . import ChefError
from .approvals import APPROVE_ACTIONS, AUTO_ACTIONS

PHASES = ("work", "assemble", "review")
DEFAULT_ACTION_TYPE = "local_write"
_ACTION_TYPES = AUTO_ACTIONS | APPROVE_ACTIONS


def _text(value):
    """비어 있지 않은 문자열인지 판별한다."""
    return isinstance(value, str) and bool(value.strip())


def _strings(value):
    """문자열 목록인지 판별한다."""
    return isinstance(value, list) and all(map(_text, value))


def _path(value) -> PureWindowsPath:
    """운영체제에 관계없이 드라이브와 루트, 상위 이동, 윈도 별칭을 차단한다."""
    if _text(value):
        path = PureWindowsPath(value)
        if (path.parts and ".." not in path.parts and not path.anchor and not path.is_reserved()
                and not any(part.endswith((".", " ")) for part in path.parts)
                and not any(c in value for c in ':*?"<>|\0')):
            return path
    raise ChefError("bad_path", "프로젝트 안의 상대 경로를 지정하세요.")


def _task_id(task) -> str:
    """업무·담당·입력·완료 조건·제한값의 필수 형식을 검사한다."""
    if not isinstance(task, dict):
        raise ChefError("bad_task", "작업은 객체여야 합니다.")
    key = task.get("task_id")
    assignee = task.get("assignee")
    source = task.get("input")
    if not (
        _text(key) and re.fullmatch(r"[\w-]+", key) and not PureWindowsPath(key).is_reserved()
        and _text(task.get("title")) and task.get("phase", "work") in PHASES
        and isinstance(assignee, dict) and _text(assignee.get("agent")) and _text(assignee.get("model"))
        and isinstance(source, dict) and _text(source.get("spec")) and isinstance(source.get("refs"), list)
        and _strings(task.get("depends_on"))
        and isinstance(task.get("write_scope"), list) and isinstance(task.get("outputs"), list)
        and _strings(task.get("done_criteria")) and task["done_criteria"]
        and all(type(task.get(k)) is int and task[k] > 0 for k in ("timeout_s", "max_attempts"))
        and isinstance(task.get("phone_ai"), bool)
    ):
        raise ChefError("bad_task", "작업 필수 항목과 값의 형식을 확인하세요.")
    return key


def _ownership(tasks):
    """동일 출력의 중복 배정을 먼저 찾고 범위 이탈과 상하위 경로 충돌을 검사한다."""
    scopes = {}
    outputs = {}
    for key, task in tasks.items():
        for ref in task["input"]["refs"]:
            _path(ref)
        scopes[key] = set(map(_path, task["write_scope"]))
        for path in map(_path, task["outputs"]):
            if outputs.setdefault(path, key) != key:
                raise ChefError("dup_output", f"여러 작업이 같은 출력을 선언했습니다 ({path})")
    for path, key in outputs.items():
        if not any(path.is_relative_to(scope) for scope in scopes[key]):
            raise ChefError("output_outside_scope", f"{key}의 출력이 쓰기 범위를 벗어납니다 ({path})")
    owners = {}
    for key, paths in scopes.items():
        for path in paths:
            for other, owner in owners.items():
                if owner != key and (path.is_relative_to(other) or other.is_relative_to(path)):
                    raise ChefError("write_scope_conflict", f"{key}와 {owner}의 쓰기 범위가 겹칩니다.")
            owners[path] = key
    return owners


class Plan:
    """검증한 분배명세에서 작업별 의존성과 경로 소유권을 조회한다."""

    def __init__(self, tasks, order, owners, digest):
        """입력과 분리된 작업 사전과 검증 결과를 보관한다."""
        self.tasks = tasks
        self._order = order
        self._owners = owners
        self._digest = digest

    def topo_order(self) -> list[str]:
        """선행 작업부터 정렬한 작업 ID를 반환한다."""
        return list(self._order)

    def phase_of(self, key):
        """명세 원문과 해시를 바꾸지 않고 생략한 단계를 적용한다."""
        return self.tasks[key].get("phase", "work")

    def action_type_of(self, key):
        """명세 원문과 해시를 바꾸지 않고 생략한 행동 종류를 적용한다."""
        return self.tasks[key].get("action_type", DEFAULT_ACTION_TYPE)

    def ready_tasks(self, done_ids) -> list[str]:
        """앞 단계 전체와 같은 단계의 선행 과제를 마친 과제만 반환한다."""
        done = set(done_ids)
        pending = [key for key in self._order if key not in done]
        if not pending:
            return []
        phase = self.phase_of(pending[0])
        return [key for key in pending if self.phase_of(key) == phase
                and done.issuperset(self.tasks[key]["depends_on"])]

    def owner_of(self, path) -> str | None:
        """주어진 경로를 쓸 수 있는 작업 ID를 찾고 없으면 None을 돌려준다."""
        target = _path(path)
        return next((key for scope, key in self._owners.items() if target.is_relative_to(scope)), None)

    def violations(self, task_id, paths):
        """경로의 소유자가 없거나 다르거나 경로 자체가 잘못되면 중단한다."""
        violations = []
        for path in paths:
            try:
                if self.owner_of(path) == task_id:
                    continue
            except ChefError:
                pass
            violations.append(str(path))
        return violations

    def spec_hash(self) -> str:
        """검증 시점의 명세 전체를 정규화한 JSON의 SHA-256을 반환한다."""
        return self._digest


def validate_plan(data) -> Plan:
    """분배명세의 구조, 작업 의존성, 경로 소유권을 검증한다."""
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ChefError("bad_version", "분배명세 버전 1이 필요합니다.")
    chef = data.get("chef")
    if not (
        _text(data.get("goal")) and _text(data.get("risk", "normal"))
        and isinstance(chef, dict) and _text(chef.get("primary"))
        and _strings(chef.get("backups")) and _strings(data.get("acceptance")) and data["acceptance"]
        and isinstance(data.get("tasks"), list) and data["tasks"]
    ):
        raise ChefError("bad_task", "목표, 지휘자, 합격 조건, 작업 목록을 확인하세요.")
    tasks = {}
    seen = set()
    for task in data["tasks"]:
        key = _task_id(task)
        action_type = task.get("action_type", DEFAULT_ACTION_TYPE)
        if not isinstance(action_type, str) or action_type not in _ACTION_TYPES:
            raise ChefError("bad_action_type", "과제의 행동 종류를 확인하세요.")
        if key.casefold() in seen:
            raise ChefError("dup_task_id", f"작업 ID가 중복됩니다 ({key})")
        seen.add(key.casefold())
        tasks[key] = task
    def phase_index(key):
        return PHASES.index(tasks[key].get("phase", "work"))

    graph = TopologicalSorter()
    for key, task in tasks.items():
        deps = task["depends_on"]
        if key in deps:
            raise ChefError("self_dependency", f"{key}는 자기 자신을 기다릴 수 없습니다.")
        if set(deps).difference(tasks):
            raise ChefError("unknown_dependency", f"{key}의 선행 작업을 찾을 수 없습니다.")
        if any(phase_index(dep) > phase_index(key) for dep in deps):
            raise ChefError("bad_task", f"{key}는 뒤 단계의 작업을 기다릴 수 없습니다.")
        graph.add(key, *deps)
    try:
        order = sorted(graph.static_order(), key=phase_index)
    except CycleError as exc:
        raise ChefError("cycle", "작업 의존성이 순환합니다.") from exc
    owners = _ownership(tasks)
    try:
        normalized = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    except (TypeError, ValueError) as exc:
        raise ChefError("bad_task", "명세에 JSON으로 표현할 수 없는 값이 있습니다.") from exc
    return Plan(deepcopy(tasks), order, owners, digest)
