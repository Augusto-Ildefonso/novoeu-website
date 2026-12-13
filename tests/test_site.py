"""Checks for the NovoEu website. Run from website/:  python3 -m unittest discover -s tests -v

They need no browser and no network: they read the files and prove the rules in .claude/plans/website-plan.md
(links, accessibility basics, copy rules, theme, contrast)."""

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = sorted(p for p in ROOT.rglob("*.html") if "tests" not in p.parts and ".git" not in p.parts)
SITE = "https://novoeu.app.br"


class Page(HTMLParser):
    """Collects what the checks need from one HTML file."""

    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.tags = []  # (tag, attrs dict) in document order
        self.text = []
        self.title = ""
        self._in_title = False
        self._in_script_or_style = 0
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == "title":
            self._in_title = True
        if tag in ("script", "style"):
            self._in_script_or_style += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in ("script", "style"):
            self._in_script_or_style -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._in_script_or_style:
            self.text.append(data)

    def all(self, tag):
        return [a for t, a in self.tags if t == tag]

    @property
    def ids(self):
        return {a["id"] for _, a in self.tags if "id" in a}

    @property
    def body_text(self):
        return re.sub(r"\s+", " ", " ".join(self.text)).strip()


def pages():
    return {p.relative_to(ROOT).as_posix(): Page(p) for p in PAGES}


def resolve(page_path, ref):
    """Map a local href/src to a file under ROOT (a directory link means its index.html), or None if external/ignored."""
    ref = ref.split("#")[0].split("?")[0]
    if not ref or ref.startswith(("mailto:", "tel:", "data:", "javascript:")) or re.match(r"^[a-z]+://", ref):
        return None
    target = ROOT / ref.lstrip("/") if ref.startswith("/") else (page_path.parent / ref)
    target = target.resolve()
    return target / "index.html" if target.is_dir() else target


class RootFiles(unittest.TestCase):
    def test_cname(self):
        self.assertEqual((ROOT / "CNAME").read_text().strip(), "novoeu.app.br")

    def test_nojekyll(self):
        self.assertTrue((ROOT / ".nojekyll").exists())

    def test_app_ads_line(self):
        lines = [l.strip() for l in (ROOT / "app-ads.txt").read_text().splitlines() if l.strip()]
        self.assertIn("google.com, pub-6323146408257170, DIRECT, f08c47fec0942fa0", lines)

    def test_robots_points_to_sitemap(self):
        self.assertIn(f"Sitemap: {SITE}/sitemap.xml", (ROOT / "robots.txt").read_text())

    def test_sitemap_lists_pages(self):
        xml = (ROOT / "sitemap.xml").read_text()
        for url in (f"{SITE}/", f"{SITE}/waitlist/"):
            self.assertIn(f"<loc>{url}</loc>", xml)

    def test_404_exists(self):
        self.assertTrue((ROOT / "404.html").exists())

    def test_nothing_private_is_published(self):
        names = {p.name for p in ROOT.rglob("*") if ".git" not in p.parts}
        for forbidden in (".env", "waitlist.sql", ".claude"):
            self.assertNotIn(forbidden, names)
        self.assertFalse((ROOT / "waitlist" / "supabase").exists(), "the Supabase function source must stay out of the public repo")


class PageBasics(unittest.TestCase):
    def test_there_are_pages(self):
        self.assertTrue({"index.html", "404.html", "waitlist/index.html"} <= set(pages()))

    def test_lang_title_description_viewport_one_h1(self):
        for name, page in pages().items():
            with self.subTest(page=name):
                html = next(a for t, a in page.tags if t == "html")
                self.assertEqual(html.get("lang"), "pt-BR")
                self.assertTrue(page.title.strip(), "title")
                metas = {a.get("name"): a.get("content", "") for a in page.all("meta")}
                self.assertTrue(metas.get("description", "").strip(), "meta description")
                self.assertIn("width=device-width", metas.get("viewport", ""))
                self.assertEqual(len([t for t, _ in page.tags if t == "h1"]), 1, "exactly one h1")

    def test_images_have_alt(self):
        for name, page in pages().items():
            for img in page.all("img"):
                with self.subTest(page=name, src=img.get("src")):
                    self.assertIn("alt", img)

    def test_first_link_is_a_skip_link(self):
        for name in ("index.html",):
            page = pages()[name]
            first = next(a for t, a in page.tags if t == "a")
            self.assertIn("skip-link", first.get("class", ""))
            self.assertIn(first["href"].lstrip("#"), page.ids)


class SiteLinks(unittest.TestCase):
    def test_local_links_resolve(self):
        for name, page in pages().items():
            refs = [a.get("href") for a in page.all("a")] + [a.get("src") for a in page.all("img")] \
                + [a.get("src") for a in page.all("script")] + [a.get("href") for a in page.all("link")]
            for ref in filter(None, refs):
                with self.subTest(page=name, ref=ref):
                    target = resolve(page.path, ref)
                    if target is not None:
                        self.assertTrue(target.exists(), f"{ref} -> {target}")
                    if ref.startswith("#"):
                        self.assertIn(ref[1:], page.ids)

    def test_css_urls_resolve(self):
        for css in ROOT.rglob("*.css"):
            for ref in re.findall(r"url\(['\"]?([^)'\"]+)['\"]?\)", css.read_text()):
                with self.subTest(css=css.name, ref=ref):
                    target = resolve(css, ref)
                    if target is not None:
                        self.assertTrue(target.exists(), f"{ref} -> {target}")

    def test_no_external_resources(self):
        for name, page in pages().items():
            # <link rel="canonical"> only names the page's own address; it loads nothing.
            loading = [a.get("href") for a in page.all("link") if a.get("rel") != "canonical"]
            refs = [a.get("src") for a in page.all("script") + page.all("img") + page.all("iframe")] + loading
            for ref in filter(None, refs):
                with self.subTest(page=name, ref=ref):
                    self.assertNotRegex(ref, r"^(https?:)?//", "a page may not load anything from another site")

    def test_no_tracking_storage(self):
        for js in ROOT.rglob("*.js"):
            text = js.read_text()
            for word in ("document.cookie", "localStorage", "sessionStorage", "gtag(", "analytics"):
                self.assertNotIn(word, text, f"{js.name}: {word}")

    def test_waitlist_posts_to_the_existing_endpoint(self):
        config = (ROOT / "waitlist" / "config.js").read_text()
        self.assertIn("https://txofrqdfjhprcqjyzzzk.supabase.co/functions/v1/waitlist", config)
        self.assertNotRegex(config, r"eyJ[A-Za-z0-9_-]{20,}", "no key may be published")

    def test_waitlist_links_home(self):
        hrefs = [a.get("href") for a in pages()["waitlist/index.html"].all("a")]
        self.assertIn("/", hrefs)


class Copy(unittest.TestCase):
    SECTIONS = ["o-que-e", "como-funciona", "habitos", "newme", "xp", "amigos", "planos", "faq"]

    def test_home_has_no_script(self):
        self.assertEqual(pages()["index.html"].all("script"), [])

    def test_home_sections_and_waitlist_link(self):
        page = pages()["index.html"]
        for section in self.SECTIONS:
            self.assertIn(section, page.ids)
        self.assertIn("/waitlist/", [a.get("href") for a in page.all("a")])

    def test_home_denylist(self):
        text = pages()["index.html"].body_text.lower()
        for word in ("grupos", "tempo de tela", "bloqueio de apps", "bloqueio de aplicativos", "r$", "cronômetro", "lorem"):
            self.assertNotIn(word, text)

    def test_home_does_not_link_pages_that_do_not_exist_yet(self):
        hrefs = [a.get("href") for a in pages()["index.html"].all("a")]
        for later in ("/privacidade/", "/termos/", "/suporte/"):
            self.assertEqual(hrefs.count(later), 1 if (ROOT / later.strip("/")).exists() else 0)

    def test_open_graph_image_exists(self):
        metas = {a.get("property"): a.get("content") for a in pages()["index.html"].all("meta") if a.get("property")}
        image = metas.get("og:image", "")
        self.assertTrue(image.startswith(f"{SITE}/"))
        self.assertTrue((ROOT / image.removeprefix(SITE + "/")).exists())


def luminance(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def tokens(css):
    """Custom properties of the light (first :root) and dark (:root inside prefers-color-scheme: dark) blocks."""
    blocks = re.findall(r":root\s*\{([^}]*)\}", css)
    parse = lambda body: dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{6})", body))
    light = parse(blocks[0])
    dark = {**light, **parse(blocks[1])}
    return light, dark


class Theme(unittest.TestCase):
    css = (ROOT / "style.css").read_text() if (ROOT / "style.css").exists() else ""

    def test_dark_and_motion_rules(self):
        self.assertIn("prefers-color-scheme: dark", self.css)
        self.assertIn("prefers-reduced-motion: reduce", self.css)

    def test_focus_visible(self):
        self.assertIn(":focus-visible", self.css)

    def test_uses_the_apps_fonts(self):
        self.assertIn('"Poetsen One"', self.css)
        self.assertIn('"Nunito"', self.css)

    def test_contrast_at_least_4_5(self):
        light, dark = tokens(self.css)
        pairs = [("--text", "--bg"), ("--text", "--surface"), ("--title", "--bg"), ("--title", "--surface"),
                 ("--on-brand", "--brand"), ("--muted", "--bg"), ("--muted", "--surface")]
        for mode, palette in (("light", light), ("dark", dark)):
            for fg, bg in pairs:
                with self.subTest(mode=mode, pair=f"{fg} on {bg}"):
                    self.assertGreaterEqual(contrast(palette[fg], palette[bg]), 4.5)


if __name__ == "__main__":
    unittest.main()
