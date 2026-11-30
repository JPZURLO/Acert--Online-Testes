import re
from urllib.parse import urlsplit

SCHEMA_VERSION = 1
SITE_LANGUAGE = "pt-BR"

PILOT_PAGE_FILES = {"index.html", "QuemSomos.html", "solucoes.html"}
ALLOWED_PAGE_FILES = {
    "index.html",
    "QuemSomos.html",
    "solucoes.html",
    "NossosPlanos.html",
    "FAQ.html",
    "contato-prototipo.html",
    "PoliticaDePrivacidade.html",
    "SolicitarAcesso.html",
}

ALLOWED_SECTION_TYPES = {"hero", "rich_text", "cards", "cta"}
ALLOWED_BUTTON_VARIANTS = {"primary", "secondary"}
ALLOWED_HERO_VARIANTS = {"home", "page"}
ALLOWED_TEXT_VARIANTS = {"default", "soft"}
ALLOWED_CARD_COLUMNS = {2, 3, 4}

THEME_COLOR_KEYS = {
    "navy", "blue", "green", "ink", "muted", "line", "soft",
    "primary", "primaryDark", "accent",
}
ALLOWED_FONTS = {
    "inter": "Inter, 'Segoe UI', Arial, sans-serif",
    "system": "system-ui, -apple-system, 'Segoe UI', Arial, sans-serif",
    "arial": "Arial, sans-serif",
}
ALLOWED_SPACING = {
    "section": {"compact", "normal", "relaxed"},
    "container": {"narrow", "default", "wide"},
    "radius": {"small", "medium", "large"},
}

MEDIA_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MEDIA_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
PAGE_FILE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,80}\.html$")
SECTION_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,80}$")
ICON_PATTERN = re.compile(r"^fa-(?:solid|regular|brands) fa-[a-z0-9][a-z0-9-]{1,63}$")
COLOR_PATTERN = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
RELATIVE_PATH_PATTERN = re.compile(r"^[A-Za-z0-9_./#?=&%:+-]+$")
SAFE_MEDIA_PATH_PATTERN = re.compile(r"^[A-Za-z0-9_./-]+$")

MAX_TEXT_LENGTH = 2000
MAX_TITLE_LENGTH = 240
MAX_DESCRIPTION_LENGTH = 320
MAX_NAV_ITEMS = 12
MAX_LOGIN_ITEMS = 8
MAX_FOOTER_COLUMNS = 4
MAX_FOOTER_LINKS = 12
MAX_SECTIONS_PER_PAGE = 30
MAX_CARDS = 8
MAX_PARAGRAPHS = 12
MAX_ACTIONS = 4


class SiteContentError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _error(errors, path, message):
    errors.append(f"{path}: {message}")


def _require_keys(value, allowed, path, errors, required):
    if not isinstance(value, dict):
        _error(errors, path, "deve ser um objeto")
        return False
    unknown = sorted(set(value) - set(allowed))
    if unknown:
        _error(errors, path, f"campos não permitidos: {', '.join(unknown)}")
    missing = sorted(set(required) - set(value))
    if missing:
        _error(errors, path, f"campos obrigatórios ausentes: {', '.join(missing)}")
    return True


def _text(value, path, errors, *, required=True, max_length=MAX_TEXT_LENGTH):
    if value is None:
        if required:
            _error(errors, path, "é obrigatório")
        return ""
    if not isinstance(value, str):
        _error(errors, path, "deve ser texto")
        return ""
    cleaned = value.strip()
    if required and not cleaned:
        _error(errors, path, "não pode ser vazio")
    if len(cleaned) > max_length:
        _error(errors, path, f"excede {max_length} caracteres")
    if any(ord(char) < 32 and char not in "\n\t" for char in cleaned):
        _error(errors, path, "contém caracteres de controle inválidos")
    return cleaned


def _bool(value, path, errors, default=False):
    if value is None:
        return default
    if not isinstance(value, bool):
        _error(errors, path, "deve ser booleano")
        return default
    return value


def _int(value, path, errors, *, minimum, maximum, default=None):
    if value is None:
        return default
    if not isinstance(value, int) or isinstance(value, bool):
        _error(errors, path, "deve ser inteiro")
        return default
    if value < minimum or value > maximum:
        _error(errors, path, f"deve estar entre {minimum} e {maximum}")
        return default
    return value


def _choice(value, path, errors, choices, default=None):
    if value is None:
        return default
    if value not in choices:
        _error(errors, path, f"deve ser um de: {', '.join(sorted(choices))}")
        return default
    return value


def validate_href(value, path, errors):
    href = _text(value, path, errors, required=True, max_length=500)
    if not href:
        return ""
    lowered = href.lower()
    if lowered.startswith(("javascript:", "data:", "vbscript:", "file:")):
        _error(errors, path, "esquema não permitido")
        return ""
    if lowered.startswith("//"):
        _error(errors, path, "URLs protocol-relative não são permitidas")
        return ""
    if "://" in lowered:
        try:
            scheme = urlsplit(href).scheme.lower()
        except ValueError:
            scheme = ""
        if scheme != "https":
            _error(errors, path, "somente links https externos são permitidos")
            return ""
        return href
    if lowered.startswith(("mailto:", "tel:")):
        return href
    if href.startswith("#"):
        if len(href) == 1:
            _error(errors, path, "âncora vazia")
            return ""
        return href
    if ".." in href or not RELATIVE_PATH_PATTERN.fullmatch(href):
        _error(errors, path, "caminho relativo inválido")
        return ""
    return href


def validate_media_path(value, path, errors):
    media_path = _text(value, path, errors, required=True, max_length=300)
    if not media_path:
        return ""
    candidate = media_path[2:] if media_path.startswith("./") else media_path
    lowered = candidate.lower()
    if (
        candidate.startswith("/")
        or "\\" in candidate
        or "://" in lowered
        or lowered.startswith(("data:", "javascript:", "vbscript:", "file:"))
        or ".." in candidate.split("/")
    ):
        _error(errors, path, "caminho de mídia não autorizado")
        return ""
    if not candidate.startswith("assets/") or not SAFE_MEDIA_PATH_PATTERN.fullmatch(candidate):
        _error(errors, path, "mídia deve estar em assets/ com caminho seguro")
        return ""
    suffix = candidate.rsplit("/", 1)[-1]
    extension = "." + suffix.rsplit(".", 1)[-1].lower() if "." in suffix else ""
    if extension not in MEDIA_EXTENSIONS:
        _error(errors, path, "extensão de mídia não permitida")
        return ""
    return candidate


def _validate_link_item(item, path, errors, *, label_max=120):
    if not _require_keys(item, {"label", "href"}, path, errors, {"label", "href"}):
        return None
    label = _text(item.get("label"), f"{path}.label", errors, max_length=label_max)
    href = validate_href(item.get("href"), f"{path}.href", errors)
    if not label or not href:
        return None
    return {"label": label, "href": href}


def _validate_button(value, path, errors):
    if not _require_keys(value, {"label", "href", "variant"}, path, errors, {"label", "href"}):
        return None
    label = _text(value.get("label"), f"{path}.label", errors, max_length=120)
    href = validate_href(value.get("href"), f"{path}.href", errors)
    variant = _choice(value.get("variant"), f"{path}.variant", errors, ALLOWED_BUTTON_VARIANTS, "primary")
    if not label or not href:
        return None
    return {"label": label, "href": href, "variant": variant}


def _validate_actions(value, path, errors):
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_ACTIONS:
        _error(errors, path, f"deve ser uma lista de até {MAX_ACTIONS} ações")
        return []
    actions = []
    for index, item in enumerate(value):
        button = _validate_button(item, f"{path}[{index}]", errors)
        if button:
            actions.append(button)
    return actions


def _validate_icon(value, path, errors):
    icon = _text(value, path, errors, required=True, max_length=120)
    if icon and not ICON_PATTERN.fullmatch(icon):
        _error(errors, path, "ícone Font Awesome inválido")
        return ""
    return icon


def _validate_section(section, path, errors, media_ids):
    if not isinstance(section, dict):
        _error(errors, path, "seção deve ser um objeto")
        return None
    section_type = section.get("type")
    if section_type not in ALLOWED_SECTION_TYPES:
        _error(errors, f"{path}.type", "tipo de seção não suportado nesta etapa")
        return None

    common_allowed = {"id", "type", "enabled"}
    schemas = {
        "hero": common_allowed | {"kicker", "title", "lead", "actions", "mediaId", "variant", "align"},
        "rich_text": common_allowed | {"kicker", "title", "lead", "paragraphs", "variant", "align"},
        "cards": common_allowed | {"kicker", "title", "lead", "columns", "items"},
        "cta": common_allowed | {"title", "text", "button"},
    }
    required = {"type"}
    if section_type == "hero":
        required |= {"title"}
    elif section_type == "rich_text":
        required |= {"title"}
    elif section_type == "cards":
        required |= {"title", "items"}
    elif section_type == "cta":
        required |= {"title", "button"}
    if not _require_keys(section, schemas[section_type], path, errors, required):
        return None

    section_id = _text(section.get("id"), f"{path}.id", errors, required=False, max_length=80)
    if section_id and not SECTION_ID_PATTERN.fullmatch(section_id):
        _error(errors, f"{path}.id", "id de seção inválido")
        section_id = ""
    enabled = _bool(section.get("enabled"), f"{path}.enabled", errors, True)

    normalized = {"id": section_id, "type": section_type, "enabled": enabled}

    if section_type == "hero":
        normalized.update({
            "kicker": _text(section.get("kicker"), f"{path}.kicker", errors, required=False, max_length=120),
            "title": _text(section.get("title"), f"{path}.title", errors, max_length=MAX_TITLE_LENGTH),
            "lead": _text(section.get("lead"), f"{path}.lead", errors, required=False, max_length=600),
            "actions": _validate_actions(section.get("actions"), f"{path}.actions", errors),
            "mediaId": _text(section.get("mediaId"), f"{path}.mediaId", errors, required=False, max_length=80),
            "variant": _choice(section.get("variant"), f"{path}.variant", errors, ALLOWED_HERO_VARIANTS, "page"),
            "align": _choice(section.get("align"), f"{path}.align", errors, {"left", "center"}, "left"),
        })
        if normalized["mediaId"] and normalized["mediaId"] not in media_ids:
            _error(errors, f"{path}.mediaId", "mídia não registrada")
        if not normalized["title"]:
            return None
    elif section_type == "rich_text":
        paragraphs = section.get("paragraphs")
        normalized_paragraphs = []
        if paragraphs is not None:
            if not isinstance(paragraphs, list) or len(paragraphs) > MAX_PARAGRAPHS:
                _error(errors, f"{path}.paragraphs", f"deve ser uma lista de até {MAX_PARAGRAPHS} parágrafos")
            else:
                for index, paragraph in enumerate(paragraphs):
                    text = _text(paragraph, f"{path}.paragraphs[{index}]", errors, max_length=MAX_TEXT_LENGTH)
                    if text:
                        normalized_paragraphs.append(text)
        normalized.update({
            "kicker": _text(section.get("kicker"), f"{path}.kicker", errors, required=False, max_length=120),
            "title": _text(section.get("title"), f"{path}.title", errors, max_length=MAX_TITLE_LENGTH),
            "lead": _text(section.get("lead"), f"{path}.lead", errors, required=False, max_length=600),
            "paragraphs": normalized_paragraphs,
            "variant": _choice(section.get("variant"), f"{path}.variant", errors, ALLOWED_TEXT_VARIANTS, "default"),
            "align": _choice(section.get("align"), f"{path}.align", errors, {"left", "center"}, "center"),
        })
        if not normalized["title"]:
            return None
    elif section_type == "cards":
        items = section.get("items")
        normalized_items = []
        if not isinstance(items, list) or not items or len(items) > MAX_CARDS:
            _error(errors, f"{path}.items", f"deve ser uma lista de 1 a {MAX_CARDS} cards")
        else:
            for index, item in enumerate(items):
                item_path = f"{path}.items[{index}]"
                if not _require_keys(item, {"icon", "title", "text", "mediaId"}, item_path, errors, {"icon", "title", "text"}):
                    continue
                icon = _validate_icon(item.get("icon"), f"{item_path}.icon", errors)
                title = _text(item.get("title"), f"{item_path}.title", errors, max_length=160)
                text = _text(item.get("text"), f"{item_path}.text", errors, max_length=500)
                media_id = _text(item.get("mediaId"), f"{item_path}.mediaId", errors, required=False, max_length=80)
                if media_id and media_id not in media_ids:
                    _error(errors, f"{item_path}.mediaId", "mídia não registrada")
                if icon and title and text:
                    normalized_items.append({"icon": icon, "title": title, "text": text, "mediaId": media_id})
        normalized.update({
            "kicker": _text(section.get("kicker"), f"{path}.kicker", errors, required=False, max_length=120),
            "title": _text(section.get("title"), f"{path}.title", errors, max_length=MAX_TITLE_LENGTH),
            "lead": _text(section.get("lead"), f"{path}.lead", errors, required=False, max_length=600),
            "columns": _choice(section.get("columns"), f"{path}.columns", errors, ALLOWED_CARD_COLUMNS, 3),
            "items": normalized_items,
        })
        if not normalized["title"] or not normalized["items"]:
            return None
    elif section_type == "cta":
        button = _validate_button(section.get("button"), f"{path}.button", errors)
        normalized.update({
            "title": _text(section.get("title"), f"{path}.title", errors, max_length=MAX_TITLE_LENGTH),
            "text": _text(section.get("text"), f"{path}.text", errors, required=False, max_length=500),
            "button": button,
        })
        if not normalized["title"] or not button:
            return None

    return normalized


def _validate_media(document_media, path, errors):
    if document_media is None:
        return {}
    if not isinstance(document_media, dict):
        _error(errors, path, "deve ser um objeto")
        return {}
    normalized = {}
    for media_id, media in document_media.items():
        media_path = f"{path}.{media_id}"
        if not isinstance(media_id, str) or not MEDIA_ID_PATTERN.fullmatch(media_id):
            _error(errors, media_path, "id de mídia inválido")
            continue
        if not _require_keys(media, {"path", "alt", "width", "height"}, media_path, errors, {"path", "alt"}):
            continue
        media_path_value = validate_media_path(media.get("path"), f"{media_path}.path", errors)
        alt = _text(media.get("alt"), f"{media_path}.alt", errors, max_length=240)
        width = _int(media.get("width"), f"{media_path}.width", errors, minimum=1, maximum=10000)
        height = _int(media.get("height"), f"{media_path}.height", errors, minimum=1, maximum=10000)
        if media_path_value and alt:
            normalized[media_id] = {
                "path": media_path_value,
                "alt": alt,
                "width": width,
                "height": height,
            }
    return normalized


def _validate_header(header, media_ids, path, errors):
    if header is None:
        return {}
    allowed = {"logoMediaId", "homeHref", "nav", "loginLabel", "loginItems"}
    if not _require_keys(header, allowed, path, errors, {"homeHref", "nav", "loginItems"}):
        return {}
    logo_media_id = _text(header.get("logoMediaId"), f"{path}.logoMediaId", errors, required=False, max_length=80)
    if logo_media_id and logo_media_id not in media_ids:
        _error(errors, f"{path}.logoMediaId", "mídia não registrada")
    home_href = validate_href(header.get("homeHref"), f"{path}.homeHref", errors)
    nav = header.get("nav")
    normalized_nav = []
    if not isinstance(nav, list) or not nav or len(nav) > MAX_NAV_ITEMS:
        _error(errors, f"{path}.nav", f"deve ser uma lista de 1 a {MAX_NAV_ITEMS} itens")
    else:
        for index, item in enumerate(nav):
            link = _validate_link_item(item, f"{path}.nav[{index}]", errors)
            if link:
                normalized_nav.append(link)
    login_items = header.get("loginItems")
    normalized_login = []
    if not isinstance(login_items, list) or not login_items or len(login_items) > MAX_LOGIN_ITEMS:
        _error(errors, f"{path}.loginItems", f"deve ser uma lista de 1 a {MAX_LOGIN_ITEMS} itens")
    else:
        for index, item in enumerate(login_items):
            link = _validate_link_item(item, f"{path}.loginItems[{index}]", errors, label_max=160)
            if link:
                normalized_login.append(link)
    return {
        "logoMediaId": logo_media_id,
        "homeHref": home_href,
        "nav": normalized_nav,
        "loginLabel": _text(header.get("loginLabel"), f"{path}.loginLabel", errors, required=False, max_length=80) or "Login",
        "loginItems": normalized_login,
    }


def _validate_footer(footer, media_ids, path, errors):
    if footer is None:
        return {}
    allowed = {"brandMediaId", "brandText", "columns", "bottomText", "whatsappHref", "whatsappLabel"}
    if not _require_keys(footer, allowed, path, errors, {"brandText", "columns", "bottomText"}):
        return {}
    brand_media_id = _text(footer.get("brandMediaId"), f"{path}.brandMediaId", errors, required=False, max_length=80)
    if brand_media_id and brand_media_id not in media_ids:
        _error(errors, f"{path}.brandMediaId", "mídia não registrada")
    columns = footer.get("columns")
    normalized_columns = []
    if not isinstance(columns, list) or not columns or len(columns) > MAX_FOOTER_COLUMNS:
        _error(errors, f"{path}.columns", f"deve ser uma lista de 1 a {MAX_FOOTER_COLUMNS} colunas")
    else:
        for column_index, column in enumerate(columns):
            column_path = f"{path}.columns[{column_index}]"
            if not _require_keys(column, {"title", "links"}, column_path, errors, {"title", "links"}):
                continue
            title = _text(column.get("title"), f"{column_path}.title", errors, max_length=120)
            links = column.get("links")
            normalized_links = []
            if not isinstance(links, list) or len(links) > MAX_FOOTER_LINKS:
                _error(errors, f"{column_path}.links", f"deve ser uma lista de até {MAX_FOOTER_LINKS} links")
            else:
                for link_index, item in enumerate(links):
                    link = _validate_link_item(item, f"{column_path}.links[{link_index}]", errors)
                    if link:
                        normalized_links.append(link)
            if title:
                normalized_columns.append({"title": title, "links": normalized_links})
    whatsapp_href = (
        validate_href(footer.get("whatsappHref"), f"{path}.whatsappHref", errors)
        if footer.get("whatsappHref") is not None
        else ""
    )
    return {
        "brandMediaId": brand_media_id,
        "brandText": _text(footer.get("brandText"), f"{path}.brandText", errors, max_length=500),
        "columns": normalized_columns,
        "bottomText": _text(footer.get("bottomText"), f"{path}.bottomText", errors, max_length=240),
        "whatsappHref": whatsapp_href,
        "whatsappLabel": _text(footer.get("whatsappLabel"), f"{path}.whatsappLabel", errors, required=False, max_length=160) or "Fale conosco pelo WhatsApp",
    }


def _validate_theme(theme, path, errors):
    if theme is None:
        return {}
    allowed = {"colors", "font", "spacing"}
    if not _require_keys(theme, allowed, path, errors, {"colors", "font", "spacing"}):
        return {}
    colors = theme.get("colors")
    normalized_colors = {}
    if not isinstance(colors, dict):
        _error(errors, f"{path}.colors", "deve ser um objeto")
    else:
        unknown = sorted(set(colors) - THEME_COLOR_KEYS)
        if unknown:
            _error(errors, f"{path}.colors", f"cores não permitidas: {', '.join(unknown)}")
        for key in sorted(THEME_COLOR_KEYS):
            value = colors.get(key)
            color = _text(value, f"{path}.colors.{key}", errors, required=True, max_length=20)
            if color and not COLOR_PATTERN.fullmatch(color):
                _error(errors, f"{path}.colors.{key}", "cor deve ser hexadecimal (#rgb, #rrggbb ou #rrggbbaa)")
            normalized_colors[key] = color
    font = _choice(theme.get("font"), f"{path}.font", errors, set(ALLOWED_FONTS), "inter")
    spacing = theme.get("spacing")
    normalized_spacing = {}
    if not isinstance(spacing, dict):
        _error(errors, f"{path}.spacing", "deve ser um objeto")
    else:
        unknown = sorted(set(spacing) - set(ALLOWED_SPACING))
        if unknown:
            _error(errors, f"{path}.spacing", f"espaçamentos não permitidos: {', '.join(unknown)}")
        for key, choices in ALLOWED_SPACING.items():
            normalized_spacing[key] = _choice(
                spacing.get(key), f"{path}.spacing.{key}", errors, choices,
                "normal" if key == "section" else ("default" if key == "container" else "medium"),
            )
    return {"colors": normalized_colors, "font": font, "spacing": normalized_spacing}


def _validate_site(site, path, errors):
    if site is None:
        return {}
    allowed = {"name", "language", "description"}
    if not _require_keys(site, allowed, path, errors, {"name", "language", "description"}):
        return {}
    language = _choice(site.get("language"), f"{path}.language", errors, {SITE_LANGUAGE}, SITE_LANGUAGE)
    return {
        "name": _text(site.get("name"), f"{path}.name", errors, max_length=120),
        "language": language,
        "description": _text(site.get("description"), f"{path}.description", errors, max_length=MAX_DESCRIPTION_LENGTH),
    }


def _validate_pages(pages, media_ids, path, errors):
    if not isinstance(pages, list) or not pages:
        _error(errors, path, "deve ser uma lista não vazia de páginas")
        return []
    if len(pages) > len(ALLOWED_PAGE_FILES):
        _error(errors, path, f"excede o máximo de {len(ALLOWED_PAGE_FILES)} páginas")
        return []
    normalized_pages = []
    seen_files = set()
    section_ids = set()
    for page_index, page in enumerate(pages):
        page_path = f"{path}[{page_index}]"
        if not _require_keys(page, {"file", "title", "description", "sections"}, page_path, errors, {"file", "title", "description", "sections"}):
            continue
        file_name = _text(page.get("file"), f"{page_path}.file", errors, required=True, max_length=120)
        if file_name:
            if not PAGE_FILE_PATTERN.fullmatch(file_name):
                _error(errors, f"{page_path}.file", "nome de arquivo HTML inválido")
            elif file_name not in ALLOWED_PAGE_FILES:
                _error(errors, f"{page_path}.file", "página não permitida nesta etapa")
            elif file_name in seen_files:
                _error(errors, f"{page_path}.file", "página duplicada")
            seen_files.add(file_name)
        sections = page.get("sections")
        normalized_sections = []
        if not isinstance(sections, list) or not sections or len(sections) > MAX_SECTIONS_PER_PAGE:
            _error(errors, f"{page_path}.sections", f"deve ser uma lista de 1 a {MAX_SECTIONS_PER_PAGE} seções")
        else:
            for section_index, section in enumerate(sections):
                normalized = _validate_section(section, f"{page_path}.sections[{section_index}]", errors, media_ids)
                if normalized:
                    if normalized["id"] and normalized["id"] in section_ids:
                        _error(errors, f"{page_path}.sections[{section_index}].id", "id de seção duplicado")
                    if normalized["id"]:
                        section_ids.add(normalized["id"])
                    normalized_sections.append(normalized)
        if file_name and normalized_sections:
            normalized_pages.append({
                "file": file_name,
                "title": _text(page.get("title"), f"{page_path}.title", errors, max_length=MAX_TITLE_LENGTH),
                "description": _text(page.get("description"), f"{page_path}.description", errors, max_length=MAX_DESCRIPTION_LENGTH),
                "sections": normalized_sections,
            })
    return normalized_pages


def validate_document(document):
    errors = []
    if not isinstance(document, dict):
        raise SiteContentError(["documento deve ser um objeto"])
    allowed = {"version", "site", "theme", "header", "footer", "media", "pages"}
    _require_keys(document, allowed, "document", errors, {"version", "site", "theme", "pages"})
    version = document.get("version")
    if version != SCHEMA_VERSION:
        _error(errors, "document.version", f"deve ser {SCHEMA_VERSION}")

    media = _validate_media(document.get("media"), "document.media", errors)
    media_ids = set(media)
    normalized = {
        "version": SCHEMA_VERSION,
        "site": _validate_site(document.get("site"), "document.site", errors),
        "theme": _validate_theme(document.get("theme"), "document.theme", errors),
        "header": _validate_header(document.get("header"), media_ids, "document.header", errors),
        "footer": _validate_footer(document.get("footer"), media_ids, "document.footer", errors),
        "media": media,
        "pages": _validate_pages(document.get("pages"), media_ids, "document.pages", errors),
    }
    if normalized["site"].get("name") is not None and not normalized["site"].get("name"):
        _error(errors, "document.site.name", "não pode ser vazio")
    if normalized["footer"].get("brandText") is not None and not normalized["footer"].get("brandText"):
        _error(errors, "document.footer.brandText", "não pode ser vazio")
    if normalized["footer"].get("bottomText") is not None and not normalized["footer"].get("bottomText"):
        _error(errors, "document.footer.bottomText", "não pode ser vazio")
    if errors:
        raise SiteContentError(errors)
    return normalized


def default_document():
    return validate_document({
        "version": SCHEMA_VERSION,
        "site": {
            "name": "Online Teste",
            "language": SITE_LANGUAGE,
            "description": "Plataforma completa para criar, aplicar e acompanhar avaliações online.",
        },
        "theme": {
            "colors": {
                "navy": "#102443",
                "blue": "#2563eb",
                "green": "#08a84b",
                "ink": "#17233a",
                "muted": "#64748b",
                "line": "#dfe7f1",
                "soft": "#f4f7fb",
                "primary": "#0f6f73",
                "primaryDark": "#0b595d",
                "accent": "#61aeb1",
            },
            "font": "inter",
            "spacing": {"section": "normal", "container": "default", "radius": "medium"},
        },
        "header": {
            "logoMediaId": "logo",
            "homeHref": "index.html",
            "nav": [
                {"label": "Home", "href": "index.html"},
                {"label": "Sobre Nós", "href": "QuemSomos.html"},
                {"label": "Soluções", "href": "solucoes.html"},
                {"label": "Planos", "href": "NossosPlanos.html"},
            ],
            "loginLabel": "Login",
            "loginItems": [
                {"label": "Login Participantes", "href": "login.html"},
                {"label": "Login Empresa", "href": "login_empresa.html"},
                {"label": "Admin", "href": "login_admin.html"},
            ],
        },
        "footer": {
            "brandMediaId": "footer-logo",
            "brandText": "Avaliações online simples, práticas e seguras para empresas e participantes.",
            "columns": [
                {
                    "title": "Institucional",
                    "links": [
                        {"label": "Sobre nós", "href": "QuemSomos.html"},
                        {"label": "Soluções", "href": "solucoes.html"},
                        {"label": "Planos", "href": "NossosPlanos.html"},
                        {"label": "Contato", "href": "contato.html"},
                    ],
                },
                {
                    "title": "Contato",
                    "links": [
                        {"label": "+55 (11) 3562-5772", "href": "tel:+551135625772"},
                        {"label": "WhatsApp: +55 (11) 97082-2573", "href": "https://api.whatsapp.com/send?phone=5511970822573"},
                        {"label": "Política de Privacidade", "href": "PoliticaDePrivacidade.html"},
                        {"label": "Perguntas frequentes", "href": "FAQ.html"},
                    ],
                },
            ],
            "bottomText": "© 2026 Online Teste. Todos os direitos reservados.",
            "whatsappHref": "https://api.whatsapp.com/send?phone=5511970822573&text=Online%20Teste%20no%20Whatsapp",
            "whatsappLabel": "Fale conosco pelo WhatsApp",
        },
        "media": {
            "logo": {"path": "assets/images/Logo.png", "alt": "Online Teste"},
            "footer-logo": {"path": "assets/images/Logo_Online_Teste_Transparente.png", "alt": "Online Teste"},
        },
        "pages": [
            {
                "file": "index.html",
                "title": "Online Teste | Avaliações online simples e seguras",
                "description": "Plataforma completa para criar, aplicar e acompanhar avaliações online.",
                "sections": [
                    {
                        "id": "home-hero",
                        "type": "hero",
                        "enabled": True,
                        "kicker": "Centro de Testes",
                        "title": "Avaliações online simples, seguras e com a sua marca",
                        "lead": "Crie, aplique e acompanhe testes em uma plataforma completa para sua organização.",
                        "variant": "home",
                        "align": "left",
                        "actions": [
                            {"label": "Quero conhecer", "href": "solucoes.html", "variant": "primary"},
                            {"label": "Acessar plataforma", "href": "login_empresa.html", "variant": "secondary"},
                            {"label": "Solicitar acesso", "href": "SolicitarAcesso.html", "variant": "secondary"},
                        ],
                    },
                    {
                        "id": "home-cards",
                        "type": "cards",
                        "enabled": True,
                        "kicker": "Tudo em um só lugar",
                        "title": "Uma experiência completa de avaliação",
                        "lead": "Do primeiro cadastro à análise final, sua equipe trabalha com clareza e agilidade.",
                        "columns": 3,
                        "items": [
                            {"icon": "fa-solid fa-file-circle-plus", "title": "Crie avaliações", "text": "Monte testes personalizados, organize questões e publique quando estiver pronto."},
                            {"icon": "fa-solid fa-users", "title": "Gerencie participantes", "text": "Cadastre pessoas, acompanhe acessos e mantenha todas as informações organizadas."},
                            {"icon": "fa-solid fa-chart-line", "title": "Analise resultados", "text": "Visualize indicadores e transforme os resultados em decisões mais inteligentes."},
                        ],
                    },
                    {
                        "id": "home-cta",
                        "type": "cta",
                        "enabled": True,
                        "title": "Pronto para transformar suas avaliações?",
                        "text": "Conheça uma plataforma criada para simplificar todo o processo.",
                        "button": {"label": "Fale com um especialista", "href": "contato.html", "variant": "primary"},
                    },
                ],
            },
            {
                "file": "QuemSomos.html",
                "title": "Sobre Nós | Online Teste",
                "description": "Conheça o propósito, os valores e a trajetória da Online Teste.",
                "sections": [
                    {
                        "id": "about-hero",
                        "type": "hero",
                        "enabled": True,
                        "kicker": "Sobre a Online Teste",
                        "title": "Nosso propósito é impulsionar pessoas e organizações por meio de avaliações inteligentes.",
                        "lead": "O Centro de Testes Online Teste, parte do Grupo ACerT – Academia Brasileira de Certificações e Treinamentos, foi desenvolvido para transformar a forma como avaliações são realizadas.",
                        "variant": "page",
                        "align": "left",
                    },
                    {
                        "id": "about-values",
                        "type": "cards",
                        "enabled": True,
                        "kicker": "O que nos guia",
                        "title": "Valores presentes em cada entrega",
                        "columns": 4,
                        "items": [
                            {"icon": "fa-solid fa-shield-heart", "title": "Confiança", "text": "Relações transparentes e uma plataforma confiável."},
                            {"icon": "fa-solid fa-lightbulb", "title": "Inovação", "text": "Evolução constante para simplificar processos."},
                            {"icon": "fa-solid fa-medal", "title": "Excelência", "text": "Cuidado com cada detalhe da experiência."},
                            {"icon": "fa-solid fa-handshake", "title": "Transparência", "text": "Comunicação clara em todas as etapas."},
                        ],
                    },
                ],
            },
            {
                "file": "solucoes.html",
                "title": "Soluções | Online Teste",
                "description": "Soluções completas para criar, aplicar e analisar avaliações online.",
                "sections": [
                    {
                        "id": "solutions-hero",
                        "type": "hero",
                        "enabled": True,
                        "kicker": "Soluções Online Teste",
                        "title": "Soluções completas para cada etapa da avaliação",
                        "lead": "Mais autonomia para sua equipe, uma experiência melhor para o participante e dados claros para orientar decisões.",
                        "variant": "page",
                        "align": "left",
                    },
                    {
                        "id": "solutions-cards",
                        "type": "cards",
                        "enabled": True,
                        "kicker": "Tudo o que sua organização precisa",
                        "title": "Recursos conectados para avaliações simples",
                        "columns": 4,
                        "items": [
                            {"icon": "fa-solid fa-list-check", "title": "Testes personalizados", "text": "Crie questões, organize seções e ajuste a avaliação à sua necessidade."},
                            {"icon": "fa-solid fa-shield-halved", "title": "Aplicação segura", "text": "Controle acessos, períodos de disponibilidade e regras de aplicação."},
                            {"icon": "fa-solid fa-chart-pie", "title": "Relatórios detalhados", "text": "Acompanhe desempenho individual e indicadores gerais em um só lugar."},
                            {"icon": "fa-solid fa-palette", "title": "Personalização", "text": "Leve a identidade visual da sua organização para toda a experiência."},
                        ],
                    },
                    {
                        "id": "solutions-cta",
                        "type": "cta",
                        "enabled": True,
                        "title": "Encontre a solução ideal para sua organização",
                        "text": "Converse com um especialista e conheça as possibilidades.",
                        "button": {"label": "Quero conhecer", "href": "contato.html", "variant": "primary"},
                    },
                ],
            },
        ],
    })
