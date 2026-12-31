#!/usr/bin/env bash
# 一键部署 Omni Info Pulse 真·分钟级实时监控服务（适配 GCP e2-micro / Ubuntu / Debian）
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_DIR"

if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "[提示] 已从 .env.example 生成 .env，请先编辑填入你的 Bark / ntfy / AI Key："
    echo "       nano $REPO_DIR/.env"
fi

echo "[1/3] 验证 Python 3 环境并执行首次全量 17 类抓取..."
python3 --version
python3 -m backend.pipeline --mode all --no-push

echo "[2/3] 生成 systemd 守护进程配置..."
SERVICE_FILE="/etc/systemd/system/omni-info-pulse.service"
USER_NAME="$(whoami)"
sed \
    -e "s|__USER__|$USER_NAME|g" \
    -e "s|__WORKDIR__|$REPO_DIR|g" \
    "$REPO_DIR/deploy/omni-info-pulse.service" | sudo tee "$SERVICE_FILE" >/dev/null

echo "[3/3] 启动并设置开机自启..."
sudo systemctl daemon-reload
sudo systemctl enable --now omni-info-pulse
sudo systemctl status omni-info-pulse --no-pager -l || true

echo "============================================================"
echo "部署完成！实时监控服务运行在端口 8787："
echo "  查看实时日志: sudo journalctl -u omni-info-pulse -f"
echo "  手动推送测试: python3 -m backend.pipeline --mode test-push"
echo "============================================================"
