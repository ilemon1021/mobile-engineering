"""Descriptive comparison of two controlled runs; consumes JSON on stdin."""
import json
import math
import statistics
import sys

CONDITIONS = {"device", "os", "mode", "scenario", "data", "network", "warmup", "method"}


def summarize(run):
    values = run["samples"]
    if not isinstance(values, list) or not values:
        raise ValueError("缺少样本")
    if any(type(v) not in (float, int) or not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("指标须为非负有限数")
    if not isinstance(run["build"], str) or not run["build"].strip():
        raise ValueError("缺少构建来源")
    return {"build": run["build"], "n": len(values), "median": statistics.median(values),
            "p95": sorted(values)[math.ceil(len(values) * 0.95) - 1]}


def compare(data):
    before, after = data["before"], data["after"]
    env = before["conditions"]
    if (not isinstance(env, dict) or not CONDITIONS <= env.keys()
            or not all(isinstance(v, str) and v.strip() for v in env.values())
            or env != after["conditions"]):
        raise ValueError("采样条件缺失或不可比，请按设备、构建模式和场景分组")
    if data["direction"] not in ("lower", "higher") or not all(
            isinstance(data[k], str) and data[k].strip() for k in ("metric", "unit")):
        raise ValueError("缺少指标、单位或方向")
    a, b = summarize(before), summarize(after)
    delta = b["median"] - a["median"]
    sign = 1 if data["direction"] == "higher" else -1
    warnings = []
    if not a["median"]:
        warnings.append("基线中位数为零，不计算相对变化")
    if min(a["n"], b["n"]) < 20:
        warnings.append("样本不足 20 时最近秩 P95 等于最大值，谨慎解读")
    if sign * delta > 0 and sign * (b["p95"] - a["p95"]) < 0:
        warnings.append("中位数改善但 P95 反向变化")
    return {"metric": data["metric"], "unit": data["unit"], "direction": data["direction"],
            "conditions": env, "before": a, "after": b, "median_delta": delta,
            "median_improvement_pct": sign * delta / a["median"] * 100 if a["median"] else None,
            "warnings": warnings}


if __name__ == "__main__":
    try:
        print(json.dumps(compare(json.load(sys.stdin)), ensure_ascii=False, allow_nan=False))
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        sys.exit(f"无法比较 {error}")
