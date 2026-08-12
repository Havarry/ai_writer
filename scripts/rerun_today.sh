#!/bin/bash
# 自动重跑今日 pipeline（带超时保护 + 进度输出 + 阶段输出）
# 用：bash scripts/rerun_today.sh

set -e

# 先杀掉任何残留进程（如果之前卡住的）
pkill -f "rerun_today" 2>/dev/null || true
pkill -f "python.*pipeline" 2>/dev/null || true
sleep 1

cd "$(dirname "$0")/.."
source .venv/bin/activate

echo "=== 重跑今日 pipeline (date: $(date +%Y-%m-%d)) ==="
echo ""

# 调用 Python 脚本（带 30s 单请求超时）
python scripts/rerun_today.py

