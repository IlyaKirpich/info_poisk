import argparse
import os
import subprocess

from fastapi import FastAPI, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import uvicorn

app = FastAPI(title="Web Search Engine")

BASE_DIR = os.path.dirname(__file__)
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")

# Создаем директории если их нет
os.makedirs(TEMPLATES_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

templates = Jinja2Templates(directory=TEMPLATES_DIR)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

INDEX_PATH = ""
SEARCH_BIN = ""


def run_search(query, limit=50, offset=0):
    proc = subprocess.run(
        [SEARCH_BIN, INDEX_PATH, "--limit", str(limit), "--offset", str(offset)],
        input=query + "\n",
        capture_output=True,
        text=True,
        timeout=30,
    )
    lines = proc.stdout.strip().split("\n")
    results = []
    total = 0

    for line in lines:
        if line.startswith("RESULTS:"):
            parts = line.split()
            if len(parts) >= 2:
                total = int(parts[1])
        elif line.startswith("QUERY:") or line == "":
            continue
        elif "\t" in line:
            parts = line.split("\t", 1)
            title = parts[0] if parts[0] else "(untitled)"
            url = parts[1] if len(parts) > 1 else ""
            results.append({"title": title, "url": url})

    return results, total


@app.get("/", response_class=HTMLResponse)
async def home_page(request: Request):
    return templates.TemplateResponse("base.html", {
        "request": request,
        "show_search": True
    })


@app.get("/search", response_class=HTMLResponse)
async def results_page(
    request: Request,
    q: str = Query(""),
    p: int = Query(1, ge=1, alias="page"),
):
    per_page = 50
    
    if not q.strip():
        return templates.TemplateResponse("base.html", {
            "request": request,
            "show_search": True
        })

    offset = (p - 1) * per_page
    results, total = run_search(q, limit=per_page, offset=offset)

    total_pages = (total + per_page - 1) // per_page
    has_next = p < total_pages
    has_prev = p > 1

    return templates.TemplateResponse("results.html", {
        "request": request,
        "query": q,
        "results": results,
        "total": total,
        "current_page": p,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    })


def main():
    global INDEX_PATH, SEARCH_BIN

    parser = argparse.ArgumentParser(description="Web Search Interface")
    parser.add_argument("--index", required=True, help="Path to .sidx index file")
    parser.add_argument("--port", type=int, default=8080, help="Server port")
    parser.add_argument("--host", default="127.0.0.1", help="Server host")
    parser.add_argument("--search-bin", default="./cpp/search", help="Path to search binary")
    args = parser.parse_args()

    INDEX_PATH = os.path.abspath(args.index)
    SEARCH_BIN = os.path.abspath(args.search_bin)

    if not os.path.exists(INDEX_PATH):
        print(f"Error: Index not found - {INDEX_PATH}")
        return 1
    if not os.path.exists(SEARCH_BIN):
        print(f"Error: Search binary not found - {SEARCH_BIN}")
        return 1

    url = f"http://{args.host}:{args.port}"
    print(f"\n🚀 Server starting at {url}")
    print(f"📁 Index: {INDEX_PATH}")
    print(f"⚙️  Binary: {SEARCH_BIN}")
    print("Press Ctrl+C to stop\n")
    
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    exit(main())