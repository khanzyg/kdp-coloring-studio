#!/usr/bin/env bash
# 뭉치 PC 협업 사무실 브리지 — Mac/Linux 원클릭 실행
#   ./scripts/start_office_bridge.sh [포트]
set -u

cd "$(dirname "$0")/.." || exit 1
PORT="${1:-8765}"
TOKEN_FILE=".office_bridge.token"
TUNNEL_FILE=".office_bridge.tunnel"
SERVER_LOG=".office_bridge_server.log"
TUNNEL_LOG=".office_bridge_tunnel.log"

echo
echo "============================================================"
echo "   뭉치 PC 협업 사무실 브리지 - 원클릭 세팅"
echo "============================================================"
echo

# ---------- 1. Python ----------
PY=""
if command -v python3 >/dev/null 2>&1; then PY="python3"; elif command -v python >/dev/null 2>&1; then PY="python"; fi
if [ -z "$PY" ]; then
  echo "[X] Python 3.9 이상이 필요합니다."
  echo "    macOS: brew install python   /   Ubuntu: sudo apt install python3"
  exit 1
fi
if ! "$PY" -c "import sys;sys.exit(0 if sys.version_info>=(3,9) else 1)" >/dev/null 2>&1; then
  echo "[X] Python 버전이 낮습니다: $("$PY" --version 2>&1)"
  exit 1
fi
echo "[1/4] Python 확인 OK ($("$PY" --version 2>&1))"

# ---------- 2. 정리 ----------
[ -f "$TOKEN_FILE" ] && rm -f "$TOKEN_FILE"
[ -f "$TUNNEL_FILE" ] && rm -f "$TUNNEL_FILE"
[ -f "$TUNNEL_LOG" ] && rm -f "$TUNNEL_LOG"

SERVER_PID=""
TUNNEL_PID=""
CLEANED=""
cleanup() {
  [ -n "$CLEANED" ] && return
  CLEANED=1
  echo
  echo "브리지 서버와 터널을 종료합니다..."
  [ -n "$TUNNEL_PID" ] && kill "$TUNNEL_PID" 2>/dev/null
  [ -n "$SERVER_PID" ] && kill "$SERVER_PID" 2>/dev/null
  rm -f "$TOKEN_FILE"
  echo "종료했습니다."
}
trap cleanup EXIT INT TERM

# ---------- 3. 서버 ----------
echo "[2/4] 브리지 서버를 켜는 중... (포트 $PORT)"
PYTHONUNBUFFERED=1 "$PY" scripts/pc_office_server.py --port "$PORT" > "$SERVER_LOG" 2>&1 &
SERVER_PID=$!

for _ in $(seq 1 80); do
  [ -s "$TOKEN_FILE" ] && break
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then break; fi
  sleep 0.5
done
if [ ! -s "$TOKEN_FILE" ]; then
  echo "[X] 서버가 뜨지 않았습니다. 로그:"
  tail -n 40 "$SERVER_LOG"
  exit 1
fi
TOKEN="$(cat "$TOKEN_FILE")"
echo "      서버 OK - 토큰을 받았습니다."
echo "      대시보드: http://localhost:$PORT/"

# ---------- 4. cloudflared ----------
TUNNEL_URL=""
if command -v cloudflared >/dev/null 2>&1; then
  echo "[3/4] cloudflared OK - 터널을 여는 중..."
  cloudflared tunnel --url "http://localhost:$PORT" > "$TUNNEL_LOG" 2>&1 &
  TUNNEL_PID=$!
else
  echo "[3/4] cloudflared 가 없습니다. 자동 설치를 시도합니다."
  if command -v brew >/dev/null 2>&1; then
    echo "      brew install cloudflared"
    brew install cloudflared && TUNNEL_CMD_OK=1 || true
  fi
  if ! command -v cloudflared >/dev/null 2>&1; then
    echo "      설치 스크립트로 재시도: https://github.com/cloudflare/cloudflared"
    if command -v curl >/dev/null 2>&1; then
      mkdir -p .office_bridge_bin
      case "$(uname -s)" in
        Darwin) CF_URL="https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-amd64.tgz";
                curl -fsSL "$CF_URL" -o .office_bridge_bin/cf.tgz && tar -xzf .office_bridge_bin/cf.tgz -C .office_bridge_bin && CF_BIN=".office_bridge_bin/cloudflared" ;;
        Linux)  CF_URL="https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64";
                curl -fsSL "$CF_URL" -o .office_bridge_bin/cloudflared && chmod +x .office_bridge_bin/cloudflared && CF_BIN=".office_bridge_bin/cloudflared" ;;
        *) CF_BIN="" ;;
      esac
      if [ -n "${CF_BIN:-}" ] && [ -x "$CF_BIN" ]; then
        cloudflared() { "$CF_BIN" "$@"; }
        echo "      로컬 바이너리로 터널을 엽니다: $CF_BIN"
      fi
    fi
  fi
  if command -v cloudflared >/dev/null 2>&1 || [ -n "${CF_BIN:-}" ]; then
    cloudflared tunnel --url "http://localhost:$PORT" > "$TUNNEL_LOG" 2>&1 &
    TUNNEL_PID=$!
  else
    echo "[!] cloudflared 자동 설치 실패. 한 줄만 직접 실행해 주세요:"
    echo "      brew install cloudflared"
    echo "    (터널 없이도 PC 안에서는 http://localhost:$PORT 로 대시보드가 열립니다)"
  fi
fi

if [ -n "$TUNNEL_PID" ]; then
  for _ in $(seq 1 90); do
    if grep -q "trycloudflare.com" "$TUNNEL_LOG" 2>/dev/null; then break; fi
    sleep 0.5
  done
  TUNNEL_URL="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$TUNNEL_LOG" 2>/dev/null | head -n 1)"
  if [ -n "$TUNNEL_URL" ]; then
    printf '%s\n' "$TUNNEL_URL" > "$TUNNEL_FILE"
  else
    echo "[!] 터널 주소를 못 받았습니다. 로그: $TUNNEL_LOG"
    tail -n 20 "$TUNNEL_LOG" 2>/dev/null
  fi
fi

# ---------- 5. 브라우저 ----------
echo "[4/4] 대시보드를 브라우저로 엽니다..."
( sleep 1; if command -v open >/dev/null 2>&1; then open "http://localhost:$PORT/";
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "http://localhost:$PORT/" >/dev/null 2>&1;
  fi ) &

echo
echo "============================================================"
echo "   준비 완료! 뭉치에게 아래 두 줄만 붙여넣으세요"
echo "============================================================"
echo
if [ -n "$TUNNEL_URL" ]; then
  echo "   주소 : $TUNNEL_URL"
else
  echo "   주소 : (터널 없음 - PC 안에서만 사용 가능)"
  echo "          brew install cloudflared"
fi
echo "   토큰 : $TOKEN"
echo
echo "------------------------------------------------------------"
echo "   PC 대시보드 : http://localhost:$PORT/"
echo "   Ctrl+C 를 누르면 서버와 터널이 꺼집니다."
echo "------------------------------------------------------------"
echo
echo "   [보안] 토큰은 이 PC 안에만 저장됩니다. 화면 공유 시 주의하세요."
echo "   서버 로그 : $(pwd)/$SERVER_LOG"
echo "   터널 로그 : $(pwd)/$TUNNEL_LOG"
echo

wait "$SERVER_PID"
