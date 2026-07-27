#!/usr/bin/env bash
# 一键安装 + 启动脚本（Linux）
# 用法：bash start.sh
#
# 启动：
#   - wiki_preprocessor  Gradio Web UI   :7860   (主前端)
#   - llm_wiki_server    Express 后端    :19828  (Wiki 编译/检索)
#
# 不自动启动 connect（需要微信扫码登录），脚本末尾会打印手动启动命令。
# 所有端口/IP 保持代码默认值不变。

set -euo pipefail

# ============================================================================
# 配置
# ============================================================================
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

PY_MIN="3.10"
NODE_MIN_MAJOR="20"

WEB_UI_PID_FILE="$ROOT_DIR/.run/web-ui.pid"
LLM_PID_FILE="$ROOT_DIR/.run/llm-wiki.pid"
WEB_UI_LOG="$ROOT_DIR/.run/web-ui.log"
LLM_LOG="$ROOT_DIR/.run/llm-wiki.log"
RUN_DIR="$ROOT_DIR/.run"

WEB_UI_PORT="7860"
LLM_PORT="19828"

mkdir -p "$RUN_DIR"

# ============================================================================
# 颜色 & 日志
# ============================================================================
if [[ -t 1 ]]; then
  C_GREEN="\033[32m"; C_YELLOW="\033[33m"; C_RED="\033[31m"; C_CYAN="\033[36m"; C_RESET="\033[0m"
else
  C_GREEN=""; C_YELLOW=""; C_RED=""; C_CYAN=""; C_RESET=""
fi
log()  { echo -e "${C_GREEN}[$(date +%H:%M:%S)]${C_RESET} $*"; }
warn() { echo -e "${C_YELLOW}[$(date +%H:%M:%S)] WARN:${C_RESET} $*"; }
err()  { echo -e "${C_RED}[$(date +%H:%M:%S)] ERROR:${C_RESET} $*" >&2; }
step() { echo -e "\n${C_CYAN}=== $* ===${C_RESET}"; }

# ============================================================================
# 1. 依赖检测
# ============================================================================
step "1/5 检测系统依赖"

# --- Python ---
PY_BIN=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1; then
    ver="$("$cand" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || echo 0.0)"
    major="${ver%%.*}"; rest="${ver#*.}"; minor="${rest%%.*}"
    req_major="${PY_MIN%%.*}"; req_minor="${PY_MIN#*.}"
    if [[ "$major" -gt "$req_major" ]] || { [[ "$major" -eq "$req_major" ]] && [[ "$minor" -ge "$req_minor" ]]; }; then
      PY_BIN="$cand"; break
    fi
  fi
done
if [[ -z "$PY_BIN" ]]; then
  err "未找到 Python >= $PY_MIN。请先安装："
  err "  Ubuntu/Debian: sudo apt install -y python3 python3-venv python3-dev"
  err "  CentOS/RHEL:   sudo dnf install -y python3 python3-devel"
  exit 1
fi
log "Python: $PY_BIN ($($PY_BIN --version))"

# --- Node ---
NODE_BIN=""
if command -v node >/dev/null 2>&1; then
  node_major="$(node -p 'process.versions.node.split(".")[0]')"
  if [[ "$node_major" -ge "$NODE_MIN_MAJOR" ]]; then
    NODE_BIN="node"
  fi
fi
if [[ -z "$NODE_BIN" ]]; then
  err "未找到 Node >= v$NODE_MIN_MAJOR。请先安装："
  err "  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -"
  err "  sudo apt install -y nodejs"
  exit 1
fi
log "Node:   $(node --version)"

# --- 系统依赖（markitdown/funasr 用） ---
MISSING_PKGS=()
if ! command -v gcc >/dev/null 2>&1; then MISSING_PKGS+=(build-essential); fi
if ! command -v ffmpeg >/dev/null 2>&1; then MISSING_PKGS+=(ffmpeg); fi
if [[ ${#MISSING_PKGS[@]} -gt 0 ]]; then
  warn "缺少系统包: ${MISSING_PKGS[*]}"
  warn "建议安装（任一）:"
  warn "  sudo apt install -y ${MISSING_PKGS[*]}"
  warn "  sudo dnf install -y ${MISSING_PKGS[*]}"
  warn "脚本继续，但 pip 安装可能失败。"
fi

# ============================================================================
# 2. Python venv + 依赖
# ============================================================================
step "2/5 准备 Python 环境"

VENV_DIR="$ROOT_DIR/.venv"
if [[ ! -d "$VENV_DIR" ]]; then
  log "创建 venv: $VENV_DIR"
  "$PY_BIN" -m venv "$VENV_DIR"
fi
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

log "升级 pip"
pip install --upgrade pip --quiet

NEED_PIP_INSTALL=0
if [[ ! -f "$VENV_DIR/.deps-installed" ]]; then
  NEED_PIP_INSTALL=1
elif ! cmp -s "$ROOT_DIR/requirements.txt" "$VENV_DIR/.deps-installed" 2>/dev/null; then
  NEED_PIP_INSTALL=1
fi

if [[ "$NEED_PIP_INSTALL" -eq 1 ]]; then
  log "安装 Python 依赖（requirements.txt）—— 首次较慢（torch/funasr 约 2 GB）"
  pip install -r "$ROOT_DIR/requirements.txt"
  cp "$ROOT_DIR/requirements.txt" "$VENV_DIR/.deps-installed"
  log "Python 依赖安装完成"
else
  log "Python 依赖已安装（增量跳过）"
fi

# ============================================================================
# 3. Node 服务构建
# ============================================================================
step "3/5 准备 Node 服务"

# --- llm_wiki_server ---
if [[ ! -d "$ROOT_DIR/llm_wiki_server/node_modules" ]]; then
  log "[llm_wiki_server] npm ci"
  (cd "$ROOT_DIR/llm_wiki_server" && npm ci)
else
  log "[llm_wiki_server] node_modules 存在，跳过 npm ci"
fi
if [[ ! -f "$ROOT_DIR/llm_wiki_server/dist-server/server.mjs" ]]; then
  log "[llm_wiki_server] npm run build"
  (cd "$ROOT_DIR/llm_wiki_server" && npm run build)
else
  log "[llm_wiki_server] dist-server 已构建，跳过"
fi

# --- connect（postinstall 会自动 build） ---
if [[ ! -d "$ROOT_DIR/connect/node_modules" ]]; then
  log "[connect] npm ci"
  (cd "$ROOT_DIR/connect" && npm ci)
else
  log "[connect] node_modules 存在，跳过（需要时手动 'cd connect && npm run build'）"
fi

# ============================================================================
# 4. 启动服务
# ============================================================================
step "4/5 启动服务"

# 健康检查函数
wait_for_http() {
  local url="$1" name="$2" max="${3:-60}"
  local i=0
  while (( i < max )); do
    if curl -fsS -o /dev/null "$url" 2>/dev/null; then
      log "$name 已就绪 (try $i)"
      return 0
    fi
    sleep 1; ((i++))
  done
  err "$name 在 ${max}s 内未就绪"
  return 1
}

# 进程是否还活着
is_pid_alive() {
  local pid="$1"
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

# --- llm_wiki_server（先起，wiki 依赖它） ---
if [[ -f "$LLM_PID_FILE" ]] && is_pid_alive "$(cat "$LLM_PID_FILE")"; then
  log "[llm-wiki] 已在运行 (pid $(cat "$LLM_PID_FILE"))，跳过"
else
  log "[llm-wiki] 启动 → $LLM_LOG"
  cd "$ROOT_DIR/llm_wiki_server"
  nohup node dist-server/server.mjs > "$LLM_LOG" 2>&1 &
  echo $! > "$LLM_PID_FILE"
  cd "$ROOT_DIR"
  wait_for_http "http://127.0.0.1:$LLM_PORT/api/v1/health" "llm-wiki" 30 || \
    warn "健康检查未通过；继续启动 web-ui。日志：tail -f $LLM_LOG"
fi

# --- web_ui（主前端） ---
if [[ -f "$WEB_UI_PID_FILE" ]] && is_pid_alive "$(cat "$WEB_UI_PID_FILE")"; then
  log "[web-ui] 已在运行 (pid $(cat "$WEB_UI_PID_FILE"))，跳过"
else
  log "[web-ui] 启动 → $WEB_UI_LOG"
  cd "$ROOT_DIR"
  nohup python -m wiki_preprocessor.web_ui > "$WEB_UI_LOG" 2>&1 &
  echo $! > "$WEB_UI_PID_FILE"
  wait_for_http "http://127.0.0.1:$WEB_UI_PORT" "web-ui" 90 || \
    err "web-ui 未就绪。日志：tail -f $WEB_UI_LOG"
fi

# ============================================================================
# 5. 打印访问地址 & 尝试打开浏览器
# ============================================================================
step "5/5 访问地址"

# 收集本机 IP
LOCAL_IP=""
if command -v hostname >/dev/null 2>&1; then
  LOCAL_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
fi
if [[ -z "$LOCAL_IP" ]] && command -v ip >/dev/null 2>&1; then
  LOCAL_IP="$(ip -4 addr show 2>/dev/null | awk '/inet /{print $2}' | cut -d/ -f1 | grep -v '^127' | head -1)"
fi

echo ""
echo -e "${C_GREEN}========================================================${C_RESET}"
echo -e "${C_GREEN} ✅ 启动成功${C_RESET}"
echo -e "${C_GREEN}========================================================${C_RESET}"
echo ""
echo -e "  Web 前端 (Gradio):"
echo -e "    ${C_CYAN}http://localhost:${WEB_UI_PORT}${C_RESET}"
[[ -n "$LOCAL_IP" ]] && echo -e "    ${C_CYAN}http://${LOCAL_IP}:${WEB_UI_PORT}${C_RESET}  (局域网)"
echo ""
echo -e "  后端服务:"
echo -e "    llm-wiki-server :${LLM_PORT}  (健康: http://localhost:${LLM_PORT}/api/v1/health)"
echo ""
echo -e "  日志:"
echo -e "    tail -f $WEB_UI_LOG"
echo -e "    tail -f $LLM_LOG"
echo ""
echo -e "  停止:"
echo -e "    kill \$(cat $WEB_UI_PID_FILE) \$(cat $LLM_PID_FILE)"
echo ""
echo -e "  可选 - 启动微信桥 connect (需扫码):"
echo -e "    cd connect && node dist/main.js setup    # 首次扫码"
echo -e "    cd connect && node dist/main.js start    # 常驻"
echo -e "${C_GREEN}========================================================${C_RESET}"
echo ""

# 尝试打开浏览器（仅当有 DISPLAY 时；服务器一般无 GUI，会跳过）
if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
  if command -v xdg-open >/dev/null 2>&1; then
    log "检测到桌面环境，尝试打开浏览器..."
    xdg-open "http://localhost:${WEB_UI_PORT}" >/dev/null 2>&1 || true
  fi
else
  warn "无桌面环境（headless）—— 请用浏览器访问上述 URL"
  warn "若从本机 SSH 上来，可用端口转发: ssh -L ${WEB_UI_PORT}:localhost:${WEB_UI_PORT} user@server"
fi
