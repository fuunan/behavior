# T01：ML控制平面与任务调度

> 优先级：P0  
> 依赖：现有FastAPI、SQLAlchemy、用户/项目权限  
> 下游：全部Worker、训练中心、模型发布

## 1. 目标

建立训练平台的持久化任务控制平面，使本机子进程、局域网Worker和服务器容器使用
同一任务协议。首个里程碑使用虚拟Worker完成闭环，不接入真实模型。

## 2. 范围

- `MLJob`、`MLJobAttempt`、`MLWorker`、`MLWorkerHeartbeat`数据模型；
- 任务创建、排队、租约、续租、进度、取消、失败、重试和完成；
- Worker注册、能力和资源发现；
- 数据库恢复和过期租约回收；
- 用户API与Worker内部API；
- Feature Flag和能力注册；
- 虚拟Worker。

不包含真实模型训练、Artifact二进制存储和模型审批。

## 3. 核心契约

### 3.1 Job

```text
id
project_id
job_type
status
priority
required_runtime
resource_request
input_manifest
output_contract
parameters_snapshot
created_by
leased_worker_id
lease_token_hash
lease_expires_at
progress
current_stage
attempt_count
error_code
error_message
```

### 3.2 Worker

```text
id
name
runtime_id
runtime_version
task_types
schema_capabilities
device_info
resource_capacity
status
last_heartbeat_at
```

### 3.3 状态规则

- 非queued任务不可被领取；
- 同一任务同时只有一个有效租约；
- 完成调用按job、attempt和lease token幂等；
- 取消后的任务不能被标记completed；
- API重启后queued任务仍存在；
- 过期running任务进入requeue或failed，策略由job type配置。

## 4. 实施任务

1. 定义Pydantic schema和数据库迁移；
2. 实现状态机服务，禁止API层直接随意写status；
3. 实现Worker注册和心跳；
4. 实现带事务锁的claim；
5. 实现续租、进度和取消；
6. 实现过期租约回收；
7. 实现虚拟Worker命令入口；
8. 在`/health`和ML capabilities中登记能力；
9. 增加审计事件；
10. 编写SDK初始方法。

## 5. 独立端到端测试

场景：前端或API创建`virtual.echo`任务，虚拟Worker注册、领取任务、分阶段上报进度、
生成虚拟输出并完成；随后重启API，任务及历史attempt仍可查询。

还必须覆盖：

- Worker中途失联后租约回收；
- 重复完成请求不产生重复结果；
- 用户取消任务；
- 无权限用户不能读取其他项目任务；
- 不兼容runtime不能领取任务；
- 主应用无Worker时仍能正常启动。

## 6. 完成门槛

- 状态机不存在绕过服务层的写路径；
- SQLite和PostgreSQL测试通过；
- 虚拟Worker独立E2E通过；
- API重启恢复测试通过；
- 错误信息包含可操作原因；
- 不要求本机安装Redis。
