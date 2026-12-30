# LoanMig：借阅系统 Flask → FastAPI 迁移题包

## 1. 任务目标

把云栖图书馆的旧借阅服务（Flask 2.3 + SQLAlchemy 1.4 + Jinja 服务端渲染）迁移到
FastAPI 0.115 + SQLAlchemy 2.0 + Pydantic v2 + PostgreSQL 17，并交付 React 18 + Vite 5 前端。
8 个旧借阅接口的**状态码与 JSON 字段逐字段冻结**；借阅期限、续借、罚金和预约顺序抽为无 IO 的领域纯函数；
600 条黄金用例与旧实现逐字段一致；并发借阅、续借、批量导入和双跑回滚都必须在真实 PostgreSQL 上验证。

## 2. 固定环境

| 组件 | 版本 |
|---|---|
| Python | 3.13（参考实测 3.13.18） |
| Flask / Jinja / SQLAlchemy 1.4 | 2.3.3 / 3.1.4 / 1.4.54 |
| FastAPI / Uvicorn / Pydantic | 0.115.14 / 0.35.0 / 2.11.7 |
| SQLAlchemy 2.0 | 2.0.41 |
| PostgreSQL | 17.6，端口 5433 |
| Node / React / Vite / Vitest | 22.23.4 / 18.3.1 / 5.4.11 / 2.1.8 |
| pytest / httpx | 8.4.1 / 0.28.1 |

两套 Python 依赖分开安装，避免 SQLAlchemy 1.4 与 2.0 相互覆盖。仓库根 `wheelhouse/` 提供
31 个离线 wheel，覆盖 legacy、new 与 verifier 三个 requirements 文件；离线安装不需要包源：

```text
python3.13 loanmig/scripts/install_offline.py
```

等价手工命令（Windows venv 的 python 在 `Scripts/`，POSIX 在 `bin/`）：

```text
python3.13 -m venv .venv-legacy
.venv-legacy/bin/python -m pip install --no-index --find-links wheelhouse -r loanmig/requirements/legacy.txt
python3.13 -m venv .venv-new
.venv-new/bin/python -m pip install --no-index --find-links wheelhouse -r loanmig/requirements/new.txt -r loanmig/requirements/verifier.txt
```

数据库连接只从环境变量读取：`PGHOST`、`PGPORT`、`PGUSER`、`PGPASSWORD`，也可显式提供
`LOANMIG_LEGACY_DATABASE_URL` 与 `LOANMIG_NEW_DATABASE_URL`。仓库不保存数据库口令。
`run.sh` 需要调用方设置 `LOANMIG_LEGACY_PYTHON`、`LOANMIG_NEW_PYTHON`、`LOANMIG_NODE`
（或让 `node` 在 PATH 中）以及 `PGPASSWORD`；也可以用 `LOANMIG_PGPASSWORD_FILE` 指向本机口令文件。

```bash
export PGPASSWORD='<local test password>'
export LOANMIG_LEGACY_PYTHON="$PWD/.venv-legacy/bin/python"
export LOANMIG_NEW_PYTHON="$PWD/.venv-new/bin/python"
export LOANMIG_NODE="$(command -v node)"
bash run.sh
```

`run.sh` 会重建两个独立数据库 `loanmig_legacy`、`loanmig_new`，各自执行 seed，启动旧服务
`127.0.0.1:9003` 与新服务 `127.0.0.1:8231`，安装前端依赖，然后跑 32 项 verifier。
固定 `SEED=20261229`、`LOANMIG_TODAY=2026-12-29`；生成 8 个馆藏分类、6000 册图书、
2000 名读者、50000 条借阅（45000 已还 / 4000 借阅中 / 1000 预约）。全部合成数据。

种子账号：管理员 `C0001 / admin123`，普通读者 `C0002 / reader123`。仅本机测试数据。

## 3. 工程与文件

```text
loanmig/
  legacy_flask/            旧 Flask 工程，18 个源文件
  new_fastapi/             待迁移的 FastAPI 工程（30 个源文件）
    backend/app/           旧契约、领域层、仓储、服务、双跑网关
    frontend/              React 18 + Vite 5 + Vitest 2
  golden/loan_golden_600.jsonl
  comparator/compare_golden.py
  scripts/                 seed_new.py、migrate.py、build_golden.py 等
  requirements/            legacy.txt、new.txt、verifier.txt
  support/                 verifier_support.py
  scripts/install_offline.py
verifier/                  10 个测试文件、32 个测试
run.sh
wheelhouse/                31 个离线 wheel（legacy/new/verifier）
```

源文件计数不含 `package-lock.json`、`node_modules`、构建产物和日志。
`new_fastapi` 的 30 个源文件是待完成骨架，需要补齐领域/仓储分层、事务与并发保护、原子导入、
全字段双跑和请求号日志，并使 32 项测试通过。
这是做题版 TASK；题包版只额外列出 `solution/` 答案目录与交付说明，不改变本规格，规则位置、
健康检查、双跑 JSONB 与前端测试要求逐字一致。

## 4. 旧契约：8 个接口逐字段冻结

旧服务入口 `flask --app legacy_flask.wsgi:app run --port 9003`；新入口
`uvicorn app.main:app --port 8231`（工作目录 `loanmig/new_fastapi/backend`）。
所有接口要求登录：

- 旧服务：`POST /api/session` 成功后使用 `loanmig_session` Cookie，服务端 `sessions` 表校验过期。
- 新服务：`POST /api/session` 返回 `token`、`token_type=Bearer`、`reader`、`expires_at`；
  业务接口带 `Authorization: Bearer <token>`。新服务也接受内部双跑签名头，但不对外暴露密钥。

新服务登录响应允许比旧服务多 `token` 与 `token_type`，除此之外不得改变 8 个业务接口字段。

| 方法 | 路径 | 成功状态 | 说明 |
|---|---|---|---|
| GET | `/api/books` | 200 | 分页、`q`、`category` |
| GET | `/api/books/{id}` | 200 | 书目详情 |
| GET | `/api/readers/{id}` | 200 | 读者与借阅额度 |
| GET | `/api/loans/{id}` | 200 | 借阅详情 |
| GET | `/api/loans` | 200 | 分页、`status`、`reader_id` |
| POST | `/api/loans` | 201 | 借阅或预约 |
| POST | `/api/loans/{id}/renew` | 200 | 续借 |
| POST | `/api/loans/{id}/return` | 200 | 归还与预约晋升 |

分页响应固定为 `{"items", "page", "page_size", "total", "pages"}`。
书目字段固定为 `id, isbn, title, author, category, category_name, total_copies, available_copies`；
详情另加 `publisher, published_year, description`。读者字段固定为
`id, card_no, name, reader_type, role, max_loans, loan_days, renew_limit,
fine_per_day_cents, fine_cap_cents, active_loan_count, reserved_loan_count`。
借阅字段固定为 `id, book_id, reader_id, book_title, reader_name, status,
borrowed_at, due_at, returned_at, reserved_at, renewed_count, fine_cents, queue_position`。
日期统一 `YYYY-MM-DD`；`fine_cents` 为整数分。

错误统一 `{"error": {"code", "message", "details"}}`，HTTP 状态与旧服务的 `code` 一致：
404 `not_found`、405 `method_not_allowed`、422 `validation_error`、401 会话错误、409 业务冲突。
FastAPI 的 422 允许在 `details.errors` 保留 Pydantic 的定位信息；归一化比较只要求状态与
`error.code` 相同，且不写库。

健康检查与请求号：旧服务 `GET /health` 返回 200 即可。新服务 `GET /health` 返回 200 JSON，
至少包含 `status: "ok"` 与 `request_id`；请求带 8–64 位 `[A-Za-z0-9_-]` 的 `X-Request-ID` 时，
响应头 `X-Request-ID` 与响应体 `request_id` 必须回显同一值，未带时由服务生成。新服务每个请求的
日志必须包含该 `request_id` 与请求路径；日志格式、其余字段和日志文件内的排版不限，默认写入
`LOANMIG_LOG_FILE` 或 `loanmig/new_fastapi/backend/loanmig-new.log`。

## 5. 借阅领域规则

| 读者类型 | 最大借阅+预约 | 可借天数 | 续借上限 | 每日罚金（分） | 封顶（分） |
|---|---:|---:|---:|---:|---:|
| student | 5 | 14 | 2 | 50 | 2000 |
| faculty | 10 | 30 | 3 | 30 | 3000 |
| staff | 7 | 21 | 2 | 50 | 2500 |
| public | 3 | 7 | 1 | 100 | 1500 |

`reference` 分类：可借 3 天、续借 0 次，其余上限与读者类型一致。

规则必须是纯函数，不连接数据库、不读文件、不发网络请求。规则位置：
`app/domain/policies.py` 的 `policy_for`、`due_date_for`、`overdue_days`、`evaluation_for`；
`app/domain/fines.py` 的 `fine_cents`；`app/domain/reservations.py` 的 `reservation_order_key`。
`app/rules.py` 只做兼容门面，不能成为另一份规则实现。

关键语义：

- 罚金 = min(max(0, 逾期天数) × 每日罚金, 封顶)。已还记录按 `returned_at` 与 `due_at` 算，
  未还记录按 `today` 与 `due_at` 算。
- 到期日当天仍可续借；逾期不可续借；续借达到上限再续借返回
  `409 renew_limit_exceeded`；逾期返回 `409 overdue_renew_forbidden`。
- 同一读者对同一本书不能同时持有 active 与 reserved；重复返回 `409 duplicate_loan`。
- 有可借库存时创建 active 并扣减 `available_copies`；无库存时创建 reserved，入队时间 `reserved_at`。
- 归还 active 时计算罚金；若有预约，按 `(reserved_at, id)` 最早者晋升为 active，库存仍占用；
  无预约才把可借数加一，且不超过总馆藏。
- 借阅、归还、续借必须在事务内对关键行加锁，保证并发下不出现负库存、不丢预约、
  续借次数只增加实际成功次数。

## 6. 批量导入与管理端

`POST /api/admin/readers/import` 仅管理员。请求：

```json
{"batch_id": "import-001", "readers": [
  {"card_no": "T0001", "name": "读者一", "reader_type": "student", "pin": "reader123"}
]}
```

`batch_id` 幂等：首次成功返回 201 和 `inserted`、`already_applied=false`；同一批次重复提交
返回 200、`inserted=0`、`already_applied=true`，不得重复入账。
整批在一个事务内完成：任意一行重复 `card_no`、重复编号或校验失败返回 422，前面已处理的
行也全部回滚。10000 行导入必须在 60 秒内完成。

`GET/POST /api/admin/switch` 只管理员：模式为 `legacy`、`dual`、`new`。
`GET /api/admin/dualrun/diffs` 返回最近的差异行；`DELETE /api/admin/dualrun/diffs` 清空。

## 7. 双跑、告警与回滚

新服务 8231 是迁移期入口，按 `runtime_switch.mode` 决定路由：

- `new`：执行新服务；写操作成功后镜像到旧服务。响应头
  `X-Loanmig-Backend: new` 与 `X-Loanmig-Mirror-Status`。
- `legacy`：转发旧服务；写操作成功后在旧服务提交并镜像到新库。响应头
  `X-Loanmig-Backend: legacy` 与 `X-Loanmig-Mirror-Status`。
- `dual`：同时执行新旧实现，比较**完整 JSON 字段**，不只比较状态码。差异写入
  `dualrun_diffs`（请求号、方法、路径、两边状态、字段级差异 JSONB），向
  `dualrun-alert.log` 写 `ALERT dualrun diff`，响应头带
  `X-Loanmig-Diff-Count`、`X-Loanmig-Alert`。

`dualrun_diffs` 的固定列为 `request_id, method, path, legacy_status, new_status,
differences(JSONB), created_at`。`differences` 存储字段差异数组；每项必须能标识字段路径
（`path` 推荐 JSONPath 如 `$.title`，也接受 `field`/`name`/`pointer` 或 RFC6902 的 `/title`），
并至少保留旧值 `legacy`、新值 `new` 之一或 RFC6902 的 `value`。只比较状态码、仅写空数组或
不记录字段标识均不合格。

一键切回旧服务即 `POST /api/admin/switch {"mode":"legacy"}`；切回新服务即
`{"mode":"new"}`。因为双向写镜像，切换前写入的数据在另一个库中仍可读取。
迁移脚本 `loanmig/scripts/migrate.py` 使用 `run_key` 幂等键，重复执行不重复入账。

## 8. 黄金语料与比对器

`loanmig/golden/loan_golden_600.jsonl` 每行包含：

- `rule_input` 与 `rule_expected`：旧纯函数在四种读者、八个分类、active/returned/reserved、
  到期/逾期/续借上限边界上的输出；
- `api_expected`：旧 Flask 服务对 600 个真实 seed 借阅的完整 JSON。

`loanmig/comparator/compare_golden.py --base-url http://127.0.0.1:8231` 读取
`LOANMIG_TOKEN`，同时比较 600 条纯函数与 600 条 API 响应，输出
`cases=600 rule_differences=0 api_differences=0` 才退出 0。

## 9. 前端

`loanmig/new_fastapi/frontend` 使用 React 18、Vite 5、Vitest 2、jsdom、Testing Library。
`npm run build` 必须通过；`npm test` 至少覆盖首屏中文标题、馆藏书目、借阅记录和中文登录表单。
测试数量不限；`npm test` 使用 Vitest JSON reporter 时，必须有状态为 passed 的用例标题分别
包含“标题”“书目”“借阅记录”“登录表单”四个关键词。verifier 不匹配任何固定测试数量。
构建产物在 `dist/`。前端请求使用 `Authorization: Bearer`，默认 API 地址
`http://127.0.0.1:8231`，可用 `VITE_API_BASE` 覆盖。

## 10. Verifier：10 文件 32 例

| 分组 | 文件 | 例数 | 覆盖 |
|---|---|---:|---|
| 契约冻结 | `test_contract_books.py`、`test_contract_loans.py`、`test_contract_errors_dates.py` | 6 | 书目结构、借阅 201、续借/归还、422/404/405、罚金整数分与日期 |
| 领域与黄金 | `test_domain_rules.py`、`test_golden.py` | 6 | 读者档位、续借/逾期、罚金封顶、预约顺序、无 IO、600 条纯函数与 API、比对器 |
| 并发与幂等 | `test_concurrency.py` | 5 | 同书并发不超库存、重复借阅、并发续借只加一次、批次幂等、10000 行 60 秒且整体事务 |
| 会话与权限 | `test_sessions_permissions.py` | 5 | 旧 Cookie、新 Bearer、过期 401、读者不可调管理端、错误结构 |
| 双跑与回滚 | `test_dualrun_gateway.py` | 4 | 差异写表与告警、切主到新、切回旧、旧模式写镜像并回切数据不丢 |
| 性能与回归 | `test_perf_queries.py`、`test_frontend_regression.py` | 6 | 借阅查询 P95 ≤ 旧服务 1.2 倍、健康检查 200 与请求号日志、50 并发无错、前端构建、首屏测试、旧 8 接口可达 |

合计 32 例，`verifier/` 目录只允许这 10 个测试文件；公共辅助放 `loanmig/support/`。

## 11. 验收与区分度

- 基线 30 源文件必须可启动、可被 verifier 收集，并在上述六个分组均有失败。
- 完成后的实现必须 32/32 通过，字段逐项一致。
- 实现必须拦截契约改名/分页改名、双跑只看状态码、借阅先去锁读后更新这三类问题。
- 初始 workspace 不包含参考实现、答案补丁、证据或任何本机凭据。
