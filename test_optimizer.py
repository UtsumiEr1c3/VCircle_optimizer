import unittest
from collections import Counter
from copy import deepcopy
from itertools import permutations
from random import Random

from placement_search import card_moves, edge_moves, improve, regrow, unit_moves
from rules import BOXES, WEIGHTS, rating, CARDS, VARIANTS, SAMPLE, OBSERVED, box_bonus, order, score, BLOCK
from solver import mix_value, seed, solve, solve_browser, team_layouts, upper_stars
from app import app
from shop import recommend_shop


def game(cells, stock, **kw):
    d = deepcopy(SAMPLE)
    d.update(
        grid="".join("O" if p in cells else "X" for p in range(36)),
        stock=stock,
        budget=0,
        seconds=3,
        box="通用",
    )
    d.update(kw)
    return d


class TestOptimizer(unittest.TestCase):
    def test_shop_duplicates(self):
        # 一张 9 级持卡与两张同名 1 级商品各占一格，沿用手填的同名上限。
        offers = [dict(name="钢铁意志", price=120), None, dict(name="钢铁意志", price=60)]
        d = game([0, 1, 2, 3, 6, 7, 8], {"钢铁意志@9": [1, 4]},
                 shop=dict(pt=180, offers=offers), mode="star", seconds=1)
        before = deepcopy(d)
        plans = recommend_shop(d)["plans"]
        self.assertEqual(d, before)
        self.assertEqual([(p["cost"], p["buy"]) for p in plans], [(0, []), (60, [2]), (180, [0, 2])])
        self.assertEqual([p["total"] for p in plans], [7, 10, 13])
        self.assertEqual(sum(a["code"] == "钢铁意志@9" for a in plans[-1]["cards"].values()), 1)
        d["shop"]["pt"] = 120
        self.assertEqual([p["cost"] for p in recommend_shop(d)["plans"]], [0, 60])

    def test_shop_reference(self):
        d = game([0, 1, 2, 6, 7], {}, seconds=1,
                 shop=dict(pt=60, offers=[dict(name="全防住了", price=60)]))
        d["grid"] = "OOT" + d["grid"][3:]
        base, bought = recommend_shop(d)["plans"]
        self.assertEqual(base["reference"], bought["reference"])
        self.assertGreater(bought["values"]["mix"], base["values"]["mix"])
        self.assertEqual(bought["parts"]["traits"], 15)
        d["minScores"] = {"traits": 15}
        self.assertEqual([p["cost"] for p in recommend_shop(d)["plans"]], [60])
        d["shop"]["pt"] = 59
        with self.assertRaisesRegex(ValueError, "最低分"):
            recommend_shop(d)

    def test_shop_skip(self):
        # 已持有足够副本时，同名商品不产生收益。技能要求也不能因购买而放宽。
        d = game([0, 1, 2, 6, 7], {"钢铁意志": [1, 15]}, mode="star", seconds=1,
                 shop=dict(pt=360, offers=[dict(name="钢铁意志", price=60)]))
        self.assertEqual([p["buy"] for p in recommend_shop(d)["plans"]], [[]])
        d["people"][0]["highest"] = "会心"
        d["shop"]["offers"].append(dict(name="洞察要害", price=60))
        self.assertEqual([p["buy"] for p in recommend_shop(d)["plans"]], [[1]])

    def test_shop_api(self):
        client = app.test_client()
        item = dict(name="钢铁意志", price=60)
        d = game([0, 1, 2, 6, 7], {}, seconds=1, shop=dict(pt=0, offers=[item]))
        plans = client.post("/solve", json=d).json["plans"]
        self.assertEqual([p["cost"] for p in plans], [0])
        d["shop"] = dict(pt=60, offers=[None]*8 + [item])
        plans = client.post("/solve", json=d).json["plans"]
        self.assertEqual([p["buy"] for p in plans], [[], [8]])
        for offers in ([], [None], [item]*10, [dict(item, name="未知")],
                       [dict(item, price=-1)], [dict(item, price=True)]):
            d["shop"]["offers"] = offers
            self.assertEqual(client.post("/solve", json=d).status_code, 400)

    def test_large_inventory_coverage(self):
        # 22 张不同卡已有 231 种盘内交换。每个备选都应先获得一次机会，之后覆盖所有位置。
        codes = list(CARDS)
        cells = list(range(22))
        cards = dict(zip(cells, codes))
        reserves = codes[22:]
        moves = list(card_moves(cards, cells, reserves))
        self.assertEqual(len(moves), 231 + 22 + 22 * len(reserves))
        self.assertEqual(set(reserves), {k for m in moves[:3 * len(reserves)] for k in m.values()} & set(reserves))
        self.assertEqual({(p, k) for m in moves for p, k in m.items() if k in reserves},
                         {(p, k) for p in cells for k in reserves})
        self.assertEqual({next(iter(cards.keys() - m.keys())) for m in moves if len(m) == 21}, set(cells))

    def test_large_board_polish(self):
        d = game(range(36), {"钢铁意志": [28, 15], "钢铁意志@9": [1, 15]}, count=2, mode="star")
        d["people"] *= 2
        # 两机体各有 8 个独立相邻格，平移不再能提高星数，单独检验库存换入。
        cards = {p: "钢铁意志" for p in set(range(36)) - BLOCK[7] - BLOCK[22]}
        initial = score(d, {0: 7, 1: 22}, cards, [])
        result = improve(d, [initial], mix_value, {}, Random(42))
        self.assertEqual(result["total"], initial["total"] + 8)
        self.assertEqual(sum(c["code"] == "钢铁意志@9" for c in result["cards"].values()), 1)

    def test_leave_slot_empty(self):
        d = game([0, 1, 2, 3, 4, 6, 7], {"逃跑路线": [3, 25]}, mode="star", seconds=1)
        full = score(d, {0: 0}, {p: "逃跑路线" for p in (2, 3, 4)}, [])
        self.assertEqual(full["total"], 12)
        for r in (seed(d, [], {}), solve_browser(d), solve(d)):
            self.assertEqual((r["total"], len(r["cards"])), (21, 2))

    def test_team_bridge(self):
        # 第二台机体本身占 4 格，但还要开两个过路格。下方一排被禁用。
        d = game([], {"钢铁意志": [2, 15]}, count=2, mode="star",
                 grid="OOLLLL" "OOXXLL" + "X" * 24, budget=6)
        d["people"] *= 2
        pool = ["钢铁意志"] * 2
        layouts = list(team_layouts(d, pool, Random(42), None))
        self.assertTrue(layouts)
        for units, cards, extra in layouts:
            self.assertEqual(set(units.values()), {0, 4})
            self.assertEqual(set(extra), {2, 3, 4, 5, 10, 11})
            score(d, units, cards, extra)
        for invalid in (dict(d, budget=5), dict(d, grid="OOX" + d["grid"][3:])):
            self.assertFalse(list(team_layouts(invalid, pool, Random(42), None)))

    def test_inventory_order(self):
        stock = {k: [1, v["cap"]] for k, v in list(CARDS.items())[:12]}
        d = game(range(18), stock, count=2, mode="star")
        d["people"] *= 2
        first = seed(d, [], {})
        self.assertIsNotNone(first)
        self.assertEqual(first, seed(dict(d, stock=dict(reversed(stock.items()))), [], {}))

    def test_unit_and_region_moves(self):
        d = game([], {"逃跑路线": [2, 25]}, count=2, mode="star",
                 grid="OOOLXX" "OOOLXX" "LLLLXX" "OOXXXX" + "X" * 12, budget=3)
        d["people"] *= 3
        units, cards, extra = {0: 0, 1: 12}, {2: "逃跑路线", 8: "逃跑路线"}, {12, 13, 14}
        opened = {0, 1, 2, 6, 7, 8, 18, 19}
        moves = list(unit_moves(d, opened, units, cards, extra))
        self.assertIn(({0: 1, 1: 12}, {0: "逃跑路线", 6: "逃跑路线"}, extra), moves)
        self.assertTrue(any(set(u) == {1, 2} for u, _, _ in moves))
        self.assertTrue(all(Counter(c.values()) == Counter(cards.values()) for _, c, _ in moves))
        self.assertTrue(all(len(e) <= d["budget"] for _, _, e in moves))
        # 只移动新开的卡位，起始开放、禁用格和机体格不变。
        cards = {14: "逃跑路线"}
        options = list(edge_moves(d, opened, units, cards, extra))
        self.assertIn((units, {3: "逃跑路线"}, {3, 12, 13}), options)
        for args in options:
            score(d, *args)
        rng = Random(9)
        replans = [regrow(d, opened, extra, [2, 8, 14], cards, rng) for _ in range(12)]
        self.assertTrue(any(replans))
        for c, e in filter(None, replans):
            self.assertEqual(Counter(c.values()), Counter(cards.values()))
            self.assertEqual(len(e), 3)
            score(d, units, c, e)

    def test_taffy_dodge(self):
        d = game([0, 1, 2, 3, 4, 6, 7, 9, 10], {"直觉闪身": [1, 15]}, count=2)
        taffy = dict(d["people"][0], vTypeId=90009001, base=[10, 30, 20, 888], will=3000)
        d["people"] = [taffy, dict(d["people"][0], base=[0, 0, 0, 7])]
        for style in (None, 1, 2):
            taffy["styleId"] = style
            r = score(d, {0: 0, 1: 3}, {2: "直觉闪身"}, [])
            self.assertEqual(r["people"][0]["values"], [10, 30, 20, 0])
            self.assertEqual(r["best"][3], 7 + r["total"])
            self.assertGreater(r["people"][0]["pressure"], 400)
            self.assertEqual(solve(d)["best"], r["best"])
        d.update(count=1, people=[taffy])
        for mode in ("sum", "star", "top3", "min", "mix"):
            r = solve(dict(d, mode=mode))
            self.assertEqual(r["best"][3], 0)
            self.assertEqual(r["metrics"]["min"], 0)
        taffy["highest"] = "闪避"
        with self.assertRaises(ValueError):
            solve(d)

    def test_style_weight(self):
        # 没有贴卡时，基础属性再高也不会得到配卡奖励。
        d = game([0, 1, 6, 7], {})
        base = d["people"][0]
        d["people"] = [dict(base, base=[100, 0, 0, 0], vTypeId=90003001, styleId=2),
                       dict(base, base=[110, 0, 0, 0])]
        for weight in (0, 25, 50):
            r = solve(dict(d, styleWeight=weight))
            self.assertEqual(r["best"][0], 110)
            self.assertEqual(r["metrics"]["top3"]/r["top3Scale"], 110)
        # 队友保持全队最高，卡贴给破军才有额外收益。
        d.update(grid="O"*36, count=2, stock={"意志轰炸": [1, 15]})
        for pos, matches in [(12, 1), (15, 0), (35, 0)]:
            r = score(d, {0: 0, 1: 3}, {pos: "意志轰炸"}, [])
            self.assertEqual(r["metrics"]["top3"]/r["top3Scale"],
                             r["values"]["top3"] + matches * r["total"] / 4)
        d["people"][1].update(vTypeId=90004001, styleId=2)
        r = score(d, {0: 0, 1: 3}, {2: "意志轰炸"}, [])
        self.assertEqual([p["matched"] for p in r["people"]], [[2], [2]])
        self.assertEqual(r["metrics"]["top3"]/r["top3Scale"], r["values"]["top3"] + r["total"]/2)

    def test_preferred_card_placement(self):
        # 左右各一个卡位。对调两张卡不改变队伍四维、总星和攻防。
        d = game([0, 1, 4, 5, 6, 7, 10, 11, 12, 17], {"意志轰炸": [1, 15], "洞察要害": [1, 15]}, count=2)
        base = d["people"][0]
        d["people"] = [dict(base, vTypeId=90003001, styleId=2), dict(base, vTypeId=90010001, styleId=1)]
        layout = {12: "意志轰炸", 17: "洞察要害"}
        wrong = score(d, {0: 4, 1: 0}, layout, [])
        for weight in (25, 50):
            r = solve(dict(d, styleWeight=weight))
            self.assertEqual(r["best"], wrong["best"])
            self.assertEqual(r["total"], wrong["total"])
            self.assertEqual(r["metrics"]["top3"]/r["top3Scale"], r["values"]["top3"] + 2*r["total"]*weight/100)
            for a in r["people"]:
                self.assertEqual([r["cards"][p]["name"] for p in a["matched"]],
                                 [["意志轰炸"], ["洞察要害"]][a["index"]])
        for config in [dict(styleWeight=0), dict(mode="top3")]:
            r = score(dict(d, **config), {0: 0, 1: 4}, layout, [])
            self.assertEqual(r["metrics"]["top3"], r["values"]["top3"])

    def test_opening(self):
        d = game([0, 1, 6, 7], {}, opening=True)
        for vid, will, bonus in [(90003001, 0, [0, 80, 0, 80]), (90005001, 209, [0]*4),
                                 (90005001, 210, [0, 120, 0, 0]), (90010001, 539, [0, 0, 300, 0]),
                                 (90010001, 540, [0, 0, 400, 0])]:
            d["people"][0].update(vTypeId=vid, styleId=1, will=will)
            r = solve(d)
            self.assertEqual(r["best"], bonus)
            self.assertEqual(r["metrics"]["top3"]/r["top3Scale"], r["values"]["top3"])
            self.assertEqual(score(dict(d, opening=False), {0: 0}, {}, [])["best"], [0]*4)

    def test_unit_duties(self):
        data = app.test_client().get("/data").json
        self.assertEqual(len(data["units"]), 12)
        for u in data["units"]:
            self.assertEqual(len(u["initial"]), 5)
            self.assertEqual([s["styleId"] for s in u["styles"]], [1, 2])
            self.assertTrue(all(s["duty"] in data["duties"] for s in u["styles"]))
        d = game([0, 1, 6, 7, 35], {"钢铁意志@9": [1, 7]})
        person = d["people"][0]
        person.update(vTypeId=90003001, styleId=1)
        for will, gain in [(29, 0), (30, 15), (899, 15), (900, 30)]:
            person["will"] = will
            r = score(d, {0: 0}, {35: "钢铁意志@9"}, [])
            self.assertEqual(r["people"][0]["pressure"], 400 + gain)
        d["stock"]["钢铁意志@9"][1] = 6
        self.assertEqual(solve(d)["metrics"]["pressure"], 400000)
        person["styleId"] = 3
        with self.assertRaisesRegex(ValueError, "流派"):
            solve(d)

    def test_duty_lineup(self):
        # 两张远离机体的卡合计 14 星，加上两台机体刚好触发辅助担当。
        d = game([0, 1, 3, 4, 6, 7, 9, 10, 30, 35], {"钢铁意志@9": [2, 7]}, count=2)
        base = dict(d["people"][0], will=900)
        support = dict(base, vTypeId=90006001, styleId=2)
        attacker = dict(base, vTypeId=90003001, styleId=2)
        d["people"] = [support, attacker, dict(base, attack=1, pressure=1)]
        r = solve(d)
        self.assertEqual(r["total"], 20)
        self.assertEqual({a["index"]: a["duty"] for a in r["people"]}, {
            0: dict(attack=0, pressure=0), 1: dict(attack=5, pressure=15)})
        self.assertEqual(r["reference"]["attack"], 42500)
        self.assertEqual(r["reference"]["pressure"], 407500)
        d["people"][2] = dict(base, attack=100, pressure=1000)
        r = solve(d)
        self.assertEqual([a["index"] for a in r["people"]], [1, 2])
        self.assertEqual(r["metrics"]["attack"], 72000)
        self.assertEqual(r["metrics"]["pressure"], 700000)

    def test_box_grids(self):
        self.assertEqual(app.test_client().get("/data").json["boxes"], BOXES)
        for name, box in BOXES.items():
            if name == "通用":
                continue
            self.assertEqual("pvp" in box, name in ("三角进攻", "合锋破阵", "区域骑士"))
            for mode in ("pve", "pvp"):
                if mode not in box:
                    continue
                grid = box[mode]
                self.assertEqual(len(grid), 36)
                self.assertLessEqual(set(grid), set("OTLS"))
                opened = {p for p, v in enumerate(grid) if v in "OT"}
                initial = {"村好剑": 6, "聚光灯++": 8}.get(name, 4)
                self.assertEqual(len(opened), 10 if mode == "pvp" else initial)
                if name == "合锋破阵" and mode == "pve":
                    self.assertEqual(opened, {7, 8, 13, 14})
                    self.assertEqual(grid[13], "T")
                self.assertTrue(any(b <= opened for b in BLOCK.values()))
                special = {p for p, v in enumerate(grid) if v in "ST"}
                self.assertEqual(len(special), 8 if name == "村好剑" else 12)
                self.assertEqual(special, {p for p, v in enumerate(box["pve"]) if v in "ST"})

    def test_box_stars(self):
        # C1 夹在两台之间，A3 只邻接角落机体，F1 只邻接非角落机体，F6 远离机体。
        layout = dict.fromkeys([2, 12, 5, 35], "钢铁意志")
        d = game(range(36), {"钢铁意志": [4, 12]}, count=0)
        d["people"] *= 3
        d["grid"] = "OOT" + "O" * 32 + "S"
        for box, count, stars in [
            ("三角进攻", 3, [12, 3, 3, 1]),
            ("三角进攻", 2, [3, 3, 3, 1]),
            ("合锋破阵", 3, [8, 8, 3, 1]),
            ("合锋破阵", 2, [3, 3, 3, 1]),
            ("区域骑士", 2, [10, 6, 6, 8]),
            ("区域骑士", 3, [8, 8, 8, 6]),
            # 机体意志均为 400，夹在两台之间也只取一次最高值。
            ("村好剑", 3, [5, 5, 5, 1]),
        ]:
            with self.subTest(box=box, count=count):
                d.update(box=box, budget=1)
                units = dict(enumerate([0, 3, 20][:count]))
                r = solve(d, (units, layout, [35]))
                self.assertEqual([r["cards"][p]["star"] for p in layout], stars)
                self.assertLessEqual(r["total"], upper_stars(d))
                if box == "三角进攻" and count == 3:
                    self.assertEqual(r["cards"][2]["sources"][box], 10)
                    self.assertEqual(r["cards"][2]["lost"], 1)

    def test_box_search(self):
        d = game([0, 1, 2, 3, 4, 6, 7, 9, 10, 24, 25, 30, 31],
                 {"钢铁意志": [1, 15]}, count=3, box="三角进攻", mode="star", seconds=1)
        d["people"] *= 3
        for calculate in (solve, solve_browser):
            self.assertEqual(calculate(d)["total"], 22)

    def test_team_attributes(self):
        # C1 同时邻接两台且邻接角落机体，后三张卡均不邻接任何机体。
        layout = {2: "洞察要害", 30: "逻辑走位", 31: "意志轰炸", 32: "钢铁意志"}
        for box, label, attr, step, targets, placement in [
            ("三角进攻", "三段论", "logic", 240, {2, 30}, 10),
            ("合锋破阵", "破阵推演", "sense", 300, {2, 31}, 5),
        ]:
            d = game(range(36), {k: [1, 30] for k in layout.values()}, box=box, count=0)
            d["people"] = [dict(d["people"][0], logic=0, sense=0) for _ in range(3)]
            for value, gain in [(step-1, 0), (step, 1), (5*step-1, 4), (5*step, 5), (6*step, 5)]:
                d["people"][0][attr] = value - 1
                d["people"][1][attr] = 1
                d["people"][2][attr] = 9999
                r = solve(d, ({0: 0, 1: 3}, layout, []))
                for p in layout:
                    self.assertEqual(r["cards"][p]["sources"].get(label, 0), gain if p in targets else 0)
                self.assertNotIn(box, r["cards"][2]["sources"])
                self.assertNotIn("assist", r["bonus"])
            r = solve(d, ({0: 0, 1: 3, 2: 15}, layout, []))
            self.assertEqual(r["cards"][2]["star"], 3 + 5 + placement)
            self.assertEqual(r["cards"][2]["sources"][box], placement)
            self.assertEqual(r["bonus"].get("assist", 0), 20 if box == "三角进攻" else 0)
            self.assertLessEqual(r["total"], upper_stars(d))

    def test_breakthrough(self):
        # 四张战歌起各封顶 24 星，加机体共 99 星。远端补卡跨过 100 星门槛。
        d = game(range(36), {"战歌起": [4, 24], "钢铁意志": [1, 15], "钢铁意志@2": [1, 15]},
                 box="合锋破阵")
        d["people"][0]["pressure"] = 0
        for card, total, pressure, damage in [(None, 99, 1485, 0), ("钢铁意志", 100, 1800, 10),
                                              ("钢铁意志@2", 101, 1818, 10.1)]:
            layout = dict.fromkeys([2, 8, 14, 20], "战歌起")
            if card:
                layout[35] = card
            r = solve(d, ({0: 0}, layout, []))
            self.assertEqual(r["total"], total)
            self.assertEqual(r["bonus"]["attack"], total)
            self.assertEqual(r["bonus"]["damage"], damage)
            self.assertEqual(r["metrics"]["pressure"], 1000 * pressure)

    def test_spotlight(self):
        grid = BOXES["聚光灯++"]["pve"]
        self.assertEqual([p for p, v in enumerate(grid) if v in "OT"], [12, 13, 14, 15, 18, 19, 20, 21])
        self.assertEqual([p for p, v in enumerate(grid) if v == "T"], [13, 18, 19])
        d = game([], {"钢铁意志": [1, 15]}, grid=grid, box="聚光灯++", mode="star", count=0, seconds=1)
        d["people"] = [dict(d["people"][0], will=w) for w in (0, 200, 400)]
        for calculate in (solve, solve_browser):
            r = calculate(d)
            self.assertEqual([a["index"] for a in r["people"]], [2])
            self.assertEqual(r["total"], 8)
            with self.assertRaisesRegex(ValueError, "仅可上阵"):
                calculate(dict(d, count=2))
        with self.assertRaisesRegex(ValueError, "机体数量"):
            score(d, {0: 12, 1: 14}, {}, [])
        with self.assertRaisesRegex(ValueError, "没有合法摆法"):
            solve(d, ({0: 12, 1: 14}, {}, []))

    def test_knight(self):
        # 第一台覆盖两个特殊格，第二台未覆盖。最后一台只作候选。
        layout = {24: "钢铁意志", 25: "意志轰炸", 26: "洞察要害", 27: "逻辑走位"}
        d = game([], {k: [1, 30] for k in layout.values()}, grid="TT"+"O"*22+"T"*4+"O"*8,
                 box="区域骑士", count=2)
        d["people"] = [dict(d["people"][0], sense=s) for s in (0, 100, 9999)]
        for sense, bonus in [(299, 0), (300, 1), (1499, 4), (1500, 5), (1800, 5)]:
            d["people"][0]["sense"] = sense - 100
            r = solve(d, ({0: 0, 1: 3}, layout, []))
            for p in layout:
                self.assertEqual(r["cards"][p]["sources"].get("骑士直觉", 0), bonus if p < 26 else 0)
                self.assertEqual(r["cards"][p]["sources"]["区域骑士"], 4)
            self.assertEqual(r["people"][0]["buffs"]["区域联动驻场增伤"], 20)
            self.assertNotIn("区域联动驻场增伤", r["people"][1]["buffs"])
            self.assertEqual(r["metrics"]["attack"], (40 + r["total"]) * 1000)
            self.assertEqual(r["metrics"]["pressure"], (400 + 15 * r["total"]) * 1000)
            self.assertLessEqual(r["total"], upper_stars(d))

    def test_team_deal(self):
        # 换成同样带特性的另一批卡，初始站位、解锁和发牌顺序不应受卡名影响。
        def layouts(pool):
            d = game(range(36), {k: [1, CARDS[k]["cap"]] for k in pool}, count=2)
            d["people"] *= 2
            d["grid"] = "OOTOOO" * 6
            return [
                (units, {p: pool.index(k) for p, k in cards.items()}, unlock)
                for units, cards, unlock in team_layouts(d, pool, Random(42), None)
            ]

        first = layouts(["心之壁", "掌控节奏", "正面压制", "记仇", "逃跑路线", "中门对狙"])
        self.assertTrue(first)
        self.assertEqual(first, layouts(["限流", "同社情", "战歌起", "贴贴", "鲸落", "联动"]))

    def test_triangle_seed(self):
        # 用历史可行解检查收益，不限制机体站位和共同相邻格数量。
        stock = {
            "自在极意": [1, 20], "正面压制": [2, 25], "心之壁": [3, 25],
            "全面戒备": [1, 20], "奖池叠加": [1, 20], "记仇": [3, 20],
            "限流": [2, 25], "掌控节奏": [2, 25], "洞察破绽": [1, 15],
            "全防住了": [1, 20], "摸头闪避": [1, 20], "意念合一": [1, 20],
        }
        main = dict(logic=502, will=582, sense=276, base=[158, 164, 74, 120], attack=67, pressure=879)
        other = dict(logic=150, will=300, sense=300, base=[100, 100, 60, 60], attack=40, pressure=400)
        d = dict(SAMPLE, grid=BOXES["三角进攻"]["pve"], box="三角进攻", budget=17,
                 people=[main, other, other.copy()], count=3, stock=stock, mode="star")
        for mode in ("star", "mix"):
            with self.subTest(mode=mode):
                d["mode"] = mode
                pool = []
                floors = {} if mode == "star" else {"min": 50000, "traits": 100000}
                r = seed(d, pool, floors)
                units = {a["index"]: a["pos"] for a in r["people"]}
                cards = {p: a["code"] for p, a in r["cards"].items()}
                self.assertEqual(r, score(d, units, cards, r["unlock"]))
                if mode == "star":
                    self.assertGreaterEqual(r["total"], 173)
                else:
                    reference = {k: max(a["metrics"][k] for a in pool) for k in WEIGHTS}
                    parts = rating(r["metrics"], reference)
                    for k, minimum in floors.items():
                        self.assertGreaterEqual(parts[k], minimum)
                    self.assertGreaterEqual(r["metrics"]["traits"], 6)

    def test_pair_seed(self):
        # 两台之间的特殊格需同时解锁，兼顾自动选人、禁用格和必激活。
        d = game([], {"贴贴": [2, 25]}, mode="star", box="区域骑士", count=0,
                 grid="OOSOOL" "OOSOOX" + "X" * 24, budget=2, required=["贴贴"])
        d["people"] = [dict(d["people"][0], sense=s) for s in (0, 0, 800)]
        r = seed(d, [], {})
        self.assertEqual(r["total"], 36)
        self.assertEqual(set(r["unlock"]), {2, 8})
        self.assertEqual(set(r["traits"]), {"贴贴"})

    def test_sword(self):
        from rules import LABEL, open_cells

        grid = BOXES["村好剑"]["pve"]
        self.assertEqual([LABEL[p] for p, v in enumerate(grid) if v in "TS"],
                         ["C1", "D2", "A3", "E3", "B4", "F4", "C5", "D6"])
        self.assertEqual(open_cells({"grid": grid}), {12, 13, 14, 15, 20, 21})
        # C1 同时邻接两台，A3 只邻接第一台，F6 无邻接。未上阵机体不参与。
        d = game(range(36), {"钢铁意志": [3, 15]}, count=2, box="村好剑")
        d["people"] = [dict(d["people"][0], will=w) for w in (199, 400, 9999)]
        layout = dict.fromkeys([2, 12, 35], "钢铁意志")
        for will, expected in [(199, 0), (200, 1), (399, 1), (400, 2)]:
            d["people"][0]["will"] = will
            r = solve(d, ({0: 0, 1: 3}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], [5, 3 + expected, 1])
            self.assertEqual(r["cards"][2]["sources"]["初心共鸣"], 2)

    def test_browser(self):
        d = game([0, 1, 2, 6, 7], {"钢铁意志": [1, 15]}, seconds=1)
        r = solve_browser(d)
        self.assertFalse(r["optimal"])
        self.assertEqual(r["total"], 6)
        self.assertEqual(r["values"]["mix"], sum(r["parts"].values()))
        self.assertEqual(r["metrics"], score(d, {0: 0}, {2: "钢铁意志"}, [])["metrics"])

    def test_demo(self):
        r = solve(dict(SAMPLE, mode="sum"))
        self.assertEqual((r["total"], r["values"]["sum"], r["unlock"]), (57, 456, []))
        self.assertTrue(r["optimal"])

    def test_star_seed(self):
        # 此盘原先限时回退时，总星试摆只有 80 星，综合评分能找到 89 星。
        names = ("意念合一 摸头闪避 意志轰炸 洞察要害 记仇 全面戒备 年功序列 限流 全防住了 "
                 "洞察破绽 意志武器 灵活走位 提前待机 抱头蹲防 狮子防守 中门对狙 磨刀石 感知防线")
        d = dict(SAMPLE, mode="star", stock={name: [1, 20] for name in names.split()})
        result = seed(d, [], {})
        self.assertGreaterEqual(result["total"], 89)
        self.assertEqual(result["total"], result["values"]["star"])

    def test_star_hint(self):
        d = game([0, 1, 6, 7], {"钢铁意志@3": [1, 15]}, mode="star", budget=1, seconds=1)
        d["grid"] = "OOL" + d["grid"][3:]
        d["starHint"] = dict(units=[[0, 0]], cards=[[2, "钢铁意志@3"]], unlock=[2], total=999)
        # 即使来不及再试摆，也能用原布局重新结算，忽略外部星数。
        for r in (seed(d, [], {}, deadline=0), solve(d), solve_browser(d)):
            self.assertEqual((r["total"], r["unlock"]), (8, [2]))
            self.assertNotIn("parts", r)
        d["budget"] = 0
        with self.assertRaisesRegex(ValueError, "解锁"):
            seed(d, [], {}, deadline=0)

    def test_bounds(self):
        rng = Random(19)
        for turn in range(300):
            n = 1 + turn % 3
            units = dict(enumerate([7, 10, 25][:n]))
            space = set(range(36)).difference(*(BLOCK[p] for p in units.values()))
            names = rng.choices(list(CARDS), k=rng.randint(1, min(8 if n == 1 else 24, len(space))))
            layout = dict(zip(rng.sample(sorted(space), len(names)), names))
            box = "聚光灯++" if n == 1 else ("区域骑士", "村好剑", "三角进攻", "合锋破阵")[turn % 4]
            d = game(range(36), {k: [names.count(k), 99] for k in names}, count=n, box=box)
            d["people"] = [
                dict(
                    logic=rng.randrange(1000),
                    will=rng.randrange(1100),
                    sense=rng.randrange(1600),
                    base=[0] * 4,
                )
                for i in range(n)
            ]
            self.assertLessEqual(score(d, units, layout, [])["total"], upper_stars(d))

    def test_three(self):
        d = game(range(36), {"贴贴": [1, 25], "年功序列": [1, 20]}, count=3, box="村好剑")
        d["people"] *= 3
        r = solve(d, ({0: 0, 1: 3, 2: 12}, {2: "贴贴", 35: "年功序列"}, []))
        self.assertEqual(r["total"], 9 + 14 + 3)

    def test_observation(self):
        self.assertEqual(len(CARDS), 58)
        total = sum(OBSERVED.values()) + 3
        self.assertEqual(total, 52)
        self.assertEqual(
            box_bonus("聚光灯++", total, 1), dict(attack=104, pressure=1560, live=1620, damage=5.2)
        )
        for box in ("村好剑", "区域骑士", "合锋破阵"):
            self.assertEqual(box_bonus(box, 50, 2), dict(attack=50, pressure=750, live=1500, damage=0))
            self.assertEqual(box_bonus(box, 51, 1), dict(attack=51, pressure=765, live=1560, damage=0))

    def test_unlock(self):
        d = game([0, 1, 6, 7], {"摸头闪避": [1, 20]}, budget=2, required=["摸头闪避"])
        d["grid"] = "OOLSOX" + "OOXXXX" + "X" * 24
        # 右边也有开放格时可直接从右边解锁。
        self.assertEqual(order(d, [3]), [3])
        d["grid"] = "OOLSXX" + "OOXXXX" + "X" * 24
        self.assertRaises(ValueError, order, d, [3])
        self.assertEqual(order(d, [3, 2]), [2, 3])
        d["grid"] = "OOLSXX" + "OOLXXX" + "X" * 24
        d["budget"] = 1
        self.assertRaises(ValueError, solve, d)
        d["budget"] = 2
        r = solve(d)
        self.assertEqual(r["unlock"], [2, 3])
        self.assertEqual(r["cards"][3]["near"], [])
        self.assertEqual(r["traits"], ["摸头闪避"])
        d["budget"] = 3
        r = solve(d)
        self.assertEqual(r["traits"], ["摸头闪避"])
        self.assertLess(r["unlock"].index(2), r["unlock"].index(3))

    def test_cap_remote_and_repeat(self):
        d = game(range(36), {"鲸落": [2, 15], "洞察要害": [1, 15], "联动": [1, 25]})
        d["people"][0]["sense"] = 9999
        r = score(d, {0: 0}, {2: "鲸落", 3: "鲸落", 4: "联动", 5: "洞察要害"}, [])
        self.assertEqual(r["cards"][2]["star"], 15)
        self.assertEqual(r["cards"][2]["lost"], 9)
        self.assertEqual(r["cards"][3]["star"], 15)
        self.assertEqual(r["cards"][3]["lost"], 12)
        self.assertEqual(r["cards"][4]["star"], 6)
        self.assertEqual(r["best"], [r["total"], 0, 0, 0])
        self.assertEqual(r["people"][0]["buffs"]["攻击"], 2.8)
        self.assertRaises(ValueError, score, d, {0: 0}, {2: "鲸落", 3: "鲸落", 4: "鲸落"}, [])

    def test_team(self):
        d = game(range(36), {"贴贴": [1, 25], "年功序列": [1, 20]}, count=0, box="村好剑")
        d["people"] *= 3
        r = solve(d, ({0: 0, 2: 3}, {2: "贴贴", 35: "年功序列"}, []))
        self.assertEqual(r["cards"][2]["star"], 1 + 8 + 1 + 2 + 1)
        self.assertEqual(r["cards"][35]["star"], 2)
        self.assertEqual(r["total"], 21)
        self.assertEqual(r["best"][3], 21)
        self.assertEqual(r["bonus"]["damage"], 0)

    def test_all_rules(self):
        rng = Random(47)
        d = game(range(36), {k: [1, 25] for k in CARDS}, count=1, mode="mix", box="聚光灯++")
        d["people"][0].update(will=650, logic=710, sense=1550)
        for turn in range(len(CARDS) - 32 + 1):
            pos = rng.choice(list(BLOCK))
            keys = list(CARDS)
            layout = dict(
                zip(rng.sample(sorted(set(range(36)) - BLOCK[pos]), 32), keys[turn:] + keys[:turn])
            )
            r = solve(d, ({0: pos}, layout, []))
            self.assertTrue(r["optimal"])
            self.assertEqual(len(r["cards"]), 32)

    def test_new_cards(self):
        layout = {2: "全面戒备", 3: "意志避险", 5: "意志避险", 8: "记仇", 11: "意志轰炸"}
        d = game(range(36), {k: [2, 20] for k in layout.values()})
        for logic, expected in [(300, 7), (299, 4)]:
            d["people"][0]["logic"] = logic
            r = solve(d, ({0: 0}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], [expected, 4, 4, 6, 1])

    def test_shouji_fankui(self):
        name = "受击反馈"
        stock = {name: [2, 30], "钢铁意志": [2, 15], "洞察要害": [1, 15]}
        d = game(range(36), stock, count=2, mode="star")
        d["people"] = [dict(d["people"][0], logic=v) for v in (299, 299, 9999)]
        # C2 夹在两台机体之间，B3 是斜角格挡卡，C4 超出范围。
        units = {0: 0, 1: 3}
        layout = {8: name, 13: "钢铁意志", 14: "洞察要害", 20: "钢铁意志"}
        for logic, bonus in [(299, 5), (300, 6), (599, 6), (600, 7)]:
            d["people"][1]["logic"] = logic
            r = solve(d, (units, layout, []))
            self.assertEqual([r["cards"][p]["sources"].get("C2" + name, 0) for p in layout],
                             [bonus, bonus, 0, 0])
            self.assertEqual(r["people"][1]["buffs"], {"抗压": 3.8, "攻击": 2.1, "协同": 5})
        d["people"][1]["logic"] = 3000
        r = solve(d, (units, {2: name, 8: name}, []))
        for card in r["cards"].values():
            self.assertEqual((card["star"], card["lost"]), (30, 1))

    def test_rexue_zuheji(self):
        name = "热血组合技"
        stock = {name: [1, 30], "洞察要害": [1, 15], "意志轰炸": [3, 15], "钢铁意志": [1, 15]}
        d = game(range(36), stock, count=2, mode="star")
        d["people"] = [dict(d["people"][0], will=v) for v in (199, 199, 9999)]
        # C4 的破招卡不触发。B3、D3 任一斜角有破招卡即可，多张只触发一次。
        for will, nearby, own, other in [
            (199, [], 0, 0), (200, [], 2, 1), (199, [13], 5, 5),
            (399, [15], 7, 6), (400, [13, 15], 9, 7),
        ]:
            d["people"][1]["will"] = will
            layout = {8: name, 14: "洞察要害", 2: "钢铁意志", 20: "意志轰炸",
                      **dict.fromkeys(nearby, "意志轰炸")}
            r = solve(d, ({0: 0, 1: 3}, layout, []))
            self.assertEqual([r["cards"][p]["sources"].get("C2" + name, 0) for p in layout],
                             [own, other, 0, 0] + [other] * len(nearby))
        r = solve(d, ({0: 0, 1: 3}, {8: name}, []))
        self.assertEqual(r["cards"][8]["star"], 5)
        for person in r["people"]:
            self.assertEqual(person["buffs"], {"攻击": 2.8, "抗压": 2.9, "积极": 2})

    def test_taokouzi_wang_neighbors(self):
        name = "讨口子王"
        d = game(range(36), {name: [1, 25], "逻辑走位": [2, 15], "钢铁意志": [1, 15]}, mode="star")
        # C1 与 D2 是斜角。D1、C2 同时有闪避卡也只给 C1 加一次，不反向加星。
        for sense, others, expected in [
            (249, {}, 4),
            (250, {3: "钢铁意志", 9: "逻辑走位"}, 5),
            (499, {3: "逻辑走位"}, 8),
            (500, {3: "逻辑走位", 8: "逻辑走位"}, 9),
        ]:
            with self.subTest(sense=sense):
                d["people"][0]["sense"] = sense
                r = solve(d, ({0: 0}, {2: name, **others}, []))
                self.assertEqual(r["cards"][2]["star"], expected)
                self.assertFalse(r["cards"][2]["active"])
                if 3 in others:
                    self.assertEqual(r["cards"][3]["star"], 1)
        d["grid"] = "OOT" + "O" * 32 + "T"
        d["people"][0]["sense"] = 9999
        r = solve(d, ({0: 0}, {35: name}, []))
        self.assertEqual(r["cards"][35]["star"], 4)
        self.assertEqual(r["traits"], [name])
        self.assertEqual(r["people"][0]["buffs"], {})
        self.assertEqual(r["best"][3], 0)
        r = solve(d, ({0: 0}, {2: name}, []))
        self.assertEqual((r["cards"][2]["star"], r["cards"][2]["lost"]), (25, 18))
        self.assertEqual(r["traits"], [name])
        self.assertEqual(r["people"][0]["buffs"], {"抗压": 3.8, "攻击": 2.1, "连携加成": 1.8})
        self.assertEqual(r["best"][3], 28)

    def test_taokouzi_wang_unlock_remote_special(self):
        name = "讨口子王"
        # C1 是贴机体的普通格，只有解锁远处的 F1 才能满足必激活。
        d = game([], {name + "@2": [1, 25]}, grid="OOOXOS" + "OOXXXX" + "X" * 24,
                 required=[name], budget=1, mode="mix", seconds=1)
        for calculate in (solve, solve_browser):
            with self.subTest(calculate=calculate.__name__):
                r = calculate(d)
                self.assertEqual(r["unlock"], [5])
                self.assertEqual(r["cards"][5]["near"], [])
                self.assertTrue(r["cards"][5]["active"])
                self.assertEqual(r["cards"][5]["star"], 5)
                self.assertEqual(r["parts"]["traits"], 15)

    def test_taokouzi_wang_highest_and_copies(self):
        name = "讨口子王"
        d = game(range(36), {name: [1, 25], name + "@2": [1, 25]}, count=3, mode="star")
        d["people"] = [dict(d["people"][0], sense=s) for s in (499, 750, 1500)]
        r = solve(d, ({0: 0, 1: 3, 2: 28}, {2: name, 8: name + "@2"}, []))
        self.assertEqual([r["cards"][p]["star"] for p in (2, 8)], [10, 11])
        # 两张都相邻最高感知机体时，能达到按同类库存计算的上界。
        r = solve(d, ({0: 0, 1: 28, 2: 3}, {2: name, 8: name + "@2"}, []))
        self.assertEqual(r["total"], 36)
        self.assertEqual(r["total"], upper_stars(d))

    def test_zizai_jiyi(self):
        name = "自在极意"
        d = game(range(36), {name: [1, 20]}, mode="star")
        d["grid"] = "OOT" + "O" * 33
        for sense, stars in [(299, 4), (300, 7)]:
            d["people"][0]["sense"] = sense
            r = solve(d, ({0: 0}, {2: name}, []))
            self.assertEqual(r["cards"][2]["star"], stars)
            self.assertEqual(r["traits"], [name])
            self.assertEqual(r["people"][0]["buffs"], {"抗压": 3.8, "攻击": 2.1})
            self.assertEqual(r["best"][3], stars + 3)
            self.assertEqual(upper_stars(d), stars + 3)
        r = solve(d, ({0: 0}, {5: name}, []))
        self.assertEqual(r["cards"][5]["star"], 1)
        self.assertEqual(r["traits"], [])

    def test_dongcha_pozhan(self):
        stock = {"洞察破绽": [2, 15], "记仇": [1, 20], "感知防线": [1, 15]}
        d = game(range(36), stock, mode="star")
        for others, stars in [
            ({}, [1]),
            ({5: "感知防线", 8: "记仇"}, [1, 1, 1]),
            ({5: "记仇"}, [4, 6]),
            ({5: "洞察破绽"}, [4, 4]),
            ({3: "洞察破绽", 5: "记仇"}, [4, 4, 6]),
        ]:
            with self.subTest(others=others):
                layout = {2: "洞察破绽", **others}
                r = solve(d, ({0: 0}, layout, []))
                self.assertEqual([r["cards"][p]["star"] for p in layout], stars)

    def test_zhongmen_duiju(self):
        layout = {18: "中门对狙", 21: "痛击弱点", 23: "钢铁意志", 30: "钢铁意志", 32: "痛击弱点"}
        stock = {"中门对狙": [1, 25], "痛击弱点": [2, 20], "钢铁意志": [2, 15]}
        d = game(range(36), stock, count=2, mode="star")
        d["people"] = [dict(d["people"][0], sense=s) for s in (500, 300, 1600)]
        for sense, bonus in [(299, 0), (300, 1), (1100, 2)]:
            d["people"][1]["sense"] = sense
            r = solve(d, ({0: 0, 1: 3}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], [3 + bonus, 1 + bonus, 1, 3, 1])

    def test_tongsheqing(self):
        layout = {2: "同社情", 14: "钢铁意志", 20: "会心一击", 35: "钢铁意志"}
        d = game(range(36), {k: [2, 25] for k in layout.values()}, count=2, mode="star")
        d["people"] = [dict(d["people"][0], logic=v) for v in (350, 299, 9999)]
        # 未上阵的高逻辑机体不计入芯盒逻辑。同列异类卡不阻断，也不加星。
        for logic, bonus in [(299, 3), (300, 4), (950, 5)]:
            d["people"][1]["logic"] = logic
            r = solve(d, ({0: 0, 1: 3}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], [1 + bonus, 1 + bonus, 1, 1])
            self.assertEqual(r["people"][0]["buffs"], {"抗压": 3.8, "攻击": 2.1, "治疗效果": 5.7})

    def test_fangshou_yibo(self):
        name = "放手一搏"
        d = game(range(36), {name: [1, 20], "钢铁意志": [1, 15], "意志轰炸": [1, 15]}, mode="star")
        # D2 是斜角，D1 才会阻断。两项条件相互独立。
        for will, shield, stars in [(299, 9, 4), (300, 9, 7), (299, 3, 1), (300, 3, 4)]:
            d["people"][0]["will"] = will
            layout = {2: name, 8: "意志轰炸", shield: "钢铁意志"}
            r = solve(d, ({0: 0}, layout, []))
            self.assertEqual(r["cards"][2]["star"], stars)
        self.assertEqual(r["people"][0]["buffs"], {"攻击": 5.6, "抗压": 2.9})

    def test_xianshou_bisheng(self):
        name = "先手必胜"
        layout = {2: name, 0: "会心一击", 5: "钢铁意志", 35: "会心一击"}
        d = game(range(36), {k: [2, 25] for k in layout.values()}, count=2, mode="star")
        d["people"] = [dict(d["people"][0], logic=v) for v in (399, 399, 9999)]
        # C1 同时邻接 C2 和 D1 两台机体，只取最高逻辑。同行其他会心卡单独加星。
        for logic, stars in [(399, 4), (400, 6), (799, 6), (800, 8)]:
            d["people"][1]["logic"] = logic
            r = solve(d, ({0: 7, 1: 3}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], [stars, 3, 3, 1])
            self.assertEqual(r["people"][0]["buffs"], {"攻击": 2.8, "抗压": 2.9, "连携加成": 1.8})

    def test_juedui_zhuanzhu(self):
        name = "绝对专注"
        d = game(range(36), {name: [2, 25], "会心一击": [1, 20], "钢铁意志": [1, 15]},
                 count=2, mode="star")
        d["people"] = [dict(d["people"][0], logic=v) for v in (300, 299, 9999)]
        for logic, others, stars in [
            (299, {}, [5]),
            (300, {14: "会心一击"}, [6, 5]),
            (900, {14: "会心一击", 32: "钢铁意志"}, [3, 1, 1]),
            (900, {14: name, 35: "钢铁意志"}, [11, 11, 1]),
        ]:
            d["people"][1]["logic"] = logic
            layout = {2: name, **others}
            r = solve(d, ({0: 0, 1: 3}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], stars)
            self.assertEqual(r["people"][0]["buffs"], {"攻击": 2.8, "抗压": 2.9, "抗压穿透": 1.0})

    def test_zhangeqi(self):
        # C1 同时相邻两台机体，取最高感知。C3 受益，F3 不受益。
        d = game(range(36), {"战歌起": [2, 30], "钢铁意志": [2, 99]}, count=2, mode="star")
        d["people"] = [dict(d["people"][0], sense=v) for v in (149, 0, 9999)]
        layout = {2: "战歌起", 14: "钢铁意志", 17: "钢铁意志"}
        for sense, gain in [(149, 5), (150, 7), (299, 7), (300, 9), (1800, 29)]:
            d["people"][1]["sense"] = sense
            r = solve(d, ({0: 0, 1: 3}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], [1 + gain, 1 + gain, 1])
            for person in r["people"]:
                self.assertEqual(person["buffs"], {"攻击": 2.8, "抗压": 2.9, "协同": 5})
        r = solve(d, ({0: 0, 1: 3}, {**layout, 32: "战歌起"}, []))
        self.assertEqual((r["cards"][2]["star"], r["cards"][2]["lost"]), (30, 5))
        self.assertEqual(r["cards"][14]["star"], 35)

    def test_gaoneng_shike(self):
        d = game(range(36), {"高能时刻": [1, 25], "钢铁意志": [3, 15]})
        layout = {2: "高能时刻", 3: "钢铁意志", 9: "钢铁意志", 14: "钢铁意志"}
        for will, expected in [(479, [3, 3, 3, 1]), (480, [4, 4, 3, 1])]:
            d["people"][0]["will"] = will
            r = solve(d, ({0: 0}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], expected)
            self.assertEqual(r["people"][0]["buffs"], {"攻击": 2.8, "抗压": 2.9, "抗压穿透": 1})
        # 机体只在斜角时不触发。两台都满足时也只触发一次。
        r = solve(d, ({0: 0}, {14: "高能时刻", 15: "钢铁意志"}, []))
        self.assertEqual(r["total"], 5)
        d["people"] *= 2
        d["count"] = 2
        r = solve(d, ({0: 0, 1: 3}, {2: "高能时刻"}, []))
        self.assertEqual(r["cards"][2]["star"], 4)

    def test_xiaoqiaosi(self):
        d = game(range(36), {"小巧思": [2, 25], "钢铁意志": [1, 15], "逻辑瞄准": [1, 15]}, count=2)
        d["people"] = [dict(d["people"][0], logic=v) for v in (300, 0, 9999)]
        for logic, others, expected in [
            (349, {9: "钢铁意志"}, [1, 1]),
            (350, {8: "逻辑瞄准", 9: "钢铁意志"}, [5, 4, 1]),
            (999, {8: "逻辑瞄准", 3: "钢铁意志"}, [2, 1, 1]),
            (1000, {8: "小巧思"}, [9, 9]),
        ]:
            d["people"][1]["logic"] = logic
            layout = {2: "小巧思", **others}
            r = solve(d, ({0: 0, 1: 24}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], expected)
            self.assertEqual(r["people"][0]["buffs"]["驻场加成"], 4 if others.get(8) == "小巧思" else 2)

    def test_three_required_cards(self):
        cards = {"战歌起": [2, 30], "高能时刻": [1, 25], "小巧思": [1, 25]}
        d = dict(SAMPLE, stock=SAMPLE["stock"] | cards, required=list(cards), seconds=1)
        r = solve_browser(d)
        self.assertEqual(set(r["traits"]), set(cards))
        self.assertEqual(len(r["unlock"]), 2)
        self.assertLessEqual(r["total"], upper_stars(d))

    def test_trait_activation_all_variants(self):
        for code, card in VARIANTS.items():
            d = game(range(36), {code: [1, 25]})
            has_trait = bool(card["trait"])
            self.assertEqual("放在特殊格上即可激活特性" in card["rule"], has_trait)
            for p, adjacent in [(2, True), (35, False)]:
                for tile in "OT":
                    with self.subTest(code=code, pos=p, tile=tile):
                        d["grid"] = "O" * p + tile + "O" * (35 - p)
                        r = score(d, {0: 0}, {p: code}, [])
                        active = has_trait and tile == "T"
                        self.assertEqual(r["cards"][p]["active"], active)
                        self.assertEqual(r["traits"], [card["name"]] if active else [])
                        self.assertEqual(bool(r["people"][0]["buffs"]), adjacent)
                        self.assertEqual(sum(r["best"]), r["total"] if adjacent else 0)

    def test_special_only_cards(self):
        # 唯一可放卡的特殊格 F1 远离机体，两个版本都应能满足必激活。
        for name, stars in [("同社情", 6), ("放手一搏", 4), ("先手必胜", 4), ("绝对专注", 7),
                            ("战歌起", 6), ("高能时刻", 1), ("小巧思", 3), ("讨口子王", 4),
                            ("受击反馈", 6), ("热血组合技", 1)]:
            d = game([], {name: [1, 20]}, grid="OOXXXT" + "OOXXXX" + "X" * 24,
                     required=[name], mode="star", seconds=1)
            d["people"][0]["logic"] = 1300
            for calculate in (solve, solve_browser):
                with self.subTest(name=name, calculate=calculate.__name__):
                    r = calculate(d)
                    self.assertEqual(r["cards"][5]["star"], stars)
                    self.assertEqual(r["traits"], [name])
                    self.assertLessEqual(r["total"], upper_stars(d))
            d.update(required=[], grid="OOOXXX" + "OOXXXX" + "X" * 24)
            self.assertEqual(solve(d, ({0: 0}, {2: name}, []))["traits"], [])

    def test_zhengmian_yazhi(self):
        name = "正面压制"
        stock = {name: [1, 25], "会心一击": [3, 20], "钢铁意志": [1, 15]}
        d = game(range(36), stock, mode="star")
        # C1 紧邻机体。同行多张会心卡也只触发一次全盘加星，异类卡不受益。
        for others, stars in [
            ([], [4, 1, 1]),
            ([4], [5, 1, 2, 5]),
            ([3, 4], [5, 1, 2, 5, 5]),
        ]:
            layout = {2: name, 5: "钢铁意志", 35: "会心一击", **dict.fromkeys(others, "会心一击")}
            r = solve(d, ({0: 0}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], stars)
            self.assertEqual(r["traits"], [])
            self.assertEqual(r["people"][0]["buffs"], {"攻击": 2.8, "抗压": 2.9, "连携加成": 1.8})
            self.assertEqual(r["people"][0]["values"][2], r["total"])

        # 两张同名卡叠加。只有远离机体的 F1 是特殊格，须能满足必激活。
        d = game([], {name: [2, 25]}, grid="OOOXXT" + "OOXXXX" + "X" * 24,
                 required=[name], mode="star", seconds=1)
        self.assertEqual(upper_stars(d), 21)
        for calculate in (solve, solve_browser):
            r = calculate(d)
            self.assertEqual(r["total"], 21)
            self.assertEqual(r["cards"][5]["near"], [])
            self.assertTrue(r["cards"][5]["active"])
            self.assertFalse(r["cards"][2]["active"])
            self.assertEqual(r["metrics"]["traits"], 1)

    def test_jiangchi_diejia(self):
        name = "奖池叠加"
        stock = {name: [2, 20], "会心一击": [4, 20], "钢铁意志": [1, 15]}
        d = game(range(36), stock, mode="star", grid="O" * 14 + "T" + "O" * 21)
        # C3 下方紧邻机体，斜角的会心卡和上方的格挡卡均不加星。
        layout = {14: name, 7: "会心一击"}
        for p, card, stars in [(8, "钢铁意志", 1), (8, "会心一击", 3), (13, "会心一击", 5)]:
            layout[p] = card
            r = solve(d, ({0: 20}, layout, []))
            self.assertEqual(r["cards"][14]["star"], stars)
            self.assertEqual(r["traits"], [name])
            self.assertEqual(r["people"][0]["values"][2], r["total"])
        self.assertEqual(r["people"][0]["buffs"], {"攻击": 2.8, "抗压": 2.9})
        # 四面都有会心卡时，远离机体也能加满 8 星，邻卡不额外受益。
        layout = {14: name, **dict.fromkeys([8, 13, 15, 20], "会心一击")}
        r = solve(d, ({0: 28}, layout, []))
        self.assertEqual([r["cards"][p]["star"] for p in layout], [9, 1, 1, 1, 1])
        self.assertEqual(r["traits"], [name])
        d = game([0, 1, 2, 6, 7, 8], {name: [2, 20]}, mode="star", seconds=1)
        self.assertEqual(upper_stars(d), 9)
        for calculate in (solve, solve_browser):
            self.assertEqual(calculate(d)["total"], 9)

    def test_zhangkong_jiezou(self):
        name = "掌控节奏"
        stock = {name: [1, 25], "摸头闪避": [2, 20], "钢铁意志": [1, 15]}
        d = game(range(36), stock, count=2, mode="star", grid="T" + "O" * 35)
        d["people"] = [dict(d["people"][0], sense=s) for s in (500, 300, 1600)]
        layout = {0: name, 2: "摸头闪避", 5: "钢铁意志", 35: "摸头闪避"}
        for sense, bonus in [(299, 0), (300, 2), (1100, 4)]:
            d["people"][1]["sense"] = sense
            r = solve(d, ({0: 6, 1: 9}, layout, []))
            self.assertEqual([r["cards"][p]["star"] for p in layout], [3 + bonus, 3 + bonus, 3, 1])
            self.assertEqual(r["traits"], [name])
            self.assertEqual(r["people"][0]["buffs"], {"抗压": 3.8, "攻击": 2.1, "同接减伤": 0.9})
        # 远离机体时仍按上阵总感知加星，同时相邻两台也只触发一次同行加星。
        r = solve(d, ({0: 18, 1: 21}, layout, []))
        self.assertEqual([r["cards"][p]["star"] for p in layout], [5, 5, 1, 1])
        self.assertEqual(r["traits"], [name])
        d["stock"] = {name: [1, 25]}
        # 选感知最高的两台（1100 + 1600）验证星数上界。
        r = solve(d, ({1: 0, 2: 3}, {2: name}, []))
        self.assertEqual(r["cards"][2]["star"], 9)
        self.assertEqual(upper_stars(d), r["total"])

    def test_escape_route(self):
        stock = {"逃跑路线": [1, 25], "摸头闪避": [1, 20], "钢铁意志": [1, 15]}
        d = game(range(36), stock, mode="star", required=["逃跑路线"])
        d["grid"] = "OOT" + "O" * 33
        for logic, others, stars in [
            (200, {}, [3]),
            (199, {5: "摸头闪避"}, [4, 4]),
            (200, {5: "摸头闪避"}, [6, 6]),
            (200, {5: "钢铁意志"}, [6, 4]),
            (200, {5: "摸头闪避", 4: "钢铁意志"}, [3, 3, 1]),
            (200, {11: "摸头闪避"}, [3, 1]),
        ]:
            with self.subTest(logic=logic, others=others):
                d["people"][0]["logic"] = logic
                layout = {2: "逃跑路线", **others}
                r = solve(d, ({0: 0}, layout, []))
                self.assertEqual([r["cards"][p]["star"] for p in layout], stars)
                self.assertEqual(r["people"][0]["buffs"]["同接减伤"], 0.9)

    def test_live_damage_reduction(self):
        for wall, expected in [("心之壁", 2.7), ("心之壁@2", 3.15), ("心之壁@9", 6.3)]:
            with self.subTest(wall=wall):
                layout = {2: wall, 8: "抱头蹲防", 12: "逃跑路线"}
                d = game(range(36), {k: [1, 25] for k in layout.values()})
                r = score(d, {0: 0}, layout, [])
                self.assertEqual(r["people"][0]["buffs"]["同接减伤"], expected)

    def test_table_cards(self):
        # C1 贴机体，D1 正邻，D2 斜邻，F1 仅同行。
        for code, others, stars in [
            ("逻辑防卫", {3: "钢铁意志", 9: "钢铁意志"}, [2, 2, 1]),
            ("锋利逻辑", {3: "意志轰炸", 9: "意志轰炸"}, [2, 2, 1]),
            ("大发明家@9", {3: "洞察要害", 5: "洞察要害"}, [16, 1, 1]),
            ("不内耗", {5: "钢铁意志", 9: "钢铁意志"}, [12, 3, 1]),
            ("闪闪发光", {3: "钢铁意志", 9: "钢铁意志", 5: "钢铁意志"}, [7, 7, 7, 1]),
            ("加厚钢板", {9: "钢铁意志"}, [19, 4]),
            ("加厚钢板", {3: "钢铁意志", 9: "钢铁意志"}, [17, 4, 4]),
            ("加厚钢板", {3: "钢铁意志", 8: "钢铁意志"}, [7, 4, 6]),
            ("上嘴脸", {3: "洞察要害", 5: "钢铁意志"}, [5, 5, 5]),
            ("上嘴脸", {3: "洞察要害", 4: "洞察要害", 5: "钢铁意志"}, [11, 11, 11, 11]),
            ("情绪雪崩", {5: "钢铁意志", 9: "钢铁意志"}, [7, 7, 1]),
        ]:
            with self.subTest(code=code, others=others):
                layout = {2: code, **others}
                d = game(range(36), {k: [3, VARIANTS[k]["cap"]] for k in layout.values()}, mode="star")
                d["people"][0].update(logic=450, will=600, sense=300)
                r = solve(d, ({0: 0}, layout, []))
                self.assertEqual([r["cards"][p]["star"] for p in layout], stars)
                self.assertLessEqual(r["total"], upper_stars(d))

    def test_table_cards_brute_force(self):
        for names in [
            ["闪闪发光@9", "加厚钢板", "不内耗", "逻辑防卫"],
            ["上嘴脸", "大发明家@8", "洞察要害", "情绪雪崩"],
        ]:
            self.check_brute_force({0, 1, 2, 6, 7, 8, 12, 13},
                                   {k: [1, VARIANTS[k]["cap"]] for k in names},
                                   logic=600, will=300, sense=450)

    def test_brute_force(self):
        cells = {0, 1, 2, 6, 7, 8, 12, 13}
        stock = {"限流": [1, 25], "贴贴": [1, 15], "鲸落": [1, 15], "精准格挡": [1, 20]}
        self.check_brute_force(cells, stock)

    def test_new_cards_brute_force(self):
        self.check_brute_force({0, 1, 2, 6, 7, 8, 12, 13},
                               {"战歌起": [1, 30], "高能时刻": [1, 25], "小巧思": [1, 25], "钢铁意志": [1, 15]},
                               logic=650, will=480, sense=450)

    def test_feedback_combo_brute_force(self):
        self.check_brute_force({0, 1, 2, 6, 7, 8, 12, 13},
                               {"受击反馈": [1, 30], "热血组合技": [1, 30], "意志轰炸": [1, 15], "钢铁意志": [1, 15]},
                               logic=600, will=400)

    def test_taokouzi_wang_brute_force(self):
        self.check_brute_force({0, 1, 2, 6, 7, 8, 12, 13},
                               {"讨口子王": [1, 25], "直觉闪身": [1, 15], "逻辑走位": [1, 15], "钢铁意志": [1, 15]},
                               sense=500)

    def check_brute_force(self, cells, stock, **stats):
        d = game(cells, stock)
        d["people"][0].update(stats)
        d["grid"] = "OOT" + d["grid"][3:]
        d["people"][0]["base"] = [10, 2, 0, 4]
        expected = {k: 0 for k in ["sum", "star", "min", "top3"]}
        candidates = []
        for pos, b in BLOCK.items():
            if not b <= cells:
                continue
            for length in range(5):
                for places in permutations(sorted(cells - b), length):
                    for cards in permutations(stock, length):
                        r = score(d, {0: pos}, dict(zip(places, cards)), [])
                        candidates.append(r["metrics"])
                        for k in expected:
                            expected[k] = max(expected[k], r["values"][k])
        maxima = {k: max(row[k] for row in candidates) for k in WEIGHTS}
        expected["mix"] = max(sum(rating(row, maxima).values()) for row in candidates) / 10000
        for mode in expected:
            d["mode"] = mode
            r = solve(d)
            self.assertTrue(r["optimal"])
            self.assertEqual(expected[mode], r["values"][mode])

    def test_ratios(self):
        self.assertEqual(WEIGHTS, dict(top3=45, min=10, attack=15, pressure=15, traits=15))
        limits = dict(top3=1000, min=100, attack=200000, pressure=1000000, traits=6)
        values = dict(top3=900, min=40, attack=100000, pressure=800000, traits=3)
        self.assertEqual(sum(rating(values, limits).values()), 715000)
        self.assertEqual(rating(values, dict(limits, traits=0))["traits"], 0)

    def test_min_scores(self):
        d = game([0, 1, 6, 7], {}, seconds=1)
        d["people"] = [
            dict(d["people"][0], base=[100, 100, 100, 20], attack=40),
            dict(d["people"][0], base=[50, 50, 50, 20], attack=80),
        ]
        # 第一台总分更高，攻击恰好 7.50 分。提高 0.01 分就只能选第二台。
        self.assertEqual(solve(dict(d, minScores={"attack": 7.5}))["people"][0]["index"], 0)
        floors = dict(top3=22.5, min=10, attack=7.51, pressure=15, traits=0)
        for calculate in (solve, solve_browser):
            r = calculate(dict(d, minScores=floors))
            self.assertEqual(r["people"][0]["index"], 1)
            self.assertEqual(r["parts"], dict(top3=22.5, min=10, attack=15, pressure=15, traits=0))
            with self.assertRaisesRegex(ValueError, "最低分"):
                calculate(dict(d, minScores=dict(floors, top3=22.51)))
        with self.assertRaisesRegex(ValueError, "最低分"):
            solve(dict(d, minScores={"traits": 0.01}))
        self.assertEqual(solve(dict(d, mode="sum", minScores={"traits": 15}))["values"]["sum"], 320)

    def test_invalid_min_scores(self):
        client = app.test_client()
        d = game([0, 1, 6, 7], {})
        for floors in ([], {"other": 1}, {"attack": True}, {"min": 10.01}, {"traits": -1}, {"top3": 1.001}):
            with self.subTest(floors=floors):
                response = client.post("/solve", json=dict(d, minScores=floors))
                self.assertEqual(response.status_code, 400)
                self.assertIn("最低分", response.json["error"])

    def test_skill(self):
        d = game([0, 1, 6, 7], {})
        d["people"][0].update(highest="格挡", base=[132, 132, 44, 80])
        for mode in ("mix", "star"):
            with self.assertRaisesRegex(ValueError, "技能"):
                solve(dict(d, mode=mode))
        d = game([0, 1, 2, 6, 7], {"钢铁意志": [1, 15], "痛击弱点": [1, 20]})
        d["people"][0].update(highest="格挡", base=[132, 132, 44, 80])
        self.assertEqual(solve(d)["cards"][2]["name"], "钢铁意志")

    def test_levels_and_traits(self):
        d = game([0, 1, 2, 6, 7, 8], {"限流": [1, 25], "限流@3": [1, 25]}, required=["限流"])
        d["grid"] = "OOTXXXOOT" + "X" * 27
        d["minScores"] = {"traits": 15}
        d["people"][0].update(logic=415, will=538, sense=159)
        r = solve(d)
        # 两张限流分别向本列两张卡加 3 星，特性分只算一次。
        self.assertEqual(r["total"], 19)
        self.assertEqual(r["logic"], 415)
        self.assertEqual(r["metrics"]["traits"], 1)
        self.assertEqual(r["people"][0]["attack"], 43.4)
        self.assertEqual(r["people"][0]["pressure"], 434.4)
        self.assertEqual(r["parts"]["traits"], 15)

    def test_center(self):
        layout = dict(
            C1="意志避险",
            D1="意志避险",
            C2="全面戒备",
            D2="全面戒备",
            A3="记仇",
            B3="痛击弱点",
            E3="意志轰炸",
            A4="限流",
            B4="摸头闪避",
            E4="洞察要害",
            B5="钢铁意志",
            C5="全防住了",
            D5="摸头闪避",
        )
        from rules import LABEL, open_cells

        cards = {LABEL.index(k): v for k, v in layout.items()}
        d = game(
            [],
            {k: [list(layout.values()).count(k), 15] for k in cards.values()},
            grid=BOXES["聚光灯++"]["pve"],
            budget=10,
            box="聚光灯++",
        )
        d["people"][0].update(logic=415, will=538, sense=159, highest="格挡", base=[128, 134, 44, 90])
        r = solve(d, ({0: 14}, cards, set(cards) - open_cells(d)))
        self.assertEqual(r["best"], [302, 395, 131, 264])
        self.assertEqual(r["total"], 87)
        self.assertEqual(
            r["metrics"], dict(top3=961, min=131, attack=221560, pressure=3097600, traits=5)
        )
        self.assertCountEqual(r["traits"], ["全面戒备", "全面戒备", "痛击弱点", "限流", "摸头闪避", "全防住了", "摸头闪避"])

    def test_party_averages(self):
        d = game(range(36), {}, count=2, box="村好剑")
        d["people"].append(dict(logic=150, sense=0, will=0, base=[1, 2, 3, 4], attack=60, pressure=800))
        r = solve(d, ({0: 0, 1: 3}, {}, []))
        self.assertEqual(r["logic"], 450)
        self.assertEqual(r["metrics"]["attack"], 56000)
        self.assertEqual(r["metrics"]["pressure"], 690000)

    def test_api(self):
        c = app.test_client()
        data = c.get("/data").json
        self.assertEqual(data["sample"]["seconds"], 15)
        self.assertEqual(len(data["cards"]), len(CARDS))
        self.assertEqual(len(data["variants"]), 9 * len(CARDS))
        with c.get("/icons") as icons:
            self.assertIsInstance(icons.json, dict)
            self.assertLessEqual(icons.json.keys(), data["cards"].keys())
        self.assertEqual(c.post("/solve", json={}).status_code, 400)
        d = game([0, 1, 6, 7], {})
        self.assertEqual(c.post("/solve", json=d).json["total"], 3)
        d["people"] *= 3
        d["count"] = 0
        d["people"][2] = dict(logic=0, will=0, sense=0, base=[7, 7, 7, 7])
        self.assertEqual(solve(d)["best"], [7] * 4)

    def test_card_data(self):
        data = app.test_client().get("/data").json
        cards = data["variants"]
        self.assertEqual(sum(len(v["bonuses"]) for v in cards.values()), 1206)
        self.assertEqual(sum(bool(c["trait"]) for c in data["cards"].values()), 46)
        for name in CARDS:
            self.assertEqual({v["level"] for v in cards.values() if v["name"] == name}, set(range(1, 10)))
        for card in cards.values():
            self.assertIn(f"入盘 +{card['level']}★", card["rule"])
            trait = data["cards"][card["name"]]["trait"]
            self.assertEqual(card["trait"], bool(trait))
            for label in ("攻击", "抗压"):
                self.assertIsInstance(card["bonuses"].get(label, 0), int)
            if trait is not None:
                self.assertTrue(trait["effect"])
                self.assertTrue({"normal", "win", "params"} <= trait.keys())
        self.assertFalse(cards["钢铁意志"]["trait"])
        self.assertEqual(cards["暴言@2"]["bonuses"], {"攻击": 43, "抗压": 43, "抗压穿透": 15})
        self.assertEqual(cards["心之壁@2"]["bonuses"]["同接减伤"], 13.5)
        self.assertEqual(cards["心之壁"]["bonuses"], {"抗压": 38, "攻击": 21, "同接减伤": 9})
        self.assertEqual(cards["中门对狙@2"]["bonuses"], {"攻击": 43, "抗压": 43, "抗压穿透": 15})
        self.assertEqual(cards["全防住了@2"]["bonuses"], {"抗压": 57, "攻击": 32})
        self.assertEqual(cards["逃跑路线@2"]["bonuses"]["同接减伤"], 13.5)
        self.assertEqual(cards["钢铁意志@9"]["bonuses"], {"抗压": 191})
        for code, value in [("限流", 20), ("限流@2", 30), ("限流@3", 40), ("限流@9", 99)]:
            self.assertEqual(cards[code]["bonuses"]["驻场加成"], value)


if __name__ == "__main__":
    unittest.main()
