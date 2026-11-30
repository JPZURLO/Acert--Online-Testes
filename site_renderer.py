import hashlib
import json
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import site_content

PROJECT_ROOT = Path(__file__).resolve().parent
FRONT_END_DIR = PROJECT_ROOT / "front-end"
SITE_STORAGE_DIR = PROJECT_ROOT / "site_storage"
RELEASES_DIR = SITE_STORAGE_DIR / "releases"
RELEASE_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,80}$")

SPACING_SECTION = {"compact": "64px", "normal": "96px", "relaxed": "124px"}
SPACING_CONTAINER = {"narrow": "980px", "default": "1160px", "wide": "1280px"}
SPACING_RADIUS = {"small": "10px", "medium": "17px", "large": "24px"}
CARD_COLUMNS_CLASS = {2: "two", 3: "", 4: "four"}


class SiteRenderError(ValueError):
    pass


def _e(value):
    return escape(str(value or ""), quote=True)


def _media_url(media):
    if not media:
        return ""
    return "./" + media["path"]


def _media_by_id(document, media_id):
    if not media_id:
        return None
    return document.get("media", {}).get(media_id)


def _css_variables(theme):
    colors = theme.get("colors", {})
    spacing = theme.get("spacing", {})
    font = site_content.ALLOWED_FONTS.get(theme.get("font"), site_content.ALLOWED_FONTS["inter"])
    mapping = {
        "--navy": colors.get("navy"),
        "--blue": colors.get("blue"),
        "--green": colors.get("green"),
        "--ink": colors.get("ink"),
        "--muted": colors.get("muted"),
        "--line": colors.get("line"),
        "--soft": colors.get("soft"),
        "--site-primary": colors.get("primary"),
        "--site-primary-dark": colors.get("primaryDark"),
        "--site-accent": colors.get("accent"),
        "--site-font": font,
        "--site-section-padding": SPACING_SECTION.get(spacing.get("section"), SPACING_SECTION["normal"]),
        "--site-container-width": SPACING_CONTAINER.get(spacing.get("container"), SPACING_CONTAINER["default"]),
        "--site-radius": SPACING_RADIUS.get(spacing.get("radius"), SPACING_RADIUS["medium"]),
    }
    return ";".join(f"{key}:{value}" for key, value in mapping.items() if value)


def render_css(document):
    theme = document.get("theme", {})
    variables = _css_variables(theme)
    return f""":root{{{variables}}}
body.public-page{{font-family:var(--site-font)}}
.site-container{{width:min(var(--site-container-width),calc(100% - 40px))}}
.content-section{{padding:var(--site-section-padding) 0}}
.site-card{{border-radius:var(--site-radius)}}
.plan-card,.integration-card,.contact-card,.contact-highlight{{border-radius:var(--site-radius)}}
.card-grid.two{{grid-template-columns:repeat(2,minmax(0,1fr))}}
.rich-paragraph{{max-width:760px;margin:0 auto 14px;color:var(--muted);font-size:17px}}
.rich-paragraph:last-child{{margin-bottom:0}}
.rich-text-left .rich-paragraph{{margin-inline:0;text-align:left}}
.hero-media{{width:min(520px,100%);margin:auto}}
.hero-media img{{width:100%;height:auto;display:block;border-radius:var(--site-radius);box-shadow:0 24px 60px rgba(15,39,68,.16)}}
@media(max-width:720px){{.card-grid.two{{grid-template-columns:1fr}}.content-section{{padding:calc(var(--site-section-padding) * .72) 0}}}}
"""


def render_js():
    return """(function(){'use strict';document.documentElement.classList.add('site-js-enabled');})();\n"""


def _render_header(document):
    header = document.get("header")
    if not header or not header.get("nav"):
        return ""
    logo_media = _media_by_id(document, header.get("logoMediaId"))
    logo_html = ""
    if logo_media:
        attrs = [f'src="{_e(_media_url(logo_media))}"', f'alt="{_e(logo_media.get("alt"))}"', 'class="public-logo"']
        if logo_media.get("width"):
            attrs.append(f'width="{logo_media["width"]}"')
        if logo_media.get("height"):
            attrs.append(f'height="{logo_media["height"]}"')
        logo_html = f'<img {" ".join(attrs)}>'
    nav_items = "".join(
        f'<li><a class="public-nav-link" href="{_e(item["href"])}">{_e(item["label"])}</a></li>'
        for item in header.get("nav", [])
    )
    login_items = "".join(
        f'<li><a class="public-login-option" href="{_e(item["href"])}">{_e(item["label"])}</a></li>'
        for item in header.get("loginItems", [])
    )
    return f"""<header class="public-header">
  <a class="public-logo-link" href="{_e(header.get("homeHref") or "index.html")}" aria-label="{_e(document.get('site', {}).get('name') or 'Online Teste')} - Página inicial">{logo_html}</a>
  <nav class="public-navigation" aria-label="Navegação principal"><ul class="public-nav-list">
    {nav_items}
    <li class="public-login-dropdown"><button class="public-login-trigger" type="button" aria-haspopup="true" aria-expanded="false" aria-controls="public-login-menu"><i class="fa-solid fa-user" aria-hidden="true"></i> {_e(header.get("loginLabel") or "Login")} <i class="fa-solid fa-chevron-down" aria-hidden="true"></i></button><ul class="public-login-menu" id="public-login-menu">{login_items}</ul></li>
  </ul></nav>
</header>"""


def _render_footer(document):
    footer = document.get("footer")
    if not footer or not footer.get("brandText"):
        return ""
    brand_media = _media_by_id(document, footer.get("brandMediaId"))
    brand_html = ""
    if brand_media:
        brand_html = f'<img class="footer-logo" src="{_e(_media_url(brand_media))}" alt="{_e(brand_media.get("alt"))}">'
    columns = []
    for column in footer.get("columns", []):
        links = "".join(f'<li><a href="{_e(link["href"])}">{_e(link["label"])}</a></li>' for link in column.get("links", []))
        columns.append(f'<div class="footer-column"><h3>{_e(column.get("title"))}</h3><ul class="footer-links">{links}</ul></div>')
    whatsapp_href = footer.get("whatsappHref") or "https://api.whatsapp.com/send?phone=5511970822573"
    whatsapp_label = footer.get("whatsappLabel") or "Fale conosco pelo WhatsApp"
    fab = (
        f'<a class="whatsapp-fab" href="{_e(whatsapp_href)}" target="_blank" rel="noopener" aria-label="{_e(whatsapp_label)}">'
        '<i class="fa-brands fa-whatsapp"></i></a>'
    )
    return f"""<footer class="public-footer"><div class="site-container"><div class="footer-grid"><div class="footer-brand">{brand_html}<p>{_e(footer.get("brandText"))}</p></div>{"".join(columns)}</div><div class="footer-bottom">{_e(footer.get("bottomText"))}</div></div></footer>{fab}"""


def _render_hero(section, document):
    kicker = f'<p class="site-kicker">{_e(section.get("kicker"))}</p>' if section.get("kicker") else ""
    lead = f"<p>{_e(section.get('lead'))}</p>" if section.get("lead") else ""
    actions = ""
    if section.get("actions"):
        buttons = []
        for action in section["actions"]:
            variant = " site-button secondary" if action.get("variant") == "secondary" else " site-button"
            buttons.append(f'<a class="{variant.strip()}" href="{_e(action["href"])}">{_e(action["label"])}</a>')
        actions = f'<div class="hero-actions">{"".join(buttons)}</div>'
    align_class = " hero-copy-centered" if section.get("align") == "center" else ""
    media = _media_by_id(document, section.get("mediaId"))
    media_html = ""
    if media:
        attrs = [f'src="{_e(_media_url(media))}"', f'alt="{_e(media.get("alt"))}"']
        if media.get("width"):
            attrs.append(f'width="{media["width"]}"')
        if media.get("height"):
            attrs.append(f'height="{media["height"]}"')
        media_html = f'<div class="hero-media"><img {" ".join(attrs)} loading="lazy"></div>'
    elif section.get("variant") == "home":
        media_html = '<div class="product-preview" aria-label="Prévia do painel da plataforma"><div class="preview-bar"><span></span><span></span><span></span></div><div class="preview-body"><div class="preview-sidebar"><i></i><i></i><i></i><i></i></div><div class="preview-content"><div class="preview-heading"></div><div class="preview-stats"><div class="preview-stat"></div><div class="preview-stat"></div><div class="preview-stat"></div></div><div class="preview-chart"><span></span><span></span><span></span><span></span><span></span></div></div></div><div class="preview-badge"><i class="fa-solid fa-circle-check"></i> Avaliação publicada</div></div>'
    copy = f'<div class="hero-copy{align_class}">{kicker}<h1 class="site-title">{_e(section.get("title"))}</h1>{lead}{actions}</div>'
    section_class = "home-hero" if section.get("variant") == "home" else "page-hero"
    return f'<section class="{section_class}"><div class="site-container hero-grid">{copy}{media_html}</div></section>'


def _render_rich_text(section):
    kicker = f'<p class="site-kicker" style="text-align:center">{_e(section.get("kicker"))}</p>' if section.get("kicker") else ""
    lead = f'<p class="section-lead">{_e(section.get("lead"))}</p>' if section.get("lead") else ""
    paragraphs = "".join(f'<p class="rich-paragraph">{_e(paragraph)}</p>' for paragraph in section.get("paragraphs", []))
    variant_class = " soft-section" if section.get("variant") == "soft" else ""
    align_class = " rich-text-left" if section.get("align") == "left" else ""
    return f'<section class="content-section{variant_class}"><div class="site-container{align_class}">{kicker}<h2 class="section-title">{_e(section.get("title"))}</h2>{lead}{paragraphs}</div></section>'


def _render_cards(section, document):
    kicker = f'<p class="site-kicker" style="text-align:center">{_e(section.get("kicker"))}</p>' if section.get("kicker") else ""
    lead = f'<p class="section-lead">{_e(section.get("lead"))}</p>' if section.get("lead") else ""
    columns = section.get("columns", 3)
    column_class = f" {CARD_COLUMNS_CLASS[columns]}" if CARD_COLUMNS_CLASS.get(columns) else ""
    cards = []
    for item in section.get("items", []):
        media = _media_by_id(document, item.get("mediaId"))
        media_html = ""
        if media:
            media_html = f'<img class="card-media" src="{_e(_media_url(media))}" alt="{_e(media.get("alt"))}" loading="lazy">'
        cards.append(
            f'<article class="site-card">{media_html}<div class="card-icon"><i class="{_e(item.get("icon"))}"></i></div><h3>{_e(item.get("title"))}</h3><p>{_e(item.get("text"))}</p></article>'
        )
    return f'<section class="content-section"><div class="site-container">{kicker}<h2 class="section-title">{_e(section.get("title"))}</h2>{lead}<div class="card-grid{column_class}">{"".join(cards)}</div></div></section>'


def _render_cta(section):
    button = section.get("button") or {}
    variant = " site-button secondary" if button.get("variant") == "secondary" else " site-button"
    text = f"<p>{_e(section.get('text'))}</p>" if section.get("text") else ""
    return f'<section class="cta-band"><div class="site-container cta-inner"><div><h2>{_e(section.get("title"))}</h2>{text}</div><a class="{variant.strip()}" href="{_e(button.get("href"))}">{_e(button.get("label"))}</a></div></section>'


SECTION_RENDERERS = {
    "hero": _render_hero,
    "rich_text": _render_rich_text,
    "cards": _render_cards,
    "cta": _render_cta,
}


def render_page(document, page):
    sections = []
    for section in page.get("sections", []):
        if not section.get("enabled", True):
            continue
        renderer = SECTION_RENDERERS.get(section.get("type"))
        if renderer is None:
            continue
        if section.get("type") in {"hero", "cards"}:
            sections.append(renderer(section, document))
        else:
            sections.append(renderer(section))
    scripts = ["./js/public-navigation.js?v=3", "./js/public-i18n.js?v=1"]
    if page.get("file") == "index.html":
        scripts.insert(1, "./js/public-contact.js?v=1")
    scripts.append("./assets/site/site.js")
    script_tags = "".join(f'<script src="{_e(src)}"></script>' for src in scripts)
    site = document.get("site", {})
    return f"""<!DOCTYPE html>
<html lang="{_e(site.get('language') or 'pt-BR')}">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="{_e(page.get('description'))}">
  <title>{_e(page.get('title'))}</title>
  <link rel="shortcut icon" href="./assets/images/Logo.ico" type="image/x-icon">
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.2/css/all.min.css">
  <link rel="stylesheet" href="./css/public-navigation.css?v=5"><link rel="stylesheet" href="./css/public-site.css?v=4"><link rel="stylesheet" href="./css/public-i18n.css?v=1"><link rel="stylesheet" href="./assets/site/site.css">
</head>
<body class="public-page">
{_render_header(document)}
<main>
  {"".join(sections)}
</main>
{_render_footer(document)}
{script_tags}
</body></html>
"""


def _ensure_output_dir(output_dir):
    target = Path(output_dir).expanduser().resolve()
    front_end = FRONT_END_DIR.resolve()
    try:
        target.relative_to(front_end)
    except ValueError:
        pass
    else:
        raise SiteRenderError("o diretório de release não pode estar dentro de front-end/")
    if target.exists() and target.is_file():
        raise SiteRenderError("o diretório de release deve ser uma pasta")
    if target.exists() and any(target.iterdir()):
        raise SiteRenderError("o diretório de release deve estar vazio ou não existir")
    target.mkdir(parents=True, exist_ok=True)
    return target


def _write_text(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def render_release(document, output_dir):
    validated = site_content.validate_document(document)
    target = _ensure_output_dir(output_dir)
    files = []
    for page in validated.get("pages", []):
        file_name = page["file"]
        html = render_page(validated, page)
        path = target / file_name
        _write_text(path, html)
        files.append({"path": file_name, "sha256": hashlib.sha256(html.encode("utf-8")).hexdigest()})
    css = render_css(validated)
    js = render_js()
    _write_text(target / "assets" / "site" / "site.css", css)
    _write_text(target / "assets" / "site" / "site.js", js)
    files.extend(
        [
            {"path": "assets/site/site.css", "sha256": hashlib.sha256(css.encode("utf-8")).hexdigest()},
            {"path": "assets/site/site.js", "sha256": hashlib.sha256(js.encode("utf-8")).hexdigest()},
        ]
    )
    manifest = {
        "schemaVersion": validated.get("version"),
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "site": validated.get("site", {}).get("name"),
        "files": files,
        "documentSha256": hashlib.sha256(json.dumps(validated, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
    }
    _write_text(target / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return {"outputDir": str(target), "manifest": manifest}


def release_dir_name(version=None):
    if version is None:
        version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    name = f"v{version}".lower()
    if not RELEASE_NAME_PATTERN.fullmatch(name):
        raise SiteRenderError("nome de release inválido")
    return name


def render_release_in_storage(document, release_name=None):
    name = release_name or release_dir_name()
    if not RELEASE_NAME_PATTERN.fullmatch(name):
        raise SiteRenderError("nome de release inválido")
    output_dir = RELEASES_DIR / name
    return render_release(document, output_dir)
