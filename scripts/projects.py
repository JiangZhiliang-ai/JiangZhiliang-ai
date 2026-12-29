"""Refresh just the public project list. Add the profile-hide topic to opt out."""
import base64
import html
import posixpath
from urllib.parse import quote, unquote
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
    "LayerLab": (
        "LayerLab｜本地 AI 拆图工具",
        "把木柜上的金猫拖到海边，原来被挡住的书脊怎么办？LayerLab 能把平面图拆成独立图层，**移走摆件，补出背景**，再导出透明 PNG 或分层 PSD。",
        "layerlab.gif", "把金色猫摆件从木柜拖到海岸照，书本留在原位",
        f"{SITE}/LayerLab/?v=012#how", "试试跨图拖动",
        f"[切换图层]({SITE}/LayerLab/?v=012#room)",
    ),
    "AgentNotch": (
        "AgentNotch｜AI 多任务工作台",
        "几个 AI 同时跑，谁在等你确认，额度还剩多少？**把鼠标移到 Mac 刘海上**，小窗会自动显示各平台的剩余额度和最近的任务消息。**单击刘海**展开工作台，查看额度重置时间、找回截图或复制常用指令。",
        "agentnotch-flow.png", "鼠标移到刘海，自动弹出额度和消息小窗。单击刘海，展开完整工作台（示例数据）。",
        f"{SITE}/scenes/desk.html", "试试悬停和点击", "",
    ),
    "PlaySpell": (
        "PlaySpell 游诀｜AI 游戏创作工具",
        "用一句话描述想玩的游戏，AI 在 Mac 上生成能直接试玩的版本。玩过一局，还能**用对话修改玩法和场景**。比如断桥总是跳不过去，就告诉游诀「桥别改，让我在空中冲刺一次」。",
        "playspell.png", "游诀的对话与试玩界面，以及《雨后邮差》和《星轨闪击》的实机画面",
        f"{SITE}/scenes/playspell.html", "看 53 秒演示",
        f"[8 款游戏]({GITHUB}/PlaySpell/blob/main/docs/GALLERY.md)",
    ),
    "product-image-agent": (
        "商品图 Agent｜AI 电商商品图生成工具",
        "商家上传一张商品照，选好场景、画幅和数量，就能**批量生成商品场景图**。工具通过 Dify 生成图片，自动去重后供你预览和下载。下面这台相机从白底换到了咖啡馆，拖动对比就能检查机身细节。",
        "camera.jpg", "左侧是白底相机原图，右侧是 AI 生成的咖啡馆手持场景",
        f"{SITE}/scenes/camera.html", "拖动看对比",
        f"[核对清单]({GITHUB}/{OWNER}/blob/main/camera-check.md)",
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
    return ordered[:3]

def readme(repo):
    endpoint = f"repos/{OWNER}/{repo['name']}/readme"
    result = subprocess.run(["gh", "api", endpoint], capture_output=True, timeout=25)
    if result.returncode:
        if b"HTTP 404" in result.stderr:
            return "", ""
        raise RuntimeError(f"Cannot read {endpoint}")
    doc = json.loads(result.stdout)
    return doc["path"], base64.b64decode(doc["content"]).decode("utf-8", "replace")


def candidates(repo, path, text):
    # Only use demonstration assets in the project's own public branch.
    branch = repo["default_branch"]
    name = repo["name"]
    raw = f"https://raw.githubusercontent.com/{OWNER}/{name}/{branch}/"
    blob = f"{GITHUB}/{name}/blob/{branch}/"
    choices = []
    text = re.sub(r"(?s)<!--.*?-->|\x60\x60\x60.*?\x60\x60\x60", "", text)
    for match in re.finditer(r'!\[([^\]]*)\]\(<?([^\s)>]+)[^)]*\)|<img\b[^>]*>', text, re.I):
        alt, src = match.groups()
        if not src:
            attrs = dict(re.findall(r"""\s(alt|src)=["']([^"']*)["']""", match.group()))
            alt, src = attrs.get("alt", ""), attrs.get("src", "")
        if src.startswith((blob, raw)):
            src = src[len(blob if src.startswith(blob) else raw):]
        elif re.match(r"^[a-zA-Z][\w+.-]*:|^//", src):
            continue
        else:
            src = posixpath.join(posixpath.dirname(path), src)
        src = posixpath.normpath(unquote(src.split("?")[0].split("#")[0])).lstrip("/")
        if src.startswith("..") or not re.search(r"\.(gif|png|webp|jpe?g)$", src, re.I):
            continue
        label = src + " " + alt
        if re.search("logo|badge|avatar|icon|二维码|徽章|图标", label, re.I):
            continue
        demo = re.search("demo|walkthrough|preview|showcase|flow|演示|预览", label, re.I)
        if not demo and not re.search(r"screenshot|screen[-_]|界面|截图|\.gif$", label, re.I):
            continue
        choices.append(((bool(demo), src.lower().endswith(".gif")), raw + quote(src), alt))
    return sorted(choices, key=lambda item: item[0], reverse=True)


def valid_image(url):
    result = subprocess.run(["curl", "-fsS", "--head", "--max-time", "12", "--retry", "1",
                             "--output", "/dev/null", "--write-out", "%{http_code} %{content_type}", url],
                            capture_output=True)
    return not result.returncode and result.stdout.startswith(b"200 image/")


def enrich(repo):
    path, text = readme(repo)
    heading = re.search(r"^#\s+([^\n]+)", text, re.M)
    title = heading[1].strip() if heading else ""
    if title.lower().startswith(repo["name"].lower()) and not re.search(r"[<>\[\]]", title):
        repo["title"] = title.replace(" · ", "｜")
    if not repo.get("description"):
        for paragraph in re.split(r"\n\s*\n", text.split("\n## ", 1)[0]):
            if re.match(r"^[\w\u4e00-\u9fff]", paragraph.strip()) and not re.search(r"<|https?://|!\[", paragraph):
                repo["description"] = paragraph.strip()
                break
    for _, url, alt in candidates(repo, path, text)[:3]:
        if valid_image(url):
            repo["preview"] = (url, alt or repo["name"] + " 演示")
            break


def render(rows):
    blocks = ["## 近期作品"]
    for date, name, repo, release in rows:
        local = datetime.fromisoformat(date.replace("Z","+00:00")).astimezone(timezone(timedelta(hours=8)))
        example = EXAMPLES.get(name)
        url = f"{GITHUB}/{name}"
        meta = f"{local:%Y.%m.%d}"
        if release:
            meta += "&nbsp;"+plain(release["tag_name"], 24)
        else:
            meta += "&nbsp;源码"
        if example:
            title, description, image, alt, demo, label, extra = example
            links = [f"**[{label}]({demo})**", extra, f"[GitHub]({url})"]
            preview = f'<a href="{demo}"><img src="./{image}" width="100%" alt="{alt}"></a>'
        else:
            title = plain(repo.get("title") or name, 60)
            description = repo.get("description") or ""
            if repo.get("title") and description.startswith(repo["title"].replace("｜", " · ") + "："):
                description = description.split("：", 1)[1]
            description = plain(description, 140)
            preview = ""
            if repo.get("preview"):
                src, alt = repo["preview"]
                preview = f'<a href="{url}#readme"><img src="{html.escape(src)}" width="100%" alt="{html.escape(alt[:120])}"></a>'
            links = [f"**[查看项目]({url}#readme)**"]
            if repo.get("has_issues"):
                links.append(f"[反馈建议]({url}/issues)")
        parts = [f"### {title}", description, preview, " · ".join(filter(None, links)) + f"  <sub>{meta}</sub>"]
        blocks.append("\n\n".join(filter(None, parts)))
    return "\n\n".join(blocks)


def update(text, rows):
    if not rows or text.count(START) != 1 or text.count(END) != 1 or text.index(START) >= text.index(END):
        raise ValueError("Missing projects or README markers")
    return text.split(START)[0]+START+"\n"+render(rows)+"\n"+END+text.split(END)[1]


if __name__ == "__main__":
    repos = pages(f"users/{OWNER}/repos")
    rows = recent(repos, lambda name: pages(f"repos/{OWNER}/{name}/releases"))
    for _, name, repo, _ in rows:
        if name not in EXAMPLES:
            enrich(repo)
    path = ROOT / "README.md"
    before = path.read_text(encoding="utf-8")
    after = update(before, rows)
    if after != before:
        path.write_text(after, encoding="utf-8")
    print(" · ".join(row[1] for row in rows))
