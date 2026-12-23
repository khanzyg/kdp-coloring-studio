"""Publish only the public bridge origin on a separate, orphan Git branch."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
BRANCH = "tunnel-state"
REF = "refs/heads/" + BRANCH
FILE = "bridge_tunnel.json"
KST = timezone(timedelta(hours=9))
# Priority: 1 tailscale (Funnel) -> 2 ngrok -> 3 cloudflared (emergency) -> ssh (last resort).
PROVIDERS = ("tailscale", "ngrok", "cloudflared", "ssh")
_ORIGIN = re.compile(
    r"https://((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})"
    r"(?::([1-9][0-9]{0,4}))?/?", re.ASCII | re.IGNORECASE,
)


class _Failure(Exception):
    """Only fixed diagnostic labels, never subprocess output or user input."""


def _now():
    return datetime.now(KST)


def _origin(value):
    match = isinstance(value, str) and _ORIGIN.fullmatch(value)
    if not match or len(match[1]) > 253 or int(match[2] or 443) > 65535:
        raise _Failure("invalid origin")
    return value


def _validate_authority(machine_id, generation):
    if not isinstance(machine_id, str) or not re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", machine_id):
        raise _Failure("invalid machine id")
    if type(generation) is not int or generation < 0:
        raise _Failure("invalid generation")


def _authority(work):
    try:
        data = json.loads((work / "server_authority.json").read_text(encoding="utf-8-sig"))
        pair = data["machine_id"], data["generation"]
        _validate_authority(*pair)
        return pair
    except (OSError, ValueError, TypeError, KeyError, _Failure):
        return "", 0


def _payload(url, provider, ngrok_url, when, machine_id="", generation=0):
    if provider not in PROVIDERS:
        raise _Failure("invalid provider")
    payload = {
        "active_url": _origin(url),
        "provider": provider,
        "ngrok_url": "" if ngrok_url == "" else _origin(ngrok_url),
        "updated_at_kst": when.astimezone(KST).isoformat(timespec="seconds"),
    }
    if machine_id != "":
        _validate_authority(machine_id, generation)
        payload.update(machine_id=machine_id, generation=generation)
    elif type(generation) is not int or generation != 0:
        raise _Failure("generation requires machine id")
    return payload


def _last():
    # Never echo arbitrary text, extra fields or credentials from a damaged cache.
    try:
        path = ROOT / "_work" / "tunnel_state.last.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        when = datetime.fromisoformat(data["updated_at_kst"])
        clean = _payload(data["active_url"], data["provider"], data["ngrok_url"], when,
                         data.get("machine_id", ""), data.get("generation", 0))
        return clean if clean == data else {}
    except (OSError, ValueError, TypeError, KeyError, OverflowError, _Failure):
        return {}


@contextmanager
def _locked(work):
    # The OS releases this lock on exit, even if the watchdog kills the process.
    with (work / "tunnel_state.lock").open("a+b") as lock:
        limit = time.monotonic() + 7
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= limit:
                    raise _Failure("publisher busy") from None
                time.sleep(0.1)
        yield


def _authority_allows(remote, machine_id, generation):
    if remote is None or remote == "" or remote == {}:
        return True
    if not isinstance(remote, dict):
        raise _Failure("invalid remote state")
    owner = remote.get("machine_id")
    if owner in (None, ""):
        return True
    previous = remote.get("generation", 0)
    _validate_authority(owner, previous)
    if not machine_id:
        return False
    _validate_authority(machine_id, generation)
    return generation >= previous if owner == machine_id else generation > previous


def _push(payload):
    # Inherited Git variables (especially from hooks) must not redirect the
    # temporary worktree's index or override the anonymous commit identity.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", GCM_INTERACTIVE="never",
               GIT_SSH_COMMAND="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes")
    deadline = time.monotonic() + 42

    def git(*args, cwd=ROOT, ok=(0,), cleanup=False):
        timeout = 2 if cleanup else max(0.01, deadline - time.monotonic())
        try:
            result = subprocess.run(
                ["git", "-c", "user.name=Tunnel State", "-c", "user.email=bot@example.invalid",
                 "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false",
                 "-c", "push.gpgSign=false", "-c", "push.followTags=false", *args],
                cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired):
            raise _Failure("git " + args[0]) from None
        if result.returncode not in ok:
            raise _Failure("git " + args[0])
        try:
            return result.stdout.decode("utf-8").strip()
        except UnicodeDecodeError:
            raise _Failure("invalid git output") from None

    def check_tree(oid):
        tree = git("ls-tree", "-z", oid)
        # ls-tree emits names in sorted order. The main bridge file is
        # required, and the independent tunnel may have one companion blob.
        regular_blob = r"100644 blob (?:[0-9a-f]{40}|[0-9a-f]{64})\t"
        allowed = (regular_blob + re.escape(FILE) + r"\x00"
                   + "(?:" + regular_blob + r"noncf_tunnel\.json\x00)?")
        if not re.fullmatch(allowed, tree):
            raise _Failure("unexpected branch contents")

    local = git("rev-parse", "--verify", "--quiet", REF, ok=(0, 1))
    lines = git("ls-remote", "--refs", "origin", REF)
    remote = lines.split()[0] if lines else ""
    if remote and not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", remote):
        raise _Failure("invalid remote ref")
    if remote:
        git("fetch", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules",
            "origin", remote)
        check_tree(remote)
        raw = git("show", remote + ":" + FILE)
        try:
            authority = json.loads(raw) if raw else {}
        except ValueError:
            raise _Failure("invalid remote JSON") from None
        if not isinstance(authority, dict) or not _authority_allows(
                authority, payload.get("machine_id"), payload.get("generation", 0)):
            raise _Failure("remote authority denied")
    if local:
        check_tree(local)
        if not remote:
            raise _Failure("unpublished branch")
        if local != remote:
            git("merge-base", "--is-ancestor", local, remote)

    with tempfile.TemporaryDirectory(prefix="tunnel_state.", dir=ROOT / "_work") as tmp:
        def here(*args):
            return git(*args, cwd=tmp)

        added = False
        try:
            if local:
                git("worktree", "add", tmp, BRANCH)
            elif remote:
                git("worktree", "add", "-b", BRANCH, tmp, remote)
            else:
                git("worktree", "add", "--detach", tmp)
            added = True
            if not remote:
                here("checkout", "--orphan", BRANCH)
                here("rm", "-rf", "--ignore-unmatch", "--", ".")
            elif local and local != remote:
                here("merge", "--ff-only", "--no-edit", remote)

            body = json.dumps(payload, ensure_ascii=True)
            (Path(tmp) / FILE).write_bytes((body + "\n").encode("ascii"))
            here("add", "--", FILE)
            if not here("diff", "--cached", "--name-only"):
                return  # Identical remote payload, e.g. after a lost cache write.
            here("commit", "-m", "Update public bridge origin")
            new = here("rev-parse", "HEAD")
            try:
                check_tree(new)
                if here("show", "HEAD:" + FILE) != body:
                    raise _Failure("unexpected committed data")
                here("push", *([] if remote else ["-u"]), "origin", BRANCH)
            except Exception:
                # Undo only our own unpublished tip. Compare-and-swap protects
                # another writer; a new orphan had no previous local ref.
                git("update-ref", REF, remote or "0" * len(new), new, cleanup=True)
                raise
        finally:
            try:
                if added or (Path(tmp) / ".git").is_file():
                    git("worktree", "remove", "--force", tmp, cleanup=True)
            finally:
                # Never expire unrelated worktrees (including offline drives).
                git("worktree", "prune", "--expire=never", cleanup=True)


def publish(url: str, provider: str, ngrok_url: str = "", machine_id=None, generation=None) -> bool:
    """Return True for a confirmed push or a fresh, identical cached success."""
    work = ROOT / "_work"
    try:
        work.mkdir(exist_ok=True)
        with _locked(work):
            now = _now()
            if machine_id is None and generation is None:
                # Launch and watchdog can publish before cutover has verified the public URL.
                if (work / "migration" / "publish.pending").exists():
                    return False
                machine_id, generation = _authority(work)
            elif machine_id is None:
                raise _Failure("generation requires machine id")
            elif generation is None:
                generation = 0
            payload = _payload(url, provider, ngrok_url, now, machine_id, generation)
            last = _last()
            if last and all(last.get(k) == payload.get(k) for k in (
                    "active_url", "provider", "ngrok_url", "machine_id", "generation")):
                age = (now - datetime.fromisoformat(last["updated_at_kst"])).total_seconds()
                if 0 <= age < 300:
                    return True
            _push(payload)
            with tempfile.TemporaryDirectory(prefix="tunnel_state.", dir=work) as tmp:
                saved = Path(tmp) / "tunnel_state.last.json"
                saved.write_text(json.dumps(payload) + "\n", encoding="utf-8")
                saved.replace(work / saved.name)
        return True
    except Exception as error:
        reason = str(error) if isinstance(error, _Failure) else "publish error"
        try:
            with (work / "tunnel_state.log").open("a", encoding="utf-8") as log:
                log.write(f"{datetime.now(KST).isoformat(timespec='seconds')} {reason}\n")
        except OSError:
            pass
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--publish", action="store_true")
    mode.add_argument("--status", action="store_true")
    parser.add_argument("--url")
    parser.add_argument("--provider", metavar="tailscale|ngrok|cloudflared|ssh")
    parser.add_argument("--ngrok-url", default="")
    parser.add_argument("--machine-id")
    parser.add_argument("--generation", type=int)
    args = parser.parse_args(argv)
    if args.status:
        print(json.dumps(_last()))
        return 0
    if args.generation is not None and not args.machine_id:
        return 1
    return 0 if publish(args.url, args.provider, args.ngrok_url, args.machine_id, args.generation) else 1


if __name__ == "__main__":
    raise SystemExit(main())
