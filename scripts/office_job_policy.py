"""Orchestration policy for jobs accepted by the PC office bridge."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys

import local_council
from office_generate_image import detect_mime


GEMINI_NEON_HIGH = "gemini-4-neon-high"
GEMINI_IMAGE_MODEL = "gemini-nano-banana-3"
IMAGE_TASK = "image"
DELEGATION_APPROVAL = "automatic"
AMBIGUOUS_TIER = "higher"
TIER_RANK = {"fast": 0, "balanced": 1, "high": 2}
IMAGE_HELPER = Path(__file__).with_name("office_generate_image.py").resolve()
POLICY_SCRIPT = Path(__file__).resolve()
MEDIA_SUFFIX = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}

ORCHESTRATION = f"""\
[브리지 운영 원칙 — 지휘자(간부)와 직원(서브에이전트) 분리]
위임 승인: {DELEGATION_APPROVAL}. 모호한 배정의 모델 등급: {AMBIGUOUS_TIER}.
이 브리지 작업의 승인된 범위 안에서는 별도 고용 승인이나 용민 님의 회신을 기다리지 말고,
필요한 직원을 자동 배정합니다. 단순 확인은 직접 하고, 위임할 때는 직원마다 단일 책임,
허용 도구, 산출물과 검증 방법을 지정하세요. 적합한 등급이 애매하면 허용된 후보 중 상위 등급을
고르세요. 명시적으로 지정된 모델·강도, 시간·호출·비용 한도, 작업 영역과 권한을 지키세요.
이 정책은 고용 판단에만 적용됩니다. 기존 도구 승인, 인증, 쓰기 권한, 공개 권한과 비용 승인에는
각각 원래의 기준이 적용됩니다. 이 범위에서 위임할 수 없는 일은 해당 부분의 사유를 기록하고
독립적으로 진행 가능한 일을 마치세요. 실제 배정과 검증 결과를 구분해 보고하세요."""

READ_ONLY = """\
이 읽기 전용 작업에서 위임할 경우 읽기 전용이 보장되는 도구만 사용하세요. 보장할 수 없으면
현재 자격으로 검토를 마치세요. 이미지 생성·편집 요청은 실행 없이 검토할 수 있습니다."""

WRITE = f"""\
위임 후보가 여러 등급에 걸쳐 애매하면 `python -B -X utf8 \"{POLICY_SCRIPT}\" --resolve-tier`에
실제로 사용 가능하고 허용된 후보만 JSON 배열로 보내세요. 항목은 `model`, `effort`, `tier`
를 포함하며 등급은 fast, balanced, high입니다. 동급은 배열에 앞서 둔 후보가 우선입니다.
제미나이 이미지 생성·편집이 실제 산출물인 경우에는 Gemini 4 Neon 높음({GEMINI_NEON_HIGH})으로
기획·검수하고 이미지 호출에는 Nano Banana 3({GEMINI_IMAGE_MODEL})을 정확히 지정하세요.
이미지 생성 요청이 기존 Google Gemini Developer API 경로와 비용 범위를 허용하면
`python -B -X utf8 \"{IMAGE_HELPER}\" --output <새 이미지 경로>`를 우선 사용하세요.
이미지 프롬프트는 UTF-8 표준입력을 통해 전달하고, 도구가 출력한 JSON의 실제 경로와 모델을 확인하세요.
허용된 이미지 도구의 모델 인자에 이 ID를 명시하거나, 현재 도구가 이 모델로 고정됨을
제공자 메타데이터로 확인한 뒤에만 호출하세요. 모델명에 대한 사용자 언급, 프롬프트 지시,
이미지 생성 도구의 이름만으로는 모델을 확인할 수 없습니다. 지정 또는 확인이 불가능하거나
모델이 거부되면 이미지 하위 작업을 '사용 불가'로 보고하고 다른 이미지 모델이나 과금 경로로
넘어가지 마세요. 검토·문서화 등 별도의 허용된 하위 작업은 계속하세요."""


def instructions(*, write: bool) -> str:
    return ORCHESTRATION + "\n" + (WRITE if write else READ_ONLY)


def supports_image_route(spec: dict) -> bool:
    cmd = spec.get("cmd") or []
    if not cmd or Path(cmd[0]).name.lower() not in {"agy", "agy.exe"}:
        return False
    for flag in ("--model", "--effort"):
        if any(arg.startswith(flag + "=") for arg in cmd) or cmd.count(flag) > 1:
            return False
        if flag in cmd:
            argument = cmd.index(flag) + 1
            if argument >= len(cmd) or cmd[argument].startswith("-"):
                return False
    return True


def gemini_image_spec(spec: dict) -> dict:
    """Bind the image job's reasoning process; the tool call binds its image model."""
    cmd = local_council.cmd_with_model(spec["cmd"], "--model", GEMINI_NEON_HIGH)
    cmd = local_council.cmd_with_model(cmd, "--effort", "high", GEMINI_NEON_HIGH)
    strict = dict(spec, model_id=GEMINI_NEON_HIGH, cmd=cmd, strict_model=True,
                  image_model=GEMINI_IMAGE_MODEL)
    strict.pop("fallback", None)
    strict.pop("model_env", None)
    return strict


def image_receipt_instruction(directory: Path) -> str:
    return (f'\n\n이 작업의 이미지 도구 명령에 --receipt-dir "{directory}"를 함께 전달하세요. '
            '이미지는 승인된 작업 폴더에 저장하고 도구가 남긴 영수증과 실제 파일을 확인하세요.')


def verified_image_artifacts(directory: Path, work_dir: Path) -> list[dict]:
    """Check tool receipt and local artifact consistency, not the provider's signature."""
    artifacts = {}
    root = work_dir.resolve()
    for receipt in sorted(directory.glob("office-image-*.json")):
        try:
            if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 8192:
                continue
            data = json.loads(receipt.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("model") != GEMINI_IMAGE_MODEL:
                continue
            size = data.get("bytes")
            digest = data.get("sha256")
            if (type(size) is not int or not 0 < size <= 64 * 1024 * 1024
                    or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)
                    or not isinstance(data.get("output"), str)):
                continue
            output = Path(data["output"])
            if not output.is_relative_to(root):
                continue
            path = output.resolve(strict=True)
            mime = MEDIA_SUFFIX.get(path.suffix.lower())
            if (not path.is_relative_to(root) or not path.is_file() or mime is None
                    or data.get("mime_type") != mime or path.stat().st_size != size):
                continue
            with path.open("rb") as file:
                content = file.read(size + 1)
            if (len(content) != size or detect_mime(content) != mime
                    or hashlib.sha256(content).hexdigest() != digest):
                continue
            relative_path = path.relative_to(root).as_posix()
            artifacts[relative_path] = dict(path=relative_path, mime_type=mime, bytes=size, sha256=digest)
        except (OSError, ValueError, RuntimeError):
            continue
    return list(artifacts.values())


def resolve_tier(candidates: list[dict]) -> dict:
    """Pick the highest tier from already eligible candidates in preference order."""
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("허용된 배정 후보를 배열에 한 개 이상 제공하세요.")
    if any(not isinstance(row, dict) or not isinstance(row.get("tier"), str)
           or row["tier"] not in TIER_RANK
           or any(not isinstance(row.get(key), str) or not row[key].strip()
                  for key in ("model", "effort")) for row in candidates):
        raise ValueError("각 후보의 model, effort, tier를 제공하세요.")
    return max(candidates, key=lambda row: TIER_RANK[row["tier"]])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=resolve_tier.__doc__)
    parser.add_argument("--resolve-tier", action="store_true", required=True)
    parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("배정 후보 JSON은 64 KiB 이하여야 합니다.")
        print(json.dumps(resolve_tier(json.loads(raw)), ensure_ascii=False))
    except ValueError as exc:
        parser.error(str(exc))
