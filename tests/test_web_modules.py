import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_browser_loads_every_package_module():
    js = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    listed = set(re.search(r"const MODULES = \[(.*?)\];", js, re.S).group(1).replace('"', "").replace("\n", "").replace(" ", "").split(","))
    pkg = os.path.join(ROOT, "futbol_lab")
    files = {f[:-3] for f in os.listdir(pkg) if f.endswith(".py") and f != "__main__.py"}
    files |= {"sources/" + f[:-3] for f in os.listdir(os.path.join(pkg, "sources")) if f.endswith(".py")}
    assert files <= listed, f"Tarayıcı listesinde eksik modül: {sorted(files - listed)}"
