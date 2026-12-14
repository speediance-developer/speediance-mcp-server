"""
Speediance Open API -> MCP adapter.

Exposes the read-only Speediance Open API (v1) as MCP tools over stdio.
API reference: speediance-open-api.md (developer portal -> API Docs, for AI agents).

与现版对外文档对齐的要点：
    - 对外接口不返回 user_id，/v1/me 也不返回出生日期；用户身份由 access token 隐式确定
    - 响应中无值的字段整体不返回，不会出现 null
    - 健康数据只来自速境硬件，第三方同步的数据不返回
    - /v1/daily-metrics 支持 night_hrv（夜间心率变异性，ms）
    - /v1/workouts 的 source 收敛为 monster / bike / ai / general / all（不区分大小写，默认 monster）
    - /v1/sleep 的 limit 为 1-30 天（默认 10），返回睡眠分期时长（分钟）
    - 错误码新增 40306：账号需要 Wellness+ / Wellness Go 会员

Environment variables:
    SPEEDIANCE_BASE_URL            API base URL, default https://open.speediance.com
    SPEEDIANCE_ACCESS_TOKEN        personal access token, sent as Authorization: Bearer
    SPEEDIANCE_TIMEOUT_SECONDS     HTTP timeout in seconds, default 30
    SPEEDIANCE_MAX_RESPONSE_CHARS  response size guard, default 30000
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import quote

import httpx
from fastmcp import FastMCP

mcp = FastMCP("speediance")

BASE_URL = os.getenv("SPEEDIANCE_BASE_URL", "https://open.speediance.com").strip().rstrip("/")
if BASE_URL and "://" not in BASE_URL:
    BASE_URL = f"https://{BASE_URL}"
ACCESS_TOKEN = os.getenv("SPEEDIANCE_ACCESS_TOKEN", "").strip()
TIMEOUT_SECONDS = float(os.getenv("SPEEDIANCE_TIMEOUT_SECONDS", "30"))
MAX_RESPONSE_CHARS = int(os.getenv("SPEEDIANCE_MAX_RESPONSE_CHARS", "30000"))

VALID_LANGUAGES = {"zh-CN", "en"}

# GET /v1/workouts?source= 的取值（训练产生方式，接口不区分大小写，默认 monster）
# monster：Gym Monster / Gym Pal / Ultra；bike：VeloNix；ai：AI 生成或手动录入；
# general：综合训练（Strap / 手动 / NANO）；all：全部来源
VALID_SOURCES = {"monster", "bike", "ai", "general", "all"}

# GET /v1/training-goals?status= 的取值
VALID_GOAL_STATUSES = {"in_progress", "paused", "ended"}

# GET /v1/daily-metrics/{metric} 支持的指标（接口区分大小写，客户端做了容错归一化）
VALID_DAILY_METRICS = {
    "walking_asymmetry", "hrv", "night_hrv", "blood_oxygen", "heart_rate",
    "respiratory_rate", "vo2max", "skin_temperature",
}
DAILY_METRIC_UNITS = {
    "walking_asymmetry": "%",
    "hrv": "ms",
    "night_hrv": "ms",
    "blood_oxygen": "%",
    "heart_rate": "bpm",
    "respiratory_rate": "breaths/min",
    "vo2max": "mL/kg/min",
    "skin_temperature": "°C",
}

# 各接口允许的最大查询区间（天），依据 API 文档
MAX_RANGE_DAYS = {
    "workouts": 60,
    "training-goals": 366,
    "daily-metrics": 183,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_iso(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 必须是 ISO 8601 时间字符串，例如 2026-01-01T00:00:00Z")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} 不是有效的 ISO 8601 时间：{value}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} 必须包含时区，例如 Z 或 +08:00")
    return parsed


def _validate_range(start: str, end: str, max_days: int, label: str) -> None:
    s = _parse_iso(start, "start")
    e = _parse_iso(end, "end")
    if e <= s:
        raise ValueError("end 必须晚于 start")
    if (e - s).total_seconds() > max_days * 24 * 60 * 60:
        raise ValueError(f"{label}查询区间不能超过 {max_days} 天，请缩小范围或分批查询")


def _check_language(language: str) -> None:
    if language not in VALID_LANGUAGES:
        raise ValueError("language 只能是 zh-CN 或 en")


def _limit(value: int, maximum: int = 100) -> int:
    """limit 为 1..maximum 的整数；训练列表与体脂秤默认 20，睡眠默认 10 且上限 30。"""
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= maximum:
        raise ValueError(f"limit 必须是 1 到 {maximum} 之间的整数")
    return value


def _request(method: str, path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    if not ACCESS_TOKEN:
        raise RuntimeError(
            "未配置 SPEEDIANCE_ACCESS_TOKEN。请在 MCP 环境变量中配置有效 access_token。"
        )
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Accept": "application/json",
    }
    url = f"{BASE_URL}{path}"
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
            response = client.request(method, url, headers=headers, params=params)
    except httpx.TimeoutException as exc:
        raise RuntimeError(f"Speediance API 请求超时（{TIMEOUT_SECONDS} 秒）") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Speediance API 网络请求失败：{type(exc).__name__}") from exc

    try:
        payload = response.json()
    except ValueError:
        excerpt = response.text[:500]
        raise RuntimeError(
            f"Speediance API 返回非 JSON 响应，HTTP {response.status_code}：{excerpt}"
        )

    if response.is_error:
        # 不回显请求头，避免泄露 access token。
        message = payload.get("message") if isinstance(payload, dict) else None
        biz_code = payload.get("code") if isinstance(payload, dict) else None
        detail = f"Speediance API HTTP {response.status_code}" + (f"：{message}" if message else "")
        if response.status_code == 401:
            detail += "；令牌缺失、无效、过期或已撤销，请重新生成令牌（不要重试）"
        elif response.status_code == 403 and biz_code in (40301, "40301"):
            detail += "；令牌缺少该接口所需 scope，请在门户重新授权"
        elif response.status_code == 403 and biz_code in (40306, "40306"):
            detail += "；该账号不是 Wellness+ / Wellness Go 会员，无法创建令牌或调用开放接口"
        if response.status_code == 429:
            reset = response.headers.get("X-RateLimit-Reset")
            remaining = response.headers.get("X-RateLimit-Remaining")
            if reset:
                detail += f"；限流重置时间 X-RateLimit-Reset={reset}（Unix 秒）"
            if remaining:
                detail += f"；当前窗口剩余 X-RateLimit-Remaining={remaining}"
        raise RuntimeError(detail)

    if not isinstance(payload, dict):
        raise RuntimeError("Speediance API 响应格式异常：顶层 JSON 应为对象")

    # 统一 envelope：code/message/data/trace_id/server_time，code=0 表示成功。
    code = payload.get("code")
    if code not in (0, "0"):
        raise RuntimeError(
            f"Speediance API 业务错误 code={code}, message={payload.get('message', '')}, "
            f"trace_id={payload.get('trace_id', '')}"
        )

    result = {
        "code": payload.get("code"),
        "message": payload.get("message"),
        "data": payload.get("data"),
        "trace_id": payload.get("trace_id"),
        "server_time": payload.get("server_time"),
    }
    serialized = json_dumps(result)
    if len(serialized) > MAX_RESPONSE_CHARS:
        raise RuntimeError(
            f"API 响应过大（约 {len(serialized)} 字符，限制 {MAX_RESPONSE_CHARS}）。"
            "请缩短时间范围或减小 limit；训练记录可用 next_token 分页。"
        )
    return result


def json_dumps(value: Any) -> str:
    import json
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


@mcp.tool
def get_user_profile() -> dict[str, Any]:
    """
    获取当前用户基本信息（昵称、生理性别、年龄）。需要 profile:read 权限。
    不返回用户 ID、手机号、邮箱与出生日期；用户身份由 access token 隐式确定。
    建议先调用本接口确认 token 有效。
    """
    return _request("GET", "/v1/me")


@mcp.tool
def get_workouts(
    start: Optional[str] = None,
    end: Optional[str] = None,
    limit: int = 20,
    source: Optional[str] = None,
    next_token: Optional[str] = None,
    language: str = "zh-CN",
) -> dict[str, Any]:
    """
    查询训练记录列表，按训练开始时间倒序，使用游标分页。需要 workouts:read 权限。

    参数：
    - start：ISO 8601 起始时间（含）。首页必填，与 end 间隔不超过 60 天。
    - end：ISO 8601 结束时间（不含），默认当前时间。
    - limit：每页条数 1-100，默认 20。
    - source：训练产生方式，单个取值，不区分大小写：monster（Gym Monster / Gym Pal / Ultra）、
      bike（VeloNix）、ai（AI 生成或手动录入）、general（综合训练：Strap / 手动 / NANO）、all（全部来源）。
      不传时接口默认 monster，只会返回 Gym Monster / Pal / Ultra 的训练；需要全部来源请传 all。
    - next_token：上一页响应 data.next_token。翻页时以其为准，start/end/source 会被忽略。
    - language：返回内容语言，zh-CN 或 en，默认 zh-CN。

    响应 data 为 {"records": [...], "next_token": "..."}；next_token 为空表示没有下一页。
    """
    _check_language(language)
    params: dict[str, Any] = {"limit": _limit(limit), "language": language}
    if next_token and next_token.strip():
        params["next_token"] = next_token.strip()
        return _request("GET", "/v1/workouts", params)
    if not start:
        raise ValueError("首页查询必须提供 start（ISO 8601，例如 2026-10-01T00:00:00Z）")
    end_value = end.strip() if end else _now_iso()
    _validate_range(start, end_value, MAX_RANGE_DAYS["workouts"], "训练记录")
    params["start"] = start.strip()
    params["end"] = end_value
    if source:
        if "," in source:
            raise ValueError("source 只接受单个取值；需要全部来源请传 all")
        value = source.strip().lower()
        if value and value not in VALID_SOURCES:
            raise ValueError(
                f"不支持的 source：{source}；可选值：{'、'.join(sorted(VALID_SOURCES))}"
            )
        if value:
            params["source"] = value
    return _request("GET", "/v1/workouts", params)


@mcp.tool
def get_workout_detail(workout_id: str, language: str = "zh-CN") -> dict[str, Any]:
    """
    根据 workout_id 获取单次训练详情（含 exercises、sets、逐组重量/次数/功率等）。
    需要 workoutdetail:read 权限。

    - workout_id：形如 course_1832456，取自 get_workouts 的 records[].id
    - language：返回内容语言，zh-CN 或 en，默认 zh-CN

    与列表相比额外包含：avg/max_heart_rate、avg/max_power_w、avg/max_cadence、avg/max_speed、
    speed_unit、avg/min/max_pace、pace_unit、步频步幅、normalized_power_w、intensity_factor、
    training_stress_score、power_to_weight、ftp_w/best_ftp_w、阻力、爬升、左右平衡，
    以及 session_number、effective_stimulation_percent、completion_rate_percent、heart_rate_source。
    exercises 按训练顺序给出；单车 / Strap / 手动等无动作的训练为空数组。
    sets[] 除基础字段外，还可能有 target_repetitions、distance_m、pace_sec_per_500m、
    stroke_rate_spm、avg_pull_n、avg_speed_mps，以及按次（每个 repetition）展开的
    base_weight_kg / extra_weight_kg / average_load_kg 与左右向心速度、功率数组
    （无逐次数据时不返回）。
    """
    if not workout_id or not workout_id.strip():
        raise ValueError("workout_id 不能为空")
    _check_language(language)
    return _request(
        "GET", f"/v1/workouts/{quote(workout_id.strip(), safe='')}",
        {"language": language},
    )


@mcp.tool
def get_training_goals(
    start: str,
    end: Optional[str] = None,
    status: Optional[str] = None,
) -> dict[str, Any]:
    """
    查询训练目标列表，按目标开始时间倒序，一次性返回（不分页）。需要 workouts:read 权限。

    参数：
    - start：ISO 8601 起始时间（含），作用于目标开始时间，必填。
    - end：ISO 8601 结束时间（不含），默认当前时间，与 start 间隔不超过 366 天。
    - status：目标状态，逗号分隔，可选 in_progress、paused、ended；不传则不过滤。

    响应 records 字段含 goal_type（muscle_building / fat_loss / ai_training /
    cardio_improvement）、status、start_time、end_time、paused_at、
    total_duration_sec、total_calorie_kcal、total_volume_kg。
    """
    if not start or not start.strip():
        raise ValueError("start 不能为空（ISO 8601，例如 2026-07-01T00:00:00Z）")
    end_value = end.strip() if end else _now_iso()
    _validate_range(start, end_value, MAX_RANGE_DAYS["training-goals"], "训练目标")
    params: dict[str, Any] = {"start": start.strip(), "end": end_value}
    if status:
        values = [x.strip() for x in status.split(",") if x.strip()]
        invalid = sorted(set(values) - VALID_GOAL_STATUSES)
        if invalid:
            raise ValueError(
                f"不支持的 status：{'、'.join(invalid)}；可选值：{'、'.join(sorted(VALID_GOAL_STATUSES))}"
            )
        params["status"] = ",".join(values)
    return _request("GET", "/v1/training-goals", params)


@mcp.tool
def get_body_metrics() -> dict[str, Any]:
    """
    获取最新身体指标（每个指标一条，取该指标的最新值）。需要 body:read 权限。

    响应 records 字段：metric、value、unit、measured_at；不返回 user_id。
    数据只来自速境硬件（体脂秤与手环），第三方同步的数据不返回。
    - 体成分：weight、height、bmi、body_fat_percentage、lean_body_mass、ffmi、bone_mass、skeletal_muscle_mass
    - 训练累计：total_training_duration、total_training_volume、total_calories、total_energy（总做功）
    - 围度：chest/waist/hip/upper_arm/forearm/thigh/calf_circumference
    - 力量：chest/shoulder/back/leg_one_rep_max（分部位估算 1RM）
    - 心率：max_heart_rate、resting_heart_rate（夜间静息心率）
    记录顺序：有测量时间的按 measured_at 倒序在前，训练累计与最大心率在最后；
    measured_at 对 1RM 指标是力量分数最后更新时刻，对训练累计与最大心率不返回。
    unit 随用户单位设置：质量与训练容量/1RM 为 kg 或 lb，身高与围度为 cm 或 in；
    体脂为 %、FFMI 为 kg/m2、训练时长为 s、卡路里为 kcal、总做功为 J、心率为 bpm、BMI 不返回。
    无数据的指标不返回（训练累计为 0 也不返回）。
    """
    return _request("GET", "/v1/body-metrics")


@mcp.tool
def get_body_fat_measurement(limit: int = 20) -> dict[str, Any]:
    """
    查询最近的体脂秤测量记录，按测量时间倒序，一次性返回（不分页）。需要 body:read 权限。

    - limit：条数 1-100，默认 20

    只返回含体成分数据（骨骼肌量）的测量，未注册账号的家庭成员测量被排除。
    响应 records 字段：id、created_at、updated_at、biological_sex、age、height_cm、body_score、
    body_type（thin/lean/lean_muscular/slim/muscular/standard/athletic/slightly_overweight/
    overweight/heavy/hidden_obesity）、obesity_level、standard_weight_kg、weight_kg、bmi、
    body_fat_percent、muscle_mass_kg、fat_mass_kg、fat_free_mass_kg、skeletal_muscle_mass_kg、ffmi、
    visceral_fat_index、subcutaneous_fat_kg、body_water_kg、protein_mass_kg、bone_mass_kg、
    basal_metabolism_kcal、neck/chest/waist/hip_cm、waist_to_hip_ratio、upper_arm_cm、thigh_cm、
    四肢与躯干的脂肪/肌肉量、device_name。
    注意：质量字段恒为 kg、长度字段恒为 cm，与用户单位设置无关；秤未测到的指标不返回。
    """
    return _request("GET", "/v1/body-fat-measurement", {"limit": _limit(limit)})


@mcp.tool
def get_daily_metrics(metric: str, start: str, end: Optional[str] = None) -> dict[str, Any]:
    """
    查询速境手环测量的每日健康指标，每天一条，按日期倒序，一次性返回（不分页）。
    需要 body:read 权限。

    参数：
    - metric：指标，必填。可选 walking_asymmetry（步行不对称，%）、hrv（HRV，ms）、
      night_hrv（夜间心率变异性，ms）、blood_oxygen（血氧饱和度，%）、heart_rate（心率，bpm）、
      respiratory_rate（呼吸频率，breaths/min）、vo2max（最大摄氧量，mL/kg/min）、
      skin_temperature（皮肤温度，°C）
    - start：ISO 8601 起始时间（含），必填
    - end：ISO 8601 结束时间（不含），默认当前时间，与 start 间隔不超过 183 天

    响应 records 字段：date（用户时区 yyyy-MM-dd）、metric_type、daily_latest、
    daily_minimum、daily_maximum、daily_average、unit。无测量数据的日期不返回。
    """
    key = (metric or "").strip().lower().replace("-", "_")
    key = {"vo2_max": "vo2max", "heartrate": "heart_rate"}.get(key, key)
    if key not in VALID_DAILY_METRICS:
        raise ValueError(
            f"不支持的 metric：{metric}；可选值：{'、'.join(sorted(VALID_DAILY_METRICS))}"
        )
    if not start or not start.strip():
        raise ValueError("start 不能为空（ISO 8601，例如 2026-09-23T00:00:00Z）")
    end_value = end.strip() if end else _now_iso()
    _validate_range(start, end_value, MAX_RANGE_DAYS["daily-metrics"], "每日指标")
    return _request(
        "GET", f"/v1/daily-metrics/{quote(key, safe='')}",
        {"start": start.strip(), "end": end_value},
    )


@mcp.tool
def get_sleep(limit: int = 10, end: Optional[str] = None) -> dict[str, Any]:
    """
    查询睡眠数据，每天一条，从 end 之前最近的一天开始倒序返回。需要 sleep:read 权限。

    - limit：天数 1-30，默认 10
    - end：ISO 8601 结束时间（不含），默认当前时间

    响应 records 字段：assigned_date（睡眠结束所在用户时区日期 yyyy-MM-dd）、
    sleep_start_time、sleep_end_time、total_sleep_duration_min（总睡眠，不含清醒）、
    core_sleep_duration_min（浅睡）、deep_sleep_duration_min（深睡）、
    rem_sleep_duration_min（REM）、unclassified_sleep_duration_min（未分类）、
    awake_duration_min（清醒）。不返回 user_id；时长均为分钟、两位小数；
    无睡眠数据的日期不返回，某个睡眠阶段无数据时该字段也不返回。
    """
    params: dict[str, Any] = {"limit": _limit(limit, 30)}
    if end:
        _parse_iso(end, "end")
        params["end"] = end.strip()
    return _request("GET", "/v1/sleep", params)


@mcp.tool
def get_devices() -> dict[str, Any]:
    """
    获取当前账号已绑定的设备，最近活跃的在前。需要 devices:read 权限。

    响应 records 字段：model（如 Gym Monster、Gym Pal、VeloNix、Speediance Strap）、
    nickname、binding_status（恒为 bound）、last_active_at。
    """
    return _request("GET", "/v1/devices")


if __name__ == "__main__":
    # Codex 通过 stdio 启动此进程；不要在 stdout 打印调试日志。
    mcp.run(transport="stdio")
