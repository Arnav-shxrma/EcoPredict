"""Build the GitHub Pages site: the same backend, run in the visitor's browser with Pyodide.

Usage: python build_pages.py <output folder>
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))

SHIM = r'''<script src="https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.js"></script>
<script>
(() => {
  const realFetch = window.fetch.bind(window);
  const note = document.createElement("div");
  note.setAttribute("role", "status");
  note.style.cssText = "position:fixed;left:12px;bottom:12px;z-index:9999;background:#064e3b;color:#fff;padding:10px 14px;border-radius:10px;font:600 13px sans-serif;max-width:80vw";
  note.textContent = "Loading the Python models in your browser. The first visit can take up to a minute.";
  document.body.appendChild(note);
  const ready = (async () => {
    const py = await loadPyodide();
    await py.loadPackage(["numpy", "scikit-learn", "statsmodels", "pydantic", "micropip"]);
    await py.runPythonAsync('import micropip\nawait micropip.install("fastapi==0.110.0")');
    py.unpackArchive(await (await realFetch("app.zip")).arrayBuffer(), "zip", { extractDir: "/site" });
    await py.runPythonAsync(`
import sys
sys.path.insert(0, "/site/backend")
import starlette.concurrency, fastapi.routing, fastapi.dependencies.utils

async def inline(func, *args, **kwargs):  # browsers have no threads
    return func(*args, **kwargs)

for module in (starlette.concurrency, fastapi.routing, fastapi.dependencies.utils):
    module.run_in_threadpool = inline

from app.main import app

async def call(method, path, query, body):
    sent, status = [], []

    async def receive():
        return {"type": "http.request", "body": body.encode(), "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            status.append(message["status"])
        else:
            sent.append(message.get("body", b""))

    await app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
               "scheme": "https", "path": path, "raw_path": path.encode(), "root_path": "",
               "query_string": query.encode(), "headers": [(b"content-type", b"application/json")],
               "client": ("browser", 0), "server": ("browser", 443)}, receive, send)
    return [status[0], b"".join(sent).decode()]
`);
    note.remove();
    return py.globals.get("call");
  })();
  ready.catch(error => { console.error(error); note.textContent = "Could not load the models. Check your connection and reload."; });
  window.fetch = async (url, options = {}) => {
    const target = new URL(url, location.href);
    const at = target.pathname.indexOf("/api/");
    if (at < 0) return realFetch(url, options);
    const call = await ready;
    const result = await call(options.method || "GET", decodeURIComponent(target.pathname.slice(at)), target.search.slice(1), options.body || "");
    const [status, text] = result.toJs();
    result.destroy();
    return new Response(text, { status, headers: { "Content-Type": "application/json" } });
  };
})();
</script>
'''
MARKER = "  <!-- APPLICATION:"


def build(out):
    with open(os.path.join(ROOT, "frontend/public/index.html"), encoding="utf-8") as handle:
        page = handle.read()
    assert page.count(MARKER) == 1
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as handle:
        handle.write(page.replace(MARKER, SHIM + MARKER))
    with zipfile.ZipFile(os.path.join(out, "app.zip"), "w", zipfile.ZIP_DEFLATED) as archive:
        for top in ("backend/app", "datasets/processed", "datasets/verified", "datasets/metadata"):
            for folder, _, files in os.walk(os.path.join(ROOT, top)):
                for name in files:
                    if name.endswith((".py", ".csv", ".json")):
                        path = os.path.join(folder, name)
                        archive.write(path, os.path.relpath(path, ROOT))
    open(os.path.join(out, ".nojekyll"), "w").close()


if __name__ == "__main__":
    build(sys.argv[1])
