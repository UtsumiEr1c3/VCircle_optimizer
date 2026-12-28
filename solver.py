"""用布尔变量表示位置，整数变量表示星数。用独立结算器核对最终解。"""

import random
from itertools import combinations, islice, permutations
import time
from collections import Counter, defaultdict
from rules import (
    BLOCK,
    BOXES,
    CORNERS,
    VARIANTS,
    WEIGHTS,
    rating,
    N4,
    N8,
    ROW,
    COL,
    TYPES,
    duty_tiers,
    point_bases,
    card_preferences,
    lineup_count,
    open_cells,
    order,
    score,
    validate,
    check,
)


def trim(d, result):
    """只删除不影响机体、卡牌及解锁路径的空格。"""
    occupied = set(result["cards"])
    for a in result["people"]:
        occupied.update(BLOCK[a["pos"]])
    for p in reversed(result["unlock"][:]):
        if p not in occupied:
            try:
                result["unlock"] = order(d, set(result["unlock"]) - {p})
            except ValueError:
                continue
    return result


def upper_stars(d):
    """把每张卡能向全盘提供的星分别取最大值，忽略互斥的位置条件，得到保守上界。"""
    team, stock = d["people"], d["stock"]
    size = lineup_count(d) or len(team)
    logic, will, sense = [max(a[k] for a in team) for k in ("logic", "will", "sense")]
    total = sum(sorted((a["sense"] for a in team), reverse=True)[:size])
    team_logic = sum(sorted((a["logic"] for a in team), reverse=True)[:size])
    qty = {t: sum(n for k, (n, _) in stock.items() if VARIANTS[k]["kind"] == t) for t in TYPES}
    cards = min(32, sum(qty.values()))
    combo_targets = min(9, qty["会心"] + qty["破招"])
    ceiling = 3 * size
    ring_loss = 0
    preset = BOXES[d["box"]]
    growth = preset.get("growth")
    if growth:
        value = team_logic if growth["attr"] == "logic" else total
        targets = sum(qty[t] for t in growth["kinds"])
        ceiling += min(cards, targets) * min(5, value // growth["step"])
    if d["box"] in ("聚光灯++", "村好剑"):
        ceiling += min(cards, 8 * size) * (will // 200)
    elif "units" in preset and size >= preset["units"]:
        # 自动上阵时也要覆盖只上两台触发区域骑士的情况。
        if d["box"] == "合锋破阵" or d["count"] in (0, preset["units"]):
            ceiling += cards * preset["stars"]
    for code, (n, _) in stock.items():
        k = VARIANTS[code]["name"]
        same = qty[VARIANTS[code]["kind"]]
        # 单机体外围八格形成四对，若所有卡都贴机体，每张最多只有一张四邻卡。
        if k in ("直觉闪身", "意志武器", "逻辑防卫", "锋利逻辑"):
            ring_loss += n * max(0, min(5, same) - 2)
        # 基础星之外，按发出加星的卡统计，每份联动只统计一次。
        bonus = {
            "暴言": 10 + min(5, same) * (logic // 350),
            "痛击弱点": 4 * (same > 1) + 2 * (will >= 300),
            "直觉闪身": min(5, same),
            "意志武器": min(5, same),
            "逻辑防卫": min(5, same),
            "锋利逻辑": min(5, same),
            "大发明家": 2 * (size + min(5, same - 1)) + team_logic // 450,
            "不内耗": 9 + min(6, cards) * (will // 300),
            "闪闪发光": min(9, cards) * (4 + sense // 150),
            "加厚钢板": 12 + (min(9, cards) + 1) * (logic // 150),
            "上嘴脸": min(6, cards) * (6 * (same >= 3) + 2 * (logic // 200)),
            "情绪雪崩": min(6, cards) * (5 + logic // 300),
            "磨刀石": min(5, same) + 2 * (will >= 100),
            "狮子防守": min(5, same) + 4 * (logic >= 300),
            "精准格挡": min(5, same) + 2 * (logic >= 100),
            "无法选中": 6,
            "会心一击": 3 + 3 * (will >= 300),
            "奖池叠加": 2 * min(4, same - 1),
            "正面压制": 3 * min(6, same) + same * (same > 1),
            "同社情": (3 + team_logic // 650) * min(6, same),
            "放手一搏": 3 + 3 * (will >= 300),
            "先手必胜": 3 + 2 * (logic // 400) + 2 * min(5, same - 1),
            "绝对专注": 4 * min(6, same) + team_logic // 600,
            "战歌起": (5 + 2 * (sense // 150)) * min(6, cards),
            "受击反馈": (5 + logic // 300) * min(9, same),
            "热血组合技": 5 * (qty["破招"] > 0) * combo_targets + (will // 200) * (combo_targets + 1),
            "高能时刻": 2 * min(9, cards) + min(5, cards) * (will >= 480),
            "小巧思": 6 * (cards >= 2) + team_logic // 650,
            "心眼": 4 * (same > 1) + 2 * (will >= 100),
            "提前待机": 4 + logic // 300,
            "年功序列": same + cards * ((total >= 600) + (total >= 1500)),
            "连吃带拿": 2 + total // 700 + 2 * min(9, cards) * (same > 1),
            "灵活走位": 4 + 2 * (sense >= 200),
            "钓鱼": 4 + will // 350,
            "抱头蹲防": min(5, same) * (2 + 3 * (logic >= 400)),
            "鲸落": 2 * min(9, cards) + min(9, same) * (sense // 500),
            "贴贴": (8 if size > 1 else 3) + sense // 400,
            "讨口子王": 3 + 3 * (same > 1) + sense // 250,
            "联动": 2 + 3 * min(9, cards) * (same > 1),
            "洞察破绽": 3 * (same > 1),
            "逻辑瞄准": 3,
            "意志避险": 3,
            "记仇": 5,
            "全面戒备": 3 + 3 * (logic >= 300),
            "感知防线": 3,
            "意念合一": 2 + 3 * (size > 1),
            "全防住了": 4 + 2 * (logic >= 200),
            "摸头闪避": 3 + 2 * (sense >= 120),
            "自在极意": 3 + 3 * (sense >= 300),
            "心之壁": 2 * min(6, cards) + 3 * min(6, same) * (will >= 480),
            "中门对狙": 2 * min(6, cards) + (total // 800) * min(6, same),
            "掌控节奏": 2 * min(6, cards) + 2 * (total // 800) * min(6, same),
            "逃跑路线": 6 * (cards >= 2) + 2 * min(6, same) * (logic >= 200),
            "限流": 6 + total // 400,
            "意志轰炸": 2,
            "逻辑走位": 2,
            "钢铁意志": 2,
            "洞察要害": 2,
        }[k]
        ceiling += n * (VARIANTS[code]["level"] + bonus)
    if size == 1 and cards <= 8 and d["box"] == "聚光灯++":
        # 有卡离开外围或未上场时，至少损失一份星光引力。
        ceiling -= min(ring_loss, will // 200)
    return ceiling


def score_floors(d):
    if d["mode"] != "mix":
        return {}
    return {k: round(v * 10000) for k, v in d.get("minScores", {}).items() if v > 0}


def mix_value(result, reference, floors):
    parts = rating(result["metrics"], reference)
    # 未达标的试摆按总缺口排序，便于继续换卡。最终只接受非负分。
    if floors:
        gap = sum(max(0, v - parts[k]) for k, v in floors.items())
        if gap:
            return -gap
    return sum(parts.values())


def finish_mix(result, limits, floors):
    # 搜索期间基准可能提高，必须按最终基准复核，包括限时回退的试摆。
    parts = rating(result["metrics"], limits)
    check(
        all(parts[k] >= v for k, v in floors.items()),
        "限时内未找到满足各项最低分的摆法，请降低要求或延长搜索时间",
    )
    result["parts"] = {k: v / 10000 for k, v in parts.items()}
    result["values"]["mix"] = sum(parts.values()) / 10000
    result["reference"] = limits


def swaps(cards, avail, stock, pairs=False):
    for a, b in combinations(sorted(avail), 2):
        if cards.get(a) != cards.get(b):
            yield {b if p == a else a if p == b else p: k for p, k in cards.items()}
    if stock:
        used = Counter(cards.values())
        for code, (qty, _) in stock.items():
            if used[code] < qty:
                for p in sorted(avail):
                    if cards.get(p) != code:
                        yield cards | {p: code}
            # 单换一张可能没有收益，成对换入能同时触发同行、同列或相邻联动。
            if pairs and qty - used[code] >= 2:
                for a, b in combinations(cards, 2):
                    if code not in (cards[a], cards[b]) and (b in ROW[a] or b in COL[a] or b in N8[a]):
                        yield cards | {a: code, b: code}


def team_layouts(d, pool, rng, deadline):
    """按芯盒加星、相邻特殊格和相邻覆盖分别挑选多人站位。"""
    opened = open_cells(d)
    usable = {p for p, state in enumerate(d["grid"]) if state != "X"}
    special = {p for p in usable if d["grid"][p] in "TS"}
    rings = {p: set().union(*(N4[q] for q in b)) - b for p, b in BLOCK.items() if b <= usable}
    people = d["people"]

    def deal(cells, active):
        cards = pool.copy()
        rng.shuffle(cards)
        layout = {}
        if active:
            # 特性优先的候选先各放一张，同名特性只算一次。
            first = {}
            for k in cards:
                if VARIANTS[k]["trait"]:
                    first.setdefault(VARIANTS[k]["name"], k)
            names = sorted(first, key=lambda name: name not in d["required"])
            for p, name in zip((p for p in cells if p in active), names):
                layout[p] = first[name]
                cards.remove(first[name])
        layout.update(zip((p for p in cells if p not in layout), cards))
        return layout

    count = lineup_count(d)
    sizes = [count] if count else range(2, len(people) + 1)
    for n in sizes:
        slots = min(len(pool), min(len(usable), len(opened) + d["budget"]) - 4 * n)
        if slots <= 0:
            continue
        plans = [[], [], []]
        for group in combinations(rings, n):
            if deadline is not None and time.perf_counter() >= deadline:
                return
            taken = set().union(*(BLOCK[p] for p in group))
            if len(taken) != 4 * n or len(taken - opened) > d["budget"]:
                continue
            free = usable - taken
            near = set().union(*(rings[p] for p in group)) & free
            shared = set().union(*(rings[a] & rings[b] for a, b in combinations(group, 2))) & free
            bonus = set()
            if BOXES[d["box"]].get("units") == n:
                if d["box"] == "三角进攻":
                    bonus = shared
                elif d["box"] == "合锋破阵":
                    bonus = set().union(*(rings[p] for p in group if p in CORNERS)) & free
                elif d["box"] == "区域骑士":
                    bonus = special & free
            hits = min(slots, len(near)) + min(slots, len(shared))
            traits = min(slots, len(near & special))
            plan = group, near, shared, bonus
            plans[0].append(((len(bonus), hits), plan))
            plans[1].append(((traits, len(bonus), hits), plan))
            plans[2].append(((hits, traits, len(bonus)), plan))

        # 分开取样，最终收益统一按实际摆法结算。
        for choices in plans:
            rng.shuffle(choices)
            choices.sort(key=lambda item: item[0], reverse=True)
            del choices[10:]
        for picks in zip(*plans):
            for style, (_, (group, near, shared, bonus)) in enumerate(picks):
                if deadline is not None and time.perf_counter() >= deadline:
                    return
                taken = set().union(*(BLOCK[p] for p in group))
                active = special - taken if style == 1 or d["required"] else set()
                cells = sorted(
                    usable - taken,
                    key=lambda q: (
                        q in active, q in bonus,
                        q in near and q in special, q in shared, q in near, q in special, rng.random(),
                    ),
                    reverse=True,
                )
                extra = taken - opened
                for q in cells:
                    if len(extra) >= d["budget"]:
                        break
                    if q not in opened:
                        extra.add(q)
                try:
                    unlock = order(d, extra)
                except ValueError:
                    continue
                cells = [q for q in cells if q in opened or q in extra][:slots]
                for ids in permutations(range(len(people)), n):
                    units = dict(zip(ids, group))
                    yield units, deal(cells, active), unlock


def seed(d, pool_results, floors, *, rng=None, deadline=None):
    """用几轮合法的试摆和交换提供初始下界，避免大盘限时搜索时没有结果。"""
    if rng is None:
        rng = random.Random(42)
    best, key = None, d["mode"]
    mixing = key == "mix"
    thorough = key in ("mix", "star")
    reference = dict.fromkeys(WEIGHTS, 0)

    # 只复用摆法，星数和合法性按当前对局重新结算。
    if key == "star" and d.get("starHint"):
        hint = d["starHint"]
        units, cards, extra = dict(hint["units"]), dict(hint["cards"]), hint["unlock"]
        check(all(type(p) is int and 0 <= p < 36 for p in [*units, *units.values(), *cards, *extra]))
        best = score(d, units, cards, extra)
        pool_results.append(best)

    def rank(r):
        if not r:
            return float("-inf")
        if key == "star":
            return 37 * r["total"] - len(r["unlock"])
        if not mixing:
            return r["values"][key]
        return mix_value(r, reference, floors)

    def evaluate(units, cards, extra):
        try:
            r = score(d, units, cards, extra)
        except ValueError:
            return None
        if mixing:
            for k, v in r["metrics"].items():
                reference[k] = max(reference[k], v)
            pool_results.append(r)
        return r

    # 部分试摆先向特殊格集中的位置扩展，剩余试摆保留随机性。
    anchors = []
    for p, block in BLOCK.items():
        ring = {q for x in block for q in N4[x]} - block
        if any(d["grid"][q] == "X" for q in block):
            continue
        value = sum(1 + 2 * (d["grid"][q] in "TS") for q in ring if d["grid"][q] != "X")
        anchors.append((value, p, ring))
    anchors.sort(reverse=True)

    pool = [k for k, (n, _) in d["stock"].items() for _ in range(n)]
    required = set(d["required"])
    count = lineup_count(d)
    multi = (count or len(d["people"])) > 1
    if multi:
        for units, layout, extra in team_layouts(d, pool, rng, deadline):
            result = evaluate(units, layout, extra)
            if not result:
                continue
            if not mixing:
                pool_results.append(result)
            if rank(result) > rank(best):
                best = result
    for attempt in range(54 if thorough else 35):
        if deadline is not None and time.perf_counter() >= deadline:
            break
        focus = (
            anchors[attempt % min(4, len(anchors)) if attempt % 2 else 0]
            if anchors and attempt % 3
            else None
        )
        avail, extra = open_cells(d), []
        for _ in range(d["budget"]):
            options = sorted(
                {q for p in avail for q in N4[p] if q not in avail and d["grid"][q] in "LS"}
            )
            if not options:
                break
            # 无锚点的试摆优先补足必激活所需的特殊格，其他轮次仍可探索不同路径。
            if required and not focus and sum(d["grid"][p] in "TS" for p in avail) < len(required):
                options = [q for q in options if d["grid"][q] == "S"] or options
            if focus:
                _, root, ring = focus
                rng.shuffle(options)
                pos = min(options, key=lambda q: 0 if q in BLOCK[root] else 1 if q in ring else 2)
            else:
                pos = rng.choice(options)
            avail.add(pos)
            extra.append(pos)
        n = count or attempt % len(d["people"]) + 1
        units = {}
        for i in rng.sample(range(len(d["people"])), n):
            valid = [p for p, b in BLOCK.items() if b <= avail]
            if not valid:
                break
            p = focus[1] if focus and focus[1] in valid else rng.choice(valid)
            units[i] = p
            avail -= BLOCK[p]
        if len(units) != n:
            continue
        near = {q for p in units.values() for x in BLOCK[p] for q in N4[x]}
        cells, names = list(avail), pool.copy()
        rng.shuffle(cells)
        rng.shuffle(names)
        cells.sort(key=lambda q: (q not in near, d["grid"][q] not in "TS"))
        if attempt % 2:
            names.sort(key=lambda k: not VARIANTS[k]["trait"])
        if required:
            # 每种必激活卡先留一张，分配到特殊格。
            special = [p for p in cells if d["grid"][p] in "TS"]
            if len(special) < len(required):
                continue
            chosen = {}
            for code in names:
                name = VARIANTS[code]["name"]
                if name in required:
                    chosen.setdefault(name, code)
            first = list(chosen.values())
            reserved = special[:len(first)]
            for code in first:
                names.remove(code)
            names = first + names
            cells = reserved + [p for p in cells if p not in reserved]
        layout = dict(zip(cells, names))
        current = None
        for turn in range(21 if thorough else 8):
            trial = layout.copy()
            if turn and len(cells) > 1:
                a, b = rng.sample(cells, 2)
                if len(names) > len(layout) and turn % 4 == 0 and a in trial:
                    remaining = names.copy()
                    for value in trial.values():
                        remaining.remove(value)
                    trial[a] = rng.choice(remaining)
                else:
                    trial = {b if p == a else a if p == b else p: k for p, k in trial.items()}
            result = evaluate(units, trial, extra)
            if not result:
                continue
            if rank(result) >= rank(current):
                layout, current = trial, result
            if not best or (rank(result), result["total"]) > (rank(best), best["total"]):
                best = result
        if current and not mixing and (multi or key == "star"):
            pool_results.append(current)
    if pool_results and (deadline is None or time.perf_counter() < deadline):
        # 对领先的不同布阵逐对换卡，让短时搜索也能利用已解锁的特殊格。
        leaders = []
        visited = set()
        for candidate in sorted(pool_results, key=rank, reverse=True):
            signature = (tuple(sorted((a["index"], a["pos"]) for a in candidate["people"])),
                         tuple(sorted(candidate["cards"])))
            if signature in visited:
                continue
            visited.add(signature)
            leaders.append(candidate)
            if len(leaders) >= 5:
                break
        for i, candidate in enumerate(leaders):
            units = {a["index"]: a["pos"] for a in candidate["people"]}
            extra = candidate["unlock"]
            avail = open_cells(d).union(extra).difference(*(BLOCK[p] for p in units.values()))
            if len(avail) > 20:
                continue
            # 多人局保留多种站位，逐个尝试换入库存里的卡。
            reserves = d["stock"] if (key == "star" and i == 0) or (multi and i < 3) else None
            # 多人局按候选限制换卡复算总量。小盘一轮较短，仍有改进就继续。
            remaining = 5 * 240
            for _ in range(len(avail) if multi else 3):
                before = candidate
                cards = {p: a["code"] for p, a in candidate["cards"].items()}
                trials = swaps(cards, avail, reserves, pairs=multi)
                for trial in islice(trials, min(240, remaining) if multi else None):
                    if deadline is not None and time.perf_counter() >= deadline:
                        break
                    remaining -= 1
                    r = evaluate(units, trial, extra)
                    if rank(r) > rank(candidate):
                        candidate = r
                # 联动成形后再交换机体，比较不同属性门槛和实际受益者。
                cards = {p: a["code"] for p, a in candidate["cards"].items()}
                for a, b in combinations(units, 2):
                    if deadline is not None and time.perf_counter() >= deadline:
                        break
                    trial = units | {a: units[b], b: units[a]}
                    r = evaluate(trial, cards, extra)
                    if rank(r) > rank(candidate):
                        units, candidate = trial, r
                if before is candidate or (multi and remaining <= 0):
                    break
            if not mixing:
                pool_results.append(candidate)
        best = max(pool_results, key=rank)
    return trim(d, best) if best else None


def solve_browser(d):
    """浏览器无法加载 CP-SAT 时，在限时内反复试摆、换卡。"""
    validate(d)
    start = time.perf_counter()
    deadline = start + d["seconds"]
    rng = random.Random(42)
    limits = dict.fromkeys(WEIGHTS, 0)
    leaders = []
    mode = d["mode"]
    floors = score_floors(d)

    def rank(a):
        value = mix_value(a, limits, floors) if mode == "mix" else a["values"][mode]
        return value, a["total"], -len(a["unlock"])

    while time.perf_counter() < deadline:
        batch = []
        best = seed(d, batch, floors, rng=rng, deadline=deadline)
        if not best:
            continue
        if mode != "mix":
            leaders = [max([*leaders, best], key=rank)]
            continue
        for k in limits:
            limits[k] = max(limits[k], max(a["metrics"][k] for a in batch))
        # 限制浏览器内存，只保留领先候选供下一轮用新基准复评。
        leaders = sorted(leaders + batch, key=rank, reverse=True)[:12]
    check(leaders, "限时内未找到摆法，请检查技能和必激活条件、延长搜索时间或改用本机版")
    result = trim(d, leaders[0])
    if mode == "mix":
        finish_mix(result, limits, floors)
    result.update(optimal=False, fallback=True, elapsed=round(time.perf_counter() - start, 2))
    return result


def solve(d, fixed=None):
    import asyncio
    from ortools.sat.python import cp_model

    return asyncio.run(solve_shared(d, cp_model, 6, fixed))


async def solve_shared(d, cp_model, workers, fixed=None):
    """两端共用建模与复核。仅 WASM 的 solve 返回可等待的 Promise 包装。"""
    validate(d)
    start = time.perf_counter()
    candidates = []
    mixing = d["mode"] == "mix"
    floors = score_floors(d)
    initial = seed(d, candidates, floors) if fixed is None else None
    model_start = time.perf_counter()
    timing = dict(seed_ms=round((model_start - start) * 1000, 2), model_ms=0, solve_ms=0,
                  call_ms=0, calls=0, workers=workers)
    m = cp_model.CpModel()
    people, stock, grid = d["people"], d["stock"], d["grid"]
    new = lambda: m.new_bool_var("")

    def atleast(expr, k=1):
        if isinstance(expr, int):
            return int(expr >= k)
        b = new()
        m.add(expr >= k).only_enforce_if(b)
        m.add(expr < k).only_enforce_if(~b)
        return b

    def gate(b, expr):
        if isinstance(expr, int):
            return b * expr
        v = m.new_int_var(0, 99999, "")
        m.add(v == expr).only_enforce_if(b)
        m.add(v == 0).only_enforce_if(~b)
        return v

    # 解锁必须有一个更早开放的上下左右邻格，深度严格递减可排除孤岛。
    opened = open_cells(d)
    cells = opened.copy()
    for _ in range(d["budget"]):
        cells |= {q for p in cells for q in N4[p] if grid[q] in "LS"}
    cells = sorted(cells)
    extra = {p: new() for p in cells if p not in opened}
    m.add(sum(extra.values()) <= d["budget"])
    depth = {p: m.new_int_var(1, d["budget"], "") for p in extra}
    for p in extra:
        if not opened.intersection(N4[p]):
            earlier = []
            for q in N4[p]:
                if q in extra:
                    link = new()
                    m.add_implication(link, extra[q])
                    m.add(depth[q] < depth[p]).only_enforce_if(link)
                    earlier.append(link)
            m.add_bool_or(earlier).only_enforce_if(extra[p])

    positions = {p: b for p, b in BLOCK.items() if b <= set(cells) and len(b - opened) <= d["budget"]}
    check(positions, "没有可用的 2×2 机体位置，请检查已开放格与解锁次数")
    ids = range(len(people))
    unit = [{p: new() for p in positions} for i in ids]
    used = [new() for i in ids]
    for i in ids:
        m.add(sum(unit[i].values()) == used[i])
    required_count = lineup_count(d)
    m.add(sum(used) == required_count if required_count else sum(used) >= 1)
    x = {p: {k: new() for k in stock} for p in cells}
    has, typ, adj = {}, {}, {}
    for p in cells:
        has[p] = new()
        m.add(sum(x[p].values()) == has[p])
        occupied = sum(unit[i][q] for q, b in positions.items() if p in b for i in ids)
        m.add(has[p] + occupied <= extra.get(p, 1))
        for t in TYPES:
            typ[p, t] = sum(v for k, v in x[p].items() if VARIANTS[k]["kind"] == t)
        for i in ids:
            adj[p, i] = new()
            m.add(
                adj[p, i]
                == sum(unit[i][q] for q, b in positions.items() if p not in b and b.intersection(N4[p]))
            )
    for name, (qty, _) in stock.items():
        m.add(sum(x[p][name] for p in cells) <= qty)

    if fixed is not None:
        units0, cards0, extra0 = fixed
    elif initial:
        units0 = {u["index"]: u["pos"] for u in initial["people"]}
        cards0 = {p: c["code"] for p, c in initial["cards"].items()}
        extra0 = initial["unlock"]
    if fixed is not None or initial:

        def hint(v, b):
            if fixed is not None:
                m.add(v == int(b))
            else:
                m.add_hint(v, int(b))

        for i in ids:
            for p, v in unit[i].items():
                hint(v, units0.get(i) == p)
        for p in cells:
            for k, v in x[p].items():
                hint(v, cards0.get(p) == k)
        for p, v in extra.items():
            hint(v, p in extra0)

    team_sense = sum(a["sense"] * used[i] for i, a in enumerate(people))
    team_logic = sum(a["logic"] * used[i] for i, a in enumerate(people))

    quotients = {}

    def quotient(step, attr="sense"):
        if (attr, step) not in quotients:
            v = m.new_int_var(0, sum(a[attr] for a in people) // step, "")
            m.add_division_equality(v, team_logic if attr == "logic" else team_sense, step)
            quotients[attr, step] = v
        return quotients[attr, step]

    income = defaultdict(list)
    active = defaultdict(list)
    box = d["box"]
    preset = BOXES[box]
    growth = preset.get("growth")
    if growth:
        growth_stars = m.new_int_var(0, 5, "")
        m.add_min_equality(growth_stars, [5, quotient(growth["step"], growth["attr"])])
    if box == "合锋破阵":
        enabled = atleast(sum(used), preset["units"])
    elif "units" in preset:
        enabled = new()
        m.add(sum(used) == preset["units"]).only_enforce_if(enabled)
        m.add(sum(used) != preset["units"]).only_enforce_if(~enabled)
    for p in cells:
        n = sum(adj[p, i] for i in ids)
        near = atleast(n)
        if grid[p] in "TS":
            for code, b in x[p].items():
                card = VARIANTS[code]
                if card["trait"]:
                    active[card["name"]].append(b)
        if box == "聚光灯++":
            income[p].append(sum(a["will"] // 200 * adj[p, i] for i, a in enumerate(people)))
        elif box == "三角进攻":
            income[p].append(preset["stars"] * gate(enabled, atleast(n, 2)))
        elif box == "合锋破阵":
            corners = [q for q in CORNERS & positions.keys() if BLOCK[q].intersection(N4[p])]
            touched = sum(unit[i][q] for q in corners for i in ids)
            income[p].append(preset["stars"] * gate(enabled, atleast(touched)))
        elif box == "区域骑士" and grid[p] in "TS":
            income[p].append(preset["stars"] * enabled)

        def count(area, t=None):
            return sum((typ[q, t] if t else has[q]) for q in area if q in x)

        def highest(key, step):
            bound = max(a[key] for a in people) // step
            if not bound:
                return 0
            if len(people) == 1:
                return bound * adj[p, 0]
            v = m.new_int_var(0, bound, "")
            m.add_max_equality(v, [a[key] // step * adj[p, i] for i, a in enumerate(people)])
            return v

        def threshold(key, k):
            return atleast(sum(adj[p, i] for i, a in enumerate(people) if a[key] >= k))

        if box == "村好剑":
            income[p].append(highest("will", 200))

        for code, b in x[p].items():
            name = VARIANTS[code]["name"]
            t = VARIANTS[code]["kind"]

            def spread(area, amount, kind=None):
                # 对未放卡的格子，累加的星数在最后统一截为零。
                effect = gate(b, amount)
                for q in area:
                    if q not in x:
                        continue
                    if not kind or (q == p and t == kind):
                        income[q].append(effect)
                    elif q != p:
                        targets = [v for k, v in x[q].items() if VARIANTS[k]["kind"] == kind]
                        if targets:
                            income[q].append(gate(atleast(sum(targets)), effect))

            val = VARIANTS[code]["level"]
            if growth and t in growth["kinds"]:
                val += growth_stars
            match name:
                case "暴言":
                    val += 2 + 2 * count(N4[p])
                    spread([p] + N4[p], highest("logic", 350), t)
                case "痛击弱点":
                    val += 4 * atleast(count(N4[p], t)) + 2 * threshold("will", 300)
                case "意志轰炸" | "逻辑走位" | "洞察要害" | "钢铁意志":
                    val += 2 * near
                case "直觉闪身" | "意志武器" | "逻辑防卫" | "锋利逻辑":
                    spread([p] + N4[p], 1, t)
                case "大发明家":
                    val += 2 * (n + count(ROW[p], t)) + quotient(450, "logic")
                case "不内耗":
                    val += 9 * near
                    spread([p] + ROW[p], highest("will", 300))
                case "闪闪发光":
                    spread([p] + N8[p], 4 + highest("sense", 150))
                case "加厚钢板":
                    others = count(N4[p])
                    steps = highest("logic", 150)
                    val += 12 - 2 * atleast(others) - 10 * atleast(others, 2) + 2 * steps
                    spread(N8[p], steps)
                case "上嘴脸":
                    spread([p] + ROW[p], 6 * atleast(count(ROW[p], t), 2) + 2 * highest("logic", 200))
                case "情绪雪崩":
                    spread([p] + ROW[p], 5 * near + highest("logic", 300))
                case "磨刀石" | "狮子防守" | "精准格挡":
                    spread([p] + N4[p], atleast(count(N4[p], t)), t)
                    attr, limit, bonus = {
                        "磨刀石": ("will", 100, 2),
                        "狮子防守": ("logic", 300, 4),
                        "精准格挡": ("logic", 100, 2),
                    }[name]
                    val += bonus * threshold(attr, limit)
                case "无法选中":
                    val += 2 * near + 4 * (1 - atleast(count(N4[p])))
                case "会心一击":
                    val += 3 * near + 3 * threshold("will", 300)
                case "奖池叠加":
                    val += 2 * count(N4[p], t)
                case "正面压制":
                    spread([p] + ROW[p], 3, t)
                    spread(cells, atleast(count(ROW[p], t)), t)
                case "同社情":
                    spread([p] + COL[p], 3 + quotient(650, "logic"), t)
                case "放手一搏":
                    val += 3 * (1 - atleast(count(N4[p], "格挡"))) + 3 * threshold("will", 300)
                case "先手必胜":
                    val += 3 + 2 * highest("logic", 400)
                    spread(ROW[p], 2, t)
                case "绝对专注":
                    other_types = count(COL[p]) - count(COL[p], t)
                    spread([p] + COL[p], 4 * (1 - atleast(other_types)))
                    val += quotient(600, "logic")
                case "战歌起":
                    spread([p] + COL[p], 5 + 2 * highest("sense", 150))
                case "受击反馈":
                    spread([p] + N8[p], 5 + highest("logic", 300), t)
                case "热血组合技":
                    bonus = 5 * atleast(count(N8[p], "破招"))
                    steps = highest("will", 200)
                    val += bonus + 2 * steps
                    for kind in ("会心", "破招"):
                        spread(N8[p], bonus + steps, kind)
                case "高能时刻":
                    spread([p] + N8[p], 2 * near)
                    spread([p] + N4[p], threshold("will", 480))
                case "小巧思":
                    others = count(N4[p])
                    spread([p] + N4[p], 3 * (atleast(others) - atleast(others, 2)))
                    val += quotient(650, "logic")
                case "心眼":
                    val += 4 * atleast(count(COL[p], t)) + 2 * threshold("will", 100)
                case "提前待机":
                    val += 4 * near + highest("logic", 300)
                case "年功序列":
                    spread(cells, near, t)
                    spread(cells, atleast(team_sense, 600) + atleast(team_sense, 1500))
                case "连吃带拿" | "联动":
                    spread([p] + N8[p], (2 if name == "连吃带拿" else 3) * atleast(count(N8[p], t)))
                    val += 2 + quotient(700) if name == "连吃带拿" else 2 * near
                case "灵活走位":
                    val += 4 * (1 - atleast(count(COL[p]))) + 2 * threshold("sense", 200)
                case "钓鱼":
                    val += 4 * (1 - atleast(count(N4[p], t))) + highest("will", 350)
                case "抱头蹲防":
                    spread([p] + N4[p], 2 + 3 * threshold("logic", 400), t)
                case "鲸落":
                    spread([p] + N8[p], 2)
                    spread([p] + N8[p], highest("sense", 500), t)
                case "贴贴":
                    val += 3 * near + 5 * atleast(n, 2) + highest("sense", 400)
                case "讨口子王":
                    val += 3 + 3 * atleast(count(N4[p], t)) + highest("sense", 250)
                case "记仇":
                    val += 5 * atleast(count(ROW[p], t))
                case "全面戒备":
                    val += 3 * near + 3 * threshold("logic", 300)
                case "洞察破绽" | "逻辑瞄准" | "感知防线" | "意志避险":
                    val += 3 * atleast(count(ROW[p], t))
                case "意念合一":
                    val += 2 * near + 3 * atleast(n, 2)
                case "全防住了":
                    val += 4 * atleast(count(ROW[p], t)) + 2 * threshold("logic", 200)
                case "摸头闪避":
                    val += 3 * near + 2 * threshold("sense", 120)
                case "自在极意":
                    val += 3 * near + 3 * threshold("sense", 300)
                case "心之壁":
                    spread([p] + ROW[p], 2)
                    spread([p] + ROW[p], 3 * threshold("will", 480), "格挡")
                case "中门对狙":
                    spread([p] + COL[p], 2)
                    spread([p] + ROW[p], quotient(800), "破招")
                case "掌控节奏":
                    spread([p] + ROW[p], 2 * near)
                    spread([p] + ROW[p], 2 * quotient(800), "闪避")
                case "逃跑路线":
                    others = count(ROW[p])
                    spread([p] + ROW[p], 3 * (atleast(others) - atleast(others, 2)))
                    spread([p] + ROW[p], 2 * threshold("logic", 200), "闪避")
                case "限流":
                    others = count(COL[p])
                    spread([p] + COL[p], 3 * (atleast(others) - atleast(others, 2)))
                    val += quotient(400)
                case _:
                    raise ValueError("缺少求解规则 " + name)
            income[p].append(gate(b, val))
    for k in d["required"]:
        m.add(sum(active[k]) >= 1)
    stars = {}
    max_star = min(
        upper_stars(d),
        sum(sorted([cap for n, cap in stock.values() for _ in range(n)], reverse=True)[:32]) + 9,
    )
    for p in cells:
        stars[p] = m.new_int_var(0, 99, "")
        cap = sum(stock[k][1] * v for k, v in x[p].items())
        m.add_min_equality(stars[p], [sum(income[p]), cap])
    total = m.new_int_var(3, max_star, "")
    m.add(total == sum(stars.values()) + 3 * sum(used))
    best = []
    individual = [[] for i in ids]
    if d["mode"] != "star" or any(a.get("highest") for a in people):
        # 每种策略只取一名角色，同一张卡在四项最高值合计中至多贡献一次。
        max_hits = min(
            8 * (required_count or len(people)),
            len(cells) - 4 * (required_count or 1),
            sum(
                min(8, sum(n for k, (n, _) in stock.items() if VARIANTS[k]["kind"] == t)) for t in TYPES
            ),
        )
        bases = [point_bases(d, a) for a in people]
        point_bound = 8 * max_star + max(v or 0 for base in bases for v in base)
        base_bound = sum(max(base[j] or 0 for base in bases) for j in range(4))
        if (
            initial
            and d["mode"] in ("sum", "top3")
            and not initial["unlock"]
            and initial["total"] == max_star
            and initial["values"][d["mode"]] == base_bound + max_hits * max_star
        ):
            timing["model_ms"] = round((time.perf_counter() - model_start) * 1000, 2)
            initial.update(
                timing=timing,
                optimal=True,
                bound=base_bound + max_hits * max_star,
                elapsed=round(time.perf_counter() - start, 2),
                fallback=False,
            )
            return initial
        preferred, weight = card_preferences(d)
        matched_points = []
        for j, t in enumerate(TYPES):
            per_unit = []
            for i, a in enumerate(people):
                if bases[i][j] is None:
                    # 失效项仍保留变量类型，供严格最高和网页版模型比较。
                    zero = used[i] * 0
                    per_unit.append(zero)
                    individual[i].append(zero)
                    continue
                hits = m.new_int_var(0, 8, "")
                m.add(hits == sum(gate(adj[p, i], typ[p, t]) for p in cells))
                points = m.new_int_var(0, 8 * max_star, "")
                m.add_multiplication_equality(points, [hits, total])
                if t in preferred.get(i, ()):
                    matched_points.append(points)
                per_unit.append(points + used[i] * bases[i][j])
                individual[i].append(per_unit[-1])
            high = m.new_int_var(0, point_bound, "")
            m.add_max_equality(high, per_unit)
            best.append(high)
        m.add(sum(best) <= base_bound + max_hits * total)
        low = m.new_int_var(0, point_bound, "")
        m.add_min_equality(low, best)
        for i, a in enumerate(people):
            if a.get("highest"):
                ix = TYPES.index(a["highest"])
                for j, other in enumerate(individual[i]):
                    if j != ix:
                        m.add(individual[i][ix] > other).only_enforce_if(used[i])
        options = {"sum": sum(best), "min": low, "top3": sum(best) - low, "star": total}
    else:
        options = {"star": total}
    if mixing:
        if weight:
            # 加权只看相邻卡贡献的拼点，不放大基础值和开局被动。
            options["top3"] = options["top3"] * 4 + sum(matched_points) * weight
        # 同名特性只计一种。多人攻防取上阵角色平均，避免多放机体直接抬高面板。
        options["traits"] = sum(atleast(sum(v)) for v in active.values())
        count_units = m.new_int_var(1, len(people), "")
        m.add(count_units == sum(used))
        flat = total * preset.get("attackPerStar", 0)
        # 锋芒毕露达到门槛后按全部星数增加抗压。
        extra_pressure = 3 * gate(atleast(total, 100), total) if box == "合锋破阵" else 0
        stats = {"attack": [], "pressure": []}
        # 同一档星数只做一次整除。辅助担当按其他上阵机体逐人计入队伍总值。
        steps = {}
        for i, a in enumerate(people):
            for step, others, field, amount in duty_tiers(a):
                if step not in steps:
                    steps[step] = m.new_int_var(0, max_star // step, "")
                    m.add_division_equality(steps[step], total, step)
                active_steps = gate(used[i], steps[step])
                if others:
                    active_steps = sum(gate(used[j], active_steps) for j in ids if j != i)
                stats[field].append(active_steps * (1000 * amount))
            atk = a.get("attack", 40)
            hp = a.get("pressure", 400)
            stats["attack"].append(atk * 1000 * used[i])
            stats["pressure"].append(hp * 1000 * used[i])
            for p in cells:
                for label, key, base in (("攻击", "attack", atk), ("抗压", "pressure", hp)):
                    bonus = sum(VARIANTS[k]["bonuses"].get(label, 0) * v for k, v in x[p].items())
                    stats[key].append(base * gate(adj[p, i], bonus))
        for key, bonus in (("attack", flat), ("pressure", 15 * flat + extra_pressure)):
            mean = m.new_int_var(0, 30000000, "")
            m.add_division_equality(mean, sum(stats[key]), count_units)
            options[key] = mean + bonus * 1000

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = workers
    if len(stock) * len(cells) >= 240:
        solver.parameters.cp_model_presolve = False

    timing["model_ms"] = (time.perf_counter() - model_start) * 1000

    async def search(expr, seconds, *, constrained=False):
        objective_start = time.perf_counter()
        m.maximize(expr)
        solver.parameters.max_time_in_seconds = max(0.02, seconds)
        before = time.perf_counter()
        timing["model_ms"] += (before - objective_start) * 1000
        status = solver.solve(m)
        if hasattr(status, "__await__"):
            status = await status
        timing["call_ms"] += (time.perf_counter() - before) * 1000
        timing["solve_ms"] += solver.wall_time * 1000
        timing["calls"] += 1
        if status == cp_model.INFEASIBLE:
            if constrained:
                raise ValueError("没有同时满足各项最低分的摆法，请降低要求")
            if initial:
                raise RuntimeError("Seed conflicts with model")
            raise ValueError("没有合法摆法，请检查技能要求、必选特性和可解锁格数")
        if status == cp_model.MODEL_INVALID:
            raise RuntimeError(m.validate())
        if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            return None, False
        read = solver.value
        units = {i: p for i in ids for p, v in unit[i].items() if read(v)}
        placed = {p: k for p in cells for k, v in x[p].items() if read(v)}
        result = score(d, units, placed, [p for p, v in extra.items() if read(v)])
        if (
            read(total) != result["total"]
            or any(read(stars[p]) != c["star"] for p, c in result["cards"].items())
            or any(read(options[k]) != v for k, v in result["metrics"].items() if mixing)
        ):
            raise RuntimeError("Independent evaluation failed")
        return result, status == cp_model.OPTIMAL

    tie = 37 * (max_star + 1)
    exact = True
    if mixing:
        # 对各分项分别找可行基准，再把剩余预算用于综合目标。小盘可证明全部基准最优。
        deadline = time.perf_counter() + d["seconds"]
        for k in WEIGHTS:
            if fixed is not None:
                break
            r, ok = await search(options[k], d["seconds"] * 0.08)
            exact &= ok
            if r:
                candidates.append(r)

        def maxima():
            return {k: max((a["metrics"][k] for a in candidates), default=0) for k in WEIGHTS}

        reference = maxima()
        model_start = time.perf_counter()
        terms = []
        for k, weight in WEIGHTS.items():
            limit = reference[k]
            if not limit:
                # 基准为零时，只有找到正值才可能满足该项最低分。
                if k in floors:
                    m.add(options[k] >= 1)
                continue
            term = m.new_int_var(0, 10**11, "")
            m.add_division_equality(term, options[k] * (weight * 10000) + limit // 2, limit)
            if k in floors:
                m.add(term >= floors[k])
            terms.append(term)
        target = sum(terms) if terms else total
        lower = max((mix_value(a, reference, floors) for a in candidates), default=-1)
        if lower >= 0:
            m.add(target >= lower)
        timing["model_ms"] += (time.perf_counter() - model_start) * 1000
        r, ok = await search(
            target * tie + total * 37 - sum(extra.values()),
            deadline - time.perf_counter(),
            constrained=bool(floors),
        )
        if r:
            candidates.append(r)
        check(candidates, "限时内没有找到可行解，请检查技能要求或延长搜索时间")
        limits = maxima()
        exact &= ok and (reference == limits or fixed is not None)

        def rank(a):
            return (mix_value(a, limits, floors), a["total"], -len(a["unlock"]))

        result = max(candidates, key=rank)
        finish_mix(result, limits, floors)
        bound = None
    else:
        target = options[d["mode"]]
        if initial:
            model_start = time.perf_counter()
            m.add(
                target * tie + total * 37 - sum(extra.values())
                >= initial["values"][d["mode"]] * tie + initial["total"] * 37 - len(initial["unlock"])
            )
            timing["model_ms"] += (time.perf_counter() - model_start) * 1000
        r, exact = await search(target * tie + total * 37 - sum(extra.values()), d["seconds"])
        result = r or initial
        check(result, "限时内没有找到可行解，请延长搜索时间或检查条件")
        if r and solver.value(target) != result["values"][d["mode"]]:
            raise RuntimeError("Target mismatch")
        bound = (round(solver.best_objective_bound) + 36) // tie if r else None
    for key in ("model_ms", "call_ms", "solve_ms"):
        timing[key] = round(timing[key], 2)
    result.update(
        timing=timing,
        optimal=exact, bound=bound, elapsed=round(time.perf_counter() - start, 2), fallback=r is None
    )
    return trim(d, result) if fixed is None else result
