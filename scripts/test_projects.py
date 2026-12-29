import unittest
from unittest.mock import patch
from projects import enrich
from projects import START, END, recent, render, update


def project(name, day=1, **kw):
    return dict(name=name, size=10, visibility="public", fork=False, disabled=False,
                archived=False, created_at=f"2026-12-{day:02}T12:00:00Z") | kw


def release(day, **kw):
    return dict(published_at=f"2026-12-{day:02}T12:00:00Z", tag_name="v1", draft=False, prerelease=False) | kw


class TestProfile(unittest.TestCase):
    def setUp(self):
        self.repos = [project("PlaySpell", 23), project("AgentNotch", 24),
                      project("product-image-agent", 2, pushed_at="2026-12-31T12:00:00Z")]
        self.events = {"PlaySpell":[release(23)], "AgentNotch":[release(24)]}

    def rows(self):
        return recent(self.repos, lambda name: self.events.get(name, []))

    def test_push_draft_and_preview_do_not_reorder(self):
        self.events["PlaySpell"].extend([release(29, prerelease=True), release(27, draft=True)])
        self.assertEqual([r[1] for r in self.rows()], ["AgentNotch", "PlaySpell", "product-image-agent"])

    def test_new_project(self):
        self.repos.append(project("New", 26))
        self.assertEqual([r[1] for r in self.rows()], ["New", "AgentNotch", "PlaySpell"])
        text = render(self.rows())
        self.assertEqual(text.count('<img src='), 2)
        self.assertLess(text.index("### New"), text.index("AgentNotch"))
        self.assertNotIn("商品图 Agent", text)
        self.assertIn("scenes/playspell.html", text)

    def test_layerlab_first(self):
        self.repos.append(project("LayerLab", 27))
        self.events["LayerLab"] = [release(28)]
        text = render(self.rows())
        self.assertTrue(text.startswith("## 近期作品\n\n### LayerLab"))
        self.assertIn("layerlab.gif", text)
        self.assertLess(text.index("AgentNotch"), text.index("PlaySpell"))
        self.assertNotIn("商品图 Agent", text)

    def test_hidden_featured_project(self):
        self.repos[0]["topics"] = ["profile-hide"]
        self.assertNotIn("PlaySpell", render(self.rows()))

    def test_notch_walkthrough(self):
        section = render(self.rows()).split("### PlaySpell")[0]
        self.assertLess(section.index("鼠标移到"), section.index("单击刘海"))
        self.assertIn('src="./agentnotch-flow.png"', section)
        self.assertIn("/scenes/desk.html", section)
        self.assertNotIn("⌘", section)

    def test_new_version(self):
        self.events["PlaySpell"].insert(0, release(28))
        self.assertEqual(self.rows()[0][1], "PlaySpell")

    def test_exclusions(self):
        self.repos += [project("JiangZhiliang-ai", 30), project("JiangZhiliang-ai.github.io", 30)]
        for flag in [dict(size=0), dict(visibility="private"), dict(fork=True),
                     dict(disabled=True), dict(archived=True), dict(topics=["profile-hide"])]:
            self.repos.append(project("other", 31, **flag))
        self.assertEqual(self.rows()[0][1], "AgentNotch")

    def test_safe_update(self):
        source = "intro"+START+END+"footer"
        self.repos.append(project("New", 29, description="test\n<img>![a](b)"))
        result = update(source, self.rows())
        self.assertEqual(result, update(result, self.rows()))
        self.assertTrue(result.startswith("intro") and result.endswith("footer"))
        self.assertNotIn("<img>", result)
        self.assertNotIn("![a]", result)
        self.assertRaises(ValueError, update, source, [])
        self.assertRaises(ValueError, update, "", self.rows())

    @patch("projects.valid_image", return_value=True)
    def test_auto_demo(self, check):
        repo = project("New", 30, default_branch="main", has_issues=True)
        doc = """# New · 创作工具

查阅原文，整理素材。

![logo](logo.gif)
![截图](images/screenshot.png)
![演示](https://other.test/demo.gif)
[![演示 "动画"](../assets/demo.gif)](https://example.com)
"""
        with patch("projects.readme", return_value=("docs/README.md", doc)):
            enrich(repo)
        check.assert_called_once_with("https://raw.githubusercontent.com/JiangZhiliang-ai/New/main/assets/demo.gif")
        self.repos.append(repo)
        text = render(self.rows())
        self.assertIn("### New｜创作工具", text)
        self.assertIn("查阅原文", text)
        self.assertIn("&quot;动画&quot;", text)
        self.assertIn("New/issues", text)
        self.assertNotIn("other.test", text)

    @patch("projects.valid_image", side_effect=[False, True])
    def test_fallback(self, check):
        repo = project("New", default_branch="main", description="简介")
        doc = '![演示](demo.gif) <img alt="截图" src="view.png">'
        with patch("projects.readme", return_value=("README.md", doc)):
            enrich(repo)
        self.assertTrue(repo["preview"][0].endswith("/view.png"))
        self.assertEqual(repo["description"], "简介")

    def test_no_demo(self):
        repo = project("New", default_branch="main", description="简介")
        with patch("projects.readme", return_value=("README.md", "![图标](demo-logo.png)")):
            enrich(repo)
        self.assertNotIn("preview", repo)
