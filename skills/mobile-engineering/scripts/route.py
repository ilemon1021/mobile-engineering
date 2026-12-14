"""Select a workflow from structured intent. Never reads or writes project data."""
import argparse
import json

INTENTS = ("investigate", "fix", "feature", "resume", "design", "review",
           "performance", "refactor", "impact", "verify", "compare", "swarm", "unknown")


def route(intent, *, read_only=False, authorized=False, existing=False,
          explicit=False, document=False):
    def result(target, action, reason):
        return dict(target=target, action=action, reason=reason)

    if intent not in INTENTS:
        raise ValueError(intent)
    specialists = {"impact": "mobile-blast-radius", "verify": "mobile-verify",
                   "compare": "mobile-cross-platform", "design": "mobile-architect",
                   "review": "mobile-code-review"}
    if intent in specialists:
        if intent == "verify" and authorized and not read_only:
            return result(specialists[intent], "verify", "仅执行授权范围内的检查，不修复")
        return result(specialists[intent], "read-only", "只分析现有材料，不写入或改变设备")
    if intent == "swarm":
        return result("mobile-swarm", "read-only", "仅规划，实际执行须继承业务门禁与单独的委派授权")
    if intent in ("performance", "refactor") and (read_only or not authorized):
        return result("mobile-" + intent, "read-only", "分析现状与方案，不修改代码")
    if intent == "investigate" or read_only:
        return result("mobile-investigate", "read-only", "只调查，不写入")
    if intent == "unknown":
        return result("standard", "clarify", "澄清目标，暂不修改")
    if intent == "resume" and not existing:
        return result("standard", "locate", "定位已有工作包，不新建")
    if existing:
        return result("mobile-feature-delivery", "restore", "核对历史状态，仅按原门禁继续")
    if intent == "feature":
        missing = [k for k, v in (("显式调用 $mobile-feature-delivery", explicit),
                                  ("有效 HTML/MD", document), ("明确开始开发", authorized)) if not v]
        if missing:
            return result("standard", "hold", "缺少 " + "、".join(missing))
        return result("mobile-feature-delivery", "preflight", "核对范围和位置，从第 1 步开始")
    if intent == "fix":
        if authorized:
            return result("mobile-bug-fix", "repair", "仅独立缺陷及授权范围")
        return result("mobile-investigate", "read-only", "没有修复授权")
    if intent in ("performance", "refactor") and authorized:
        return result("mobile-" + intent, intent, "仅按授权范围实施并复验")
    return result("standard", "clarify", "无法确定执行范围")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intent", choices=INTENTS)
    for flag in ("read-only", "authorized", "existing", "explicit", "document"):
        parser.add_argument("--" + flag, action="store_true")
    print(json.dumps(route(**vars(parser.parse_args())), ensure_ascii=False))
