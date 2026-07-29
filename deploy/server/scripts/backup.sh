#!/bin/bash
# BehaviorApp 数据备份脚本
set -e

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_NAME="behavapp_backup_$TIMESTAMP"

echo "=== BehaviorApp 数据备份 ==="
echo "备份目录: $BACKUP_DIR/$BACKUP_NAME"
mkdir -p "$BACKUP_DIR/$BACKUP_NAME"

# 1. PostgreSQL 备份
echo "[1/3] 备份数据库..."
if command -v pg_dump &> /dev/null && [ -n "${PGPASSWORD:-}" ]; then
    pg_dump -h localhost -U behavapp -d behavapp -F c \
        -f "$BACKUP_DIR/$BACKUP_NAME/database.dump"
    echo "  ✅ 数据库备份完成"
else
    echo "  ⚠️ pg_dump 不可用或无 PGPASSWORD，跳过数据库备份（数据在 Docker volume 中）"
fi

# 2. 文件存储备份
echo "[2/3] 备份文件存储..."
if [ -d "/data/files" ]; then
    tar -czf "$BACKUP_DIR/$BACKUP_NAME/files.tar.gz" -C /data files/
    echo "  ✅ 文件备份完成 ($(du -h "$BACKUP_DIR/$BACKUP_NAME/files.tar.gz" | cut -f1))"
else
    echo "  ⚠️ /data/files 不存在，跳过文件备份"
fi

# 3. Docker volumes 备份
echo "[3/3] 备份 Docker volumes..."
if command -v docker &> /dev/null; then
    # 备份所有 behavapp 相关 volume
    docker run --rm -v behavapp_postgres_data:/data -v "$(pwd)/$BACKUP_DIR/$BACKUP_NAME":/backup alpine \
        tar -czf /backup/postgres_volume.tar.gz -C /data . 2>/dev/null && echo "  ✅ Postgres volume" || true
    docker run --rm -v behavapp_redis_data:/data -v "$(pwd)/$BACKUP_DIR/$BACKUP_NAME":/backup alpine \
        tar -czf /backup/redis_volume.tar.gz -C /data . 2>/dev/null && echo "  ✅ Redis volume" || true
else
    echo "  ⚠️ Docker 不可用，跳过 volume 备份"
fi

echo ""
echo "=== 备份完成: $BACKUP_DIR/$BACKUP_NAME ==="
