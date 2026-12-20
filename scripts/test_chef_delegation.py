"""2단 직원 위임(어벤저스) — 규칙 주입, 직원 모델 관측, 1단 분배 작업표를 검사한다."""

import json
import unittest

import local_council
from chef import delegation, quickplan
from chef.executor import FakeExecutor, _ModelScan
import test_chef_api
import test_chef_engine

STAFF = '{"staff":[{"role":"구현","model":"claude-haiku-4-5","effort":"fast","write_scope":[],"result":"완료"}]}'


class DelegationRulesTests(unittest.TestCase):
    def test_rules_name_leader_skills_single_owner_and_staff_json(self):
        rules = delegation.rules_for("claude")
        for needle in ("[claude] 팀의 대장", "avengers/SKILL.md", "astra-playbook/SKILL.md",
                       "claudex-route/SKILL.md", "fable-playbook/SKILL.md", delegation.ROUTE_PREVIEW,
                       "추가 승인을 기다리지 말고", "단독 책임", "중복 배정", '{"staff":[{"role"'):
            self.assertIn(needle, rules)
        self.assertEqual(delegation.MAX_OBSERVED, 8)
        self.assertEqual(delegation.LEADERS, quickplan.AGENTS)

    def test_single_command_rules_are_exec_scoped_and_default_is_unchanged(self):
        default = delegation.rules_for("claude")
        self.assertIn("이 작업표(plan)는 사용자가 이미 승인했다.", default)
        self.assertNotIn("단순 1회 조회·답변", default)
        single = delegation.rules_for("claude", single_command=True)
        for needle in ("[claude] 팀의 대장", "이 단건 지시(/exec)는 사용자가 이미 실행 위임했다",
                       "단순 1회 조회·답변(읽기 전용·파일 수정 금지 등)이면 대장인 네가 바로 답하고",
                       "파일 수정·구현·반복 작업이 포함되면 반드시 하위 모델 직원에게",
                       "단독 책임(꼬임 방지)", "avengers/SKILL.md", delegation.ROUTE_PREVIEW,
                       '{"staff":[{"role"'):
            self.assertIn(needle, single)
        self.assertNotIn("이 작업표(plan)는 사용자가 이미 승인했다", single)
        self.assertNotIn("write_scope 안 파일만", single)

    def test_staff_models_keeps_valid_models_in_order(self):
        text = ('작업 끝.\n```json\n{"staff":[{"model":"claude-haiku-4-5"},{"model":"bad model"},'
                '{"model":"claude-sonnet-4-5"},{"model":"auto"},{"model":7},"x"]}\n```\n'
                '덧붙임 {"note":{"staff":[{"model":"claude-haiku-4-5"},{"model":"gpt-6.3-mini"}]}}')
        self.assertEqual(delegation.staff_models(text),
                         ["claude-haiku-4-5", "claude-sonnet-4-5", "gpt-6.3-mini"])
        for broken in ('{"staff":[{"model":"claude-haiku-4-5"}', '{"staff":"claude-haiku-4-5"}', "", None):
            self.assertEqual(delegation.staff_models(broken), [])


class ModelScanTests(unittest.TestCase):
    def feed(self, data, size):
        seen = []
        scan = _ModelScan(seen.append)
        for i in range(0, len(data), size):
            scan.feed(data[i:i + size])
        return seen

    def test_long_json_line_split_into_chunks_keeps_front_model(self):
        line = ('{"model":"claude-haiku-4-5","text":"' + "a" * 1960 + '"}').encode()
        self.assertEqual(self.feed(b"log\n" + line + b"\n", 300), ["claude-haiku-4-5"])
        # 앞 줄바꿈과 같은 조각에 400자 넘는 미완성 줄이 오던 경우(옛 꼬리 400자에서 놓치던 자리).
        self.assertEqual(self.feed(b"log\n" + line + b"\n", len(line) - 5), ["claude-haiku-4-5"])

    def test_extra_keys_filter_and_limit_of_eight(self):
        self.assertEqual(self.feed(b'{"model_name":"m-one"}\n{"modelId":"m-two"}\n{"model_id":"m-three"}\n'
                                   b'{"model":"unknown"}\n{"model":"auto"}\n', 4096),
                         ["m-one", "m-two", "m-three"])
        many = "".join(f'{{"model":"staff-{i}"}}\n' for i in range(9)).encode()
        self.assertEqual(self.feed(many, 4096), [f"staff-{i}" for i in range(8)])

    def test_flush_scans_last_line_without_newline(self):
        seen = []
        scan = _ModelScan(seen.append)
        scan.feed(b'log\n{"model":"tail-model-9"}')
        self.assertEqual(seen, [])
        scan.flush()
        scan.flush()
        self.assertEqual((seen, scan.tail), (["tail-model-9"], ""))


class QuickplanTasksTests(unittest.TestCase):
    def test_tasks_are_normalized(self):
        raw = json.dumps(dict(method="나눠서", agent="claude", prompt="해라", tasks=[
            dict(task_id="core", title=" 코어 ", team="claude", phase="work", write_scope=["scripts/", "", 3],
                 outputs=["scripts/a.py"], depends_on=[], done_criteria=["테스트 통과", ""]),
            dict(task_id="ui", title="", team="nobody", phase="ship", write_scope="ui/",
                 depends_on=["core", "ghost", "ui"]),
            dict(task_id="CORE", title="중복"), "문자열", dict(task_id="a b", team="grok"),
        ]))
        tasks = quickplan._parse_proposal(raw, "요청", "codex")["tasks"]
        self.assertEqual(tasks[0], dict(task_id="core", title="코어", team="claude", phase="work",
                                        write_scope=["scripts/"], outputs=["scripts/a.py"], depends_on=[],
                                        done_criteria=["테스트 통과"]))
        self.assertEqual(tasks[1], dict(task_id="ui", title="작업 2", team="claude", phase="work",
                                        write_scope=[], outputs=[], depends_on=["core"], done_criteria=[]))
        self.assertEqual([(t["task_id"], t["team"]) for t in tasks[2:]], [("t5", "grok")])

    def test_missing_or_broken_tasks_fall_back_to_single_task(self):
        single = dict(task_id="t1", team="gemini", phase="work", write_scope=[], outputs=[],
                      depends_on=[], done_criteria=[])
        parsed = quickplan._parse_proposal('{"method":"한 번에","agent":"claude"}', "요청", "gemini")
        self.assertEqual(parsed["tasks"], [dict(single, title="한 번에", team="claude")])
        self.assertEqual(parsed["agent"], "claude")
        broken = quickplan._parse_proposal("JSON 아님", "원문 요청", "gemini")
        self.assertTrue(broken["degraded"])
        self.assertEqual(broken["tasks"], [dict(single, title="원문 요청")])
        self.assertEqual(quickplan._parse_proposal('{"tasks":[]}', "x", "gemini")["tasks"],
                         [dict(single, title="요청")])

    def test_prompt_asks_for_team_split_without_staff_models(self):
        prompt = quickplan._build_prompt("표지 만들기")
        for needle in ("아래 JSON 객체 하나만 출력. 설명·코드펜스 금지.", '"tasks":[', "write_scope",
                       "하위 모델 ID 는 적지 마라", "1단 총괄셰프", "depends_on", "표지 만들기"):
            self.assertIn(needle, prompt)


class EngineDelegationTests(unittest.TestCase):
    setUp, boot, wait_for, types, submit = (getattr(test_chef_engine.EngineTests, name)
                                            for name in ("setUp", "boot", "wait_for", "types", "submit"))

    def test_prompt_carries_tier_two_rules(self):
        key = self.submit("claude", approve=False)
        job = self.engine._jobs[key]
        packet = json.loads(self.engine._prompt(job, job["tasks"]["first"], test_chef_engine.plan("claude")["tasks"][0]))
        for kept in ("goal", "task", "forbidden", "handoff", "instructions"):
            self.assertIn(kept, packet)
        rules = packet["delegation"]
        self.assertEqual((rules["tier"], rules["leader"], rules["team"], rules["plan_approved"]),
                         (2, "claude", "claude", True))
        self.assertEqual(rules["rules"], delegation.rules_for("claude"))
        self.assertEqual(rules["skills"], delegation.skill_paths())
        self.assertTrue(rules["route_preview"].endswith(delegation.ROUTE_PREVIEW))

    def test_staff_json_in_final_answer_is_observed(self):
        self.boot(FakeExecutor([dict(status="done", output="끝냈다.\n" + STAFF)]))
        key = self.submit("claude")
        self.wait_for(lambda: self.engine.state(key)["job"]["status"] == "done")
        task = self.engine.state(key)["tasks"][0]
        self.assertEqual(task["observed_models"], ["claude-haiku-4-5"])
        rows = [r for r in self.events.since(job_id=key) if r["event_type"] == "task.model"]
        self.assertEqual([(r["payload"]["observed_model"], r["payload"]["observed_source"]) for r in rows],
                         [("claude-haiku-4-5", "staff")])


class DispatchTasksTests(unittest.TestCase):
    start, shutdown, response, request, wait_for = (
        getattr(test_chef_api.ChefHTTPTests, name)
        for name in ("start", "shutdown", "response", "request", "wait_for"))

    def test_team_tasks_become_a_multi_task_plan_with_one_approval(self):
        self.start(attempts=[dict(status="done", output="완료"), dict(status="done", output="완료")])
        res = self.request("/dispatch", dict(prompt="새 초안 파일 만들기", agent="claude", idempotency_key="dt-1", tasks=[
            dict(task_id="t1", title="코어", team="claude", write_scope=["docs/core/"],
                 done_criteria=["코어 확인"]),
            dict(task_id="t2", title="화면", team="Gemini", write_scope=["docs/ui/"], depends_on=["t1", "t9"]),
            dict(task_id="t3", title="버림", team="nobody"),
        ]))
        state = self.wait_for(f"/state?job_id={res['job_id']}", lambda s: s["job"]["status"] == "done")
        tasks = {t["task_id"]: t for t in state["tasks"]}
        self.assertEqual(sorted(tasks), ["t1", "t2"])
        for tid, team in (("t1", "claude"), ("t2", "gemini")):
            self.assertEqual((tasks[tid]["agent"], tasks[tid]["model"]),
                             (team, local_council.TOP_MODEL_IDS[team]))
            self.assertEqual(tasks[tid]["status"], "done")
        self.assertEqual((tasks["t1"]["depends_on"], tasks["t2"]["depends_on"]), ([], ["t1"]))
        self.assertEqual(tasks["t2"]["write_scope"], ["docs/ui/"])
        approvals = state["approvals"]
        self.assertEqual([(a["kind"], a["status"]) for a in approvals], [("step1_spec", "granted")])

    def test_overlapping_scopes_fall_back_to_single_task(self):
        self.start(attempts=[dict(status="done", output="완료")])
        res = self.request("/dispatch", dict(prompt="새 초안 파일 만들기", agent="codex", idempotency_key="dt-2", tasks=[
            dict(task_id="a", team="claude", write_scope=["docs/"]),
            dict(task_id="b", team="gemini", write_scope=["docs/ui/"]),
        ]))
        state = self.wait_for(f"/state?job_id={res['job_id']}", lambda s: s["job"]["status"] == "done")
        self.assertEqual([(t["task_id"], t["agent"]) for t in state["tasks"]], [("t1", "codex")])

    def test_review_phase_without_outputs_runs_as_work(self):
        self.start(attempts=[dict(status="done", output="완료")])
        res = self.request("/dispatch", dict(prompt="새 초안 파일 만들기", agent="claude", idempotency_key="dt-3", tasks=[
            dict(task_id="rv", team="claude", phase="review", write_scope=["docs/rv/"], outputs=[]),
        ]))
        state = self.wait_for(f"/state?job_id={res['job_id']}", lambda s: s["job"]["status"] == "done")
        self.assertEqual([(t["task_id"], t["phase"], t["status"]) for t in state["tasks"]],
                         [("rv", "work", "done")])


if __name__ == "__main__":
    unittest.main()
