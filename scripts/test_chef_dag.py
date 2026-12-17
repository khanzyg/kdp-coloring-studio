"""셰프 분배명세 형식과 작업 순서, 경로 소유권 시험."""

import hashlib
import json
import unittest

from chef import ChefError
from chef.dag import validate_plan


def task(key, *deps):
    """작업별로 서로 다른 출력 경로를 가진 명세 항목을 만든다."""
    return {
        "task_id": key, "title": "자료 정리",
        "assignee": {"agent": "claude", "model": "claude-fable-5-2"},
        "depends_on": list(deps), "input": {"spec": "검토", "refs": ["README.md"]},
        "write_scope": [f"docs/{key}"], "outputs": [f"docs/{key}/result.md"],
        "done_criteria": ["판정 기록"], "timeout_s": 900, "max_attempts": 3, "phone_ai": False,
    }


def spec(*tasks):
    """시험에 필요한 최소한의 1판 명세를 조립한다."""
    return {
        "version": 1, "goal": "검토", "acceptance": ["검토 완료"], "tasks": list(tasks),
        "chef": {"primary": "codex", "backups": ["claude", "gemini", "grok"]},
    }


class DagTests(unittest.TestCase):
    """유효한 작업 조회와 오류별 거부 사유를 검증한다."""

    def check_error(self, data, code):
        """검증기가 정확한 오류 코드를 반환하는지 확인한다."""
        with self.assertRaises(ChefError) as caught:
            validate_plan(data)
        self.assertEqual(caught.exception.code, code)

    def test_topology_and_ready(self):
        """입력 순서에 관계없이 선행 작업이 끝나야 다음 단계가 열린다."""
        plan = validate_plan(spec(task("c", "a", "b"), task("b", "a"), task("a")))
        self.assertEqual(plan.topo_order(), ["a", "b", "c"])
        self.assertEqual(plan.ready_tasks([]), ["a"])
        self.assertEqual(plan.ready_tasks({"a"}), ["b"])
        self.assertEqual(plan.ready_tasks({"a", "b"}), ["c"])
        self.assertEqual(plan.ready_tasks(plan.tasks), [])
        self.assertEqual(plan.owner_of(r"DOCS\a\result.md"), "a")
        self.assertIsNone(plan.owner_of("docs/aa/result.md"))

    def test_phase_gates_and_backward_dependencies(self):
        data = spec(task("r") | {"phase": "review"}, task("a") | {"phase": "assemble"},
                    task("w"), task("x") | {"phase": "work"})
        plan = validate_plan(data)
        self.assertEqual(plan.topo_order(), ["w", "x", "a", "r"])
        self.assertEqual(plan.ready_tasks([]), ["w", "x"])
        self.assertEqual(plan.ready_tasks(["x"]), ["w"])
        self.assertEqual(plan.ready_tasks(["w", "x"]), ["a"])
        self.assertEqual(plan.ready_tasks(["w", "x", "a"]), ["r"])
        self.assertNotIn("phase", data["tasks"][2])
        data["tasks"][2]["depends_on"] = ["a"]
        self.check_error(data, "bad_task")
        self.check_error(spec(task("a") | {"phase": "other"}), "bad_task")
        self.check_error(spec(task("a")) | {"risk": ""}, "bad_task")

    def test_action_types(self):
        data = spec(task("a"))
        self.assertEqual(validate_plan(data).action_type_of("a"), "local_write")
        self.assertNotIn("action_type", data["tasks"][0])
        for action in ("read", "draft", "local_write", "publish", "send", "payment", "delete",
                       "account_change", "external_share", "paid_ai"):
            with self.subTest(action=action):
                plan = validate_plan(spec(task("a") | {"action_type": action}))
                self.assertEqual(plan.action_type_of("a"), action)
        for invalid in ("unknown", "PUBLISH", "", None, []):
            with self.subTest(invalid=invalid):
                self.check_error(spec(task("a") | {"action_type": invalid}), "bad_action_type")

    def test_scope_violations(self):
        plan = validate_plan(spec(task("a"), task("b")))
        unsafe = ["docs/b/out", "../docs/a", "docs/away", "/docs/a", "other"]
        self.assertEqual(plan.violations("a", [r"DOCS\a\file", "docs/a", *unsafe]), unsafe)

    def test_invalid_structure(self):
        """버전, 빈 필수 필드, 불리언을 정수로 넘기는 실수를 구별한다."""
        for version in (True, 2, "1"):
            self.check_error(spec(task("a")) | {"version": version}, "bad_version")
        for field, value in (("task_id", ""), ("task_id", "CON"), ("task_id", "a/b"), ("assignee", {}), ("input", None),
                             ("max_attempts", True), ("timeout_s", 0), ("phone_ai", "false")):
            self.check_error(spec(task("a") | {field: value}), "bad_task")

    def test_dependencies(self):
        """중복 ID, 미지의 선행 작업, 자기 의존과 순환을 각각 진단한다."""
        self.check_error(spec(task("a"), task("a")), "dup_task_id")
        self.check_error(spec(task("A"), task("a")), "dup_task_id")
        self.check_error(spec(task("a", "b")), "unknown_dependency")
        self.check_error(spec(task("a", "a")), "self_dependency")
        self.check_error(spec(task("a", "b"), task("b", "a")), "cycle")

    def test_paths(self):
        """참조와 쓰기 범위, 출력에서 윈도 및 유닉스 경로 이탈을 막는다."""
        for path in ("", " ", ".", "..", "../x", "a/../x", r"a\..\x", "C:foo",
                     r"D:\x", r"\\host\share\x", "/tmp/x", "x:alt", "a/.. /x"):
            with self.subTest(path=path):
                self.check_error(spec(task("a") | {"write_scope": [path]}), "bad_path")
                self.check_error(spec(task("a") | {"outputs": [path]}), "bad_path")
                self.check_error(spec(task("a") | {"input": {"spec": "검토", "refs": [path]}}), "bad_path")

    def test_ownership(self):
        """동일 출력은 중복 오류로, 중첩된 디렉터리는 범위 충돌로 구별한다."""
        other = task("b") | {"write_scope": ["DOCS"], "outputs": [r"docs\a\RESULT.md"]}
        self.check_error(spec(task("a"), other), "dup_output")
        other["outputs"] = ["docs/b.md"]
        self.check_error(spec(task("a"), other), "write_scope_conflict")
        self.check_error(spec(other, task("a")), "write_scope_conflict")
        self.check_error(spec(task("a") | {"outputs": ["docs/aa/log"]}), "output_outside_scope")

    def test_read_only(self):
        """쓰기 범위가 비어 있는 작업에는 산출물을 허용하지 않는다."""
        item = task("a") | {"write_scope": []}
        self.check_error(spec(item), "output_outside_scope")
        plan = validate_plan(spec(item | {"outputs": []}))
        self.assertIsNone(plan.owner_of("docs/a/result.md"))

    def test_spec_hash(self):
        """사전 키의 순서와 입력 사후 변경에 영향받지 않는 해시를 검증한다."""
        data = spec(task("a"))
        plan = validate_plan(data)
        canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(plan.spec_hash(), hashlib.sha256(canonical.encode()).hexdigest())
        self.assertEqual(plan.spec_hash(), validate_plan(dict(reversed(data.items()))).spec_hash())
        data["tasks"][0]["title"] = "새 목표"
        self.assertNotEqual(plan.spec_hash(), validate_plan(data).spec_hash())
        self.assertEqual(plan.tasks["a"]["title"], "자료 정리")


if __name__ == "__main__":
    unittest.main()
