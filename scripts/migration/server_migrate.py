"""Portable server migration commands for Python 3.9+. All results are UTF-8 JSON."""
import argparse
import ast
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatchcase
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import zipfile


def now():
    return datetime.now(timezone(timedelta(hours=9)))


def read_json(path):
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream)


@contextmanager
def staging(out):
    """Publish only closed, complete files on the same volume."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp) / "data.tmp"
        yield path
        os.replace(path, out)


def save_json(path, data):
    with staging(path) as temp:
        temp.write_bytes((json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode())


def is_link(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    mount_point = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", None) == mount_point


def relative(value):
    # Validate Windows maps even when running a rehearsal on POSIX.
    parts = value.replace("\\", "/").split("/")
    if any(p in ("", ".", "..") or ":" in p or p.endswith((" ", "."))
           or PureWindowsPath(p).is_reserved() for p in parts):
        raise ValueError("unsafe relative path")
    return Path(*parts)


def child(root, rel):
    path = root
    for part in relative(rel).parts:
        if path != root and is_link(path):
            raise ValueError("linked parent")
        path /= part
    return path


def walk(path, skip=()):
    """Yield (path, kind) without descending through reparse points."""
    if is_link(path):
        yield path, "link"
    elif path.is_file():
        yield path, "file"
    elif path.is_dir() and path.name.lower() not in skip:
        yield path, "dir"
        with os.scandir(path) as entries:
            children = sorted(entries, key=lambda item: item.name)
        for entry in children:
            if (entry.is_dir(follow_symlinks=False) or entry.is_file(follow_symlinks=False)
                    or is_link(Path(entry.path))):
                yield from walk(Path(entry.path), skip)


def files(root, skip=()):
    if not root.is_dir() or is_link(root):
        raise NotADirectoryError()
    for path, kind in walk(root, skip):
        if kind == "file":
            yield path


def link_target(path):
    raw = os.readlink(path)
    if os.name == "nt":
        if raw.startswith("\\\\?\\UNC\\"):
            raw = "\\\\" + raw[8:]
        elif raw.startswith("\\\\?\\"):
            raw = raw[4:]
    return Path(os.path.abspath(path.parent / raw))


ROOTS = [f".{name}/skills" for name in ("agents", "claude", "codex", "gemini", "grok")]
ROOTS += [".agents/" + name for name in (
    "skill-sources", ".skill-lock.json", "VIDEO_SKILLS.md",
    "VIDEO_SKILLS_MANIFEST.json", "INSTAGRAM_SKILLS_MANIFEST.json")]


def excluded_skill_file(path):
    name = path.name.lower()
    return (name in {"auth.json", ".credentials.json", "oauth_creds.json", ".claude.json",
                     ".office_bridge.token", ".office_bridge.tunnel", ".office_bridge.failover.json",
                     "tunnel_state.last.json", ".ui_token", "cookies"}
            or name.endswith((".dpapi", ".lock", ".pid", ".log", ".tmp")))


SKILL_SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__"}


def skills_export(args):
    home, out = args.home.resolve(strict=True), args.out_dir.resolve()
    roots = []
    links = []
    count = size = broken = 0
    seen = set()
    for name in dict.fromkeys(ROOTS + args.extra_rel):
        root = child(home, name)
        if not is_link(root) and not root.exists():
            continue
        if out.is_relative_to(root) or root.is_relative_to(out):
            raise ValueError("overlapping export")
        roots.append(root.relative_to(home).as_posix())
        for path, kind in walk(root, SKILL_SKIP):
            if path.name.lower() in SKILL_SKIP or (kind != "dir" and excluded_skill_file(path)):
                continue
            if path in seen:
                continue
            seen.add(path)
            rel = path.relative_to(home).as_posix()
            if kind == "link":
                target = link_target(path)
                exists = target.exists()
                broken += int(not exists)
                directory = target.is_dir() if exists else (
                    os.name != "nt" or bool(path.lstat().st_file_attributes &
                                            stat.FILE_ATTRIBUTE_DIRECTORY))
                record = dict(link=rel, kind="dir" if directory else "file",
                              target_exists=exists)
                if target.is_relative_to(home) and target != home:
                    record["target"] = target.relative_to(home).as_posix()
                else:
                    record.update(target="", outside_home=True)
                links.append(record)
                continue
            dest = child(out, rel)
            if is_link(dest):
                raise ValueError("linked destination")
            if kind == "dir":
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest, follow_symlinks=False)
                count += 1
                size += dest.stat().st_size
    counts = dict(copied_files=count, copied_bytes=size, broken_links=broken)
    save_json(args.map, dict(schema=1, generated_at=now().isoformat(), roots=roots,
                             links=links, **counts))
    return dict(map_out=str(args.map), skipped_broken=broken, **counts)


def create_link(path, target, directory):
    if os.name == "nt" and directory:
        # Disable AutoRun and delayed expansion. Expand quoted paths only once.
        subprocess.run('cmd.exe /d /v:off /c mklink /J "%MIG_LINK%" "%MIG_TARGET%"',
                       env=dict(os.environ, MIG_LINK=str(path), MIG_TARGET=str(target)),
                       capture_output=True, check=True)
    else:
        os.symlink(target, path, target_is_directory=directory)


def junctions(args):
    home = args.home.resolve(strict=True)
    verify = args.command == "junctions-verify"
    result = dict(total=0, ok=0, broken=[], skipped_broken=[])
    if verify:
        result.update(missing=[], wrong_target=[])
    else:
        result.update(created=0, repaired=0, conflicts=[])
    for item in read_json(args.map)["links"]:
        if item.get("target_exists") is False:
            result["skipped_broken"].append(item["link"])
            continue
        if item.get("outside_home"):
            continue
        result["total"] += 1
        name = item["link"]

        def fail(reason):
            result["broken"].append(dict(link=name, reason=reason))

        try:
            link = child(home, name)
            target = child(home, item["target"])
            if not target.resolve().is_relative_to(home) or target.is_relative_to(link):
                raise ValueError("unsafe target")
        except (ValueError, RuntimeError):
            fail("unsafe_path")
            continue
        directory = item.get("kind", "dir") == "dir"
        linked = is_link(link)
        if verify and not linked:
            result["missing"].append(name)
            continue
        if not (target.is_dir() if directory else target.is_file()):
            fail("target_missing")
            continue
        if linked and link_target(link) == target and link.exists():
            result["ok"] += 1
            continue
        if verify:
            if link.exists():
                result["wrong_target"].append(name)
            else:
                fail("target_missing")
            continue
        conflict = not linked and link.exists()
        if conflict and not args.force:
            result["conflicts"].append(name)
            continue
        if not args.dry_run:
            link.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if conflict:
                backup = link.with_name(link.name + now().strftime(".pre_migration_bak_%Y%m%d%H%M%S%f"))
                if os.path.lexists(backup):
                    raise FileExistsError()
                link.rename(backup)
            elif linked:
                if os.name == "nt" and not link.is_symlink():
                    link.rmdir()
                else:
                    link.unlink()
            try:
                create_link(link, target, directory)
            except (OSError, subprocess.CalledProcessError):
                if backup and not os.path.lexists(link):
                    backup.rename(link)
                fail("creation_failed")
                continue
        result["repaired" if linked else "created"] += 1
    return result


def path_replacer(config):
    pairs = [(config.get("old_" + key), config.get("new_" + key))
             for key in ("repo", "revenue", "home")]
    pairs.extend((item.get("old"), item.get("new")) for item in config.get("extra", []))
    variants = {}
    for old, new in pairs:
        if not old or not new:
            continue
        for separator in ("\\", "/", "\\\\"):
            before, after = (s.replace("\\", "/").replace("/", separator) for s in (old, new))
            variants.setdefault(before.lower(), after)
    if not variants:
        return lambda s: (s, 0)
    pattern = re.compile("|".join(map(re.escape, sorted(variants, key=len, reverse=True))), re.I)

    def replace(text):
        count = 0

        def match_path(match):
            nonlocal count
            # Check after the longest match so a sibling like repo-old cannot
            # fall back to rewriting the shorter home prefix.
            if match.end() < len(text):
                char = text[match.end()]
                if char.isalnum() or char in "_.-":
                    return match[0]
            new = variants.get(match[0].lower(), match[0])
            count += int(new != match[0])
            return new

        return pattern.sub(match_path, text), count

    return replace


def paths_rewrite(args):
    replace = path_replacer(read_json(args.map))
    changes = []
    scanned = total = 0
    map_path = args.map.resolve()
    for path in files(args.root, ("portable", ".git")):
        if path.resolve() == map_path or path.stat().st_size > 5 * 1024 * 1024:
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
        scanned += 1
        count = 0

        def visit(value):
            nonlocal count
            if isinstance(value, str):
                value, n = replace(value)
                count += n
            elif isinstance(value, list):
                return [visit(item) for item in value]
            elif isinstance(value, dict):
                return {key: visit(item) for key, item in value.items()}
            return value

        if path.suffix.lower() == ".json":
            try:
                updated = json.dumps(visit(json.loads(text)), ensure_ascii=False, indent=1)
            except json.JSONDecodeError:
                updated = visit(text)
        else:
            updated = visit(text)
        if count:
            total += count
            changes.append(dict(file=path.relative_to(args.root).as_posix(), replacements=count))
            if not args.dry_run:
                encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
                with staging(path) as temp:
                    temp.write_bytes(updated.encode(encoding))
                    shutil.copymode(path, temp)
    return dict(files_scanned=scanned, files_changed=len(changes),
                total_replacements=total, changes=changes, dry_run=args.dry_run)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pack_files(root, exclude):
    exclude = exclude.resolve()
    return {p.relative_to(root).as_posix(): p for p in files(root)
            if p.name.lower() not in ("manifest.json", "manifest.sha256")
            and not p.name.lower().endswith((".log", ".tmp")) and p.resolve() != exclude}


def build_manifest(args):
    meta = read_json(args.meta) if args.meta else {}
    if not isinstance(meta, dict):
        raise ValueError("invalid metadata")
    entries = [dict(path=name, size=p.stat().st_size, sha256=sha256(p))
               for name, p in sorted(pack_files(args.pack, args.out).items())]
    summary = dict(file_count=len(entries), total_bytes=sum(e["size"] for e in entries))
    save_json(args.out, dict(schema=1, created_at_kst=now().isoformat(),
                             files=entries, meta=meta, **summary))
    return dict(ok=True, out=str(args.out), **summary)


def verify_manifest(args):
    actual = pack_files(args.root, args.manifest)
    entries = read_json(args.manifest)["files"]
    failures = []
    for entry in entries:
        name = entry["path"]
        path = actual.pop(name, None)
        if path is None:
            reason = "missing"
        elif path.stat().st_size != entry["size"]:
            reason = "size"
        elif sha256(path) != entry["sha256"]:
            reason = "sha256"
        else:
            continue
        failures.append(dict(path=name, reason=reason))
    return dict(ok=not failures, checked=len(entries), failures=failures, extra_count=len(actual))


def protect_settings(root, private):
    """Separate inline credentials from the unencrypted archive, never print matches."""
    if private.is_relative_to(root) or root.is_relative_to(private):
        raise ValueError("overlapping staging")
    moved = 0
    assignment = re.compile(
        r"""(?i)(?:password|passwd|secret|api[_-]?key|token|authorization)["']?\s*[:=]\s*["']?([^\s"',}]{8,})""")
    for path in list(files(root)):
        rel = path.relative_to(root)
        if rel.parts[0] not in {"home", "repo", "appdata", "revenue", "env_user.json"}:
            continue
        if path.suffix.lower() in {".exe", ".db", ".dll", ".png", ".jpg", ".mp4", ".zip"}:
            continue
        with path.open("rb") as stream:
            tail = ""
            while chunk := stream.read(256 * 1024):
                text = tail + chunk.decode("utf-8", "ignore")
                if TOKEN.search(text) or assignment.search(text) or re.search(r"://[^/\s:@]+:[^/\s@]+@", text):
                    target = child(private, rel.as_posix())
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists() or is_link(target):
                        raise ValueError("duplicate sensitive file")
                    break
                tail = text[-512:]
            else:
                continue
        path.rename(target)
        moved += 1
    return moved


def zip_dir(args):
    count = 0
    output = args.out.resolve()
    protected = protect_settings(args.src.resolve(), args.secrets_dir.resolve()) if args.secrets_dir else 0
    with staging(args.out) as temp:
        excluded = {temp.resolve(), output}
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in files(args.src):
                if path.resolve() in excluded:
                    continue
                archive.write(path, path.relative_to(args.src).as_posix())
                count += 1
        summary = dict(ok=True, out=str(args.out), file_count=count,
                       bytes=temp.stat().st_size, sha256=sha256(temp))
        if args.secrets_dir:
            summary["protected_files"] = protected
    return summary


def open_readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def db_info(path):
    info = dict(ok=False, size=path.stat().st_size, integrity="failed", user_version=None, tables={})
    try:
        with closing(open_readonly(path)) as db:
            db.execute("BEGIN")
            if not info["size"] or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                return info
            version = db.execute("PRAGMA user_version").fetchone()[0]
            tables = {}
            for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                    "AND name NOT LIKE 'sqlite_%' ORDER BY name"):
                quoted = '"' + name.replace('"', '""') + '"'
                tables[name] = db.execute("SELECT count(*) FROM " + quoted).fetchone()[0]
            info.update(ok=True, integrity="ok", tables=tables, user_version=version)
    except sqlite3.DatabaseError:
        pass
    return info


def db_backup(args):
    src, out = args.src.resolve(strict=True), args.out.resolve()
    if src == out or (args.report and args.report.resolve() in (src, out)):
        raise ValueError("overlapping database paths")
    if any(os.path.exists(str(out) + suffix) for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("destination in use")
    result = dict(src=str(args.src), out=str(args.out), ok=False, integrity="failed",
                  size=0, user_version=None, tables={})
    try:
        with staging(args.out) as temp:
            if not src.stat().st_size:
                raise sqlite3.DatabaseError()
            with closing(open_readonly(src)) as source, closing(sqlite3.connect(temp)) as dest:
                source.backup(dest)
            result.update(db_info(temp))
            if not result["ok"]:
                raise sqlite3.DatabaseError()
    except sqlite3.DatabaseError:
        result["ok"] = False
    if args.report:
        save_json(args.report, result)
    return result


SENSITIVE_NAMES = (
    "*.dpapi", ".env", ".env.*", "id_rsa", "id_ed25519", "*.pem", "*.pfx", "*.p12",
    "*.key", "*.kdbx", "auth.json", ".credentials.json", "oauth_creds.json",
    "credentials.json", "token.json", "client_secret*.json",
)
TOKEN = re.compile(
    r"(?P<private_key>-----BEGIN [A-Z ]*PRIVATE KEY-----)"
    r"|(?P<authorization>(?i:\bBearer\s+[A-Za-z0-9._~+/=-]{8,}|\bBasic\s+[A-Za-z0-9+/=]{8,}))"
    r"|(?P<api_token>sk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,})"
    r"|(?P<github>gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"
    r"|(?P<google>AIza[0-9A-Za-z_-]{30,})"
    r"|(?P<slack>xox[baprs]-[0-9A-Za-z-]{10,})"
    r"|(?P<aws>AKIA[0-9A-Z]{16})"
    r"|(?P<oauth>ya29\.[0-9A-Za-z_-]{20,})"
    r"|(?P<jwt>eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,})"
)
ASSIGN = re.compile(r"""(?i)(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\s*[:=]\s*['"]([^'"\s]{12,})['"]""")
TEST_PATH = re.compile(r"(^|/)(tests?/|test_[^/]*$|spec)", re.I)
PLACEHOLDER = re.compile(
    r"test|fixture|example|dummy|fake|sample|placeholder|mock|secret123|your-|\*{3}|\.{3}", re.I)
PREFIX = re.compile(r"^(?:sk-(?:proj-|ant-)?|gh[pousr]_|github_pat_|AIza|xox[baprs]-|AKIA|ya29\.)")


def masked(value):
    return value[:6] + "…"


def safe_path(path):
    path = ASSIGN.sub(lambda m: masked(m[1]), path)
    return TOKEN.sub(lambda m: masked(m[0]), path)


def git(repo, *args, allowed=(0,)):
    proc = subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=false", *args],
                          capture_output=True, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    if proc.returncode not in allowed:
        # Never forward git stderr, command arguments or patch text.
        raise RuntimeError("git " + args[0])
    return proc.stdout.decode("utf-8", errors="replace")


def additions(patch):
    """Parse zero-context hunks. A source line may itself start with '++'."""
    path = None
    number = None
    for line in patch.split("\n"):
        if line.startswith("diff --git "):
            path = number = None
        elif number is None and line.startswith("+++ "):
            name = line[4:].rstrip("\t")
            if name.startswith('"'):
                name = ast.literal_eval(name)
            path = name[2:] if name.startswith("b/") else name
        elif line.startswith("@@ "):
            number = int(re.search(r" \+(\d+)", line)[1])
        elif number is not None and line.startswith("+"):
            yield path or "", number, line[1:]
            number += 1
        elif number is not None and line.startswith(" "):
            number += 1


def scan_commit(repo, sha, report):
    date = git(repo, "show", "-s", "--format=%cI", sha).strip()
    seen = set()

    def record(path, rule, value, line=None):
        item = dict(commit=sha, short=sha[:10], date=date, path=safe_path(path),
                    kind="content" if line else "filename", rule=rule, sample=masked(value))
        if line:
            item["line"] = line
        key = path, rule, line, value
        if key in seen:
            return
        seen.add(key)
        payload = PREFIX.sub("", value)
        warning = (TEST_PATH.search(path) or PLACEHOLDER.search(value)
                   or (len(payload) >= 8 and len(set(payload)) == 1))
        report["warnings" if warning else "blocking"].append(item)
        report["summary_by_rule"][rule] += 1

    def check(path, text, line=None):
        for match in TOKEN.finditer(text):
            record(path, match.lastgroup, match[0], line)
        for match in ASSIGN.finditer(text):
            record(path, "assignment", match[1], line)

    names = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-z", "-r",
                "--root", "-m", "--no-renames", sha)
    for path in sorted(set(names.split("\0")) - {""}):
        name = path.split("/")[-1]
        if any(fnmatchcase(name.lower(), pattern) for pattern in SENSITIVE_NAMES):
            record(path, "sensitive_filename", name)
        check(path, path)
    patch = git(repo, "show", "--format=", "--no-ext-diff", "--no-textconv", "--unified=0",
                "--no-color", "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", "-m", sha)
    for path, number, text in additions(patch):
        check(path, text, number)


def scan(args):
    repo, remote = args.repo, args.remote
    if not remote or remote.startswith("-") or any(c in remote for c in "*?["):
        raise ValueError("invalid remote")
    branches = []
    commits = {}
    tips = {}
    # Pin the tips used for both rev-list and push, even if a branch moves mid-scan.
    refs = git(repo, "for-each-ref", "--format=%(refname:strip=2) %(objectname)", "refs/heads/")
    for entry in refs.splitlines():
        name, sha = entry.rsplit(" ", 1)
        if name.startswith("backup/"):
            continue
        unique = git(repo, "rev-list", sha, "--not", "--remotes=" + remote).splitlines()
        branches.append(dict(name=safe_path(name), unique_commits=len(unique)))
        commits.update(dict.fromkeys(unique))
        tips[name] = sha, len(unique)
    report = dict(repo=safe_path(str(repo)), scanned_commits=len(commits), branches=branches,
                  blocking=[], warnings=[], summary_by_rule=Counter())
    for sha in commits:
        scan_commit(repo, sha, report)
    report["ok"] = not report["blocking"]
    return report, tips


def scan_git_secrets(args):
    report, _ = scan(args)
    if args.out:
        save_json(args.out, report)
    return dict(ok=report["ok"], scanned_commits=report["scanned_commits"],
                blocking_count=len(report["blocking"]), warning_count=len(report["warnings"]),
                summary_by_rule=report["summary_by_rule"], out=str(args.out))


def clean_ref(value):
    value = re.sub(r"[\s~^:?*\[\\\x00-\x1f\x7f]|@\{", "-", value)
    return "/".join(re.sub(r"\.{2,}|\.lock$", "-", part.strip("."))
                    for part in value.split("/") if part.strip("."))


def push_backup_branches(args):
    repo, remote = args.repo, args.remote
    report, tips = scan(args)
    prefix = clean_ref(args.prefix)
    if not prefix:
        raise ValueError("invalid prefix")
    result = dict(ok=report["ok"], prefix=safe_path(prefix), pushed=[], conflicts=[],
                  blocked=not report["ok"], blocking_count=len(report["blocking"]))
    if not report["ok"]:
        if args.dry_run:
            result["report"] = report
        else:
            path = Path(git(repo, "rev-parse", "--absolute-git-dir").strip()) / "migration-blocked.json"
            save_json(path, report)
            result["report"] = str(path)
        return result

    def remote_sha(ref):
        lines = git(repo, "ls-remote", "--refs", remote, ref)
        return next((s.split("\t")[0] for s in lines.splitlines() if s.endswith("\t" + ref)), None)

    for branch, (sha, count) in tips.items():
        name = f"{prefix}/{clean_ref(branch)}"
        ref = f"refs/heads/{name}"
        git(repo, "check-ref-format", ref)
        # A successful push can make unique_commits zero on the next run.
        if not count and not git(repo, "rev-parse", "--verify", "--quiet",
                                 f"refs/remotes/{remote}/{name}", allowed=(0, 1)):
            continue
        before = remote_sha(ref)
        item = dict(branch=safe_path(branch), ref=safe_path(ref), sha=sha)
        if before == sha:
            status = "unchanged"
        elif not count:
            continue
        elif before and git(repo, "merge-base", before, sha, allowed=(0, 1, 128)).strip() != before:
            result["conflicts"].append(dict(**item, reason="diverged"))
            continue
        elif args.dry_run:
            status = "skipped"
        else:
            try:
                git(repo, "push", "--no-verify", "--no-follow-tags", remote, f"{sha}:{ref}")
                if remote_sha(ref) != sha:
                    raise RuntimeError("remote mismatch")
            except RuntimeError:
                result["conflicts"].append(dict(**item, reason="push_or_verify_failed"))
                continue
            status = "ff" if before else "pushed"
        result["pushed"].append(dict(**item, status=status))
    result["ok"] = not result["conflicts"]
    return result


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)

    def command(name, handler, paths, dry_run=False):
        sub = commands.add_parser(name)
        sub.set_defaults(handler=handler)
        for flag in paths.split():
            sub.add_argument("--" + flag, type=Path, required=True)
        if dry_run:
            sub.add_argument("--dry-run", action="store_true")
        return sub

    export = command("skills-export", skills_export, "home out-dir")
    export.add_argument("--map-out", type=Path, dest="map", required=True)
    export.add_argument("--extra-rel", action="extend", nargs="+", default=[])
    command("junctions-restore", junctions, "home map", True).add_argument("--force", action="store_true")
    command("junctions-verify", junctions, "home map")
    command("paths-rewrite", paths_rewrite, "root map", True)
    command("build-manifest", build_manifest, "pack out").add_argument("--meta", type=Path)
    command("verify-manifest", verify_manifest, "manifest root")
    scan_cmd = command("scan-git-secrets", scan_git_secrets, "repo")
    scan_cmd.add_argument("--out", type=Path)
    push_cmd = command("push-backup-branches", push_backup_branches, "repo", True)
    push_cmd.add_argument("--prefix", required=True)
    for sub in (scan_cmd, push_cmd):
        sub.add_argument("--remote", default="origin")
    command("db-backup", db_backup, "src out").add_argument("--report", type=Path)
    command("db-verify", lambda a: dict(file=str(a.file), **db_info(a.file)), "file")
    command("zip-dir", zip_dir, "src out").add_argument("--secrets-dir", type=Path)
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = args.handler(args)
        failed = result.get("ok") is False
        if args.command.startswith("junctions-"):
            failed = any(result.get(key) for key in ("broken", "missing", "wrong_target", "conflicts"))
        code = 2 if failed else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError,
            sqlite3.Error, subprocess.SubprocessError, SyntaxError, OverflowError) as error:
        # Exceptions can include credentials, git URLs, and unredacted input.
        result = dict(ok=False, command=args.command, error=type(error).__name__)
        if isinstance(error, OSError):
            result["errno"] = error.errno
        code = 1
    print(json.dumps(result, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
