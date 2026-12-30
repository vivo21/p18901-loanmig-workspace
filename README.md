# LoanMig 初始工作区

本仓库是借阅系统迁移任务的做题起点：旧 Flask 服务（18 源文件）可独立运行，
`loanmig/new_fastapi` 是 30 源文件的目标骨架，供完成 FastAPI 0.115 + SQLAlchemy 2.0 +
Pydantic v2 + PostgreSQL 17 + React 18 迁移。完整规格见 `TASK.md`。

## 环境

```bash
python3.13 -m venv .venv-legacy
.venv-legacy/bin/pip install -r loanmig/requirements/legacy.txt
python3.13 -m venv .venv-new
.venv-new/bin/pip install -r loanmig/requirements/new.txt -r loanmig/requirements/verifier.txt
```

需要 Node 22.23.4、PostgreSQL 17.6（端口 5433）与可用的 `PGPASSWORD`。
所有测试数据由 `SEED=20261229` 合成，时钟固定为 `LOANMIG_TODAY=2026-12-29`。

```bash
export PGPASSWORD='<local test password>'
export LOANMIG_LEGACY_PYTHON="$PWD/.venv-legacy/bin/python"
export LOANMIG_NEW_PYTHON="$PWD/.venv-new/bin/python"
export LOANMIG_NODE="$(command -v node)"
bash run.sh
```

`run.sh` 建两个独立测试库、各自 seed、启动旧服务 9003 与新服务 8231、安装前端依赖并运行
`verifier/` 的 10 个文件 32 项测试。首跑前端会执行一次 `npm ci`。

## 起点行为

基线工程可启动、可被 verifier 收集，但六组测试均有失败：书目字段与旧契约不一致、
领域纯函数/仓储分层缺失、导入逐行提交、借阅缺少并发行锁、管理端权限与请求号日志未接、
双跑只比较状态码。任务是在不改变旧服务 8 个接口契约的前提下完成迁移。

关键资料：

- `TASK.md`：字段契约、借阅规则、并发/幂等、双跑/回滚和 32 项测试映射。
- `loanmig/golden/loan_golden_600.jsonl`：600 条规则与旧 API 黄金用例。
- `loanmig/legacy_flask/`：旧服务与可运行的旧契约 oracle。
- `verifier/`：10 个测试文件，共 32 项。
- `SOURCES.md`：依赖许可证与合成数据授权。
