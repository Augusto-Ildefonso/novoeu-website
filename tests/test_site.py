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

    def test_the_legal_pages_do_not_link_to_the_waitlist(self):
        for page in ("privacidade", "termos", "suporte"):
            hrefs = [a.get("href") for a in pages()[f"{page}/index.html"].all("a")]
            self.assertNotIn("/waitlist/", hrefs, page)


class Legal(unittest.TestCase):
    """The privacy policy, the terms and the support page. Their claims come from how the app and the server really work
    (account deletion, backups, processors), so a change there needs a change here."""

    PAGES = {"privacidade/index.html": "Política de Privacidade", "termos/index.html": "Termos de Uso", "suporte/index.html": "Suporte"}
    OWNER = "Augusto Fernandes Ildefonso"
    CONTACT = "support@novoeu.app.br"

    def test_pages_exist_in_the_sitemap_and_the_footer(self):
        sitemap = (ROOT / "sitemap.xml").read_text()
        hrefs = [a.get("href") for a in pages()["index.html"].all("a")]
        for path in self.PAGES:
            url = "/" + path.removesuffix("index.html")
            self.assertIn(path, pages())
            self.assertIn("https://novoeu.app.br" + url, sitemap)
            self.assertEqual(hrefs.count(url), 1)

    def test_each_page_names_the_owner_the_contact_and_the_date(self):
        for path, title in self.PAGES.items():
            page = pages()[path]
            with self.subTest(page=path):
                self.assertEqual([t for t, _ in page.tags].count("h1"), 1)
                self.assertIn(title.lower(), page.body_text.lower())
                self.assertIn(self.CONTACT, page.body_text)
                self.assertRegex(page.body_text, r"Atualizado em \d{1,2} de \w+ de 20\d\d")
                mails = {a["href"] for a in page.all("a") if a.get("href", "").startswith("mailto:")}
                self.assertEqual(mails, {"mailto:" + self.CONTACT})
        for path in ("privacidade/index.html", "termos/index.html"):
            self.assertIn(self.OWNER, pages()[path].body_text)

    def test_privacy_policy_covers_what_the_law_and_the_stores_ask(self):
        text = pages()["privacidade/index.html"].body_text
        for needle in ("LGPD", "CPF", "data de nascimento", "fotografias", "Amazon Web Services", "Supabase", "Resend", "Apple",
                       "Google AdMob", "GitHub", "30 (trinta) dias", "fora do Brasil", "não personalizados",
                       "Autoridade Nacional de Proteção de Dados", "18 (dezoito) anos", "encarregado", "Resolução CD/ANPD",
                       "dados pessoais sensíveis", "art. 11", "art. 19", "Denúncias e moderação", "link para sair da lista",
                       "Perfil, Privacidade", "confirmação específica de que os amigos",
                       "dados de desempenho, de falhas e de diagnóstico", "identificador interno da conta e do hábito"):
            self.assertIn(needle, text)
        for right in ("confirmação da existência de tratamento", "acesso", "correção", "eliminação", "portabilidade", "revogação"):
            self.assertIn(right, text)

    def test_terms_cover_subscription_ads_health_moderation_and_deletion(self):
        text = pages()["termos/index.html"].body_text
        for needle in ("App Store", "renova automaticamente", "cancelamento", "Não constitui aconselhamento", "Anúncios",
                       "excluir sua conta", "legislação brasileira", "18 (dezoito) anos", "licença não exclusiva",
                       "Como denunciar", "10 (dez) dias úteis", "Propriedade intelectual", "direito de arrependimento",
                       "bloquear", "Restaurar compras", "consentimento específico"):
            self.assertIn(needle, text)

    def test_the_pages_are_the_clean_text_of_the_lawyers_review(self):
        """The reviewed drafts carry markup and internal notes ("NÃO PUBLICAR", "EXCLUIR", pending lists, [fields]): none of it is published."""
        for path in ("privacidade/index.html", "termos/index.html", "suporte/index.html"):
            text = pages()[path].body_text
            with self.subTest(page=path):
                for forbidden in ("NÃO PUBLICAR", "EXCLUIR:", "MINUTA", "PENDÊNCIAS", "USO INTERNO", "LEGENDA", "[Informar", "[Confirmar", "ATENÇÃO:"):
                    self.assertNotIn(forbidden, text)
                self.assertNotRegex(text, r"\[[A-Za-zÀ-ú]")  # a [field] left to fill

    def test_claims_the_lawyer_removed_are_gone(self):
        """He struck these promises: the product does not keep them as written (a fixed 24 hours, "anonimizamos", a 15-day deadline)."""
        for path in ("privacidade/index.html", "termos/index.html", "suporte/index.html"):
            text = pages()[path].body_text
            with self.subTest(page=path):
                for removed in ("até 24 horas", "anonimizamos", "em até 15 dias", "tolerância zero", "para sempre", "suporte da Apple"):
                    self.assertNotIn(removed, text)

    def test_the_pages_say_the_cpf_is_not_asked(self):
        """The CPF was removed from the app and the server (2026-12-16): the pages must not describe it as collected."""
        privacy = pages()["privacidade/index.html"].body_text
        terms = pages()["termos/index.html"].body_text
        self.assertIn("não solicita nem utiliza o CPF", privacy)
        self.assertIn("sem exigência geral de CPF", terms)
        for text in (privacy, terms):
            self.assertNotIn("exigido atualmente", text)
            self.assertNotIn("por isso pedimos o CPF", text)
            self.assertNotIn("confirmação de e-mail", text)  # no such check exists
        # the one place that may name the CPF in the data list is the sentence that says it is not collected
        self.assertNotRegex(privacy.split("3. Quais dados pessoais tratamos")[1].split("Dados pessoais sensíveis")[0], r"nome, data de nascimento, CPF")

    def test_the_waitlist_has_a_page_to_leave_it_with_the_token_of_the_message(self):
        page = pages()["waitlist/sair/index.html"]
        self.assertIn("noindex", [a.get("content") for t, a in page.tags if t == "meta" and a.get("name") == "robots"])
        scripts = [a.get("src") for a in page.all("script") if a.get("src")]
        self.assertIn("/waitlist/config.js", scripts)
        self.assertIn("/waitlist/sair/app.js", scripts)
        self.assertEqual([t for t, _ in page.tags].count("h1"), 1)
        self.assertIn("Sair da lista", page.body_text)
        self.assertIn("/privacidade/", [a.get("href") for a in page.all("a")])
        config = (ROOT / "waitlist" / "config.js").read_text()
        self.assertIn("https://txofrqdfjhprcqjyzzzk.supabase.co/functions/v1/waitlist-unsubscribe", config)
        script = (ROOT / "waitlist" / "sair" / "app.js").read_text()
        self.assertIn("URLSearchParams", script)  # the token comes from the link in the message
        self.assertIn("unsubscribeEndpoint", script)
        self.assertNotIn("console.log", script)  # the token is a secret of the person: never logged

    def test_the_waitlist_page_says_how_to_leave_the_list(self):
        text = pages()["waitlist/index.html"].body_text
        self.assertIn("link para sair da lista", text)

    def test_the_waitlist_tells_what_the_email_is_for_and_links_the_policy(self):
        page = pages()["waitlist/index.html"]
        self.assertIn("/privacidade/", [a.get("href") for a in page.all("a")])
        self.assertIn("só para avisar", page.body_text)

    def test_support_answers_the_common_questions(self):
        text = pages()["suporte/index.html"].body_text.lower()
        for needle in ("esqueci minha senha", "excluir minha conta", "cancelar a assinatura", "bloquear", "privacidade"):
            self.assertIn(needle, text)

    def test_no_price_and_no_tracking_promises_we_cannot_keep(self):
        for path in self.PAGES:
            text = pages()[path].body_text.lower()
            with self.subTest(page=path):
                for word in ("r$", "100% seguro", "à prova de", "nunca será vazado"):
                    self.assertNotIn(word, text)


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

    def test_plans_are_a_comparison_table(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        section = re.search(r'<section[^>]*id="planos".*?</section>', html, re.S).group(0)
        self.assertEqual(len(re.findall(r"<table", section)), 1)
        self.assertIn("<caption", section)
        head = re.search(r"<thead>.*?</thead>", section, re.S).group(0)
        self.assertEqual(re.findall(r'<th scope="col"[^>]*>(.*?)</th>', head, re.S)[1:], ["Grátis", "Pro"])
        rows = re.findall(r"<tr>(.*?)</tr>", re.search(r"<tbody>.*?</tbody>", section, re.S).group(0), re.S)
        self.assertEqual(len(rows), 3)  # only what the Pro changes
        for row in rows:
            self.assertEqual(len(re.findall(r'<th scope="row"', row)), 1)
            cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
            self.assertEqual(len(cells), 2)
            for cell in cells:  # a yes/no mark carries text for screen readers, never only a symbol
                self.assertTrue(re.sub(r"<[^>]+>|&[a-z]+;|[✓✕–—\s]", "", cell), cell)

    def test_the_plans_table_sells_the_pro(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        section = re.search(r'<section[^>]*id="planos".*?</section>', html, re.S).group(0)
        rows = re.findall(r"<tr>(.*?)</tr>", re.search(r"<tbody>.*?</tbody>", section, re.S).group(0), re.S)
        cells = [re.findall(r"<td[^>]*>(.*?)</td>", r, re.S) for r in rows]
        visible = [[re.sub(r"<span class=\"sr-only\">.*?</span>|<[^>]+>", "", c).strip() for c in row] for row in cells]
        # ads: a check for the Free plan (it has them) and a cross for the Pro (it does not); "Outros": 1 and infinity; freezes: 1x and 2x
        self.assertIn("mark-yes", cells[0][0])
        self.assertIn("mark-no", cells[0][1])
        self.assertIn("Sem anúncios", cells[0][1])  # a screen reader says what the cross means
        self.assertEqual(visible[1], ["1", "∞"])
        self.assertIn("Ilimitados", cells[1][1])
        self.assertEqual(visible[2], ["1x", "2x"])
        self.assertIn("pro-win", section)  # the Pro's gains are highlighted
        self.assertIn('class="intro"', section)  # the benefit in one sentence above the table
        self.assertIn("/waitlist/", re.findall(r'href="([^"]+)"', section))  # and a way in below it
        self.assertIn("teste grátis", section.lower())  # the trial is the strongest reason to try the Pro
        self.assertNotIn("r$", section.lower())  # no price until it is in App Store Connect

    def test_the_site_calls_the_streak_ofensiva_like_the_app(self):
        for name, page in pages().items():
            metas = " ".join(a.get("content", "") for t, a in page.tags if t == "meta")
            text = (page.body_text + " " + metas).lower()
            with self.subTest(page=name):
                self.assertNotRegex(text, r"(?<![a-zà-ú])streak")
                self.assertNotRegex(text, r"(?<![a-zà-ú])sequência")  # not "consequência"

    def test_home_does_not_link_pages_that_do_not_exist_yet(self):
        hrefs = [a.get("href") for a in pages()["index.html"].all("a")]
        for later in ("/privacidade/", "/termos/", "/suporte/"):
            self.assertEqual(hrefs.count(later), 1 if (ROOT / later.strip("/")).exists() else 0)

    def test_the_logo_is_the_full_red_newme_with_all_three_colors(self):
        tags = pages()["index.html"].tags
        brand = next(i for i, (t, a) in enumerate(tags) if t == "a" and "brand" in a.get("class", ""))
        logo = next(a for t, a in tags[brand:] if t == "img")
        self.assertEqual(logo["src"], "/img/stage-3.svg")  # stage 3: red, orange and yellow
        self.assertEqual((ROOT / "img/favicon.svg").read_bytes(), (ROOT / "img/stage-3.svg").read_bytes())
        self.assertTrue((ROOT / "img/apple-touch-icon.png").exists())

    def test_every_browser_gets_the_icon(self):
        # Safari and older browsers ignore SVG icons and ask for /favicon.ico: it must exist, with the usual sizes.
        from PIL import Image

        ico = Image.open(ROOT / "favicon.ico")
        self.assertEqual(ico.format, "ICO")
        self.assertTrue({(16, 16), (32, 32), (48, 48)} <= set(ico.info["sizes"]))
        png = Image.open(ROOT / "img/favicon-32.png")
        self.assertEqual(png.size, (32, 32))
        for name, page in pages().items():
            with self.subTest(page=name):
                icons = {a.get("href"): a for t, a in page.tags if t == "link" and a.get("rel") == "icon"}
                self.assertIn("/img/favicon.svg", icons)
                self.assertEqual(icons["/img/favicon-32.png"].get("sizes"), "32x32")
                self.assertIn("/favicon.ico", [a.get("href") for t, a in page.tags if t == "link" and a.get("rel") == "shortcut icon"])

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
    """Custom properties of the (only) :root block: the site is always light."""
    blocks = re.findall(r":root\s*\{([^}]*)\}", css)
    assert len(blocks) == 1, "the site is light only: exactly one :root block"
    return dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{6})", blocks[0]))


class Theme(unittest.TestCase):
    css = (ROOT / "style.css").read_text() if (ROOT / "style.css").exists() else ""

    def test_the_site_is_always_light_and_respects_reduced_motion(self):
        for css in ROOT.rglob("*.css"):
            text = css.read_text()
            with self.subTest(css=css.relative_to(ROOT).as_posix()):
                self.assertNotIn("prefers-color-scheme: dark", text, "the site has no dark mode")
        self.assertIn("color-scheme: light", self.css)
        self.assertIn("prefers-reduced-motion: reduce", self.css)

    def test_pages_declare_a_light_only_color_scheme(self):
        for name, page in pages().items():
            with self.subTest(page=name):
                metas = [a for a in page.all("meta")]
                self.assertIn("light", [a.get("content") for a in metas if a.get("name") == "color-scheme"])
                themes = [a for a in metas if a.get("name") == "theme-color"]
                self.assertEqual(len(themes), 1, "one theme-color, no dark variant")
                self.assertNotIn("dark", themes[0].get("media", ""))

    def test_focus_visible(self):
        self.assertIn(":focus-visible", self.css)

    def test_uses_the_apps_fonts(self):
        self.assertIn('"Poetsen One"', self.css)
        self.assertIn('"Nunito"', self.css)

    def test_contrast_at_least_4_5(self):
        palette = tokens(self.css)
        pairs = [("--text", "--bg"), ("--text", "--surface"), ("--title", "--bg"), ("--title", "--surface"),
                 ("--on-brand", "--brand"), ("--muted", "--bg"), ("--muted", "--surface"), ("--ink", "--bg")]
        for fg, bg in pairs:
            with self.subTest(pair=f"{fg} on {bg}"):
                self.assertGreaterEqual(contrast(palette[fg], palette[bg]), 4.5)


CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


@unittest.skipUnless(CHROME.exists(), "needs Google Chrome for the layout check")
class Layout(unittest.TestCase):
    """Loads each page in real frames of phone and desktop widths (headless Chrome) and measures the layout."""

    WIDTHS = (320, 390, 768, 1024, 1280, 1440)
    PATHS = ("/", "/waitlist/", "/waitlist/sair/", "/404.html", "/privacidade/", "/termos/", "/suporte/")

    HARNESS = """<!doctype html><meta charset=utf-8><body><pre id=out>pending</pre><script>
    const widths=%s, paths=%s, results=[]; let todo=widths.length*paths.length;
    for (const path of paths) for (const w of widths) {
      const f=document.createElement('iframe'); f.width=w; f.height=900; f.style.border=0; f.src=path;
      f.onload=()=>{ const t0=Date.now(); const ready=()=>{ const d=f.contentDocument; return d && d.body && getComputedStyle(d.body).backgroundColor!=='rgba(0, 0, 0, 0)' && d.fonts.status==='loaded'; };
      const wait=()=>{ if(ready()||Date.now()-t0>10000) setTimeout(go,100); else setTimeout(wait,100); };
      const go=()=>{ const d=f.contentDocument, e=d.documentElement, b=d.querySelector('.brand');
        const left=sel=>{const n=d.querySelector(sel);return n?Math.round(n.getBoundingClientRect().left):null};
        const broken=[]; const walker=d.createTreeWalker(d.body,NodeFilter.SHOW_TEXT);
        while(walker.nextNode()){ const n=walker.currentNode; const tag=n.parentElement.tagName; if(tag==='SCRIPT'||tag==='STYLE'||tag==='TITLE') continue;
          for(const m of n.nodeValue.matchAll(/\\S+/g)){ if(m[0].includes('-')) continue; const r=d.createRange(); r.setStart(n,m.index); r.setEnd(n,m.index+m[0].length);
            const tops=new Set([...r.getClientRects()].map(x=>Math.round(x.top/4))); if(tops.size>1) broken.push(m[0]); } }
        const gaps=[...d.querySelectorAll('.section > .wrap > p')].map(p=>{const c=p.parentElement, cs=getComputedStyle(c); return Math.round(c.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight)-p.getBoundingClientRect().width)});
        results.push({path, w, introGap:gaps.length?Math.max(...gaps):0, broken:broken.slice(0,6), scrollWidth:e.scrollWidth, brandHeight:b?b.getBoundingClientRect().height:0,
          h1Left:left('.hero h1'), leadLeft:left('.hero .lead'), ctaLeft:left('.hero .cta'), artLeft:left('.hero-art')});
        if(--todo===0) document.getElementById('out').textContent=JSON.stringify(results); };
      wait(); };
      document.body.appendChild(f);
    }</script>"""

    @classmethod
    def setUpClass(cls):
        import http.server, json, socketserver, subprocess, threading
        harness = (cls.HARNESS % (json.dumps(cls.WIDTHS), json.dumps(cls.PATHS))).encode()

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **k):
                super().__init__(*a, directory=str(ROOT), **k)

            def do_GET(self):
                if self.path == "/__harness.html":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(harness)
                else:
                    super().do_GET()

            def log_message(self, *a):
                pass

        socketserver.TCPServer.allow_reuse_address = True
        cls.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{cls.server.server_address[1]}/__harness.html"
        dom = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--virtual-time-budget=20000", "--dump-dom", url],
                             capture_output=True, text=True, timeout=120).stdout
        match = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
        import html as htmllib
        cls.results = json.loads(htmllib.unescape(match.group(1))) if match and match.group(1) != "pending" else []

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_measured_every_page_and_width(self):
        self.assertEqual(len(self.results), len(self.WIDTHS) * len(self.PATHS))

    def test_no_horizontal_scroll(self):
        for r in self.results:
            with self.subTest(path=r["path"], width=r["w"]):
                self.assertLessEqual(r["scrollWidth"], r["w"])

    def test_hero_text_shares_one_column_beside_the_mascot_on_wide_screens(self):
        for r in (r for r in self.results if r["path"] == "/" and r["w"] >= 720):
            with self.subTest(width=r["w"]):
                self.assertEqual(r["leadLeft"], r["h1Left"], "the intro paragraph is not under the headline")
                self.assertEqual(r["ctaLeft"], r["h1Left"], "the button is not under the headline")
                self.assertGreater(r["artLeft"], r["h1Left"], "the mascot should sit to the right of the text")

    def test_paragraphs_under_a_title_span_the_full_width_of_the_cards(self):
        for r in (r for r in self.results if r["path"] == "/"):
            with self.subTest(width=r["w"]):
                self.assertLessEqual(r["introGap"], 1, "a paragraph stops short of the edge the cards reach")

    def test_no_word_is_broken_in_the_middle(self):
        for r in self.results:
            with self.subTest(path=r["path"], width=r["w"]):
                self.assertEqual(r["broken"], [], "words split across two lines")

    def test_the_logo_stays_on_one_line(self):
        for r in (r for r in self.results if r["path"] == "/"):
            with self.subTest(width=r["w"]):
                self.assertLessEqual(r["brandHeight"], 40, "the NovoEu logo wrapped onto two lines")


if __name__ == "__main__":
    unittest.main()
