# 运行报告

## 环境

| 项 | 值 |
| --- | --- |
| 操作系统 | Windows（本机联调机） |
| Python | 3.11.9 |
| pytest | 8.4.2 |
| Playwright | 1.64.1 |
| 浏览器 | Chromium 156.0.8078.4（Playwright 驱动，headless） |
| 数据库 | SQLite（每次运行使用临时库，跑完即弃） |

## 执行命令

```bash
python -m pytest -q
```

## 实测输出（节选）

```text
...........                                                              [100%]
11 passed, 2 warnings in 9.52s
```

两条 warning 来自 uvicorn 依赖的 websockets 库（`websockets.legacy` 已废弃），与本仓库代码无关。

用例耗时分布（`--durations=8` 实测）：

```text
2.17s setup    tests/test_e2e_apply_flow.py::test_ac1_ac2_submit_flow[chromium]
1.46s call     tests/test_e2e_apply_flow.py::test_ac1_ac2_submit_flow[chromium]
1.27s setup    tests/test_api_contract.py::test_missing_human_token_returns_400
1.24s teardown tests/test_e2e_apply_flow.py::test_ac4b_missing_token_400[chromium]
0.62s call     tests/test_e2e_apply_flow.py::test_ac3_duplicate_in_browser[chromium]
0.54s setup    tests/test_e2e_apply_flow.py::test_ac3_duplicate_in_browser[chromium]
0.47s setup    tests/test_e2e_apply_flow.py::test_ac4a_consent_gate[chromium]
0.43s setup    tests/test_e2e_apply_flow.py::test_ac4b_missing_token_400[chromium]
```

## 用例与 AC 对照

| 用例 | 覆盖 | 断言要点 |
| --- | --- | --- |
| `test_missing_human_token_returns_400` | AC4 | 400 且 `code=missing_human_check_token`，不落库 |
| `test_invalid_human_token_returns_400` | AC4 边界 | token 错误同样 400，错误码区分 |
| `test_missing_consent_returns_400` | AC4 边界 | 服务端二次兜底，`privacy_consent_required` |
| `test_lead_fields_and_attribution` | AC1 | 7 个表单字段 + `status=new` + 三个 UTM 字段 |
| `test_first_contact_due_is_24_hours` | AC2 | 差值严格等于 `timedelta(hours=24)` |
| `test_duplicate_phone_within_window` | AC3 | 200 + 复用 lead_id + 线索数 1 |
| `test_lead_list_filters` | AC1 边界 | source/status 过滤与空来源返回空列表 |
| `test_ac1_ac2_submit_flow` | AC1 + AC2 | 真实浏览器：UTM 隐藏域、按钮门禁、成功文案、页面显示的截止时间与接口一致 |
| `test_ac3_duplicate_in_browser` | AC3 | 「再提交一次」后二次提交，页面出现重复提示 |
| `test_ac4a_consent_gate` | AC4 | disabled → 勾选 enabled → 取消 disabled |
| `test_ac4b_missing_token_400` | AC4 | 真实 400 响应渲染成证据卡片，访问日志留痕 |

## 证据文件

| 文件 | 生成方式 |
| --- | --- |
| `docs/checks/pytest.log` | 完整 pytest 输出（含 summary 与耗时） |
| `docs/checks/server-access.log` | 接口桩访问日志，由中间件逐请求写盘 |
| `docs/checks/ac-states.log` | 每条 AC 的期望/实测/证据，测试会话结束时落盘 |
| `docs/checks/ac1-leads-sample.log` | `scripts/apply_http.py` + `scripts/leads_dump.py` 的真实终端输出 |
| `docs/checks/ac4-missing-token.log` | `scripts/probe_400.py` 的真实终端输出 |
| `docs/screenshots/*.png` | Playwright 真实截图，390×844（移动）/ 900×640（证据卡片） |

## 复现步骤

1. `python -m pip install -r requirements.txt`；2. 若本机无 Playwright 浏览器，执行 `python -m playwright install chromium`；3. `python -m pytest -q`；4. 检查 `docs/checks/` 与 `docs/screenshots/` 是否刷新，`ac-states.log` 应有 10 行（表头 + 9 条记录）。

## 已知缺口

见 README 第 10 节：并发去重未加唯一约束、人机校验用固定测试 token、只测 Chromium、未覆盖下游短信与工作台回写。

