"""office_routes 경로표 단위 테스트 — 기존 if/elif 와 같은 결정을 내리는지 확인."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import office_routes  # noqa: E402
import pc_office_server  # noqa: E402


class RouteTableTests(unittest.TestCase):
    def check(self, method, path, handler, args=None):
        route, got = office_routes.resolve(method, path)
        self.assertIsNotNone(route, f"{method} {path} 가 표에 없음")
        self.assertEqual(route.handler, handler)
        if args is not None:
            self.assertEqual(got, args)

    def test_public_routes_any_method(self):
        for m in ("GET", "POST"):
            self.assertTrue(office_routes.resolve(m, "/health")[0].public)
            self.assertTrue(office_routes.resolve(m, "/")[0].public)

    def test_param_routes(self):
        self.check("GET", "/jobs/job_abc", "_send_job", ["job_abc"])
        self.check("POST", "/jobs/job_abc/cancel", "route_job_cancel", ["job_abc"])
        self.check("GET", "/api/projects/p1/context", "_send_project_context", ["p1"])
        self.check("GET", "/api/inbox/file/msg_x.png", "_send_inbox_file", ["msg_x.png"])

    def test_overlapping_cancel_keeps_old_slice(self):
        # 예전 코드: "/jobs/cancel" → 빈 job_id → 400 job_id_required
        self.check("POST", "/jobs/cancel", "route_job_cancel", [""])

    def test_method_mismatch_is_not_found(self):
        self.assertIsNone(office_routes.resolve("GET", "/run")[0])
        self.assertIsNone(office_routes.resolve("POST", "/api/live")[0])
        self.assertIsNone(office_routes.resolve("GET", "/nope")[0])

    def test_every_handler_exists(self):
        for r in office_routes.ROUTES:
            self.assertTrue(hasattr(pc_office_server.BridgeHandler, r.handler), r.handler)

    def test_groups_cover_all(self):
        groups = office_routes.table_by_group()
        self.assertEqual(set(groups), {"system", "ui", "jobs", "projects", "inbox", "settings", "chef", "talk", "orca"})


if __name__ == "__main__":
    unittest.main()
