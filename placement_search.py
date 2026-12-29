"""在合法摆法之间移动。所有动作都用 rules.score 重新结算。"""

import math
import time
from collections import Counter, deque
from itertools import combinations, zip_longest

from rules import BLOCK, N4, N8, ROW, COL, open_cells, score


def connect_units(opened, usable, taken, budget):
    """从开放区域逐段接到最近的未连通机体，估算试摆所需解锁格。"""
    reached = opened.copy()
    pending = taken - reached
    while pending:
        queue = deque(sorted(reached))
        parent = dict.fromkeys(reached)
        while queue:
            p = queue.popleft()
            if p in pending:
                break
            for q in N4[p]:
                if q in usable and q not in parent:
                    parent[q] = p
                    queue.append(q)
        else:
            return None
        while p not in reached:
            reached.add(p)
            pending.discard(p)
            p = parent[p]
        if len(reached) - len(opened) + len(pending) > budget:
            return None
    return reached - opened


def unpack(result):
    return (
        {a["index"]: a["pos"] for a in result["people"]},
        {p: c["code"] for p, c in result["cards"].items()},
        set(result["unlock"]),
    )


def exchange(cards, a, b):
    moved = cards.copy()
    x, y = moved.pop(a, None), moved.pop(b, None)
    if x:
        moved[b] = x
    if y:
        moved[a] = y
    return moved


def free_cells(opened, units, extra):
    return (opened | extra).difference(*(BLOCK[p] for p in units.values()))


def bench(stock, cards):
    used = Counter(cards.values())
    return [code for code, (qty, _) in stock.items() if used[code] < qty]


def card_moves(cards, cells, reserves):
    """每轮每种库存卡先试一个位置，交错枚举盘内交换、留空、补位和替换。"""
    swaps = (exchange(cards, a, b) for a, b in combinations(cells, 2)
             if cards.get(a) != cards.get(b))
    drops = ({q: k for q, k in cards.items() if q != p} for p in cells if p in cards)

    def inserts():
        for offset in range(len(cells)):
            for j, code in enumerate(reserves):
                p = cells[(j + offset) % len(cells)]
                if cards.get(p) != code:
                    yield cards | {p: code}

    for group in zip_longest(inserts(), swaps, drops):
        for trial in group:
            if trial is not None:
                yield trial


def unit_moves(d, opened, units, cards, extra):
    """换人、互换位置，或将 2×2 机体平移一格，把被挤出的卡送回空出的边。"""
    for i, j in combinations(units, 2):
        yield units | {i: units[j], j: units[i]}, cards, extra
    taken = set().union(*(BLOCK[p] for p in units.values()))
    for i, p in units.items():
        for j in range(len(d["people"])):
            if j not in units:
                yield {j if k == i else k: v for k, v in units.items()}, cards, extra
        for q in N4[p]:
            if q not in BLOCK:
                continue
            entering = BLOCK[q] - BLOCK[p]
            if entering & taken or any(d["grid"][x] == "X" for x in entering):
                continue
            leaving = BLOCK[p] - BLOCK[q]
            layout, unlock = cards.copy(), extra | (entering - opened)
            for a, b in zip(sorted(entering), sorted(leaving)):
                if a in layout:
                    layout[b] = layout.pop(a)
            need = max(0, len(unlock) - d["budget"])
            for drop in combinations(sorted((leaving & extra) - layout.keys()), need):
                yield units | {i: q}, layout, unlock.difference(drop)


def edge_moves(d, opened, units, cards, extra):
    """移动新开的非机体格。移除桥格后的连通性由结算器检查。"""
    for p in sorted(free_cells(opened, units, extra) & extra):
        rest = (opened | extra) - {p}
        for q, state in enumerate(d["grid"]):
            if state in "LS" and q not in extra and rest.intersection(N4[q]):
                yield units, exchange(cards, p, q), (extra - {p}) | {q}


def neighbors(d, result, rng):
    """完整一轮包含全部单卡替换、交换、留空和一步几何变化，不按盘面大小截断。"""
    units, cards, extra = unpack(result)
    opened = open_cells(d)
    cells = sorted(free_cells(opened, units, extra))
    reserves = sorted(bench(d["stock"], cards))
    rng.shuffle(cells)
    rng.shuffle(reserves)
    layouts = ((units, trial, extra) for trial in card_moves(cards, cells, reserves))
    for group in zip_longest(layouts, unit_moves(d, opened, units, cards, extra),
                             edge_moves(d, opened, units, cards, extra)):
        for move in group:
            if move is not None:
                yield move


def regrow(d, opened, extra, cells, cards, rng):
    movable = sorted(extra.intersection(cells))
    if not movable:
        return None
    removed = rng.sample(movable, min(len(movable), rng.choice((1, 1, 1, 2, 3))))
    region = (opened | extra).difference(removed)
    for _ in removed:
        edge = [q for q, state in enumerate(d["grid"])
                if state in "LS" and q not in region and region.intersection(N4[q])]
        if not edge:
            return None
        region.add(rng.choice(edge))
    new = region - opened
    if extra == new:
        return None
    layout = cards.copy()
    for a, b in zip(sorted(extra - new), sorted(new - extra)):
        if a in layout:
            layout[b] = layout.pop(a)
    return layout, new


def anneal(d, starts, rank, evaluate, rng, deadline):
    """多起点降温。允许当前状态暂时退步，始终保留已找到的最佳解。"""
    opened = open_cells(d)
    stock = dict(sorted(d["stock"].items()))
    mode = d["mode"]
    best = starts[0]
    round_no = 0
    # 不传截止时间时只走固定轮次，方便单独复核试摆。
    while (round_no < 2 * len(starts) if deadline is None else time.perf_counter() < deadline):
        # 穿插从原始不同站位重新出发，避免只围绕当前最优改卡。
        current = best if round_no % 2 else starts[(round_no // 2) % len(starts)]
        units, cards, extra = unpack(current)
        cells = sorted(free_cells(opened, units, extra))
        if round_no % 4 == 2:
            # 将已找到的强卡组放到另一个起点，打破站位与库存的相互限制。
            codes = [a["code"] for a in best["cards"].values()]
            rng.shuffle(codes)
            layout = dict(zip(cards, codes))
            crossed = evaluate(units, layout, extra)
            if crossed:
                cards, current = layout, crossed
                if rank(current) > rank(best):
                    best = current
        reserves = bench(stock, cards)
        steps = 180 + 36 * len(cells)
        # 温度按目标的数值单位设定，只控制退步概率，不计入推荐分。
        if mode == "mix":
            heat = 26000  # 2.6 分
        elif mode == "star":
            heat = max(3, current["total"] * .022)
        else:
            heat = max(5, current["total"] * .45)
        if round_no % 4 == 1:
            heat *= .4
        for step in range(steps):
            if deadline is not None and time.perf_counter() >= deadline:
                break
            roll = rng.random()
            u, layout, unlock = units, cards, extra
            if roll < .08 or not cells:
                moves = list(unit_moves(d, opened, units, cards, extra))
                if not moves:
                    continue
                u, layout, unlock = rng.choice(moves)
            elif roll < .25:
                changed = regrow(d, opened, extra, cells, cards, rng)
                if not changed:
                    continue
                layout, unlock = changed
            elif roll < .30:
                p = rng.choice(cells)
                if p not in cards:
                    continue
                layout = cards.copy()
                del layout[p]
            elif roll < .59 and reserves:
                p, code = rng.choice(cells), rng.choice(reserves)
                if cards.get(p) == code:
                    continue
                layout = cards | {p: code}
                if roll < .37:
                    # 同款副本或不同类型的联动卡可以一起换入。
                    links = [q for q in cells if q in ROW[p] or q in COL[p] or q in N8[p]]
                    if links:
                        k = code if rng.random() < .5 else rng.choice(reserves)
                        if k != code or stock[code][0] - list(cards.values()).count(code) >= 2:
                            layout[rng.choice(links)] = k
            else:
                if len(cells) < 2:
                    continue
                a, b = rng.sample(cells, 2)
                if cards.get(a) == cards.get(b):
                    continue
                layout = exchange(cards, a, b)
            trial = evaluate(u, layout, unlock)
            if trial is None:
                continue
            value = rank(trial)
            if value > rank(best):
                best = trial
            delta = value[0] - rank(current)[0]
            temp = heat * (.012 + (1 - step / steps) ** 2)
            if delta >= 0 or rng.random() < math.exp(delta / temp):
                if units != u or unlock != extra:
                    cells = sorted(free_cells(opened, u, unlock))
                if layout is not cards:
                    reserves = bench(stock, layout)
                current, units, cards, extra = trial, u, layout, unlock
        round_no += 1
    return best


def improve(d, candidates, mix_value, floors, rng, *, deadline=None, explore=False):
    """只保留各分项极值和领先方案，避免按退火步数积累整盘的加星明细。"""
    mode = d["mode"]
    mixing = mode == "mix"
    maxima = {}
    reference = {}
    if mixing:
        for k in candidates[0]["metrics"]:
            maxima[k] = max(candidates, key=lambda a: a["metrics"][k])
            reference[k] = maxima[k]["metrics"][k]

    def rank(r):
        v = mix_value(r, reference, floors) if mixing else r["values"][mode]
        return v, r["total"], -len(r["unlock"])

    def evaluate(units, cards, extra):
        try:
            r = score(d, units, cards, extra)
        except ValueError:
            return None
        if mixing:
            for k, v in r["metrics"].items():
                if v > reference[k]:
                    reference[k], maxima[k] = v, r
        return r

    leaders, seen = [], set()
    for candidate in sorted(candidates, key=rank, reverse=True):
        signature = (tuple(sorted((a["index"], a["pos"]) for a in candidate["people"])),
                     tuple(sorted(candidate["unlock"])), tuple(sorted(candidate["cards"])))
        if signature not in seen:
            seen.add(signature)
            leaders.append(candidate)
            if len(leaders) == 10:
                break
    if explore:
        now = time.perf_counter()
        end = None if deadline is None else now + .82 * (deadline - now)
        best = anneal(d, leaders, rank, evaluate, rng, end)
        candidates.append(best)
        leaders = [max(candidates, key=rank)]
    else:
        leaders = leaders[:3] if deadline is None else leaders[:1]
    for candidate in leaders:
        for _ in range(6):
            before = candidate
            for args in neighbors(d, before, rng):
                if deadline is not None and time.perf_counter() >= deadline:
                    break
                trial = evaluate(*args)
                if trial and rank(trial) > rank(candidate):
                    candidate = trial
            if before is candidate:
                break
            candidates.append(candidate)
    candidates.extend(maxima.values())
    return max(candidates, key=rank)
