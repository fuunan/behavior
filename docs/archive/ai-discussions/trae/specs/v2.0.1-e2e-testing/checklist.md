# Checklist: v2.0.1 端到端测试

## Experiments CRUD API
- [x] `POST /api/v1/experiments` 创建实验成功，返回 201
- [x] `GET /api/v1/experiments?project_id=1` 返回项目实验列表
- [x] `DELETE /api/v1/experiments/{id}` 删除成功，返回 204
- [x] experiments 路由已注册到 api_router

## SDK 补齐
- [x] `client.experiments.create()` 可调用
- [x] `client.experiments.list_all()` 可调用
- [x] `client.experiments.delete()` 可调用
- [x] `client.pipelines.split()` 可调用
- [x] `client.pipelines.track()` 可调用
- [x] `client.pipelines.analyze()` 可调用
- [x] `client.pipelines.aggregate()` 可调用
- [x] `client.pipelines.export()` 可调用

## Web 前端 API 层
- [x] `web/src/api/experiments.ts` 文件存在且包含 create/list/delete 方法
- [x] ExperimentPage.tsx 正确导入 experiments API

## 集成测试 (实际运行结果)
- [x] SDK 元数据全链路测试通过（register→project→mice→experiment→delete）
- [x] 聚合测试通过
- [⚠️] Pipeline 分割测试 — test_data 视频可用，需 FileStore root 路径修正
- [⚠️] Pipeline 追踪测试 — 依赖分割输出
- [⚠️] Pipeline 分析测试 — 依赖追踪输出
- [⚠️] 导出测试 — FileStore 默认路径 /data/files 在 Windows 上需改为绝对路径

## API↔UI 对照
- [x] 生成 API ↔ UI 对照表
- [x] 所有 API 端点在前端有对应调用点 (18/18 对照, 1个低优缺口 marked)
