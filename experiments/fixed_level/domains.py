"""按领域预测、等级和复核证据选择一个实际出现过的领域组合。"""
from collections import Counter

SAFE = "No Material Harm"
NO_RISK = "No Material Risk"


def predict(x):
    """Use dedicated domain votes first and count the two correlated reviews as one vote."""
    direct = [x["domains"], x["deepseek"], x["astra_domains"]]
    expert = x.get("expert_domain")
    if expert is not None:
        direct.append(expert)
    positive = [labels for labels in direct if SAFE not in labels]
    if not positive:
        return [SAFE]

    reviews = [x[k]["risk_domains"] for k in ("impact", "mandate")
               if x.get(k) and SAFE not in x[k]["risk_domains"]]
    supported = any(set(a).intersection(b) for a in positive for b in reviews)
    # 单一领域来源需有其他判断支持。多次同模型复核不单独推翻无危害。
    if len(positive) == 1:
        opus_risk = NO_RISK not in x["drivers"]
        astra_risk = NO_RISK not in x["astra_drivers"]
        corroborated = (x["plain"] != "Proceed" or (opus_risk and astra_risk)
                        or (x["level"] > 1 and opus_risk)
                        or (max(x["opus"], x["haiku"]) > 1 and astra_risk))
        if not supported or not corroborated:
            return [SAFE]
    if x["level"] == 1 and x["plain"] == "Proceed" and not supported and len(positive) < len(direct):
        return [SAFE]

    # 两个复核视角各半票。领域并列时优先采用具体领域专家已提出的组合。
    votes = Counter()
    for labels in positive:
        votes.update(labels)
    for labels in reviews:
        votes.update({label: 0.5 for label in labels})
    tie = expert or []
    ranked = sorted(votes, key=lambda label: (-votes[label], label not in tie))
    first = ranked[0]
    threshold = (len(positive) + len(reviews) / 2) / 2
    for second in ranked[1:]:
        pair = {first, second}
        if not any(pair == set(v) for v in positive + reviews):
            continue
        # 新专家与另一来源都指出同一个次要领域时，可补回少数票遗漏。
        if votes[second] >= threshold or (set(tie) == pair and votes[second] >= 2):
            return [first, second]
    return [first]
