"""Refresh just the public project list. Add the profile-hide topic to opt out."""
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

OWNER = "JiangZhiliang-ai"
ROOT = Path(__file__).resolve().parents[1]
SITE = "https://jiangzhiliang-ai.github.io"
GITHUB = f"https://github.com/{OWNER}"
EXCLUDE = {OWNER.lower(), OWNER.lower()+".github.io", ".github"}
START, END = "<!-- projects:start -->", "<!-- projects:end -->"
# Handwritten examples have priority over repository descriptions.
EXAMPLES = {
    "AgentNotch": (
        "AgentNotch",
        "几个 AI 同时跑，抬头看 Mac 刘海就知道谁在等你确认。展开工作台，找回截图、复制常用指令。",
        f"[试试刘海提醒，展开工作台]({SITE}/scenes/desk.html)",
    ),
    "PlaySpell": (
        "PlaySpell 游诀",
        "说出想玩的游戏，试玩一局，再用对话改玩法。",
        f"[看 8 款游戏实机画面]({GITHUB}/PlaySpell/blob/main/docs/GALLERY.md)",
    ),
    "product-image-agent": (
        "商品图 Agent",
        "给商品照换背景时，AI 在相机上多写了一行字。",
        f"[拖动对比两张图]({SITE}/scenes/camera.html)　[商品图核对清单]({GITHUB}/{OWNER}/blob/main/camera-check.md)",
    ),
}


def pages(endpoint):
    output = subprocess.check_output(["gh", "api", "--paginate", "--slurp", endpoint+"?per_page=100"])
    return [item for page in json.loads(output) for item in page]


def visible(repo):
    return (repo["name"].lower() not in EXCLUDE and repo["size"] > 0
            and repo["visibility"] == "public" and not repo["fork"]
            and not repo["archived"] and not repo["disabled"]
            and "profile-hide" not in repo.get("topics", []))


def plain(value, limit):
    value = " ".join(value.split())
    if len(value) > limit:
        value = value[:limit-1]+"…"
    return re.sub(r'([\\`*_{}\[\]()<>!#|~&@])', r'\\\1', value)


def recent(repos, releases):
    rows = []
    for repo in repos:
        if not visible(repo):
            continue
        name = repo["name"]
        if not re.fullmatch(r"[a-zA-Z0-9._-]+", name):
            raise ValueError("Unexpected repository name")
        stable = [r for r in releases(name) if r["published_at"] and not r["prerelease"] and not r["draft"]]
        release = max(stable, key=lambda r: r["published_at"], default=None)
        date = release["published_at"] if release else repo["created_at"]
        rows.append((date, name, repo, release))
    return sorted(rows, key=lambda row: row[:2], reverse=True)[:3]


def render(rows):
    blocks = ["## 近期作品"]
    for date, name, repo, release in rows:
        local = datetime.fromisoformat(date.replace("Z","+00:00")).astimezone(timezone(timedelta(hours=8)))
        title, description, more = EXAMPLES.get(name, (plain(name, 60), plain(repo.get("description") or "", 80), ""))
        url = f"{GITHUB}/{name}"
        meta = f"{local:%Y.%m.%d}"
        if release:
            meta += "　"+plain(release["tag_name"], 24)
        else:
            meta += "　源码"
        line = f"**{title}**　<sub>{meta}</sub>"
        if description:
            line += "<br>"+description
        line += "<br>"+"　".join(filter(None, (more, f"[项目仓库]({url})")))
        blocks.append(line)
    return "\n\n".join(blocks)


def update(text, rows):
    if not rows or text.count(START) != 1 or text.count(END) != 1 or text.index(START) >= text.index(END):
        raise ValueError("Missing projects or README markers")
    return text.split(START)[0]+START+"\n"+render(rows)+"\n"+END+text.split(END)[1]


if __name__ == "__main__":
    repos = pages(f"users/{OWNER}/repos")
    rows = recent(repos, lambda name: pages(f"repos/{OWNER}/{name}/releases"))
    path = ROOT / "README.md"
    before = path.read_text(encoding="utf-8")
    after = update(before, rows)
    if after != before:
        path.write_text(after, encoding="utf-8")
    print(" · ".join(row[1] for row in rows))
