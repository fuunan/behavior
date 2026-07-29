"""端到端集成测试 — 使用 SDK + 真实测试数据"""
import os
import sys
import pytest
import httpx
from pathlib import Path
from functools import lru_cache

# 设置测试环境
PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEST_RUNTIME = PROJECT_ROOT / "data" / "test"
TEST_RUNTIME.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_RUNTIME / 'test_e2e.db'}"
os.environ["BEHAVAPP_URL"] = "http://localhost:8000"

TEST_DATA_DIR = str(PROJECT_ROOT / "tests" / "fixtures" / "videos")


@lru_cache(maxsize=1)
def _short_of_video() -> str:
    """从真实旷场视频截取一个短片段，保留真实编码与画面但控制回归耗时。"""
    import cv2
    of_dir = os.path.join(TEST_DATA_DIR, "旷场")
    source = next(
        os.path.join(of_dir, name)
        for name in os.listdir(of_dir)
        if name.lower().endswith(".avi")
    )
    runtime = os.environ["BEHAVAPP_E2E_RUNTIME"]
    output = os.path.join(runtime, "of_real_smoke.avi")
    if os.path.exists(output):
        return output

    capture = cv2.VideoCapture(source)
    fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(
        output,
        cv2.VideoWriter_fourcc(*"MJPG"),
        fps,
        (width, height),
    )
    written = 0
    while written < 300:
        ok, frame = capture.read()
        if not ok:
            break
        writer.write(frame)
        written += 1
    writer.release()
    capture.release()
    if written < 30:
        raise RuntimeError("无法从真实旷场视频生成回归片段")
    return output


def _get_client():
    from sdk import BehaviorAppClient
    return BehaviorAppClient(os.environ.get("BEHAVAPP_URL", "http://127.0.0.1:8000"))


class TestSDKMetadataPipeline:
    """Test 1: SDK 元数据全链路（不需要真实视频）"""

    def test_register_and_login(self):
        import uuid
        client = _get_client()
        email = f"e2e_{uuid.uuid4().hex[:8]}@test.com"
        result = client.register(email, "test123", "E2E测试", "E2E实验室")
        assert "access_token" in result
        assert result["role"] == "owner"
        # 重新登录
        client2 = _get_client()
        result2 = client2.login(email, "test123")
        assert result2["access_token"]

    def test_create_project(self):
        client = _get_client()
        client.register("e2e_proj@test.com", "test123", "项目测试", "E2E实验室")
        project = client.projects.create("E2E旷场项目", "端到端测试")
        assert project["id"] > 0
        assert project["name"] == "E2E旷场项目"

    def test_add_mice(self):
        client = _get_client()
        client.register("e2e_mice@test.com", "test123", "小鼠测试", "E2E实验室")
        project = client.projects.create("鼠测试项目")

        for i in range(1, 5):
            m = client.projects.mice.create(
                project["id"],
                mouse_id=f"E2E-{i:03d}",
                genotype="WT" if i % 2 == 0 else "KO",
                sex="M" if i <= 2 else "F",
            )
            assert m["id"] > 0
            assert m["mouse_id"].startswith("E2E-")

        # 列表验证
        all_mice = client.projects.mice.list_all(project["id"])
        assert len(all_mice) == 4

        # 筛选验证
        ko_mice = client.projects.mice.list_all(project["id"], genotype="KO")
        assert len(ko_mice) == 2

    def test_create_and_delete_experiment(self):
        import uuid
        client = _get_client()
        email = f"e2e_exp_{uuid.uuid4().hex[:8]}@test.com"
        client.register(email, "test123", "实验测试", "E2E实验室")
        project = client.projects.create("E2E实验项目")

        # 创建实验
        exp = client.experiments.create(project["id"], "OF_20260723", "OF")
        assert exp["id"] > 0
        assert exp["paradigm"] == "OF"
        assert exp["status"] == "pending"

        # 列出实验
        exps = client.experiments.list_all(project["id"])
        assert len(exps) == 1
        assert exps[0]["name"] == "OF_20260723"

        # 删除实验
        client.experiments.delete(exp["id"])
        exps_after = client.experiments.list_all(project["id"])
        assert len(exps_after) == 0


class TestPipelineWithRealData:
    """Test 2-4: 使用 test_data 进行真实视频流水线测试"""

    def test_split_of_video(self):
        """OF 视频分割"""
        # 检查测试视频是否存在
        of_dir = os.path.join(TEST_DATA_DIR, "旷场")
        videos = [f for f in os.listdir(of_dir) if f.endswith('.avi')]
        if not videos:
            pytest.skip("No OF test videos found")

        client = _get_client()
        client.register("e2e_pipeline@test.com", "test123", "流水线测试", "E2E实验室")
        project = client.projects.create("OF真实测试")
        exp = client.experiments.create(project["id"], "OF_REAL_01", "OF")

        video_path = _short_of_video()
        result = client.pipelines.split(exp["id"], [video_path])
        assert result["ok"] == True
        assert len(result["results"]) > 0
        # 应输出 4 个象限
        mouse_ids = result["results"][0].get("mouse_ids", [])
        assert len(mouse_ids) > 0
        print(f"Split OK: {len(mouse_ids)} quadrants from {videos[0]}")

    def test_track_of_video(self):
        """OF 视频追踪"""
        of_dir = os.path.join(TEST_DATA_DIR, "旷场")
        videos = [f for f in os.listdir(of_dir) if f.endswith('.avi')]
        if not videos:
            pytest.skip("No OF test videos found")

        client = _get_client()
        client.register("e2e_track@test.com", "test123", "追踪测试", "E2E实验室")
        project = client.projects.create("OF追踪测试")
        exp = client.experiments.create(project["id"], "OF_TRACK_01", "OF")

        video_path = _short_of_video()
        client.pipelines.split(exp["id"], [video_path])

        # 追踪
        result = client.pipelines.track(exp["id"])
        assert result["ok"] == True
        tracked = [r for r in result["results"] if r.get("ok")]
        assert len(tracked) > 0
        print(f"Track OK: {len(tracked)} mice tracked")

    def test_analyze_of_video(self):
        """OF 视频分析"""
        of_dir = os.path.join(TEST_DATA_DIR, "旷场")
        videos = [f for f in os.listdir(of_dir) if f.endswith('.avi')]
        if not videos:
            pytest.skip("No OF test videos found")

        client = _get_client()
        client.register("e2e_analyze@test.com", "test123", "分析测试", "E2E实验室")
        project = client.projects.create("OF分析测试")
        exp = client.experiments.create(project["id"], "OF_ANALYZE_01", "OF")

        video_path = _short_of_video()
        client.pipelines.split(exp["id"], [video_path])
        client.pipelines.track(exp["id"])

        # 分析
        result = client.pipelines.analyze(exp["id"], {"total_min": 10})
        assert result["ok"] == True
        analyzed = [r for r in result["results"] if "indicators" in r]
        assert len(analyzed) > 0
        # 验证 OF 特有指标
        first = analyzed[0]
        assert "total_dist" in first["indicators"]
        assert "center_time" in first["indicators"]
        assert first["indicators"]["total_dist"] > 0
        print(f"Analyze OK: {len(analyzed)} mice, indicators={list(first['indicators'].keys())}")

    def test_aggregate_and_export(self):
        """聚合+导出"""
        client = _get_client()
        client.register("e2e_agg@test.com", "test123", "聚合测试", "E2E实验室")
        project = client.projects.create("聚合导出测试")
        exp = client.experiments.create(project["id"], "AGG_01", "OF")

        # 聚合
        agg = client.pipelines.aggregate([exp["id"]])
        assert agg["ok"] == True

        # 导出
        # 空实验不再伪造一个只有表头的“成功导出”；真实结果产生后才允许下载。
        with pytest.raises(httpx.HTTPStatusError) as error:
            client.pipelines.export([exp["id"]], "tidy")
        assert error.value.response.status_code == 400
