# Speediance MCP Server 使用说明

## 1. 这个工具做什么

本项目把 Speediance Open API v1 封装成 MCP Server，供 Codex 等 MCP 客户端调用。它是一个轻量适配层：

- MCP 工具负责接收模型参数、做边界校验。
- 通过 HTTPS 调用 Speediance Open API（`GET ${BASE_URL}${path}`）。
- 使用 `Authorization: Bearer <access_token>` 认证。
- 按统一响应 envelope 解析，把 `code`、`message`、`data`、`trace_id`、`server_time` 返回给 MCP 客户端。
- 使用 stdio 传输，不需要额外开放 HTTP 端口或部署公网服务。

当前提供 9 个 MCP 工具，覆盖 API 文档中的全部对外接口（均为只读）：

| MCP 工具名 | API | Scope |
|---|---|---|
| `get_user_profile` | `GET /v1/me` | `profile:read` |
| `get_workouts` | `GET /v1/workouts` | `workouts:read` |
| `get_workout_detail` | `GET /v1/workouts/{workout_id}` | `workoutdetail:read` |
| `get_training_goals` | `GET /v1/training-goals` | `workouts:read` |
| `get_body_metrics` | `GET /v1/body-metrics` | `body:read` |
| `get_body_fat_measurement` | `GET /v1/body-fat-measurement` | `body:read` |
| `get_daily_metrics` | `GET /v1/daily-metrics/{metric}` | `body:read` |
| `get_sleep` | `GET /v1/sleep` | `sleep:read` |
| `get_devices` | `GET /v1/devices` | `devices:read` |

> 早期版本的 `GET /v1/heart-rate` 与 `GET /v1/hrv` 已由 `GET /v1/daily-metrics/{metric}` 取代并暂停对外，本项目同步移除对应工具，改为通过 `get_daily_metrics(metric="heart_rate" | "hrv")` 查询。

## 2. 环境要求

- Python 3.10 或更高版本
- 可访问 `https://open.speediance.com` 的网络
- 门户生成的个人访问令牌（access token），以及对应接口的 scope
- 支持 MCP 的 Codex CLI

## 3. 安装

### macOS / Linux

```bash
mkdir -p ~/mcp-servers/speediance
cd ~/mcp-servers/speediance
# 将 speediance_mcp.py 放入此目录
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Windows PowerShell

```powershell
mkdir "$HOME\mcp-servers\speediance"
cd "$HOME\mcp-servers\speediance"
# 将 speediance_mcp.py 放入此目录
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

如果你只拿到了单独的 Python 文件，也可以直接安装依赖：

```bash
pip install "fastmcp>=2.0,<3.0" "httpx>=0.27,<1.0"
```

## 4. 配置环境变量

程序读取以下环境变量：

| 变量 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `SPEEDIANCE_BASE_URL` | 否 | `https://open.speediance.com` | API 根地址 |
| `SPEEDIANCE_ACCESS_TOKEN` | 是 | 无 | 门户生成的个人访问令牌 |
| `SPEEDIANCE_TIMEOUT_SECONDS` | 否 | `30` | HTTP 超时时间 |
| `SPEEDIANCE_MAX_RESPONSE_CHARS` | 否 | `30000` | 单次返回大小保护阈值 |

不要把真实 token 写进代码、提交到 Git，或作为 MCP 工具参数交给模型。

## 5. 配置 Codex

编辑用户级配置文件：

- macOS / Linux：`~/.codex/config.toml`
- Windows：`%USERPROFILE%\.codex\config.toml`

将下面配置加入文件。请把路径改成你自己的实际路径。

### macOS / Linux 示例

```toml
[mcp_servers.speediance]
command = "/Users/你的用户名/mcp-servers/speediance/.venv/bin/python"
args = ["/Users/你的用户名/mcp-servers/speediance/speediance_mcp.py"]

[mcp_servers.speediance.env]
SPEEDIANCE_BASE_URL = "https://open.speediance.com"
SPEEDIANCE_ACCESS_TOKEN = "替换成你的真实token"
SPEEDIANCE_TIMEOUT_SECONDS = "30"
SPEEDIANCE_MAX_RESPONSE_CHARS = "30000"
```

### Windows 示例

```toml
[mcp_servers.speediance]
command = "C:\\Users\\你的用户名\\mcp-servers\\speediance\\.venv\\Scripts\\python.exe"
args = ["C:\\Users\\你的用户名\\mcp-servers\\speediance\\speediance_mcp.py"]

[mcp_servers.speediance.env]
SPEEDIANCE_BASE_URL = "https://open.speediance.com"
SPEEDIANCE_ACCESS_TOKEN = "替换成你的真实token"
SPEEDIANCE_TIMEOUT_SECONDS = "30"
SPEEDIANCE_MAX_RESPONSE_CHARS = "30000"
```

注意：

1. TOML 字符串中的 Windows 反斜杠要写成 `\\`。
2. `command` 建议使用虚拟环境中的 Python 绝对路径，避免 Codex 使用到其他 Python 环境。
3. `SPEEDIANCE_ACCESS_TOKEN` 是敏感凭证。请限制配置文件的本机访问权限。
4. 不要在 stdout 输出日志；stdio 是 MCP 协议通信通道。

保存后完全退出并重新启动 Codex。

## 6. 检查是否连接成功

在终端执行：

```bash
codex mcp list
```

如果列表中出现 `speediance`，说明 Codex 已读取到该 MCP 配置。然后在 Codex 对话中询问：

- “调用 Speediance 获取当前用户资料。”
- “查询我最近 30 天的训练记录。”
- “查询我的最新身体指标。”
- “查询最近 7 天的每日心率。”

如果 Codex 无法调用，先检查：

- Python 可执行文件路径是否正确。
- `speediance_mcp.py` 是否存在。
- `SPEEDIANCE_ACCESS_TOKEN` 是否有效。
- token 是否具有所调用工具要求的 scope。
- 本机是否能访问 API 域名。
- Codex 是否在修改配置后重启。

## 7. 工具调用示例

以下是自然语言示例，实际参数由 Codex 根据你的问题生成。所有时间均为 ISO 8601 UTC，例如 `2026-10-01T00:00:00Z`；如需使用 `+08:00` 这类数字时区偏移，客户端会自动做 URL 编码。

### 7.1 用户资料

“获取当前账号资料。”

对应工具：`get_user_profile`，返回 `user_id`、`nickname`、`biological_sex`、`date_of_birth`、`age`（不含手机号、邮箱等敏感字段）。建议先用它确认 token 有效。

### 7.2 训练列表

“查询 2026 年 10 月 1 日至 10 月 31 日的训练记录，最多每页 50 条。”

对应工具参数示例：

```json
{
  "start": "2026-10-01T00:00:00Z",
  "end": "2026-11-01T00:00:00Z",
  "limit": 50,
  "language": "zh-CN"
}
```

如响应 `data.next_token` 非空，继续调用 `get_workouts` 并传入该 `next_token`（此时 `start`、`end`、`source` 会被忽略）。`next_token` 为空表示没有更多数据。

`source` 为单个取值，不区分大小写；不传时服务端按 `monster` 处理：

| source | 含义 |
|---|---|
| `monster` | Gym Monster / Gym Pal / Gym Monster Ultra |
| `bike` | VeloNix |
| `ai` | AI 生成或手动录入 |
| `general` | 综合训练（Strap / 手动 / NANO） |
| `all` | 全部来源 |

注意：不传 `source` 时只返回 Gym Monster / Pal / Ultra 的训练记录；需要跨设备、跨来源的全量数据时请显式传 `source="all"`。

响应记录字段包括 `id`（如 `course_1832456`，用于查详情）、`start_time`、`end_time`、`timezone_offset`、`training_mode`、`training_name`、`training_source`、`device_type`、`device_name`、`sport_type`、`course_id`、`course_name`、`distance`、`distance_unit`、`duration_milli`、`total_volume_kg`、`set_count`、`calorie_kcal`、`energy_kj`。

### 7.3 训练详情

“查询 workout_id 为 course_1832456 的训练详情。”

对应工具：`get_workout_detail`

参数：
- `workout_id`：训练记录 ID，取自训练列表
- `language`：`zh-CN` 或 `en`

除列表字段外，还包含 `avg_heart_rate`、`max_heart_rate`、`avg_power_w`、`max_power_w`、`avg_cadence`、`max_cadence`、`avg_speed`、`max_speed`、`speed_unit`、`avg_pace`、`min_pace`、`max_pace`、`pace_unit`、步幅、`step_count`、`normalized_power_w`、`intensity_factor`、`training_stress_score`、`power_to_weight`、`ftp_w`、`best_ftp_w`、阻力、爬升、`left_balance_percent` / `right_balance_percent`，以及 `session_number`、`effective_stimulation_percent`、`completion_rate_percent`、`heart_rate_source`。

`exercises` 按训练顺序给出（单车、Strap、手动等无动作的训练为空数组），`sets` 除重量、次数、功率、时长、休息外，还可能包含 `target_repetitions`、`distance_m`、`pace_sec_per_500m`、`stroke_rate_spm`、`avg_pull_n`、`avg_speed_mps`，以及按次展开的 `base_weight_kg`、`extra_weight_kg`、`average_load_kg` 与左右向心速度/功率数组（无逐次数据时为 null）。由于含逐次数组，详情响应体可能较大。

### 7.4 训练目标

“查询 2026 年 7 月 1 日至今仍在进行或已暂停的训练目标。”

对应工具：`get_training_goals`

```json
{
  "start": "2026-07-01T00:00:00Z",
  "status": "in_progress,paused"
}
```

`start` 必填，与 `end` 间隔不超过 366 天；`status` 可选 `in_progress`、`paused`、`ended`。响应含 `goal_type`（`muscle_building` / `fat_loss` / `ai_training` / `cardio_improvement`）、`total_duration_sec`、`total_calorie_kcal`、`total_volume_kg` 等。

### 7.5 身体指标

“获取最新的体重、BMI、体脂率和骨骼肌量。”

对应工具：`get_body_metrics`

返回 `records`，每个指标一条 `{user_id, metric, value, unit, measured_at}`，覆盖体成分（体重、身高、BMI、体脂率、去脂体重、FFMI、骨量、骨骼肌量）、训练累计（总时长、总容量、总卡路里、总做功）、围度、各部位估算 1RM，以及最大心率与全天静息心率。

- 记录顺序：有测量时间的按 `measured_at` 倒序在前，训练累计与最大心率在最后（`measured_at` 为 null）。
- 单位随用户设置：质量类与训练容量/1RM 为 `kg` 或 `lb`，身高与围度为 `cm` 或 `in`；体脂 `%`、FFMI `kg/m2`、训练时长 `s`、卡路里 `kcal`、总做功 `J`、心率 `bpm`、BMI 为 null。
- 无数据的指标不返回（训练累计为 0 也不返回）。

### 7.6 体脂秤测量记录

“看下我最近 10 次体脂秤测量的体脂率和内脏脂肪。”

对应工具：`get_body_fat_measurement`

```json
{ "limit": 10 }
```

返回最近 `limit` 条（1-100，默认 20）全身成分数据：体重、BMI、体脂率、肌肉量、脂肪量、去脂体重、骨骼肌量、FFMI、内脏脂肪指数、皮下脂肪、体水分、蛋白质、骨量、基础代谢、腰臀等围度、四肢与躯干脂肪/肌肉量、`body_type`、`body_score`、`device_name`。质量字段恒为 kg、长度字段恒为 cm，与用户单位设置无关。只返回含体成分数据（骨骼肌量）的测量，未注册账号的家庭成员测量被排除。

### 7.7 每日健康指标（心率、HRV、血氧、VO2 max 等）

“查询 2026 年 9 月 23 日至 10 月 23 日每天的心率。”

对应工具：`get_daily_metrics`

```json
{
  "metric": "heart_rate",
  "start": "2026-09-23T00:00:00Z",
  "end": "2026-10-23T00:00:00Z"
}
```

`metric` 取值与单位：

| metric | 含义 | 单位 |
|---|---|---|
| `walking_asymmetry` | 步行不对称 | `%` |
| `hrv` | HRV | `ms` |
| `blood_oxygen` | 血氧饱和度 | `%` |
| `heart_rate` | 心率 | `bpm` |
| `respiratory_rate` | 呼吸频率 | `breaths/min` |
| `vo2max` | 最大摄氧量 | `mL/kg/min` |
| `skin_temperature` | 皮肤温度 | `°C` |

`start` 必填，与 `end` 间隔不超过 183 天。每天一条：`date`（用户时区日期）、`metric_type`、`daily_latest`、`daily_minimum`、`daily_maximum`、`daily_average`、`unit`；无测量数据的日期不返回。

### 7.8 睡眠

“获取最近 20 条睡眠数据。”

对应工具：`get_sleep`

参数：
- `limit`：天数 1 到 30，默认 10
- `end`：可选 ISO 8601 结束时间，默认当前时间

响应含 `assigned_date`（睡眠结束在用户时区的日期）、`sleep_start_time`、`sleep_end_time`、`total_sleep_duration_min`（总睡眠，不含清醒）、`core_sleep_duration_min`（浅睡）、`deep_sleep_duration_min`（深睡）、`rem_sleep_duration_min`、`unclassified_sleep_duration_min`、`awake_duration_min`；时长均为分钟、保留两位小数。睡眠接口不分页，无睡眠数据的日期不返回。

### 7.9 绑定设备

“列出当前账号绑定的设备。”

对应工具：`get_devices`

返回 `model`、`nickname`、`binding_status`（恒为 `bound`）、`last_active_at`，最近活跃的在前。

## 8. 参数与边界校验

MCP Server 会在请求 API 前执行以下校验：

- 时间必须是带时区的 ISO 8601 格式，例如 `2026-10-01T00:00:00Z` 或 `2026-10-01T08:00:00+08:00`。
- `end` 必须晚于 `start`。
- 查询区间上限：训练记录 60 天、训练目标 366 天、每日指标 183 天。
- `limit` 必须为整数：`get_workouts` 与 `get_body_fat_measurement` 为 1-100（默认 20），`get_sleep` 为 1-30（默认 10）。
- `language` 仅允许 `zh-CN` 或 `en`。
- `source` 仅允许 `monster`、`bike`、`ai`、`general`、`all`（不区分大小写，单个取值，不要传逗号列表）；`status` 仅允许 `in_progress`、`paused`、`ended`。
- `metric` 仅允许文档列出的 7 个指标（客户端会把大小写、`-` 与 `vo2_max` 归一化）。
- 首页查训练记录必须提供 `start`；带 `next_token` 翻页时以游标为准。

## 9. 错误码与排查

| code | HTTP | 含义 | 处理方式 |
|---|---|---|---|
| 40001 | 400 | 参数缺失或格式错误 | 按提示修正参数，注意区间上限差异 |
| 40102 | 401 | token 缺失、无效、过期或已撤销 | 不要重试，向门户重新生成令牌 |
| 40301 | 403 | token 缺少接口所需 scope | 按工具表检查授权范围 |
| 40306 | 403 | 账号不是 Wellness+ / Wellness Go 会员 | 非会员不能创建/刷新令牌，已有令牌也无法调用接口；先开通会员 |
| 40401 | 404 | 资源不存在或无权访问 | 检查 workout_id 与 base URL |
| 42901 | 429 | 用户维度限流（默认 100 次 / 15 分钟） | 等待响应头 `X-RateLimit-Reset`（Unix 秒）后重试 |
| 50000 / 50301 | 500 / 503 | 服务端临时错误 | 退避后重试 |

常见现象排查：

| 现象 | 常见原因 | 处理方式 |
|---|---|---|
| 提示未配置 token | 环境变量缺失 | 检查 Codex MCP 配置中的 `SPEEDIANCE_ACCESS_TOKEN` |
| 请求超时 | 网络或服务端响应慢 | 检查网络，适当增加 timeout |
| 响应过大 | 查询范围或记录数量过多 | 减少 limit、缩短时间范围；训练记录用 next_token 分页 |
| MCP 工具未出现 | Codex 配置或 Python 路径错误 | 检查 TOML、绝对路径并重启 Codex |
| 查不到心率/HRV | 仍在使用旧接口思路 | 改用 `get_daily_metrics`，`metric` 传 `heart_rate` / `hrv` |

业务错误信息会保留 `code`、`message` 与 `trace_id`；`trace_id` 可在门户「请求日志」中检索，反馈问题请一并提供。

## 10. 安全建议

本项目可访问身体指标、心率、HRV、睡眠等敏感个人数据，建议：

1. token 只授予业务必需的读取 scope。
2. 不要将 token 放入提示词、工具参数、代码仓库或日志。
3. 不要把 MCP Server 暴露到公网；本地 Codex 场景优先使用 stdio。
4. 在共享电脑上限制 `config.toml` 文件权限。
5. 不要把完整健康数据响应复制到公开 issue 或群聊。
6. 若 token 泄露，立即在门户刷新令牌（签发即轮换旧令牌）。

## 11. 当前版本说明与已知限制

- 这是基于门户《speediance-open-api.md》（面向 AI Agent 的接口说明）编写的客户端适配器，不代表 Speediance 官方 SDK。
- 仅封装文档列出的 9 个 GET 接口，不包含写入、删除或设备控制能力。
- 文档不包含 token 申请/刷新流程，因此需要预先准备有效 token。
- 只有 `get_workouts` 支持游标分页；其余列表接口一次性返回全部结果。
- 返回内容语言默认按 `zh-CN` 传递，可通过工具参数改为 `en`。
- 未在本地拥有真实 API token 的情况下，无法验证线上账号权限、真实返回字段和数据完整性；部署前建议先用只读账号联调。

## 12. 项目文件

- `speediance_mcp.py`：MCP Server 主程序
- `requirements.txt`：Python 依赖
- `.env.example`：环境变量模板（不要填入真实 token）
- `README.md`：本使用说明
