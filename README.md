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

> 本文介绍本地 stdio 服务。`SPEEDIANCE_BASE_URL` 指向账号所在区域的 Open API 根地址，只填协议和域名，不加 `/v1` 或 `/mcp`。例如中国区使用 `https://openapi-cn.speediance.com`。

## 2. 环境要求

- Python 3.10 或更高版本
- 可访问对应区域 Open API 的网络
- 门户生成的个人访问令牌（access token），以及对应接口的 scope
- 支持 MCP 的 Codex CLI

## 3. 安装

### macOS / Linux

```bash
mkdir -p ~/mcp-servers/speediance
cd ~/mcp-servers/speediance
# 将 speediance_mcp.py 和 requirements.txt 放入此目录
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Windows PowerShell

```powershell
mkdir "$HOME\mcp-servers\speediance"
cd "$HOME\mcp-servers\speediance"
# 将 speediance_mcp.py 和 requirements.txt 放入此目录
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

程序从进程环境读取以下变量。`.env.example` 仅作参考，程序不会自动加载 `.env`。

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

列表出现 `speediance` 表示配置已加载。先调用 `get_user_profile` 确认授权和账号，再查询其他数据。例如在 Codex 中输入

- “调用 Speediance 获取当前用户资料。”
- “查询我最近 30 天所有来源的训练记录，读取全部分页。”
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

以下 JSON 是工具参数。按用户所在时区查询自然日时，建议使用 `yyyy-MM-dd`。也可传带时区的 ISO 8601 时间，如 `2026-10-01T00:00:00Z` 或 `2026-10-01T08:00:00+08:00`。HTTP 客户端会自动编码偏移量中的 `+`。

成功响应的 `code` 为 `0`。列表位于 `data.records`，时间戳使用 UTC。没有值的业务字段通常直接省略。健康指标和睡眠只返回速境硬件来源的数据，第三方同步记录不在查询范围内。统计时保留缺测日期，避免将其计为零。

### 7.1 用户资料

“获取当前账号资料。”

`get_user_profile` 无需参数。返回昵称 `nickname`、生理性别 `biological_sex` 和周岁 `age`。未设置性别或出生日期时省略相应字段。响应不含用户 ID、出生日期、手机号或邮箱。

### 7.2 训练列表

“查询 2026 年 10 月 1 日至 10 月 31 日的训练记录，最多每页 50 条。”

`get_workouts` 按训练开始时间倒序返回，仅用 `start_time` 筛选。以下示例覆盖用户当地 10 月全月的所有训练来源。

```json
{
  "start": "2026-10-01",
  "end": "2026-11-01",
  "source": "all",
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
| `ai` | AI 生成 |
| `general` | 综合训练（Strap / 手动 / NANO） |
| `all` | 全部来源 |

注意：不传 `source` 时只返回 Gym Monster / Pal / Ultra 的训练记录；需要跨设备、跨来源的全量数据时请显式传 `source="all"`。

响应记录字段包括 `id`（如 `course_1832456`，用于查详情）、`start_time`、`end_time`、`timezone_offset`、`training_mode`、`training_name`、`training_source`、`device_type`、`device_name`、`sport_type`、`course_id`、`course_name`、`distance`、`distance_unit`、`duration_milli`、`total_volume_kg`、`exercise_count`、`calorie_kcal`、`mechanical_work_kj`。

`exercise_count` 是已训练动作数。`mechanical_work_kj` 是机械做功（kJ），与消耗热量 `calorie_kcal` 分开统计。距离按 `distance_unit` 解读。

### 7.3 训练详情

“查询 workout_id 为 course_1832456 的训练详情。”

对应工具：`get_workout_detail`

参数：
- `workout_id`：训练记录 ID，取自训练列表
- `language`：`zh-CN` 或 `en`，列表与详情均默认 `en`。

详情中的 `set_count` 统计所有动作的总组数，包含未训练动作和未训练组。`exercises[].set_count` 同样包含未训练组。统计实际完成量时请核对每组的 `repetitions`（完成次数）和 `weight_kg`（组内最大负重）。

自由训练在列表中统一显示为 `Free Lift`，详情可区分自由或目标划船、滑雪。根据训练类型，详情还可包含机械做功 `mechanical_work_kj`、心率、功率、配速、训练压力和完成率等。

`exercises[].sets[]` 可包含每组的时长、休息时间以及逐次负重、速度和功率数组。没有逐次数据时省略相应字段。若单条详情超出本地响应大小限制，可调整 `SPEEDIANCE_MAX_RESPONSE_CHARS`。

### 7.4 训练目标

“查询 2026 年 7 月 1 日至今仍在进行或已暂停的训练目标。”

对应工具：`get_training_goals`

```json
{
  "start": "2026-07-01",
  "status": "in_progress,paused"
}
```

按目标开始时间筛选，早于区间开始的目标即使仍在进行也可能不返回。`status` 可选 `in_progress`、`paused`、`ended`。响应含 `goal_type`（`muscle_building` / `fat_loss` / `ai_training` / `cardio_improvement`）、`total_duration_sec`、`total_calorie_kcal`、`total_volume_kg` 等。

### 7.5 身体指标

“获取最新的体重、BMI、体脂率和骨骼肌量。”

对应工具：`get_body_metrics`

每个 `metric` 只返回最新的 `value`，各项测量日期可能不同。可查询体成分、围度、分部位估算 1RM、训练累计、最大心率及夜间静息心率。

- `measured_at` 表示测量时间，1RM 使用力量分数最后更新时间。训练累计和最大心率省略该字段。
- 质量、训练容量和 1RM 用 `kg`，身高和围度用 `cm`，体脂率用 `%`，FFMI 用 `kg/m2`，心率用 `bpm`。BMI 省略 `unit`。
- 累计训练时长用秒，热量用 `kcal`，累计做功 `total_energy` 用焦耳（J）。与单次训练的 `mechanical_work_kj` 对比前需换算单位。

### 7.6 体脂秤测量记录

“看下我最近 10 次体脂秤测量的体脂率和内脏脂肪。”

对应工具：`get_body_fat_measurement`

```json
{ "limit": 10 }
```

返回最近 `limit` 条（1-100，默认 20）测量记录，`created_at` 为测量时间。可用字段包括体重、BMI、体脂率、肌肉量、脂肪量、去脂体重、骨骼肌量、FFMI、内脏脂肪指数、皮下脂肪、体水分、蛋白质、骨量、基础代谢、腰臀等围度、四肢与躯干脂肪/肌肉量、`body_type`、`body_score`、`device_name`。质量字段恒为 kg、长度字段恒为 cm，与用户单位设置无关。未测得的指标可能省略。按日期分析时需自行筛选返回记录，最多可取最近 100 条。

### 7.7 每日健康指标（心率、HRV、血氧、VO2 max 等）

“查询 2026 年 10 月 17 日至 10 月 23 日每天的心率。”

对应工具：`get_daily_metrics`

```json
{
  "metric": "heart_rate",
  "start": "2026-10-17",
  "end": "2026-10-24"
}
```

`metric` 取值与单位：

| metric | 含义 | 单位 |
|---|---|---|
| `walking_asymmetry` | 步行不对称 | `%` |
| `hrv` | 心率变异性 | `ms` |
| `night_hrv` | 夜间心率变异性 | `ms` |
| `blood_oxygen` | 血氧饱和度 | `%` |
| `heart_rate` | 心率 | `bpm` |
| `respiratory_rate` | 夜间呼吸频率 | `breaths/min` |
| `vo2max` | 最大摄氧量 | `mL/kg/min` |
| `skin_temperature` | 皮肤温度 | `°C` |

`metric` 必填，建议使用表中的小写值。按用户当地日期 `date` 倒序返回，每天一条，包含 `metric_type`、`daily_average` 和 `unit`。`daily_latest`、`daily_minimum` 和 `daily_maximum` 在不可用时省略。

### 7.8 睡眠

`get_sleep` 根据睡眠结束时用户所在时区的日期 `assigned_date` 筛选。**起止日期都包含在内，即使 `end` 是零点也包含当天。** 跨夜睡眠归到醒来的那一天。

查询 2026 年 10 月 23 日这一天的睡眠，将 `start` 和 `end` 设为同一天。

```json
{"start": "2026-10-23", "end": "2026-10-23"}
```

查询 10 月 17 日至 23 日共 7 天的睡眠。对比上一节，查同一周的每日心率时，`end` 要填 10 月 24 日。

```json
{"start": "2026-10-17", "end": "2026-10-23", "limit": 7}
```

`limit` 只控制最多返回多少条记录。服务按归属日期倒序返回，不会从区间外补齐。只传 `limit=30` 仍使用默认日期范围。要查询连续 30 个自然日，请将 `start` 设为 `end` 前 29 天。

`sleep_start_time` 和 `sleep_end_time` 是 UTC 时间戳。`total_sleep_duration_min` 为不含清醒的净睡眠分钟数。浅睡、深睡、REM、未分类和清醒时长分别为 `core_sleep_duration_min`、`deep_sleep_duration_min`、`rem_sleep_duration_min`、`unclassified_sleep_duration_min` 和 `awake_duration_min`，最多两位小数。没有未分类片段时该项为 0。

### 7.9 绑定设备

“列出当前账号绑定的设备。”

对应工具：`get_devices`

返回 `model`、`nickname`、`binding_status`（恒为 `bound`）、`last_active_at`（最近一次登录或绑定时间）。未设置昵称时省略 `nickname`。

## 8. 参数与边界校验

四个支持时间范围的工具均可省略 `start` 和 `end`。默认 `end` 为当前时间，`start` 为 `end` 前 7 天。纯日期由服务端按用户时区零点解析。日期和时间戳混用时，区间校验交给服务端。

| 工具 | 筛选依据 | 日期边界 | 最大起止间隔 | 条数与分页 |
|---|---|---|---|---|
| `get_workouts` | 训练开始时间 | 含起不含止 | 60 天 | `limit` 1–100，默认 20，游标分页 |
| `get_training_goals` | 目标开始时间 | 含起不含止 | 366 天 | 不分页 |
| `get_daily_metrics` | 每日指标 | 含起不含止 | 183 天 | 不分页 |
| `get_sleep` | 睡眠归属日期 | 包含首尾，允许同日 | 30 天 | `limit` 1–30，默认 30，不分页 |

前三项要求 `end` 晚于 `start`。睡眠的起止日期若相隔 30 天，实际覆盖 31 个自然日，最多返回其中最近的 30 条记录。

## 9. 错误码与排查

| code | HTTP | 含义 | 处理方式 |
|---|---|---|---|
| 40001 | 400 | 参数缺失或格式错误 | 按提示修正参数，注意区间上限差异 |
| 40004 | 400 | 时间跨度超限 | 按第 8 节的边界拆分查询 |
| 40102 | 401 | token 缺失、无效、过期或已撤销 | 不要重试，向门户重新生成令牌 |
| 40301 | 403 | token 缺少接口所需 scope | 按工具表检查授权范围 |
| 40306 | 403 | 需要 Wellness 会员资格 | 非会员不能创建/刷新令牌，已有令牌也无法调用接口；先开通会员 |
| 40401 | 404 | 资源不存在或无权访问 | 检查 workout_id 与 base URL |
| 42901 | 429 | 用户维度限流（默认 100 次 / 15 分钟，以平台配置为准） | 等待响应头 `X-RateLimit-Reset`（Unix 秒）后重试 |
| 50000 / 50301 | 500 / 503 | 服务端临时错误 | 退避后重试 |

常见现象排查：

| 现象 | 常见原因 | 处理方式 |
|---|---|---|
| 提示未配置 token | 环境变量缺失 | 检查 Codex MCP 配置中的 `SPEEDIANCE_ACCESS_TOKEN` |
| 请求超时 | 网络或服务端响应慢 | 检查网络，适当增加 timeout |
| 响应过大 | 查询范围或记录数量过多 | 减少 limit、缩短时间范围；训练记录用 next_token 分页 |
| MCP 工具未出现 | Codex 配置或 Python 路径错误 | 检查 TOML、绝对路径并重启 Codex |
| 查不到心率/HRV | 日期范围或数据来源不匹配 | 确认速境手环在查询期间有记录，检查 `heart_rate`、`hrv` 或 `night_hrv` |

业务错误信息会保留 `code`、`message` 与 `trace_id`；`trace_id` 可在门户「请求日志」中检索，反馈问题请一并提供。

## 10. 安全建议

本项目可访问身体指标、心率、HRV、睡眠等敏感个人数据，建议：

1. token 只授予业务必需的读取 scope。
2. 不要将 token 放入提示词、工具参数、代码仓库或日志。
3. 不要把 MCP Server 暴露到公网；本地 Codex 场景优先使用 stdio。
4. 在共享电脑上限制 `config.toml` 文件权限。
5. 不要把完整健康数据响应复制到公开 issue 或群聊。
6. 若 token 泄露，立即在门户刷新令牌（签发即轮换旧令牌）。

## 11. 适用范围

本地适配器提供文档列出的 9 个只读 GET 接口。访问令牌需提前在门户准备。只有 `get_workouts` 支持游标分页，体脂秤与睡眠查询均受 `limit` 限制。

## 12. 项目文件

- `speediance_mcp.py`：MCP Server 主程序
- `requirements.txt`：Python 依赖
- `.env.example`：环境变量模板（不要填入真实 token）
- `README.md`：本使用说明
