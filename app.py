"""仅在本机运行，局面保存在浏览器。"""

import logging
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen

from flask import Flask, jsonify, request, send_file
from rules import BOXES, CARDS, ROSTER, VARIANTS, WEIGHTS, SAMPLE, OBSERVED, box_bonus
from solver import solve
from shop import recommend_shop

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 65536
app.json.ensure_ascii = False
lock = threading.Lock()


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/data")
def data():
    return jsonify(
        boxes=BOXES,
        **ROSTER,
        cards=CARDS,
        variants=VARIANTS,
        weights=WEIGHTS,
        sample=SAMPLE,
        observed=OBSERVED,
        bonus=box_bonus("聚光灯++", sum(OBSERVED.values()) + 3, 1),
    )


@app.get("/icons")
def icons():
    path = Path(__file__).with_name("local") / "icons.json"
    return send_file(path) if path.is_file() else jsonify({})


@app.post("/solve")
def optimize():
    if not request.is_json:
        return jsonify(error="请使用 JSON 输入"), 400
    if not lock.acquire(blocking=False):
        return jsonify(error="上次搜索仍在进行，请稍候"), 409
    try:
        d = request.get_json()
        return jsonify(recommend_shop(d) if isinstance(d, dict) and "shop" in d else solve(d))
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        msg = (
            str(exc)
            if isinstance(exc, ValueError) and not str(exc).isascii()
            else "输入无效，请检查机体、卡牌和格子"
        )
        return jsonify(error=msg), 400
    except Exception:
        app.logger.exception("Solver failure")
        return jsonify(error="求解结果未通过校验，请查看终端"), 500
    finally:
        lock.release()


if __name__ == "__main__":
    from werkzeug.serving import is_running_from_reloader, run_simple

    logging.basicConfig(level=logging.INFO)
    url = "http://127.0.0.1:5186/"

    def page_ready():
        try:
            with urlopen(url, timeout=1) as page:
                return "心得卡配装".encode() in page.read(1024)
        except OSError:
            return False

    def open_when_ready():
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            time.sleep(0.2)
            if page_ready():
                webbrowser.open(url)
                return
        logging.warning("启动较慢，请稍后手动打开 %s", url)

    if "--no-browser" not in sys.argv and not is_running_from_reloader():
        if page_ready():
            webbrowser.open(url)
            sys.exit(0)
        threading.Thread(target=open_when_ready, daemon=True).start()
    # 静态文件会即时更新，服务也要同步重载 Python 规则和数据表。
    run_simple(
        "127.0.0.1", 5186, app, threaded=True, use_reloader=True,
        extra_files=[str(Path(__file__).with_name(name)) for name in ("cards.json", "units.json")],
    )
