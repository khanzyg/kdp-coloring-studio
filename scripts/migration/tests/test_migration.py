"""Isolated migration rehearsals. No access to production DBs, services or remotes."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server_migrate as migrate


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


def load(path):
    return json.loads(path.read_bytes())


def directory_link(link, target):
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        subprocess.run(f'cmd.exe /d /c mklink /J "{link}" "{target}"', check=True, capture_output=True)
    else:
        os.symlink(target, link, target_is_directory=True)


class Sandbox(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="이전 검사 ", dir=Path(__file__).resolve().parent)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.map = self.root / "map.json"

    def cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", migrate.__file__, *map(str, args)],
                              capture_output=True)
        self.assertEqual(proc.returncode, code, msg=str(args[0]) + " " + proc.stderr.decode(errors="replace"))
        return json.loads(proc.stdout.decode("utf-8"))


class Skills(Sandbox):
    def setUp(self):
        super().setUp()
        self.real = self.home / ".agents/skills/한 글"
        write(self.real / "SKILL.md", "data")
        self.link = self.home / ".claude/skills/한 글"
        write(self.map, json.dumps({"schema": 1, "links": [
            {"link": ".claude/skills/한 글", "target": ".agents/skills/한 글", "kind": "dir"}]}))

    def run_map(self, *flags, code=0, verify=False):
        return self.cli("junctions-verify" if verify else "junctions-restore",
                        "--home", self.home, "--map", self.map, *flags, code=code)

    def test_exclusions_and_preexisting_broken_link(self):
        for name in (".git", "node_modules", "venv", ".venv", "__pycache__"):
            write(self.real / name / "ignored", "excluded")
        directory_link(self.link, self.real)
        directory_link(self.link.parent / "missing", self.home / "gone")
        out = self.root / "restored"
        info = self.cli("skills-export", "--home", self.home, "--out-dir", out, "--map-out", self.map)
        self.assertEqual(info["copied_files"], 1)
        self.home = out
        restored = self.run_map()
        self.assertEqual(restored["created"], 1)
        for result in (restored, self.run_map(verify=True)):
            self.assertEqual(result["skipped_broken"], [".claude/skills/missing"])
            self.assertEqual(result["total"], 1)

    def test_zip_long_skill(self):
        rel = Path(".agents/skills") / ("x" * 90) / ("y" * 90) / "SKILL.md"
        write(self.home / rel, "long")
        self.assertGreater(len(str(self.home / rel)), 260)
        stage = self.root / "stage"
        self.cli("skills-export", "--home", self.home, "--out-dir", stage, "--map-out", self.map)
        archive = self.root / "long.zip"
        self.cli("zip-dir", "--src", stage, "--out", archive)
        with zipfile.ZipFile(archive) as z:
            restored = z.extract(rel.as_posix(), self.root / "restored")
        self.assertEqual(Path(restored).read_bytes(), b"long")

    def test_export(self):
        directory_link(self.link, self.real)
        directory_link(self.link.parent / "missing", self.home / "gone")
        directory_link(self.home / ".grok/skills", self.root)
        write(self.home / "추가/test.txt", "xyz")
        out = self.root / "out"
        info = self.cli("skills-export", "--home", self.home, "--out-dir", out,
                        "--map-out", self.map, "--extra-rel", "추가")
        self.assertEqual((info["copied_files"], info["copied_bytes"], info["broken_links"]), (2, 7, 1))
        data = load(self.map)
        self.assertEqual(data["schema"], 1)
        self.assertEqual(len(data["links"]), 3)
        for item in data["links"]:
            for name in (item["link"], item["target"]):
                self.assertNotRegex(name, r"[:\\]|^/|\.\.")
        self.assertTrue(any(item.get("outside_home") for item in data["links"]))
        self.assertFalse((out / ".claude/skills/한 글").exists())
        self.assertEqual((out / ".agents/skills/한 글/SKILL.md").read_bytes(), b"data")

    def test_restore_dry_run_and_idempotence(self):
        self.assertEqual(self.run_map("--dry-run")["created"], 1)
        self.assertFalse(self.link.parent.exists())
        self.assertEqual(len(self.run_map(verify=True, code=2)["missing"]), 1)
        self.assertEqual(self.run_map()["created"], 1)
        self.assertEqual((self.link / "SKILL.md").read_bytes(), b"data")
        again = self.run_map()
        self.assertEqual((again["created"], again["ok"], again["total"]), (0, 1, 1))
        self.assertEqual(self.run_map(verify=True)["ok"], 1)

    def test_conflict_and_force(self):
        keep = write(self.link / "keep", "important")
        self.assertTrue(self.run_map(code=2)["conflicts"])
        self.run_map("--force", "--dry-run")
        self.assertTrue(keep.exists())
        self.run_map("--force")
        saved, = self.link.parent.glob("*.pre_migration_bak_*")
        self.assertEqual((saved / "keep").read_bytes(), b"important")
        self.assertEqual(self.run_map(verify=True)["ok"], 1)

    def test_repair_wrong_and_broken(self):
        other = self.home / "other"
        other.mkdir()
        directory_link(self.link, other)
        self.assertTrue(self.run_map(verify=True, code=2)["wrong_target"])
        self.assertEqual(self.run_map()["repaired"], 1)
        self.assertTrue(other.exists())
        self.real.rename(other / "moved")
        self.assertEqual(self.run_map(code=2)["broken"][0]["reason"], "target_missing")
        self.assertTrue(self.run_map(verify=True, code=2)["broken"])
        self.assertFalse(self.real.exists())

    def test_export_round_trip_long_path_and_broken_repair(self):
        link = self.home / ".gemini/skills" / ("긴" * 80) / ("x" * 96) / "new"
        link.parent.mkdir(parents=True)
        self.assertGreater(len(str(link)), 260)
        try:
            os.symlink(self.real, link, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            directory_link(link, self.real)
        out = self.root / "new home"
        self.cli("skills-export", "--home", self.home, "--out-dir", out, "--map-out", self.map)
        record, = load(self.map)["links"]
        self.assertEqual(record["target"], ".agents/skills/한 글")
        self.assertTrue(record["target_exists"])
        dest = out / record["link"]
        directory_link(dest, out / "gone")
        self.home = out
        self.assertEqual(self.run_map()["repaired"], 1)
        self.assertEqual(self.run_map(verify=True)["ok"], 1)
        self.assertEqual((dest / "SKILL.md").read_bytes(), b"data")

    def test_no_escape(self):
        outside = self.root / "outside"
        outside.mkdir()
        directory_link(self.home / "escape", outside)
        write(self.map, json.dumps({"links": [
            {"link": name, "target": ".agents/skills/한 글"}
            for name in ("escape/x", "../outside/x", str(outside / "x"), "C:/x")]}))
        self.assertEqual(len(self.run_map("--force", code=2)["broken"]), 4)
        self.assertFalse((outside / "x").exists())


class Paths(Sandbox):
    def test_variants_longest_match_and_json(self):
        home = r"C:\Users\YongMin"
        repo = home + r"\Desktop\kdp-coloring-studio"
        new = r"D:\새 폴더\공장"
        write(self.map, json.dumps(dict(old_home=home, new_home=r"D:\나", old_repo=repo, new_repo=new,
                                        extra=[dict(old=repo, new=new)])))
        text = "\r\n".join([repo.upper(), repo.replace("\\", "/"), repo.replace("\\", "\\\\"),
                            repo + "-old", repo + ".bak", home + r"\files"])
        raw = write(self.home / "한 글.ps1", text)
        obj = write(self.home / ".office_projects.json",
                    json.dumps({repo: [{"root": repo, "canonical_root": repo + "\\경로"}, 1]}).encode("utf-8-sig"))
        args = "paths-rewrite", "--root", self.home, "--map", self.map
        self.assertEqual(self.cli(*args, "--dry-run")["total_replacements"], 6)
        self.assertEqual(raw.read_bytes(), text.encode())
        self.assertEqual(load(obj)[repo][0]["root"], repo)
        self.assertEqual(self.cli(*args)["files_changed"], 2)
        self.assertEqual(raw.read_bytes().decode().split("\r\n"), [
            new, new.replace("\\", "/"), new.replace("\\", "\\\\"), repo + "-old",
            repo + ".bak", r"D:\나\files"])
        self.assertEqual(load(obj)[repo], [dict(root=new, canonical_root=new + "\\경로"), 1])

    def test_skips_and_invalid_json(self):
        write(self.map, '{"old_home":"C:/old","new_home":"D:/new"}')
        write(self.home / "portable/a.txt", "C:/old")
        write(self.home / "binary", "C:/old\0")
        write(self.home / "large.txt", "C:/old" + "x" * 5242880)
        raw = write(self.home / "bad.json", "[C:/old]")
        self.assertEqual(self.cli("paths-rewrite", "--root", self.home, "--map", self.map)["files_scanned"], 1)
        self.assertEqual(raw.read_bytes(), b"[D:/new]")


class Pack(Sandbox):
    def test_inline_credential_separation(self):
        config = self.root / "config"
        private = self.root / "private"
        value = "sk" + "-" + "ab" * 16
        write(config / "home/settings.json", json.dumps({"api_key": value}))
        bearer = "Bearer " + "aB34" * 4
        basic = "Basic " + "XY12" * 4
        write(config / "home/.codex/config.toml", 'headers = { Authorization = "' + bearer + '" }')
        write(config / "home/.gemini/config/mcp_config.json", json.dumps({"Authorization": bearer}))
        write(config / "home/.claude/settings.json", json.dumps({"Authorization": basic}))
        write(config / "repo/state.json", "{}")
        archive = self.root / "settings.zip"
        result = self.cli("zip-dir", "--src", config, "--out", archive, "--secrets-dir", private)
        self.assertEqual(result["protected_files"], 4)
        self.assertNotIn(value, json.dumps(result))
        self.assertEqual(load(private / "home/settings.json")["api_key"], value)
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.namelist(), ["repo/state.json"])

    def test_zip_manifest_and_tampering(self):
        write(self.home / "폴더/파일.txt", "한글")
        directory_link(self.home / "link", self.home / "폴더")
        pack = self.root / "pack"
        out = pack / "설정.zip"
        result = self.cli("zip-dir", "--src", self.home, "--out", out)
        self.assertEqual(result["sha256"], hashlib.sha256(out.read_bytes()).hexdigest())
        with zipfile.ZipFile(out) as archive:
            self.assertEqual(archive.namelist(), ["폴더/파일.txt"])
            self.assertEqual(archive.read("폴더/파일.txt").decode(), "한글")
        write(pack / "a.txt", "abcd")
        for name in ("skip.log", "manifest.sha256", "skip.tmp"):
            write(pack / name, "skip")
        manifest = pack / "manifest.json"
        write(self.map, '{"test": [1]}')
        build = "build-manifest", "--pack", pack, "--out", manifest, "--meta", self.map
        verify = "verify-manifest", "--root", pack, "--manifest", manifest
        self.assertEqual(self.cli(*build)["file_count"], 2)
        info = load(manifest)
        self.assertEqual(info["meta"], load(self.map))
        self.assertEqual([e["path"] for e in info["files"]], ["a.txt", "설정.zip"])
        self.cli(*build)
        self.assertEqual(info["files"], load(manifest)["files"])
        self.assertTrue(self.cli(*verify)["ok"])
        write(pack / "a.txt", "abce")
        self.assertEqual(self.cli(*verify, code=2)["failures"][0]["reason"], "sha256")
        write(pack / "a.txt", "abc")
        out.unlink()
        write(pack / "extra", "x")
        bad = self.cli(*verify, code=2)
        self.assertEqual(bad["extra_count"], 1)
        self.assertEqual([f["reason"] for f in bad["failures"]], ["size", "missing"])


class Database(Sandbox):
    def test_invalid_source_preserves_previous_backup(self):
        src = write(self.home / "broken.db", b"broken" * 200)
        out = write(self.home / "previous.db", b"previous")
        info = self.cli("db-backup", "--src", src, "--out", out, code=2)
        self.assertFalse(info["ok"])
        self.assertEqual(out.read_bytes(), b"previous")
        write(src, b"")
        self.cli("db-backup", "--src", src, "--out", out, code=2)
        self.assertEqual(out.read_bytes(), b"previous")

    def test_online_wal_and_truncated_copy(self):
        src = self.root / "수익 # 1%.db"
        out = self.root / "backup.db"
        schema = "SELECT * FROM sqlite_master ORDER BY name"
        with closing(sqlite3.connect(src)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
            db.execute("PRAGMA user_version=42")
            db.execute('CREATE TABLE "a""b" (x)')
            db.execute('INSERT INTO "a""b" VALUES (1), (2)')
            db.commit()
            db.execute('INSERT INTO "a""b" VALUES (3)')
            backup = self.cli("db-backup", "--src", src, "--out", out, "--report", self.map)
            self.assertEqual(backup, load(self.map))
            self.assertEqual(backup["integrity"], "ok")
            self.assertEqual(backup["user_version"], 42)
            self.assertEqual(backup["tables"], {'a"b': 2})
            db.commit()
            with closing(sqlite3.connect(out)) as copy:
                self.assertEqual(copy.execute(schema).fetchall(), db.execute(schema).fetchall())
                self.assertEqual(copy.execute('SELECT count(*) FROM "a""b"').fetchone()[0], 2)
        self.assertTrue(self.cli("db-verify", "--file", out)["ok"])
        write(out, out.read_bytes()[:256])
        self.assertFalse(self.cli("db-verify", "--file", out, code=2)["ok"])


class GitBackup(Sandbox):
    def setUp(self):
        super().setUp()
        from unittest.mock import patch
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        clean.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        env = patch.dict(os.environ, clean, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.remote = self.root / "remote.git"
        self.git("init", "--bare", self.remote)
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Migration Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("remote", "add", "origin", self.remote)
        self.commit("base", "base")
        self.git("push", "origin", "main")
        self.git("switch", "-c", "feature/한글")
        self.prefix = "backup/local-branches-20261220"
        self.ref = "refs/heads/" + self.prefix + "/feature/한글"
        self.push = "push-backup-branches", "--repo", self.home, "--prefix", self.prefix
        self.scan = "scan-git-secrets", "--repo", self.home, "--out", self.map

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.home, *args], stderr=subprocess.PIPE).decode().strip()

    def commit(self, path, content):
        write(self.home / path, content)
        self.git("add", "--", path)
        self.git("commit", "-m", "test")
        return self.git("rev-parse", "HEAD")

    def test_blocked_no_push_and_redaction(self):
        token = "sk-" + "aB9z" * 7
        sha = self.commit("설정 파일.txt", "first\n" + token)
        self.commit("설정 파일.txt", "removed")
        self.git("branch", "also-unpushed")
        dry = self.cli("scan-git-secrets", "--repo", self.home, code=2)
        self.assertEqual(dry["blocking_count"], 1)
        self.assertFalse(self.map.exists())
        self.cli(*self.scan, code=2)
        info = load(self.map)
        self.assertEqual(info["scanned_commits"], 2)
        hit, = info["blocking"]
        self.assertEqual((hit["commit"], hit["line"], hit["path"]), (sha, 2, "설정 파일.txt"))
        self.assertEqual(hit["sample"], token[:6] + "…")
        self.assertFalse(token in self.map.read_text(encoding="utf8"))
        result = self.cli(*self.push, code=2)
        self.assertTrue(result["blocked"])
        self.assertFalse(load(Path(result["report"]))["ok"])
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/backup/*"), "")

    def test_warnings_dry_run_push_and_unchanged(self):
        self.commit("config.py", 'password = "' + "test_fixture_token" + '"')
        self.commit("tests/demo", "gh" + "p_" + "Zr2" * 9)
        sha = self.commit("settings", "sk-" + "a" * 24)
        self.assertEqual(self.cli(*self.scan)["warning_count"], 3)
        self.assertTrue(load(self.map)["ok"])
        args = *self.push, "--remote", self.remote
        self.assertTrue(all(p["status"] == "skipped" for p in self.cli(*args, "--dry-run")["pushed"]))
        self.assertFalse(self.git("ls-remote", "origin", self.ref))
        self.assertTrue(self.cli(*args)["ok"])
        self.assertEqual(self.git("ls-remote", "origin", self.ref), sha + "\t" + self.ref)
        self.assertTrue(all(p["status"] == "unchanged" for p in self.cli(*args)["pushed"]))

    def test_tracked_remote_ff_and_divergence(self):
        self.commit("a", "first")
        self.assertEqual(self.cli(*self.push)["pushed"][0]["status"], "pushed")
        self.assertEqual(self.cli(*self.push)["pushed"][0]["status"], "unchanged")
        tip = self.commit("a", "second")
        self.assertEqual(self.cli(*self.push)["pushed"][0]["status"], "ff")
        self.git("switch", "-C", "feature/한글", "main")
        self.commit("other", "diverged")
        self.assertTrue(self.cli(*self.push, code=2)["conflicts"])
        self.assertEqual(self.git("ls-remote", "origin", self.ref), tip + "\t" + self.ref)

    def test_masked_filename_and_added_lines_only(self):
        token = "sk-" + "cD85" * 7
        self.commit("tracked", token + "\n")
        self.git("push", "origin", "HEAD:refs/heads/previous")
        self.commit("tracked", "clean")
        self.commit("path/" + token, b"\x00")
        self.cli(*self.scan, code=2)
        info = load(self.map)
        self.assertFalse(token in self.map.read_text(encoding="utf8"))
        hit, = info["blocking"]
        self.assertEqual(hit["kind"], "filename")
        self.assertEqual(hit["path"], "path/" + token[:6] + "…")

    def test_backup_exclusion_and_binary_filename(self):
        self.git("switch", "-c", "backup/ignored")
        self.commit(".env", "ignored")
        self.git("switch", "feature/한글")
        self.commit("keys/client_secret_1.json", b"\x00\xff")
        self.cli(*self.scan, code=2)
        report = load(self.map)
        self.assertEqual(report["scanned_commits"], 1)
        self.assertEqual(report["blocking"][0]["kind"], "filename")
        self.assertEqual(len(report["blocking"]), 1)


class Commands(Sandbox):
    def test_help_and_bad_arguments(self):
        for name in ("skills-export", "junctions-restore", "junctions-verify", "paths-rewrite",
                     "build-manifest", "verify-manifest", "scan-git-secrets", "push-backup-branches",
                     "db-backup", "db-verify", "zip-dir"):
            with self.subTest(name=name):
                cmd = [sys.executable, "-B", migrate.__file__, name]
                self.assertIn(b"--help", subprocess.check_output(cmd + ["--help"]))
                self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)
        self.assertFalse(self.cli("db-verify", "--file", self.root / "absent", code=1)["ok"])


class WindowsFormats(unittest.TestCase):
    def test_powershell_format(self):
        scripts = list(Path(migrate.__file__).parent.rglob("*.ps1"))
        self.assertGreaterEqual(len(scripts), 8)
        for script in scripts:
            data = script.read_bytes()
            self.assertTrue(data.startswith(b"\xef\xbb\xbf"), script)
            data.decode("utf-8-sig")
            self.assertNotIn(b"\n", data.replace(b"\r\n", b""), script)

    def test_bootstrap_format(self):
        data = Path(migrate.__file__).with_name("bootstrap.cmd").read_bytes()
        self.assertIn("chcp 65001 >nul", data.decode("ascii"))
        self.assertIn(b"\r\n", data)
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))


if __name__ == "__main__":
    unittest.main()
