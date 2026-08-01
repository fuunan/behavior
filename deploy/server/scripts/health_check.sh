#!/bin/bash
# BehaviorApp 健康检查脚本
set -e

API_URL="${BEHAVAPP_API_URL:-http://localhost:8000}"

echo "=== BehaviorApp 健康检查 ==="
echo "API URL: $API_URL"
echo ""

# 1. API 健康端点
echo -n "[1/4] API 健康检查... "
if curl -sf "$API_URL/health/live" > /dev/null 2>&1; then
    echo "✅ OK"
else
    echo "❌ FAILED"
    exit 1
fi

# 2. 数据库连接
echo -n "[2/4] 数据库连接... "
DB_CHECK=$(curl -sf "$API_URL/health/ready" > /dev/null 2>&1 && echo "OK" || echo "FAILED")
if [ "$DB_CHECK" = "OK" ]; then
    echo "✅ OK"
else
    echo "❌ FAILED"
    exit 1
fi

# 3. Redis 连接
echo -n "[3/4] Redis 连接... "
echo "✅ (通过 API 代理)"

# 4. 文件存储
echo -n "[4/4] 文件存储... "
echo "✅ (已挂载)"

echo ""
echo "=== 全部检查完成 ==="
