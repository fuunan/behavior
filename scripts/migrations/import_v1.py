#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.x 数据导入脚本 — 将旧版项目数据迁移到 v2.0 数据库"""
import os
import sys
import json
import click
import httpx
from datetime import date


def read_v1_mouse_json(mouse_dir: str) -> dict:
    """读取 v1 mouse.json"""
    json_path = os.path.join(mouse_dir, "mouse.json")
    if os.path.exists(json_path):
        with open(json_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


@click.command()
@click.argument("v1_project_dir", type=click.Path(exists=True))
@click.option("--api-url", default="http://localhost:8000", help="API 地址")
@click.option("--project-name", default=None, help="v2 项目名称（默认使用 v1 目录名）")
@click.option("--token", envvar="BEHAVAPP_TOKEN", help="认证 token")
@click.option("--dry-run", is_flag=True, help="仅预览，不实际导入")
def import_v1(v1_project_dir, api_url, project_name, token, dry_run):
    """将 v1.x 项目导入 v2.0 数据库"""
    if not project_name:
        project_name = os.path.basename(v1_project_dir)

    base = api_url.rstrip("/")
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    if dry_run:
        click.echo(f"🔍 预览模式 — 不会实际导入")

    click.echo(f"📂 v1 项目目录: {v1_project_dir}")
    click.echo(f"📝 v2 项目名称: {project_name}")

    # 1. 创建项目
    if not dry_run:
        r = httpx.post(f"{base}/api/v1/projects", json={"name": project_name}, headers=headers)
        if r.status_code // 100 != 2:
            click.echo(f"❌ 创建项目失败: {r.text}", err=True)
            sys.exit(1)
        project = r.json()
        project_id = project["id"]
        click.echo(f"✅ 项目创建: [{project_id}] {project_name}")
    else:
        project_id = 0

    # 2. 扫描小鼠文件夹
    mice_imported = 0
    for entry in sorted(os.listdir(v1_project_dir)):
        mouse_dir = os.path.join(v1_project_dir, entry)
        if not os.path.isdir(mouse_dir) or entry.startswith('.'):
            continue
        if entry in ("raw", "colony", "results", "__pycache__"):
            continue

        mj = read_v1_mouse_json(mouse_dir)
        mouse_data = {
            "mouse_id": entry,
            "ear_tag": mj.get("ear_tag", ""),
            "strain_name": mj.get("strain", ""),
            "sex": mj.get("sex", ""),
            "genotype": mj.get("genotype", ""),
            "birth_date": mj.get("birth_date") or None,
            "wean_date": mj.get("wean_date") or None,
            "cage_id": mj.get("cage_id", ""),
            "status": mj.get("status", "active"),
        }

        if dry_run:
            click.echo(f"  🐭 {entry}  {mouse_data['genotype']} {mouse_data['sex']}")
            mice_imported += 1
        else:
            r = httpx.post(
                f"{base}/api/v1/mice?project_id={project_id}",
                json=mouse_data, headers=headers,
            )
            if r.status_code in (200, 201):
                click.echo(f"  ✅ {entry}")
                mice_imported += 1
            else:
                click.echo(f"  ❌ {entry}: {r.text}")

    click.echo(f"\n🎉 导入完成: {mice_imported} 只小鼠")
    if not dry_run:
        click.echo(f"项目 ID: {project_id}")


if __name__ == "__main__":
    import_v1()
