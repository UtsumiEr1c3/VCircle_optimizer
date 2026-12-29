"""当前货架的购买组合试摆。本机和浏览器共用，预览不改原库存。"""

import random
import time
from collections import Counter, defaultdict
from itertools import combinations, product

from placement_search import improve, unpack
from rules import CARDS, VARIANTS, WEIGHTS, check, score, validate
from solver import finish_mix, mix_value, score_floors, seed, trim


def recommend_shop(d):
    validate(d)
    shop = d["shop"]
    check(isinstance(shop, dict), "商店输入无效")
    pt, offers = shop.get("pt"), shop.get("offers")
    check(type(pt) is int and 0 <= pt <= 999999, "请核对可用 PT")
    check(isinstance(offers, list) and 1 <= len(offers) <= 9, "最多支持九个货位")
    slots = defaultdict(list)
    for i, item in enumerate(offers):
        if item is None:
            continue
        check(isinstance(item, dict) and isinstance(item.get("name"), str)
              and item["name"] in CARDS, "请核对商品名称")
        check(type(item.get("price")) is int and 0 < item["price"] <= 999999, "请核对商品价格")
        slots[item["name"]].append(i)
    check(slots, "请先录入商店商品")
    for ids in slots.values():
        ids.sort(key=lambda i: offers[i]["price"])

    # 同名商品按低价优先，同价按格号优先。已有高等级副本保留原等级。
    stock = d["stock"]
    caps = {VARIANTS[k]["name"]: cap for k, (_, cap) in stock.items()}

    def inventory(buy):
        result = stock.copy()
        for i in buy:
            k = offers[i]["name"]
            result[k] = [result.get(k, (0,))[0] + 1, caps.get(k, CARDS[k]["cap"])]
        return result

    def cost(buy):
        return sum(offers[i]["price"] for i in buy)

    choices = []
    for k, ids in slots.items():
        limit = min(len(ids), 32 - stock.get(k, (0,))[0])
        choices.append([ids[:n] for n in range(limit + 1)])
    carts = []
    for groups in product(*choices):
        buy = tuple(i for group in groups for i in group)
        if cost(buy) <= pt:
            carts.append(buy)
    carts.sort(key=lambda buy: (len(buy), cost(buy)))

    start = time.perf_counter()
    end = start + d["seconds"]
    floors = score_floors(d)
    reference = dict.fromkeys(WEIGHTS, 0)
    mixing = d["mode"] == "mix"

    def rank(r):
        value = mix_value(r, reference, floors) if mixing else r["values"][d["mode"]]
        return value, r["total"], -len(r["unlock"])

    # 先试不买，再把少买一张的摆法交给下一组换卡，所有组合共用一次搜索预算。
    leaders = {}
    candidates = []
    for j, buy in enumerate(carts):
        now = time.perf_counter()
        if now >= end:
            break
        share = (end - now) / (len(carts) - j)
        if not buy:
            share = max(share, d["seconds"] * .12)
        trial = dict(d, stock=inventory(buy), starHint=None)
        batch = []
        parents = [leaders[p] for p in combinations(buy, len(buy) - 1) if p in leaders] if buy else []
        seed(trial, batch, floors, deadline=now + share * (.6 if parents else 1))
        batch.extend(parents)
        if not batch:
            continue
        if parents and time.perf_counter() < now + share:
            improve(trial, batch, mix_value, floors, random.Random(43), deadline=now + share)
        if mixing:
            for k in reference:
                reference[k] = max(reference[k], max(r["metrics"][k] for r in batch))
        # 只留下少量领先摆法，最后统一复评，避免浏览器保存数万份逐格明细。
        batch.sort(key=rank, reverse=True)
        leaders[buy] = batch[0]
        candidates.extend(batch[:8])

    # 只对最终放入盘中的缺口收费。未使用的商品即使参与过试摆也不购买。
    best = {}
    for r in candidates:
        if rank(r)[0] < 0:
            continue
        used = Counter(c["code"] for c in r["cards"].values())
        buy = sorted(i for k, ids in slots.items()
                     for i in ids[:max(0, used[k] - stock.get(k, (0,))[0])])
        price = cost(buy)
        if price not in best or rank(r) > rank(best[price][1]):
            best[price] = buy, r

    plans = []
    for price, (buy, r) in sorted(best.items()):
        if plans and rank(r)[0] <= rank(plans[-1])[0]:
            continue
        trial = dict(d, stock=inventory(buy))
        result = trim(trial, score(trial, *unpack(r)))
        if mixing:
            finish_mix(result, reference, floors)
        result.update(cost=price, buy=buy, optimal=False, fallback=True)
        plans.append(result)
    check(plans, "限时内未找到符合要求的购买方案，请核对盘面、技能和最低分，或延长搜索时间")
    return dict(plans=plans, elapsed=round(time.perf_counter() - start, 2))
