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
        "AgentNotch｜Mac 上的 AI 多任务工作台",
        "同时用 Claude 和 Codex，怎么知道谁在等你？选中**「仅需处理时弹窗」**，Codex 做完的清单留在收件箱，Claude 等你确认时，Mac 刘海就会提醒你。展开工作台，还能查看各平台剩余额度、找回截图和复制常用指令。",
        "agentnotch.png", "Claude 等待确认、Codex 已完成，以及工作台里的额度和待办（示例数据）",
        f"{SITE}/scenes/desk.html", "切换提醒模式，体验工作台", "",
    ),
    "PlaySpell": (
        "PlaySpell 游诀｜AI 游戏创作工具",
        "用一句话描述想玩的游戏，AI 在 Mac 上生成能直接试玩的版本。玩过一局，还能**用对话修改玩法和场景**。比如断桥总是跳不过去，就告诉游诀「桥别改，让我在空中冲刺一次」。",
        "playspell.png", "游诀的对话与试玩界面，以及《雨后邮差》和《星轨闪击》的实机画面",
        f"{SITE}/scenes/playspell.html", "看 53 秒实机演示",
        f"[浏览 8 款游戏]({GITHUB}/PlaySpell/blob/main/docs/GALLERY.md)",
    ),
    "product-image-agent": (
        "商品图 Agent｜AI 电商商品图生成工具",
        "商家上传一张商品照，选好场景、画幅和数量，就能**批量生成商品场景图**。工具通过 Dify 生成图片，自动去重后供你预览和下载。下面这台相机从白底换到了咖啡馆，拖动对比就能检查机身细节。",
        "camera.jpg", "左侧是白底相机原图，右侧是 AI 生成的咖啡馆手持场景",
        f"{SITE}/scenes/camera.html", "拖动对比原图与成图",
        f"[商品图核对清单]({GITHUB}/{OWNER}/blob/main/camera-check.md)",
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
    ordered = sorted(rows, key=lambda row: row[:2], reverse=True)
    # Keep illustrated projects visible even after a new release enters the top three.
    return [row for i, row in enumerate(ordered) if i < 3 or row[1] in EXAMPLES]


def render(rows):
    blocks = ["## 近期作品"]
    others = []
    for date, name, repo, release in rows:
        local = datetime.fromisoformat(date.replace("Z","+00:00")).astimezone(timezone(timedelta(hours=8)))
        example = EXAMPLES.get(name)
        url = f"{GITHUB}/{name}"
        meta = f"{local:%Y.%m.%d}"
        if release:
            meta += "　"+plain(release["tag_name"], 24)
        else:
            meta += "　源码"
        if example:
            title, description, image, alt, demo, label, extra = example
            links = [f"**[{label}]({demo})**", extra]
            preview = f'<a href="{demo}"><img src="./{image}" width="100%" alt="{alt}"></a>'
        else:
            title, description = plain(name, 60), plain(repo.get("description") or "", 120)
            others.append(f"**[{title}]({url})**　<sub>{meta}</sub>" + ("<br>" + description if description else ""))
            continue
        links += [f"[GitHub 仓库]({url})", f"<sub>{meta}</sub>"]
        parts = [f"### {title}", description, preview, "　·　".join(filter(None, links))]
        blocks.append("\n\n".join(filter(None, parts)))
    if others:
        blocks += ["### 更多近期项目", *others]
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
