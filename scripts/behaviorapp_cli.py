#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BehaviorApp v2.0.0 CLI 工具 — 命令行操作入口"""
import os
import sys
import json
from pathlib import Path
import httpx
import click

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sdk import BehaviorAppClient


def get_client():
    """从环境变量获取客户端"""
    url = os.environ.get("BEHAVAPP_URL", "http://localhost:8000")
    token = os.environ.get("BEHAVAPP_TOKEN", "")
    return BehaviorAppClient(url, token)


@click.group()
@click.version_option(version="2.0.0")
def cli():
    """BehaviorApp — 实验鼠行为学数据管理分析平台 CLI"""
    pass


# ==================== Auth ====================

@cli.command()
@click.option("--email", prompt=True, help="邮箱")
@click.option("--password", prompt=True, hide_input=True, help="密码")
def login(email, password):
    """登录获取 token"""
    client = BehaviorAppClient(os.environ.get("BEHAVAPP_URL", "http://localhost:8000"))
    try:
        result = client.login(email, password)
        click.echo(f"✅ 登录成功: {result['display_name']} ({result['role']})")
        click.echo(f"Token: {result['access_token']}")
    except Exception as e:
        click.echo(f"❌ 登录失败: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option("--email", prompt=True)
@click.option("--password", prompt=True, hide_input=True)
@click.option("--name", prompt="姓名")
@click.option("--org", prompt="实验室名称", default="默认实验室")
def register(email, password, name, org):
    """注册新账户"""
    client = BehaviorAppClient(os.environ.get("BEHAVAPP_URL", "http://localhost:8000"))
    try:
        result = client.register(email, password, name, org)
        click.echo(f"✅ 注册成功: {result['display_name']}")
        click.echo(f"Token: {result['access_token']}")
    except Exception as e:
        click.echo(f"❌ 注册失败: {e}", err=True)
        sys.exit(1)


# ==================== Projects ====================

@cli.group()
def projects():
    """项目管理"""
    pass


@projects.command("list")
def list_projects():
    """列出所有项目"""
    client = get_client()
    try:
        data = client.projects.list_all()
        if not data:
            click.echo("(暂无项目)")
            return
        for p in data:
            click.echo(f"  [{p['id']}] {p['name']}  🐭{p.get('mouse_count',0)}只  🧪{p.get('experiment_count',0)}次实验")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


@projects.command("create")
@click.argument("name")
@click.option("--desc", default="", help="描述")
def create_project(name, desc):
    """创建项目"""
    client = get_client()
    try:
        p = client.projects.create(name, desc)
        click.echo(f"✅ 项目创建成功: [{p['id']}] {p['name']}")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


@projects.command("delete")
@click.argument("project_id", type=int)
def delete_project(project_id):
    """删除项目"""
    client = get_client()
    try:
        client.projects.delete(project_id)
        click.echo(f"✅ 项目 {project_id} 已删除")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


# ==================== Mice ====================

@cli.group()
def mice():
    """小鼠管理"""
    pass


@mice.command("list")
@click.option("--project", "-p", type=int, required=True, help="项目ID")
@click.option("--genotype", "-g", default=None, help="基因型筛选")
@click.option("--sex", "-s", default=None, help="性别筛选")
def list_mice(project, genotype, sex):
    """列出项目中的小鼠"""
    client = get_client()
    try:
        data = client.projects.mice.list_all(project, genotype=genotype, sex=sex)
        if not data:
            click.echo("(暂无小鼠)")
            return
        for m in data:
            click.echo(f"  [{m['id']}] {m['mouse_id']}  {m.get('genotype','?')}  {m.get('sex','?')}  {m.get('strain_name','?')}  笼:{m.get('cage_id','?')}  {m.get('status','?')}")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


@mice.command("add")
@click.option("--project", "-p", type=int, required=True)
@click.option("--mouse-id", required=True, help="小鼠名称")
@click.option("--genotype", default="")
@click.option("--sex", default="")
@click.option("--strain", default="")
@click.option("--cage", default="")
def add_mouse(project, mouse_id, genotype, sex, strain, cage):
    """添加小鼠"""
    client = get_client()
    try:
        m = client.projects.mice.create(project, mouse_id=mouse_id, genotype=genotype, sex=sex, strain_name=strain, cage_id=cage)
        click.echo(f"✅ 添加成功: [{m['id']}] {m['mouse_id']}")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


@mice.command("batch-cage")
@click.option("--project", "-p", type=int, required=True)
@click.option("--cage", required=True, help="新笼位号")
@click.argument("mouse_ids", nargs=-1, type=int)
def batch_cage(project, cage, mouse_ids):
    """批量改笼位"""
    if not mouse_ids:
        click.echo("请指定至少一个小鼠ID")
        return
    client = get_client()
    try:
        client.projects.mice.batch_update(list(mouse_ids), {"cage_id": cage})
        click.echo(f"✅ 已更新 {len(mouse_ids)} 只小鼠笼位为 {cage}")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


# ==================== Experiments ====================

@cli.group()
def experiments():
    """实验管理"""
    pass


@experiments.command("create")
@click.option("--project", "-p", type=int, required=True)
@click.option("--name", required=True, help="实验名称")
@click.option("--paradigm", required=True, type=click.Choice(["OF", "NOR", "EPM", "3CT"]))
@click.option("--mice", "-m", multiple=True, type=int, help="小鼠ID（可多次指定）")
def create_experiment(project, name, paradigm, mice):
    """创建实验"""
    base = os.environ.get("BEHAVAPP_URL", "http://localhost:8000")
    token = os.environ.get("BEHAVAPP_TOKEN", "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = f"{base}/api/v1/experiments"
    try:
        r = httpx.post(url, json={
            "name": name, "paradigm": paradigm,
            "project_id": project, "mouse_ids": list(mice),
        }, headers=headers)
        r.raise_for_status()
        data = r.json()
        click.echo(f"✅ 实验创建成功: [{data['id']}] {data['name']}")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


# ==================== Pipeline ====================

@cli.group()
def pipeline():
    """分析流水线"""
    pass


@pipeline.command("split")
@click.option("--experiment", "-e", type=int, required=True)
@click.argument("videos", nargs=-1)
def split_videos(experiment, videos):
    """分割视频"""
    if not videos:
        click.echo("请指定至少一个视频路径")
        return
    base = os.environ.get("BEHAVAPP_URL", "http://localhost:8000")
    token = os.environ.get("BEHAVAPP_TOKEN", "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = f"{base}/api/v1/pipelines/split"
    try:
        r = httpx.post(url, json={"experiment_id": experiment, "raw_video_paths": list(videos)}, headers=headers)
        r.raise_for_status()
        click.echo(f"✅ 分割完成: {r.json()}")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


@pipeline.command("analyze")
@click.option("--experiment", "-e", type=int, required=True)
@click.option("--total-min", type=float, default=10.0, help="实验时长(分钟)")
def analyze_exp(experiment, total_min):
    """执行分析"""
    base = os.environ.get("BEHAVAPP_URL", "http://localhost:8000")
    token = os.environ.get("BEHAVAPP_TOKEN", "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = f"{base}/api/v1/pipelines/analyze"
    try:
        r = httpx.post(url, json={"experiment_id": experiment, "params": {"total_min": total_min}}, headers=headers)
        r.raise_for_status()
        data = r.json()
        if data.get("ok"):
            for res in data.get("results", []):
                if "error" in res:
                    click.echo(f"  ❌ {res.get('mouse_id','?')}: {res['error']}")
                else:
                    click.echo(f"  ✅ {res.get('mouse_id','?')}: {len(res.get('indicators',{}))} 个指标")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


@pipeline.command("export")
@click.option("--experiments", "-e", multiple=True, type=int, required=True)
@click.option("--format", "-f", default="tidy", type=click.Choice(["wide", "tidy"]))
@click.option("--output", "-o", default="", help="输出路径")
def export_results(experiments, format, output):
    """导出结果"""
    base = os.environ.get("BEHAVAPP_URL", "http://localhost:8000")
    token = os.environ.get("BEHAVAPP_TOKEN", "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = f"{base}/api/v1/pipelines/export"
    try:
        r = httpx.post(url, json={
            "experiment_ids": list(experiments), "format": format, "output_path": output,
        }, headers=headers)
        r.raise_for_status()
        data = r.json()
        click.echo(f"✅ 已导出: {data.get('output_path', 'done')}")
    except Exception as e:
        click.echo(f"❌ {e}", err=True)


if __name__ == "__main__":
    cli()
