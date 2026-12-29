"""在真实静态站对照 Flask 与浏览器。先运行 python build_pages.py。"""

import argparse
import http.server
import json
import threading
import zipfile
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from app import app
from build_pages import RUNTIME_ZIP
from rules import CARDS, SAMPLE, WEIGHTS, rating, score
from test_optimizer import game


def cases():
    # 与 test_brute_force 的穷举输入相同。
    small = game([0, 1, 2, 6, 7, 8, 12, 13],
                 {"限流": [1, 25], "贴贴": [1, 15], "鲸落": [1, 15], "精准格挡": [1, 20]})
    small["grid"] = "OOT" + small["grid"][3:]
    small["people"][0]["base"] = [10, 2, 0, 4]
    for mode in ("sum", "star", "min", "top3", "mix"):
        yield mode, dict(small, mode=mode)
    yield "path", game([], {"摸头闪避": [1, 20]}, required=["摸头闪避"],
                       grid="OOLSXX" + "OOLXXX" + "X" * 24, budget=3)
    team = game([0, 1, 2, 3, 4, 6, 7, 9, 10, 24, 25, 30, 31],
                {"洞察要害": [1, 25]}, count=3, box="三角进攻", mode="star")
    team["people"] *= 3
    yield "team", team
    person = dict(SAMPLE["people"][0], will=900)
    yield "duties", game([0, 1, 3, 4, 6, 7, 9, 10, 30, 35], {"钢铁意志@9": [2, 7]}, count=2,
                         people=[dict(person, vTypeId=90006001, styleId=2),
                                 dict(person, vTypeId=90003001, styleId=2)])
    yield "passives", game([0, 1, 2, 3, 4, 6, 7, 9, 10], {"直觉闪身": [1, 15]}, count=2,
                           opening=True, people=[dict(person, vTypeId=90009001, styleId=1, base=[0, 10, 0, 888]),
                                                  dict(person, vTypeId=90003001, styleId=1)])
    yield "preference", game([0, 1, 4, 5, 6, 7, 10, 11, 12, 17], {"意志轰炸": [1, 15], "洞察要害": [1, 15]},
                             count=2, people=[dict(person, vTypeId=90003001, styleId=2),
                                              dict(person, vTypeId=90010001, styleId=1)])
    yield "breakthrough", game([0, 1, 6, 7, 2, 8, 14, 20, 35],
                              {"战歌起": [4, 24], "钢铁意志": [1, 15]}, box="合锋破阵")
    floors = game([0, 1, 6, 7], {}, minScores={"attack": 7.51})
    person = floors["people"][0]
    floors["people"] = [dict(person, base=[100, 100, 100, 20]), dict(person, base=[50, 50, 50, 20], attack=80)]
    yield "floors", floors
    yield "cards", game([0, 1, 2, 6, 7], {k: [1, 25] for k in CARDS}, mode="star")
    yield "levels", dict(small, mode="mix", required=["加厚钢板"],
                         stock={"加厚钢板@9": [1, 30], "心之壁@2": [1, 25],
                                "闪闪发光@7": [1, 30], "情绪雪崩@4": [1, 30]})
    yield "upper", dict(SAMPLE, mode="sum", stock=dict(sorted(SAMPLE["stock"].items())))
    yield "demo-sum", dict(SAMPLE, mode="sum", seconds=12)
    yield "demo", SAMPLE


class StaticSite(http.server.SimpleHTTPRequestHandler):
    # 与 github.io 一样部署在子目录，服务端不设置任何隔离头。
    def translate_path(self, path):
        return super().translate_path(path.removeprefix("/VCircle_optimizer"))

    def do_GET(self):
        if self.server.blocked is not None and "/runtime/" in self.path:
            self.server.blocked.append(self.path)
            self.send_error(404)
            return
        super().do_GET()

    def log_message(self, *args):
        pass


@contextmanager
def site(url, blocked=None):
    if url:
        yield url.rstrip("/") + "/"
        return
    assert Path("dist/site/index.html").exists(), "请先运行 python build_pages.py"
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0),
            lambda *args: StaticSite(*args, directory="dist/site")) as server:
        server.blocked = blocked
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/VCircle_optimizer/"
        finally:
            server.shutdown()


def verify(d, r):
    assert "error" not in r, r.get("error")
    units = {u["index"]: u["pos"] for u in r["people"]}
    cards = {int(p): c["code"] for p, c in r["cards"].items()}
    check = score(d, units, cards, r["unlock"])
    for k in ("metrics", "total", "people", "best", "bonus", "unlock"):
        assert r[k] == check[k], (k, r[k], check[k])
    assert {int(p): c for p, c in r["cards"].items()} == check["cards"]
    if d["mode"] == "mix":
        parts = rating(check["metrics"], r["reference"])
        assert r["parts"] == {k: v / 10000 for k, v in parts.items()}
        assert all(r["parts"][k] >= v for k, v in d.get("minScores", {}).items())
        check["values"]["mix"] = sum(parts.values()) / 10000
    assert r["values"] == check["values"]


def log(label, name, d, r):
    verify(d, r)
    t = r["timing"]
    print(label, name, t["workers"], t["calls"], t["seed_ms"], t["model_ms"], t["solve_ms"],
          t["call_ms"], r["elapsed"], r["values"][d["mode"]], r["total"], r["optimal"], flush=True)


def open_page(browser, url, isolated):
    page = browser.new_page(service_workers="allow" if isolated else "block")
    page.on("pageerror", lambda error: print("JS error:", error))
    page.goto(url, wait_until="commit")
    if isolated:
        page.wait_for_function("self.crossOriginIsolated && !!document.querySelector('#solve')", timeout=15000)
    page.wait_for_function("!document.body.inert && !!document.querySelector('#solve')?.onclick")
    assert page.evaluate("crossOriginIsolated") == isolated
    return page


def query(page, d):
    return page.evaluate("""async d=>{
      const attempts=[]
      const result=await window.solveInBrowser(d,p=>{if(p.threads!=null)attempts.push(p.threads)})
      return {...result,attempts}
    }""", d)


def check_downloads(browser, url, d):
    # 缩短本地测试的无进展超时，分别挂起基础库和求解器。
    page = open_page(browser, url, False)
    pending = []

    def short_timeout(route):
        response = route.fetch()
        route.fulfill(response=response, body=response.text().replace("controller.abort(),45000", "controller.abort(),2000"))

    page.context.route("**/static/worker.js", short_timeout)
    page.context.route("**/stdlib.bin", lambda route: pending.append(route), times=1)
    page.click("#solve")
    page.wait_for_selector("#status progress", timeout=5000)
    page.wait_for_function("!document.querySelector('#solve').disabled", timeout=10000)
    assert "基础库加载超时" in page.inner_text("#status")
    pending.pop().abort()
    page.context.route("**/cp_sat_runtime*.wasm", lambda route: pending.append(route), times=1)
    result = query(page, d)
    assert result["attempts"] == [1, 0] and result["fallback"]
    pending.pop().abort()
    verify(d, result)
    page.close()

    # 刷新后禁止再次联网取大文件，检查缓存命中和重新启动后的计算结果。
    page = open_page(browser, url, True)
    verify(d, query(page, d))
    page.reload()
    page.wait_for_function("!!document.querySelector('#solve')?.onclick")
    page.context.route("**/runtime/**", lambda route: route.abort())
    result = page.evaluate("""async d=>{
      const cached=[]
      const r=await solveInBrowser(d,p=>{if(p.cached)cached.push(p.label)})
      return {...r,cached}
    }""", d)
    assert result["cached"] == ["Python 基础库", "CP-SAT 求解器"]
    verify(d, result)
    page.close()


def check_offline_import(browser, d):
    # 在服务端拒绝运行库请求，覆盖 Service Worker 发起的脚本下载。
    blocked = []
    with site(None, blocked) as url, TemporaryDirectory() as tmp:
        page = open_page(browser, url, True)
        page.set_viewport_size({"width": 375, "height": 812})

        def select_zip(path):
            with page.expect_file_chooser() as chooser:
                page.click("#importRuntime")
            chooser.value.set_files(path)
            page.wait_for_function("!document.querySelector('#importRuntime').disabled")
            assert page.is_enabled("#solve")
            return page.inner_text("#runtimeNote")

        bad = Path(tmp) / "bad.zip"
        bad.write_bytes(b"invalid")
        assert "不完整" in select_zip(bad)
        assert "已就绪" in select_zip(RUNTIME_ZIP)
        verify(d, query(page, d))
        # 篡改内容但保持解压长度一致，确保未通过哈希校验的脚本不会覆盖缓存。
        with zipfile.ZipFile(RUNTIME_ZIP) as source, zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as target:
            for name in source.namelist():
                content = source.read(name)
                if name == "runtime/pyodide.mjs":
                    content = bytes(len(content))
                target.writestr(name, content)
        assert "校验失败" in select_zip(bad)
        page.reload()
        page.wait_for_function("document.querySelector('#runtimeNote')?.innerText.includes('已就绪')")
        result = query(page, d)
        verify(d, result)
        assert result["timing"]["workers"] > 1 and not blocked, blocked
        page.close()


def compare(url, channel):
    inputs = dict(cases())
    rows = {}
    print("backend case threads calls seed_ms model_ms solve_ms call_ms elapsed_s value stars optimal")
    client = app.test_client()
    for name, d in inputs.items():
        # 保留原始库存顺序，与页面输入一致。
        r = client.post("/solve", data=json.dumps(d), content_type="application/json").get_json()
        log("native", name, d, r)
        rows[name] = [r]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=channel)
        for isolated in (True, False):
            page = open_page(browser, url, isolated)
            page.select_option(".character", "90003001")
            page.select_option(".style", "1")
            assert page.locator(".tiers .unlocked").count() == 1
            page.locator(".person input").nth(1).fill("900")
            assert page.locator(".tiers .unlocked").count() == 2
            page.click(".initial summary")
            page.select_option(".initial select", label="5 级")
            page.click(".initial button")
            assert page.locator(".person input").evaluate_all("inputs=>inputs.map(i=>+i.value)") == [
                43, 61, 131, 37, 21, 27, 25, 28, 285]
            page.select_option(".character", "90009001")
            page.select_option(".style", "2")
            dodge = page.locator(".person input").nth(6)
            assert dodge.is_disabled() and dodge.input_value() == "0"
            page.select_option(".character", "90003001")
            assert dodge.is_enabled() and dodge.input_value() == "25"
            page.once("dialog", lambda dialog: dialog.accept())
            page.click("#demo")
            page.select_option("#choose", "心之壁")
            page.locator("details:has(#cardInfo) summary").click()
            page.select_option("#previewLevel", "2")
            page.fill("#previewLogic", "235")
            assert "1.35%" in page.inner_text("#cardInfo")
            assert "155.2%" in page.inner_text("#traitInfo")
            page.click("#add")
            level = page.locator('select[aria-label="调整一张心之壁的等级"]')
            assert level.input_value() == "心之壁"
            level.select_option("心之壁@9")
            assert level.input_value() == "心之壁@9"
            assert page.input_value("#cap") == "25"
            shelf = game([0, 1, 2, 6, 7], {}, seconds=1,
                         shop=dict(pt=60, offers=[dict(name="钢铁意志", price=60)]))
            base, bought = query(page, shelf)["plans"]
            assert base["buy"] == [] and bought["buy"] == [0] and bought["cost"] == 60
            assert base["reference"] == bought["reference"]
            verify(shelf, base)
            verify(dict(shelf, stock={"钢铁意志": [1, 15]}), bought)
            for name, d in inputs.items():
                r = query(page, d)
                log("browser", name, d, r)
                threads = r["timing"]["workers"]
                assert r["attempts"] == [threads] and (threads > 1 if isolated else threads == 1)
                if name in ("upper", "demo-sum"):
                    # 同一局的两种库存顺序都应在试摆阶段达到上界。
                    assert r["timing"]["calls"] == 0 and r["bound"] == 456
                else:
                    assert r["timing"]["calls"] == (6 if d["mode"] == "mix" else 1)
                native = rows[name][0]
                if name != "demo" or (r["optimal"] and native["optimal"]):
                    assert r["optimal"] and native["optimal"], name
                    assert r.get("reference") == native.get("reference"), name
                    assert r.get("bound") == native.get("bound"), name
                    for key in (d["mode"], "star"):
                        assert r["values"][key] == native["values"][key], name
                    assert len(r["unlock"]) == len(native["unlock"]), name
                rows[name].append(r)
            star = rows["star"][-1]
            hint = dict(units=[[u["index"], u["pos"]] for u in star["people"]],
                        cards=[[int(p), c["code"]] for p, c in star["cards"].items()], unlock=star["unlock"])
            hinted = query(page, dict(inputs["star"], starHint=hint))
            verify(inputs["star"], hinted)
            assert hinted["optimal"] and hinted["total"] == star["total"]
            impossible = dict(inputs["floors"], minScores={"traits": 0.01})
            assert "最低分" in query(page, impossible)["error"]
            assert "输入" in query(page, dict(SAMPLE, seconds=0))["error"]
            if isolated:
                page.locator("#solve").click()
                page.wait_for_function("!document.querySelector('#solve').disabled")
                assert "CP-SAT" in page.locator("#status").inner_text()
                assert page.locator("#report").inner_text()
            page.close()

        # 适配层不经 Service Worker 缓存，模拟它首次加载失败后重试单线程。
        page = open_page(browser, url, True)
        page.context.route("**/cp_model_wasm.py", lambda route: route.abort(), times=1)
        r = query(page, inputs["star"])
        verify(inputs["star"], r)
        assert len(r["attempts"]) == 2 and r["attempts"][0] > 1 and r["attempts"][1] == 1, r["attempts"]
        assert r["timing"]["workers"] == 1 and r["optimal"]
        page.close()

        # 强制 CP-SAT 加载失败，Pyodide 和启发式搜索仍可用。
        page = open_page(browser, url, False)
        page.route("**/ortools/browser/cp-sat.js", lambda route: route.abort())
        d = dict(inputs["star"], seconds=1)
        r = query(page, d)
        verify(d, r)
        assert r["attempts"] == [1, 0] and r["fallback"] and not r["optimal"]
        page.close()
        if url.startswith("http://127.0.0.1:"):
            check_downloads(browser, url, d)
            check_offline_import(browser, d)
        browser.close()

    reference = {k: max(r["reference"][k] for r in rows["demo"]) for k in WEIGHTS}
    print("demo common reference", reference)
    print("demo comparable scores (native / multi / single)",
          [sum(rating(r["metrics"], reference).values()) / 10000 for r in rows["demo"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="已部署本分支的静态站根地址，默认本地 dist/site")
    parser.add_argument("--channel", default="chrome", help="chrome 或 chromium")
    args = parser.parse_args()
    with site(args.url) as url:
        compare(url, args.channel)
