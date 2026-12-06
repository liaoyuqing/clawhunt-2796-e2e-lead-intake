# 官网入驻申请 → 招商线索入池（端到端用例）

对应工单【S4-E2E-027】。仓库内含一条可直接跑通的完整链路：静态官网申请页 `/apply`（HTML + CSS + JS，移动优先）、FastAPI 接口桩（申请落库 + 线索查询）、Playwright 端到端用例与证据。全链路纯本地运行，不访问外网，不依赖任何第三方 SDK。

## 1. 目录结构

```text
app/
  main.py            FastAPI 应用工厂与三条路由（申请页、申请提交、线索列表）+ 访问日志中间件
  settings.py        运行时配置（环境变量驱动，缺省值仅用于本地联调）
  models.py          线索表 sales_leads（含统一审计字段与软删除标记）
  db.py              SQLAlchemy 2 引擎与会话工厂
  industry.py        产业方向字典（虚构，6 个条目）
  static/apply.html  申请页结构（手机号、企业名称、产业方向、工位数、意向入驻时间、隐私授权）
  static/apply.css   移动优先样式（390px 视口为基准，420px / 760px 两档增强）
  static/apply.js    UTM 归因读取、授权门禁、提交与成功/重复/错误三态渲染
tests/
  conftest.py        session 级夹具：进程内起 uvicorn、准备 Chromium、收口 AC 状态文件
  support.py         虚构测试数据、请求体构造、AC 状态记录器
  test_api_contract.py  接口层契约（AC1/AC2/AC3/AC4 的 API 分支）
  test_e2e_apply_flow.py  真实浏览器端到端（提交成功、重复提示、授权门禁、缺 token 400）
scripts/
  serve.py           本地起接口桩并打印运行地址
  apply_http.py      不经浏览器直接提交一份申请（联调/手工复现）
  leads_dump.py      打印线索池 JSON（逐字段核对）
  probe_400.py       缺 token 场景探测，命中 400 时退出码 0
docs/
  screenshots/       6 张真实截图（表单未授权、表单就绪、提交成功、重复提示、400 响应、线索接口）
  checks/            运行日志与机器可读 AC 状态表
```

## 2. 环境与依赖

Python 3.11.9（3.11 及以上均可）、Chromium（Playwright 驱动）。依赖见 `requirements.txt`：FastAPI 0.115.6、uvicorn 0.34.0、SQLAlchemy 2.0.36、pydantic 2.10.4、httpx 0.28.1、pytest 8.4.2、playwright 1.64.1。

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium   # 本机已装 Chromium 时可跳过
```

## 3. 一条命令跑完

```bash
python -m pytest -q
```

该命令会自行在回环地址上拉起接口桩（端口由系统分配）、用真实 Chromium 走完 AC1–AC4、生成 6 张截图与 4 份日志。实测输出（2026-12-06，本机）：

```text
11 passed, 2 warnings in 9.52s
```

失败时按 `docs/checks/pytest.log` 末尾的 `short test summary info` 定位；截图只在断言之前生成，因此失败用例的最后一张截图往往停在出错的那一屏。

## 4. 手工联调（不跑测试时）

```bash
python scripts/serve.py                  # 打印运行地址，Ctrl+C 退出
python scripts/apply_http.py --base <运行地址> --phone 13800138088 --seats 12
python scripts/leads_dump.py --base <运行地址> --source website --phone 13800138088
python scripts/probe_400.py --base <运行地址>   # 期望 HTTP 400 且 RESULT PASS
```

运行地址由 `serve.py` 在启动时打印（回环地址 + 端口），仓库内不写死任何地址。

## 5. 接口契约

### POST /api/apply

请求体（JSON）：`company_name`、`contact_name`、`phone`、`industry`、`seats_required`、`intended_move_in_date`（YYYY-MM-DD）、`consent_privacy`、`human_check_token`、`attribution{utm_source,utm_campaign,utm_medium,landing_path,referrer}`。

| 场景 | 状态码 | 响应要点 |
| --- | --- | --- |
| 首次提交 | 201 | `status=created`，`message=提交成功，预计 24 小时内联系您`，返回 `lead_id`、`created_at`、`first_contact_due_at` |
| 同手机号 10 分钟内重复 | 200 | `status=duplicate`，`message=我们已经收到您的申请`，复用首次 `lead_id` |
| 缺 `human_check_token` | 400 | `detail.code=missing_human_check_token` |
| token 与配置不一致 | 400 | `detail.code=invalid_human_check_token` |
| 未勾选隐私授权 | 400 | `detail.code=privacy_consent_required` |
| 手机号/工位数/日期不合法 | 400 | `invalid_phone` / `invalid_seats` / `invalid_move_in_date` |

### GET /api/sales/leads

查询参数：`source`、`status`、`phone`、`limit`（1–200，默认 50）、`offset`。返回 `{total, limit, offset, filters, items[]}`；`items[]` 字段与表单一致，另含 `id`、`org_id`、`site_id`、`source`、`status`、`attribution`、`first_contact_due_at`、`created_at`、`created_by`、`updated_at`、`deleted_at`。

### 其他

`GET /healthz` 健康检查；`GET /api/meta/industries` 返回产业方向字典；`GET /apply` 返回申请页；`/static/*` 静态资源。

## 6. 数据模型与时间约定

`sales_leads` 按统一约定带 `id`(UUID)、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at`（软删除）。时间统一以 UTC 存储：SQLite 只保存朴素时间，写入前换算为 UTC，读出一律补 `+00:00` 输出 ISO 8601；`first_contact_due_at = created_at + 24h` 在写入时一次算好，不依赖读取时计算。去重窗口按 `created_at >= now - 10 分钟` 且手机号相同、`deleted_at` 为空来判定。

## 7. 验收标准对照

| AC | 判据 | 命令 | 证据 |
| --- | --- | --- | --- |
| AC1 线索字段与 UTM 归因 | 页面提交后 `GET /api/sales/leads?source=website` 出现该线索，`status=new`，7 个表单字段一致，`attribution.utm_source=e2e`、`utm_campaign=apply` | `python -m pytest -q tests/test_api_contract.py::test_lead_fields_and_attribution` / `...::test_ac1_ac2_submit_flow` | `docs/checks/ac1-leads-sample.log`、`docs/checks/ac-states.log`、`docs/screenshots/03-submit-success.png`、`docs/screenshots/06-leads-api.png` |
| AC2 首次联系时限 24 小时 | `first_contact_due_at - created_at == 24h`，两端均为 UTC ISO | `...::test_first_contact_due_is_24_hours` | `docs/checks/ac-states.log`、`docs/screenshots/03-submit-success.png`（页面显示截止时间） |
| AC3 10 分钟内重复只生成 1 条 | 第二次提交返回 200 + `我们已经收到您的申请`，该手机号线索数仍为 1 | `...::test_duplicate_phone_within_window` / `...::test_ac3_duplicate_in_browser` | `docs/screenshots/04-duplicate-received.png`、`docs/checks/server-access.log` |
| AC4 未授权与缺 token | 未勾选时按钮 disabled 且有提示；不带 token 的请求 400 | `...::test_ac4a_consent_gate` / `...::test_ac4b_missing_token_400` / `python scripts/probe_400.py --base <运行地址>` | `docs/screenshots/01-form-consent-required.png`、`docs/screenshots/05-missing-token-400.png`、`docs/checks/ac4-missing-token.log` |

`docs/checks/ac-states.log` 是机器可读状态表，列为 `AC|检查项|期望|实测|证据文件`，每行由对应用例在断言通过后用真实返回值写入。

## 8. 截图清单

| 文件 | 画面内容 |
| --- | --- |
| `docs/screenshots/01-form-consent-required.png` | 390×844 移动端视口，表单已填满、UTM 来源角标可见、隐私授权未勾选，提交按钮灰置，红色提示「请先阅读并勾选隐私授权」 |
| `docs/screenshots/02-form-ready.png` | 同一表单勾选授权后，提示消失、按钮变为可点击的品牌绿 |
| `docs/screenshots/03-submit-success.png` | 表单隐藏、成功面板显示「提交成功，预计 24 小时内联系您」、线索编号与首次联系截止时间（UTC） |
| `docs/screenshots/04-duplicate-received.png` | 二次提交后同一面板显示「我们已经收到您的申请」与复用的线索编号 |
| `docs/screenshots/05-missing-token-400.png` | 深色证据卡片：`POST /api/apply` 返回 HTTP 400、错误码、服务端访问日志末 6 行（含 `-> 400`） |
| `docs/screenshots/06-leads-api.png` | 深色证据卡片：`GET /api/sales/leads?source=website` 的真实 JSON，含 attribution 与 24 小时截止时间 |

## 9. 对接点（正式环境替换项）

- **S4-SITE（官网）**：当前 `/apply` 由接口桩直接托管，正式环境改为官网静态站点，提交逻辑复用 `static/apply.js`；页面里的固定测试 token 换成站点侧的人机校验组件（滑块/行为校验）产生的短时 token。
- **S3-SALES（业务员工作台）**：`GET /api/sales/leads` 是线索池读取的最小契约，正式环境由工作台后端提供，字段名与 `status` 枚举保持一致；`source=website` 固定表示官网来源。
- **存储**：测试用 SQLite 便于一键跑通；正式环境按统一约定使用 PostgreSQL 16，表结构交由 Alembic 迁移，`attribution` 可改为 JSONB。
- **配置**：`APPLY_DATABASE_URL`、`APPLY_HUMAN_CHECK_TOKEN`、`APPLY_ORG_ID`、`APPLY_SITE_ID`、`APPLY_DEDUPE_MINUTES`、`APPLY_FIRST_CONTACT_HOURS`、`APPLY_BIND_PORT`，全部只从环境变量读取。

## 10. 已知缺口

- 去重只按「手机号 + 10 分钟窗口」串行判定，未加数据库唯一约束，高并发下同一手机号理论上可能写入两条；正式环境需要唯一索引或分布式锁。
- 人机校验在测试环境用固定 token 模拟，只验证「有/无/错」三态，未接真实校验服务。
- 只覆盖 Chromium（Playwright 自带内核），未跑 WebKit/Firefox；移动端用视口模拟，未上真机。
- 未覆盖短信通知、线索分配、工作台回写等下游环节。
- 时间为服务器本地时钟，测试未固定系统时间（未使用时间冻结库），因此断言基于「同一请求内的两个时间戳」，不受时钟漂移影响。

## 11. 数据与合规

测试数据全部虚构：企业「星澜智造（虚构）」「云栖数贸（虚构）」，联系人「林舟」「沈禾」，手机号 13800138000 段为测试号段。仓库不包含任何真实企业、个人信息、账号凭据或访问令牌；运行期不发外部网络请求。

