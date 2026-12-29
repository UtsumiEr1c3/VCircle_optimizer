"""将公开的静态资源和浏览器求解所需的文件打包到 dist/site。"""

import base64
import hashlib
import json
import shutil
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

from rules import BOXES, CARDS, ROSTER, SAMPLE, VARIANTS, WEIGHTS

CP_VERSION, PY_VERSION = "2.2.2", "314.0.8"
RUNTIME_ZIP = Path(f"dist/VCircle-runtime-{PY_VERSION}-{CP_VERSION}.zip")


def npm_archive(name, version, expected):
    archive = Path(f"dist/{name}-{version}.tgz")
    if not archive.exists():
        with urlopen(f"https://registry.npmjs.org/{name}/-/{archive.name}", timeout=90) as response:
            data = response.read()
    else:
        data = archive.read_bytes()
    if hashlib.sha512(data).digest() != base64.b64decode(expected):
        raise ValueError(f"{name} checksum mismatch")
    if not archive.exists():
        archive.write_bytes(data)
    return tarfile.open(archive)


def build():
    site = Path("dist/site")
    runtime = site / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    (site / "static").mkdir(exist_ok=True)
    for name in ("rules.py", "placement_search.py", "solver.py", "shop.py", "cp_model_wasm.py", "cards.json", "units.json", "LICENSE"):
        shutil.copyfile(name, site / name)
    for name in ("style.css", "ui.js", "shop.js", "scan.js", "import.js"):
        shutil.copyfile(Path("static") / name, site / "static" / name)
    data = dict(boxes=BOXES, cards=CARDS, variants=VARIANTS, weights=WEIGHTS, sample=SAMPLE, **ROSTER)
    (site / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    html = Path("static/index.html").read_text(encoding="utf-8")
    html = html.replace('<script src="static/ui.js">', '<script src="static/pages.js"></script>\n<script src="static/ui.js">')
    html = html.replace('<div id="report">', '''<div id="offline">
<input id="runtimeZip" type="file" accept=".zip,application/zip,application/x-zip-compressed" hidden>
<button type="button" id="importRuntime" disabled>导入离线依赖包</button>
<span id="runtimeNote" role="status">下载慢？直接选择网盘里的依赖 ZIP，无需解压。</span>
</div>
<p>浏览器本地求解，CP-SAT 不可用时自动切换为试摆。
<a href="https://github.com/UtsumiEr1c3/VCircle_optimizer">下载本机版</a></p>
<div id="report">''')
    (site / "index.html").write_text(html, encoding="utf-8")

    # 运行库随站点部署，玩家无需访问其他 CDN。
    assets = []
    with npm_archive("cp-sat-wasm", CP_VERSION,
                     "Cvlp/iWbxbDCESJKkwwBY3+ABeeO/t7xqu6dug46RMdaKeAP+ePpYFFkMwMpisEfPHsRqTut4mQmgq6hotWFBQ==") as package:
        # 保留 ESM 的相对路径。浏览器按 JSPI 支持情况只加载一种运行库。
        root = runtime / "ortools"
        prefix = "package/build/javascript/"
        for member in package:
            if not member.name.startswith(prefix):
                continue
            path = Path(member.name[len(prefix):])
            if (member.isfile() and not path.is_absolute() and ".." not in path.parts
                    and path.parts[0] in ("browser", "wasm") and path.suffix in (".js", ".wasm")):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(package.extractfile(member).read())
                assets.append(root / path)
        (root / "LICENSE").write_bytes(package.extractfile("package/LICENSE").read())

    with npm_archive("pyodide", PY_VERSION,
                     "74Wq1kXOC+CCEzAfxuRAO701nAcCMLjf8NrwvWpu8S41dVMXwXmLQ05dYB+F4e46AdnGo0oq7YHSVUpHsoarLQ==") as package:
        for name in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "pyodide-lock.json"):
            (runtime / name).write_bytes(package.extractfile("package/" + name).read())
            assets.append(runtime / name)
        # 避开下载管理器对 .zip 的接管，也省去标准库转 Base64 的开销。
        (runtime / "stdlib.bin").write_bytes(package.extractfile("package/python_stdlib.zip").read())
        assets.append(runtime / "stdlib.bin")

    # 依赖包放在站点目录之外。固定条目时间，避免重复构建时仅因时间戳产生差异。
    with zipfile.ZipFile(RUNTIME_ZIP, "w") as package:
        for path in [*assets, root / "LICENSE"]:
            entry = zipfile.ZipInfo(path.relative_to(site).as_posix())
            package.writestr(entry, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        package.writestr(zipfile.ZipInfo("runtime/SOURCES.txt"), (
            f"Pyodide {PY_VERSION} (MPL-2.0) https://github.com/pyodide/pyodide/tree/{PY_VERSION}\n"
            "https://www.mozilla.org/MPL/2.0/\n"
            f"cp-sat-wasm {CP_VERSION} (Apache-2.0) https://github.com/Axelwickm/or-tools-wasm\n"
        ), compress_type=zipfile.ZIP_DEFLATED)

    # 在线下载与离线导入使用同一份原始大小和哈希清单。
    manifest = {p.relative_to(runtime).as_posix(): [p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()]
                for p in assets}
    shared = f"const runtimeFiles={json.dumps(manifest)}\n" + Path("static/runtime.js").read_text(encoding="utf-8")
    for name in ("pages.js", "worker.js", "isolation.js"):
        target = site / name if name == "isolation.js" else site / "static" / name
        target.write_text(shared + "\n" + (Path("static") / name).read_text(encoding="utf-8"), encoding="utf-8")


if __name__ == "__main__":
    build()
