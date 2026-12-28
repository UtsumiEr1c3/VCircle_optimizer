"""芯盒几何、数据检查、按实盘逐卡结算。格子以 A1=0 开始，按行排列。"""

import json
from collections import Counter
from pathlib import Path

TYPES = ["破招", "格挡", "会心", "闪避"]
CELLS = range(36)
LABEL = ["ABCDEF"[p % 6] + str(p // 6 + 1) for p in CELLS]
ROW = [[q for q in CELLS if q != p and q // 6 == p // 6] for p in CELLS]
COL = [[q for q in CELLS if q != p and q % 6 == p % 6] for p in CELLS]
N4, N8, BLOCK = [], [], {}
for p in CELLS:
    y, x = divmod(p, 6)
    N4.append([q for q in CELLS if abs(q // 6 - y) + abs(q % 6 - x) == 1])
    N8.append([q for q in CELLS if q != p and max(abs(q // 6 - y), abs(q % 6 - x)) == 1])
    if x < 5 and y < 5:
        BLOCK[p] = {p, p + 1, p + 6, p + 7}


# 卡名用于判断联动，库存键用于区分同名卡的不同等级。
def variants():
    table = {}
    cards = {}
    source = json.loads(Path(__file__).with_name("cards.json").read_text(encoding="utf-8"))
    for name, src in source.items():
        placement = "；".join(
            f"{p['when']}，{p.get('target', '自身')} +{p['stars']}★" for p in src["placement"]
        )
        if src["trait"]:
            placement += "；放在特殊格上即可激活特性"
        for key, attrs in src["bonuses"].items():
            level = int(key)
            # 沿用十分之一百分点，攻防保持整数供求解器使用，同接减伤保留半个单位。
            buffs = {}
            for label, value in attrs.items():
                hundredths = round(value * 100)
                buffs[label] = hundredths // 10 if hundredths % 10 == 0 else hundredths / 10
            code = name if level == 1 else f"{name}@{level}"
            table[code] = dict(
                kind=src["kind"],
                name=name,
                level=level,
                bonuses=buffs,
                rule=f"入盘 +{level}★；{placement}。",
                trait=bool(src["trait"]),
                cap=src["cap"],
            )
        # 各等级共用同一套战斗参数，接口只需按卡名传一份曲线。
        cards[name] = dict(table[name], trait=src["trait"])
    return cards, table


CARDS, VARIANTS = variants()
ROSTER = json.loads(Path(__file__).with_name("units.json").read_text(encoding="utf-8"))
UNITS = {u["vTypeId"]: u for u in ROSTER["units"]}
STYLES = {(vid, s["styleId"]): s for vid, u in UNITS.items() for s in u["styles"]}
WEIGHTS = {"top3": 45, "min": 10, "attack": 15, "pressure": 15, "traits": 15}


def style_of(person):
    return STYLES.get((person.get("vTypeId"), person.get("styleId")), {})


def point_bases(d, person):
    """None 表示该项失效，连相邻卡带来的拼点也要跳过。"""
    base = person["base"]
    if UNITS.get(person.get("vTypeId"), {}).get("noDodge"):
        return [*base[:3], None]
    if d.get("opening"):
        for tier in reversed(style_of(person).get("opening", [])):
            if person["will"] >= tier["will"]:
                return [v + tier.get(t, 0) for t, v in zip(TYPES, base)]
    return base


def card_preferences(d):
    """按候选编号查偏好的卡类。倍率以四分之一点为单位，所有摆法用同一尺度。"""
    weight = d.get("styleWeight", 25) // 25
    if d["mode"] != "mix" or not weight:
        return {}, 0
    preferred = {}
    for i, person in enumerate(d["people"]):
        rec = style_of(person).get("recommend", "")
        if rec and rec not in ("无", "任意"):
            preferred[i] = rec.split("/")
    return preferred, weight if preferred else 0


def duty_tiers(person):
    """仅计算随全盘星数变化的担当加成，固定属性沿用输入面板。"""
    duty = ROSTER["duties"].get(style_of(person).get("duty"))
    if duty:
        for tier in duty["tiers"]:
            if person["will"] >= tier["will"]:
                yield duty["step"], duty["others"], tier["field"], tier["amount"]


def rating(metrics, reference):
    # 以万分之一分为单位，求解器和独立结算使用相同的四舍五入方式。
    return {
        key: (metrics[key] * weight * 10000 + reference[key] // 2) // reference[key]
        if reference[key]
        else 0
        for key, weight in WEIGHTS.items()
    }


# 社区版型来源见 README。逐行记录，O/T 为开放普通/特殊，L/S 为锁定普通/特殊，X 禁用。
BOXES = {
    "聚光灯++": dict(
        pve="LLSLLL" "LLSSLL" "OTOOSS" "TTOOSL" "LLSSLL" "LLLSLL",
        fixedCount=1, attackPerStar=2,
        note="仅上阵 1 台，从候选机体中择优。机体每满 200 意志给相邻卡 +1★，另有攻防和驻场增伤。",
    ),
    "村好剑": dict(
        pve="LLSLLL" "LLLSLL" "TOOOSL" "LSOOLS" "LLSLLL" "LLLSLL",
        attackPerStar=1,
        note="初心共鸣按相邻机体的最高意志计算，每满 200 点给这张卡 +1★。",
    ),
    "三角进攻": dict(
        pve="LSLLSL" "LLSSLL" "LSOOSL" "LSOOSL" "SLLLLS" "LSLLSL",
        pvp="LSLLSL" "LOTSLL" "LTOOSL" "LSOOTL" "SLLOOS" "LSLLSL",
        units=3, stars=10, attackPerStar=1,
        growth=dict(name="三段论", attr="logic", step=240, kinds=["会心", "闪避"]),
        note="同时相邻至少 2 台机体的卡",
    ),
    "合锋破阵": dict(
        pve="LLSSLL" "LOOSLL" "STOLSL" "LSLLSS" "LLSLLL" "LLSSLL",
        pvp="LLSSLL" "LOOSLL" "STOOSL" "LSOOTS" "LLSOOL" "LLSSLL",
        units=3, stars=5, attackPerStar=1,
        growth=dict(name="破阵推演", attr="sense", step=300, kinds=["破招", "会心"]),
        note="与位于角落的机体相邻的心得卡",
    ),
    "区域骑士": dict(
        pve="LLLLSL" "LSLSLL" "SLLLLS" "LSSOTL" "SLLOOS" "LLSSLL",
        pvp="LLLLSL" "LSLSLL" "SLOOLS" "LSTOTL" "SLLOOT" "LLSSOO",
        units=2, stars=4, attackPerStar=1,
        growth=dict(name="骑士直觉", attr="sense", step=300, kinds=["破招", "格挡"]),
        note="特殊格上的心得卡",
    ),
    "通用": dict(note="保留当前盘面，不计算芯盒专属加成。"),
}
# 用 2×2 机体左上格标记四个角落。
CORNERS = {0, 4, 24, 28}


SAMPLE = dict(
    grid="LLSLLLLLOOLLOOOOOSTOOOOLLLOOLLLLLSLL",
    budget=2,
    box="聚光灯++",
    logic=318,
    count=1,
    mode="mix",
    seconds=15,
    people=[dict(logic=300, will=400, sense=500, base=[0] * 4, attack=40, pressure=400, highest="")],
    stock={
        "直觉闪身": [2, 15],
        "痛击弱点": [1, 20],
        "限流": [1, 25],
        "意志轰炸": [1, 15],
        "年功序列": [1, 20],
        "洞察要害": [1, 15],
        "摸头闪避": [1, 20],
    },
    required=[],
)
# 仅记录能够读到的格子和星数，不从图标反推卡名。
OBSERVED = {"C2": 5, "D2": 5, "B3": 8, "B4": 4, "E3": 6, "E4": 10, "C5": 4, "D5": 7}


def box_bonus(box, total, n):
    if box == "聚光灯++":
        check(n == 1, "聚光灯++仅可上阵 1 台机体")
    attack = total * BOXES[box].get("attackPerStar", 0)
    if not attack:
        return dict(attack=0, pressure=0, live=0, damage=0)
    breakthrough = box == "合锋破阵" and total >= 100
    bonus = dict(
        attack=attack,
        pressure=15 * attack + (3 * total if breakthrough else 0),
        live=30 * total + 30 * max(0, total - 50),
        damage=total / 10 if box == "聚光灯++" or breakthrough else 0,
    )
    if box == "三角进攻" and n == 3:
        bonus["assist"] = 20
    return bonus


def check(ok, msg="输入数据格式有误"):
    if not ok:
        raise ValueError(msg)


def lineup_count(d):
    """自动选择人数时也要遵守芯盒的上阵限制。"""
    fixed = BOXES[d["box"]].get("fixedCount")
    if fixed:
        check(d["count"] in (0, fixed), f'{d["box"]}仅可上阵 {fixed} 台机体')
    return fixed or d["count"]


def validate(d):
    def num(v, hi=9999):
        return type(v) is int and 0 <= v <= hi

    check(
        isinstance(d, dict)
        and isinstance(d["grid"], str)
        and len(d["grid"]) == 36
        and set(d["grid"]) <= set("OTLSX"),
        "请设置 6×6 芯盒",
    )
    check(isinstance(d["box"], str) and d["box"] in BOXES, "未知芯盒")
    check(num(d["budget"], 36) and num(d["seconds"], 120) and d["seconds"] >= 1)
    check(d["mode"] in ("star", "sum", "top3", "min", "mix"))
    check(type(d.get("opening", False)) is bool, "开局加成选项无效")
    weight = d.get("styleWeight", 25)
    check(type(weight) is int and weight in (0, 25, 50), "流派权重无效")
    floors = d.get("minScores", {}) if d["mode"] == "mix" else {}
    check(isinstance(floors, dict) and floors.keys() <= WEIGHTS.keys(), "请检查最低分项目")
    for k, value in floors.items():
        check(
            type(value) in (int, float) and 0 <= value <= WEIGHTS[k] and round(value, 2) == value,
            f"最低分须在 0 到该项满分（{WEIGHTS[k]} 分）之间，最多两位小数",
        )
    check(isinstance(d["people"], list) and 1 <= len(d["people"]) <= 3)
    check(num(d["count"], len(d["people"])), "固定上阵数不能超过候选机体数")
    lineup_count(d)
    for a in d["people"]:
        vid, style = a.get("vTypeId"), a.get("styleId")
        check(vid is None or type(vid) is int and vid in UNITS, "未知机体")
        check(style is None or type(style) is int and (vid, style) in STYLES, "机体流派无效")
        check(all(num(a[k]) for k in ("logic", "will", "sense")))
        check(
            all(num(a.get(k, 400)) for k in ("attack", "pressure")), "请填写 0 至 9999 的基础攻击和抗压"
        )
        check(a.get("highest", "") in [""] + TYPES, "技能要求无效")
        check(isinstance(a["base"], list) and len(a["base"]) == 4 and all(num(x) for x in a["base"]))
    check(isinstance(d["stock"], dict))
    for name, (n, cap) in d["stock"].items():
        check(
            name in VARIANTS and num(n, 32) and n and num(cap, 99) and cap, "请检查卡名、数量和星数上限"
        )
    check(
        isinstance(d["required"], list)
        and all(
            k in CARDS and CARDS[k]["trait"] and any(VARIANTS[c]["name"] == k for c in d["stock"])
            for k in d["required"]
        ),
        "必选特性必须属于持有的特性卡",
    )


def open_cells(d):
    return {p for p, c in enumerate(d["grid"]) if c in "OT"}


def order(d, extra):
    opened, todo, result = open_cells(d), set(extra), []
    check(len(todo) <= d["budget"] and all(d["grid"][p] in "LS" for p in todo), "解锁格子无效")
    while todo:
        p = next((p for p in sorted(todo) if opened.intersection(N4[p])), None)
        check(p is not None, "解锁路径不连通")
        result.append(p)
        opened.add(p)
        todo.remove(p)
    return result


def score(d, units, placed, extra):
    """独立按实际摆放结算，用于复核求解结果。"""
    unlock = order(d, extra)
    available = open_cells(d) | set(unlock)
    check(1 <= len(units) <= 3 and lineup_count(d) in (0, len(units)), "机体数量不符")
    for i, p in units.items():
        check(0 <= i < len(d["people"]) and p in BLOCK and BLOCK[p] <= available, "机体位置无效")
        available -= BLOCK[p]
    check(placed.keys() <= available, "卡牌位置无效")
    for name, qty in Counter(placed.values()).items():
        check(name in d["stock"] and qty <= d["stock"][name][0], "超出持卡数")
    team = {i: d["people"][i] for i in units}
    box = d["box"]
    preset = BOXES[box]
    sense = sum(a["sense"] for a in team.values())
    logic = sum(a["logic"] for a in team.values())
    growth = preset.get("growth")
    if growth:
        value = logic if growth["attr"] == "logic" else sense
        growth_stars = min(5, value // growth["step"])
    adjacent = {p: [i for i, q in units.items() if BLOCK[q].intersection(N4[p])] for p in placed}
    sources = {p: {} for p in placed}
    kind = {p: VARIANTS[k]["kind"] for p, k in placed.items()}
    for p, code in placed.items():
        card = VARIANTS[code]
        name = card["name"]

        def give(amount, targets=None, label=None):
            if amount:
                for j in [p] if targets is None else targets:
                    key = label or (LABEL[p] + name)
                    sources[j][key] = sources[j].get(key, 0) + amount

        def matching(cells, t=None):
            return [q for q in cells if q in placed and (not t or kind[q] == t)]

        near = adjacent[p]
        l, w, s = [max((team[i][k] for i in near), default=0) for k in ("logic", "will", "sense")]
        same = matching(N4[p], kind[p])
        a, around = matching(N4[p]), matching(N8[p])
        give(card["level"], label="入盘")
        if growth and kind[p] in growth["kinds"]:
            give(growth_stars, label=growth["name"])
        if box == "聚光灯++":
            give(w // 200, label="星光引力")
        elif box == "村好剑":
            give(w // 200, label="初心共鸣")
        elif box == "合锋破阵":
            if len(team) >= preset["units"] and any(units[i] in CORNERS for i in near):
                give(preset["stars"], label=box)
        elif len(team) == preset.get("units"):
            if (
                (box == "三角进攻" and len(near) >= 2)
                or (box == "区域骑士" and d["grid"][p] in "TS")
            ):
                give(preset["stars"], label=box)
        match name:
            case "暴言":
                give(2 + 2 * len(a))
                give(l // 350, [p] + same)
            case "痛击弱点":
                give(4 * bool(same) + 2 * (w >= 300))
            case "意志轰炸" | "逻辑走位" | "洞察要害" | "钢铁意志":
                give(2 * bool(near))
            case "直觉闪身" | "意志武器" | "逻辑防卫" | "锋利逻辑":
                give(1, [p] + same)
            case "大发明家":
                give(2 * (len(near) + len(matching(ROW[p], "会心"))) + logic // 450)
            case "不内耗":
                give(9 * bool(near))
                give(w // 300, [p] + matching(ROW[p]))
            case "闪闪发光":
                give(4 + s // 150, [p] + around)
            case "加厚钢板":
                give(12 if not a else 10 if len(a) == 1 else 0)
                give(2 * (l // 150))
                give(l // 150, around)
            case "上嘴脸":
                give(6 * (len(matching(ROW[p], "会心")) >= 2) + 2 * (l // 200), [p] + matching(ROW[p]))
            case "情绪雪崩":
                give(5 * bool(near) + l // 300, [p] + matching(ROW[p]))
            case "磨刀石" | "狮子防守" | "精准格挡":
                if same:
                    give(1, [p] + same)
                give(
                    {"磨刀石": 2 * (w >= 100), "狮子防守": 4 * (l >= 300), "精准格挡": 2 * (l >= 100)}[
                        name
                    ]
                )
            case "无法选中":
                give(2 * bool(near) + 4 * (not a))
            case "会心一击":
                give(3 * bool(near) + 3 * (w >= 300))
            case "奖池叠加":
                give(2 * len(same))
            case "正面压制":
                others = matching(ROW[p], "会心")
                give(3, [p] + others)
                if others:
                    give(1, matching(placed, "会心"))
            case "同社情":
                give(3 + logic // 650, [p] + matching(COL[p], "格挡"))
            case "放手一搏":
                give(3 * (not matching(N4[p], "格挡")) + 3 * (w >= 300))
            case "先手必胜":
                give(3 + 2 * (l // 400))
                give(2, matching(ROW[p], "会心"))
            case "绝对专注":
                column = matching(COL[p])
                if all(kind[q] == "会心" for q in column):
                    give(4, [p] + column)
                give(logic // 600)
            case "战歌起":
                give(5 + 2 * (s // 150), [p] + matching(COL[p]))
            case "受击反馈":
                give(5 + l // 300, [p] + matching(N8[p], "格挡"))
            case "热血组合技":
                breaks = matching(N8[p], "破招")
                steps = w // 200
                give(5 * bool(breaks) + steps, [p] + matching(N8[p], "会心") + breaks)
                give(steps)
            case "高能时刻":
                if near:
                    give(2, [p] + around)
                if w >= 480:
                    give(1, [p] + a)
            case "小巧思":
                if len(a) == 1:
                    give(3, [p] + a)
                give(logic // 650)
            case "心眼":
                give(4 * bool(matching(COL[p], "会心")) + 2 * (w >= 100))
            case "提前待机":
                give(4 * bool(near) + l // 300)
            case "年功序列":
                if near:
                    give(1, matching(placed, "破招"))
                give((sense >= 600) + (sense >= 1500), placed)
            case "连吃带拿" | "联动":
                if matching(N8[p], kind[p]):
                    give(2 if name == "连吃带拿" else 3, [p] + around)
                give(2 + sense // 700 if name == "连吃带拿" else 2 * bool(near))
            case "灵活走位":
                give(4 * (not matching(COL[p])) + 2 * (s >= 200))
            case "钓鱼":
                give(4 * (not same) + w // 350)
            case "抱头蹲防":
                give(2 + 3 * (l >= 400), [p] + same)
            case "鲸落":
                give(2, [p] + around)
                give(s // 500, [p] + matching(N8[p], "破招"))
            case "贴贴":
                give((8 if len(near) >= 2 else 3 * bool(near)) + s // 400)
            case "讨口子王":
                give(3 + 3 * bool(same) + s // 250)
            case "记仇":
                give(5 * bool(matching(ROW[p], kind[p])))
            case "全面戒备":
                give(3 * bool(near) + 3 * (l >= 300))
            case "洞察破绽" | "逻辑瞄准" | "感知防线" | "意志避险":
                give(3 * bool(matching(ROW[p], kind[p])))
            case "意念合一":
                give(2 * bool(near) + 3 * (len(near) >= 2))
            case "全防住了":
                give(4 * bool(matching(ROW[p], "格挡")) + 2 * (l >= 200))
            case "摸头闪避":
                give(3 * bool(near) + 2 * (s >= 120))
            case "自在极意":
                give(3 * bool(near) + 3 * (s >= 300))
            case "心之壁":
                give(2, matching([p] + ROW[p]))
                give(3 * (w >= 480), matching([p] + ROW[p], "格挡"))
            case "中门对狙":
                give(2, matching([p] + COL[p]))
                give(sense // 800, matching([p] + ROW[p], "破招"))
            case "掌控节奏":
                give(2 * bool(near), matching([p] + ROW[p]))
                give(2 * (sense // 800), matching([p] + ROW[p], "闪避"))
            case "逃跑路线":
                row = matching([p] + ROW[p])
                if len(row) == 2:
                    give(3, row)
                give(2 * (l >= 200), matching(row, "闪避"))
            case "限流":
                column = matching([p] + COL[p])
                if len(column) == 2:
                    give(3, column)
                give(sense // 400)
            case _:
                raise ValueError("缺少摆放规则 " + name)
    cards, traits = {}, []
    for p, code in placed.items():
        card = VARIANTS[code]
        name = card["name"]
        raw = sum(sources[p].values())
        star = min(raw, d["stock"][code][1])
        active = bool(card["trait"] and d["grid"][p] in "TS")
        if active:
            traits.append(name)
        cards[p] = dict(
            name=name,
            code=code,
            star=star,
            lost=raw - star,
            sources=sources[p],
            near=adjacent[p],
            active=active,
        )
    check(set(d["required"]) <= set(traits), "必选特性没有激活")
    total = 3 * len(units) + sum(c["star"] for c in cards.values())
    bonus = box_bonus(d["box"], total, len(units))
    duty = {i: dict(attack=0, pressure=0) for i in units}
    for src, person in team.items():
        for step, others, field, amount in duty_tiers(person):
            for target in units:
                if (target != src) == others:
                    duty[target][field] += total // step * amount
    preferred, weight = card_preferences(d)
    people = []
    stats = {"attack": 0, "pressure": 0}
    for i, p in units.items():
        hits = [q for q in placed if i in adjacent[q]]
        buffs = Counter()
        for q in hits:
            buffs.update(VARIANTS[placed[q]]["bonuses"])
        if box == "区域骑士" and any(d["grid"][q] in "TS" for q in BLOCK[p]):
            buffs["区域联动驻场增伤"] = 200
        # 百分比先作用于基础面板，再加芯盒与担当固定值。保留千分之一点。
        panel = {}
        for field, label in (("attack", "攻击"), ("pressure", "抗压")):
            raw = (
                team[i].get(field, 40 if field == "attack" else 400) * (1000 + buffs[label])
                + 1000 * (bonus[field] + duty[i][field])
            )
            stats[field] += raw
            panel[field] = raw / 1000
        bases = point_bases(d, team[i])
        matched = sorted(q for q in hits if kind[q] in preferred.get(i, ())
                         and bases[TYPES.index(kind[q])] is not None)
        values = [
            0 if base is None else base + total * sum(kind[q] == t for q in hits)
            for t, base in zip(TYPES, bases)
        ]
        required = team[i].get("highest")
        if required:
            j = TYPES.index(required)
            check(all(values[j] > v for t, v in enumerate(values) if t != j), "技能要求未满足")
        people.append(
            dict(index=i, **panel, pos=p, values=values, duty=duty[i], matched=matched,
                 buffs={k: v / 10 for k, v in buffs.items()})
        )
    best = [max(vals) for vals in zip(*(a["values"] for a in people))]
    # 本人相邻的匹配卡独立贡献偏好收益，即使该项全队最高值来自队友。
    scale = 4 if weight else 1
    top3 = sum(best) - min(best)
    preference = total * weight * sum(len(a["matched"]) for a in people)
    metrics = dict(
        top3=top3 * scale + preference,
        min=min(best),
        traits=len(set(traits)),
        **{k: v // len(units) for k, v in stats.items()},
    )
    values = dict(
        sum=sum(best),
        min=min(best),
        star=total,
        top3=top3,
    )
    return dict(
        total=total,
        people=people,
        cards=cards,
        unlock=unlock,
        best=best,
        top3Scale=scale,
        metrics=metrics,
        logic=logic,
        bonus=bonus,
        values=values,
        traits=traits,
    )
