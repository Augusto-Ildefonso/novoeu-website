# NovoEu website

The public site for `https://novoeu.app.br`: a product introduction (home), the TestFlight waitlist (`/waitlist/`) and
`app-ads.txt`. Plain HTML and CSS, no build step, no JavaScript on the home page, no cookies, no trackers. Published by
GitHub Pages from the root of the `main` branch. Everything is in Portuguese (pt-BR) and follows the app's theme, in its light version only (no dark mode, on purpose).

## Files
| Path | What |
|---|---|
| `index.html`, `style.css` | Home page and the theme (the app's light colors, Poetsen One + Nunito) |
| `waitlist/` | The waitlist page, `app.js` and `config.js` copied unchanged from the `waitlist` worktree. It posts to the Supabase function named in `config.js` |
| `img/`, `fonts/` | The app's own artwork (SVG, exported from its asset catalog) and fonts |
| `app-ads.txt` | AdMob's seller line (`pub-6323146408257170`) |
| `CNAME`, `.nojekyll` | GitHub Pages: the custom domain, and "do not run Jekyll" |
| `404.html`, `robots.txt`, `sitemap.xml` | Standard site files |
| `tests/test_site.py` | The checks |

**Legal pages:** `/privacidade/`, `/termos/`, `/suporte/`. They are the **clean text of the lawyer's review of 2026-12-14**
(`NovoEu_*_Revisao_Marcada.pdf` in the project root), without his markup or his internal pending lists, plus a few factual
adjustments where his text would promise something the product does not do yet (see `front-end/NovoEu/.claude/plans/legal-review-changes-plan.md`; the CPF is no longer asked, so his no-CPF wording applies:
the separate consent for sensitive data has no screen, and the international-transfer table is
not filled in). When the product changes what it collects or keeps, change these pages and the date, and bump `TERMS_VERSION` in
the back end (everybody then accepts again). The checks (`Legal` in `tests/test_site.py`) fail if the lawyer's markup comes back, if a claim
he removed returns, or if a page promises what the app does not do.

## Preview and checks
```bash
python3 -m http.server 8080          # then open http://127.0.0.1:8080
python3 -m unittest discover -s tests -v
```
The checks cover links and assets, page basics (language, title, description, one `h1`, image `alt`), copy rules (no
price, nothing about groups or screen-time blocking, no script on the home page), no external requests or tracking
storage, light-only colors and reduced motion, a visible focus style, text contrast of at least 4.5:1 in both modes, and, with
Google Chrome installed, the real layout at 320, 390, 768 and 1280 px (no sideways scroll, the logo on one line, the hero
laid out in two columns on wide screens).

## Going live
1. **Create the public repo and push** (publishes the files):
   `gh repo create novoeu-website --public --source . --push`
2. **GitHub Pages:** repo Settings > Pages > Source "Deploy from a branch", branch `main`, folder `/ (root)`. Custom domain
   `novoeu.app.br`, Save. (Optional but recommended: account Settings > Pages > Add a domain, to verify `novoeu.app.br` so
   nobody else can claim it.)
3. **DNS at Registro.br** (Meus domínios > novoeu.app.br > Editar zona). Add these; leave every existing record alone
   (the root `MX` for Resend, `resend._domainkey`, `send`, `rsend`, `_dmarc`, `api` and the ACM validation record stay):

   | Type | Name | Value |
   |---|---|---|
   | A | `novoeu.app.br` | `185.199.108.153` |
   | A | `novoeu.app.br` | `185.199.109.153` |
   | A | `novoeu.app.br` | `185.199.110.153` |
   | A | `novoeu.app.br` | `185.199.111.153` |
   | AAAA | `novoeu.app.br` | `2606:50c0:8000::153` |
   | AAAA | `novoeu.app.br` | `2606:50c0:8001::153` |
   | AAAA | `novoeu.app.br` | `2606:50c0:8002::153` |
   | AAAA | `novoeu.app.br` | `2606:50c0:8003::153` |
   | CNAME | `www` | `augusto-ildefonso.github.io` |

   In the **Name** column type the full domain `novoeu.app.br` for the root records (not the word "root"); `www` for the CNAME.

   Source: GitHub's "Managing a custom domain for your GitHub Pages site" (checked 2026-12-13). TTL 300 while testing.
4. Check: `dig +short novoeu.app.br A`, then wait for GitHub's certificate and tick **Enforce HTTPS** in Pages settings
   (it can take up to 24 hours).
5. Verify: `https://novoeu.app.br/`, `https://www.novoeu.app.br/` (redirects to the root), `/app-ads.txt`, `/waitlist/`,
   a missing page shows `404.html`; and that e-mail (Resend) and `https://api.novoeu.app.br/health/ready` still work.

**Rollback:** delete the nine records above at Registro.br and remove the custom domain in the Pages settings.

## Notes
- `waitlist/config.js` holds the public URL of the Supabase function (no key). The function currently allows any origin;
  restricting it to `https://novoeu.app.br` is an optional hardening step, done in the function, not here.
- `img/og.png` (link preview) and `img/apple-touch-icon.png` were drawn from the app's artwork and fonts with headless Chrome.
- AdMob reads `app-ads.txt` from the **root** domain (`https://novoeu.app.br/app-ads.txt`); set the same domain as the
  developer website in App Store Connect.

## Leaving the waitlist
Every message sent to the waitlist must carry a link `https://novoeu.app.br/waitlist/sair/?t=<unsubscribe_token>`, where the token is the
row's `unsubscribe_token` in Supabase (`public.waitlist`). The page posts it to the `waitlist-unsubscribe` Edge Function, which deletes the
row (the token proves the address is the person's, so nobody can remove somebody else). The function source lives in Supabase, not in this
public repo. Someone who has no message can ask by e-mail and the row is deleted by hand.
