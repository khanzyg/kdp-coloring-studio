"""실제 임시 Git 저장소로 목록 조회와 작업 트리 격리를 검사한다."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chef import ChefError, projects, worktree
from chef.config import ChefConfig


def _git(root, *args, date="2026-01-01T00:00:00+00:00"):
    """테스트용 저장소에서 사용자 전역 설정을 바꾸지 않고 Git을 실행한다."""
    return subprocess.check_output(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", *args], cwd=root,
        env={**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date},
        stderr=subprocess.PIPE,
    )


class ProjectsTests(unittest.TestCase):
    """설정된 루트 밖의 저장소를 읽지 않는다."""

    def setUp(self):
        """저장소 루트와 작업 상태 폴더를 분리한다."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.projects = self.root / "repos"
        self.projects.mkdir()
        self.config = self.root / "chef.local.json"
        self.config.write_text(json.dumps(dict(projects_roots=["repos"], hidden_projects=["secret"],
                                               projects=dict(max_readme_chars=12))), encoding="utf-8")
        self.cfg = ChefConfig.load(self.root, state_dir=self.root / "state")

    def repo(self, name, date="2026-01-01T00:00:00+00:00"):
        """파일 하나를 커밋한 임시 저장소를 준비한다."""
        path = self.projects / name
        path.mkdir(parents=True)
        _git(path, "init", "-b", "main")
        (path / "first").write_bytes(b"a")
        _git(path, "add", "first")
        _git(path, "commit", "-m", "첫 커밋", date=date)
        return path

    def test_readonly_listing(self):
        """최신순, 미추적 파일, 설명, 숨김, 1단계 탐색과 기존 선택 보존을 확인한다."""
        registry = self.root / ".office_projects.json"
        original = b'{"default_id":"old","projects":[{"id":"old","root":"old"}]}'
        registry.write_bytes(original)
        self.repo("old")
        recent = self.repo("recent", "2026-01-03T00:00:00+09:00")
        self.repo("missing/nested")
        self.repo(".hidden")
        self.repo("secret")
        (self.projects / "broken" / ".git").mkdir(parents=True)
        (recent / "README.md").write_text("# 제목\n\n첫 문단\n둘째 줄입니다.\n\n다음", encoding="utf-8")
        rows = projects.list_projects(self.cfg)
        self.assertEqual(rows.git_error, 1)
        self.assertEqual([row["name"] for row in rows], ["recent", "old"])
        self.assertNotIn(str(self.root), str(rows))
        self.assertEqual(rows[0]["description"], "첫 문단 둘째 줄입니다."[:12])
        self.assertEqual(rows[0]["description_source"], "readme")
        self.assertEqual(rows[0]["branch"], "main")
        self.assertTrue(rows[0]["dirty"])
        self.assertFalse(rows[1]["dirty"])
        self.assertEqual(rows[1]["description"], "첫 커밋")
        self.assertEqual(rows[1]["description_source"], "commit")
        self.assertEqual(registry.read_bytes(), original)

    def test_redact_metadata(self):
        """커밋 제목과 소개에서 비밀을 제거한 뒤 캐시에 쓴다."""
        path = self.repo("test")
        _git(path, "commit", "--allow-empty", "-m", "token=abcdefgh")
        (path / "README.md").write_text("password=abcdefghi", encoding="utf-8")
        row, = projects.list_projects(self.cfg)
        self.assertEqual(row["description"], "[가림]")
        self.assertEqual(row["commit_subject"], "[가림]")
        data = (self.cfg.state_root() / "projects-cache.json").read_text(encoding="utf-8")
        self.assertNotIn("abcdefgh", data)

    def test_cache_hit_refresh_and_invalidation(self):
        """상태는 매번 읽고 설명은 지문과 TTL이 유효할 때만 재사용한다."""
        path = self.repo("test")
        readme = path / "README.md"
        with patch.object(projects, "_paragraph", wraps=projects._paragraph) as parse, \
                patch.object(projects.time, "time", return_value=1000) as clock:
            projects.list_projects(self.cfg)
            self.assertTrue((self.cfg.state_root() / "projects-cache.json").is_file())
            (path / "new").touch()
            self.assertTrue(projects.list_projects(self.cfg)[0]["dirty"])
            self.assertEqual(parse.call_count, 1)
            readme.write_text("새 소개", encoding="utf-8")
            self.assertEqual(projects.list_projects(self.cfg)[0]["description"], "새 소개")
            self.assertEqual(parse.call_count, 2)
            _git(path, "commit", "--allow-empty", "-m", "다음")
            self.assertEqual(projects.list_projects(self.cfg)[0]["commit_subject"], "다음")
            self.assertEqual(parse.call_count, 3)
            projects.list_projects(self.cfg, refresh=True)
            self.assertEqual(parse.call_count, 4)
            clock.return_value += 60
            projects.list_projects(self.cfg)
            self.assertEqual(parse.call_count, 5)

    def test_worktree_lifecycle(self):
        """재사용은 같은 브랜치에 한정하고 변경 파일이 있으면 제거하지 않는다."""
        root = self.repo("source")
        dest = self.projects / "isolated"
        branch = "chef/job_123456789abc/task"
        self.assertEqual(worktree.ensure(root, dest, branch), dest)
        self.assertEqual(worktree.ensure(root, dest, branch), dest)
        self.assertEqual(len(projects.list_projects(self.cfg)), 2)
        with self.assertRaises(ChefError) as err:
            worktree.ensure(root, dest, branch + "2")
        self.assertEqual(err.exception.code, "worktree_failed")
        with self.assertRaises(ChefError):
            worktree.remove(root, root)
        new = dest / "새 파일"
        new.write_bytes(b"x")
        self.assertEqual(worktree.changed_files(dest), ["새 파일"])
        self.assertEqual(worktree.changed_files(root), [])
        with self.assertRaises(ChefError):
            worktree.remove(root, dest)
        self.assertEqual(new.read_bytes(), b"x")
        new.unlink()
        worktree.remove(root, dest)
        self.assertFalse(dest.exists())
        self.assertEqual(worktree.ensure(root, dest, branch), dest)
        worktree.remove(root, dest)

    def test_worktree_opt_out_and_bad_destination(self):
        """비격리는 원본을 돌려주고 관련 없는 폴더는 변경하지 않는다."""
        root = self.repo("source")
        dest = self.repo("other")
        branch = "chef/job_123456789abc/task"
        with self.assertRaises(ChefError):
            worktree.ensure(root, dest, branch)
        with self.assertRaises(ChefError):
            worktree.remove(root, dest)
        self.assertTrue((dest / "first").exists())
        self.config.write_text('{"worktree_isolation":false}', encoding="utf-8")
        self.assertEqual(worktree.ensure(root, dest, branch, cfg=ChefConfig.load(self.root)), root)


if __name__ == "__main__":
    unittest.main()
