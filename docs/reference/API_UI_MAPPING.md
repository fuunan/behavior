# API ↔ UI 接口对照表 — BehaviorApp v2.0.1

| API 端点 | 方法 | 前端页面 | 前端组件/调用 | 状态 |
|----------|------|---------|-------------|------|
| /auth/register | POST | LoginPage | RegisterPage.tsx | ✅ |
| /auth/login | POST | LoginPage | LoginPage.tsx | ✅ |
| /projects | GET | DashboardPage | api/projects.ts → listProjects() | ✅ |
| /projects | POST | DashboardPage | api/projects.ts → createProject() | ✅ |
| /projects/{id} | DELETE | DashboardPage | api/projects.ts → deleteProject() | ✅ |
| /mice?project_id= | GET | ColonyPage | api/mice.ts → listMice() | ✅ |
| /mice?project_id= | POST | ColonyPage | api/mice.ts → createMouse() | ✅ |
| /mice/{id} | PATCH | ColonyPage | api/mice.ts → updateMouse() | ✅ |
| /mice/batch | POST | ColonyPage | api/mice.ts → batchUpdate() | ✅ |
| /mice/{id}/life-events | POST | ColonyPage | (详情Drawer，未接API) | ⚠️ |
| /experiments?project_id= | GET | ExperimentPage | api/experiments.ts → listExperiments() | ✅ |
| /experiments?project_id= | POST | ExperimentPage | api/experiments.ts → createExperiment() | ✅ |
| /experiments/{id} | DELETE | ExperimentPage | api/experiments.ts → deleteExperiment() | ✅ |
| /pipelines/split | POST | ExperimentPage | api/pipelines.ts → splitVideos() | ✅ |
| /pipelines/track | POST | ExperimentPage | api/pipelines.ts → trackMice() | ✅ |
| /pipelines/analyze | POST | ExperimentPage | api/pipelines.ts → analyzeExperiment() | ✅ |
| /pipelines/aggregate | POST | AnalysisPage | api/pipelines.ts → aggregateResults() | ✅ |
| /pipelines/export | POST | AnalysisPage | api/pipelines.ts → exportResults() | ✅ |

## 已知缺口
- `/mice/{id}/life-events` POST: 前端 ColonyPage 的 Detail Drawer 未接生命周期事件添加API（⚠️ 低优先级）
