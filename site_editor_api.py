import hashlib
import json
import re

from flask import Blueprint, jsonify, request, Response
from mysql.connector import errors as mysql_errors

import site_content
import site_renderer


DRAFT_ID = 1
DRAFT_SELECT = (
    "SELECT document_json, document_sha256, version, updated_by, updated_at "
    "FROM site_editor_drafts WHERE id = %s"
)
PREVIEW_ROUTE = "/api/admin/site-editor/preview/"
PUBLIC_ONLY_PAGE_FILES = {
    "login.html",
    "login_empresa.html",
    "login_admin.html",
    "login_cliente.html",
    "contato.html",
    "contato-legado.html",
    "base-conhecimento.html",
    "BaseConhecimento.html",
    "manutencao.html",
    "AtivarEmpresa.html",
    "EsqueciSenha.html",
}
_PREVIEW_HREF_PATTERN = re.compile(r'href="([^"]*)"')


def _canonical_json(document):
    return json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _document_sha256(document_json):
    return hashlib.sha256(document_json.encode("utf-8")).hexdigest()


def _serialize_timestamp(value):
    return value.isoformat() if value else None


def _draft_payload(row, document):
    return {
        "exists": True,
        "version": int(row["version"]),
        "document": document,
        "sha256": row.get("document_sha256"),
        "updatedBy": row.get("updated_by"),
        "updatedAt": _serialize_timestamp(row.get("updated_at")),
    }


def _empty_draft_payload():
    return {
        "exists": False,
        "version": 0,
        "document": site_content.default_document(),
        "sha256": None,
        "updatedBy": None,
        "updatedAt": None,
    }


def _load_draft(cursor):
    cursor.execute(DRAFT_SELECT, (DRAFT_ID,))
    return cursor.fetchone()


def _load_validated_draft(cursor):
    row = _load_draft(cursor)
    if not row:
        return _empty_draft_payload(), site_content.default_document()
    document = json.loads(row["document_json"])
    return _draft_payload(row, document), site_content.validate_document(document)


def _preview_href_rewriter(document):
    draft_files = {page.get("file") for page in document.get("pages", []) if page.get("file")}
    allowed_files = site_content.ALLOWED_PAGE_FILES

    def replace(match):
        href = match.group(1)
        if not href or href.startswith(("#", "http://", "https://", "mailto:", "tel:", "data:")):
            return match.group(0)
        candidate = href[2:] if href.startswith("./") else href
        path_part = candidate.split("?", 1)[0].split("#", 1)[0]
        suffix = candidate[len(path_part):]
        if "/" in path_part:
            return match.group(0)
        if path_part in draft_files or path_part in allowed_files:
            return f'href="{PREVIEW_ROUTE}{path_part}{suffix}"'
        if path_part in PUBLIC_ONLY_PAGE_FILES:
            return f'href="/{path_part}{suffix}"'
        if path_part.endswith(".html"):
            return f'href="{PREVIEW_ROUTE}{path_part}{suffix}"'
        return match.group(0)

    return replace


def _rewrite_preview_links(html, document):
    return _PREVIEW_HREF_PATTERN.sub(_preview_href_rewriter(document), html)


def create_site_editor_blueprint(open_database, token_payload):
    blueprint = Blueprint("site_editor", __name__)

    def admin_id_or_error():
        payload, error = token_payload("admin")
        if error:
            return None, error
        try:
            return int(payload["sub"]), None
        except (KeyError, TypeError, ValueError):
            return None, (jsonify({"success": False, "message": "Sessão administrativa inválida."}), 401)

    @blueprint.get("/api/admin/site-editor/draft")
    def get_site_editor_draft():
        _admin_id, error = admin_id_or_error()
        if error:
            return error
        connection = open_database()
        cursor = connection.cursor(dictionary=True)
        try:
            row = _load_draft(cursor)
            if not row:
                return jsonify({"success": True, "draft": _empty_draft_payload()})
            document = json.loads(row["document_json"])
            return jsonify({"success": True, "draft": _draft_payload(row, document)})
        except (TypeError, ValueError, json.JSONDecodeError):
            return jsonify({"success": False, "message": "Rascunho armazenado está corrompido."}), 500
        finally:
            cursor.close()
            connection.close()

    @blueprint.put("/api/admin/site-editor/draft")
    def put_site_editor_draft():
        admin_id, error = admin_id_or_error()
        if error:
            return error
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "message": "Corpo JSON inválido."}), 400
        raw_document = data.get("document")
        if raw_document is None:
            return jsonify({"success": False, "message": "Campo document é obrigatório."}), 400
        base_version = data.get("baseVersion")
        if not isinstance(base_version, int) or isinstance(base_version, bool) or base_version < 0:
            return jsonify({"success": False, "message": "Campo baseVersion inteiro >= 0 é obrigatório."}), 400
        try:
            document = site_content.validate_document(raw_document)
        except site_content.SiteContentError as exc:
            return jsonify({"success": False, "message": "Documento inválido.", "errors": exc.errors}), 400

        document_json = _canonical_json(document)
        document_hash = _document_sha256(document_json)
        page_count = len(document.get("pages", []))

        connection = open_database()
        cursor = connection.cursor(dictionary=True)
        try:
            connection.start_transaction()
            cursor.execute(
                "SELECT version FROM site_editor_drafts WHERE id = %s FOR UPDATE",
                (DRAFT_ID,),
            )
            row = cursor.fetchone()
            if row is None:
                if base_version != 0:
                    connection.rollback()
                    return jsonify({"success": False, "message": "Conflito de versão: o rascunho já foi alterado."}), 409
                try:
                    cursor.execute(
                        "INSERT INTO site_editor_drafts "
                        "(id, document_json, document_sha256, version, updated_by) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (DRAFT_ID, document_json, document_hash, 1, admin_id),
                    )
                except mysql_errors.IntegrityError:
                    connection.rollback()
                    return jsonify({"success": False, "message": "Conflito de versão: o rascunho já foi alterado."}), 409
                new_version = 1
                operation = "create"
            else:
                current_version = int(row["version"])
                if base_version != current_version:
                    connection.rollback()
                    return jsonify({"success": False, "message": "Conflito de versão: recarregue o rascunho antes de salvar."}), 409
                cursor.execute(
                    "UPDATE site_editor_drafts "
                    "SET document_json = %s, document_sha256 = %s, version = %s, updated_by = %s "
                    "WHERE id = %s AND version = %s",
                    (document_json, document_hash, current_version + 1, admin_id, DRAFT_ID, current_version),
                )
                if cursor.rowcount == 0:
                    connection.rollback()
                    return jsonify({"success": False, "message": "Conflito de versão: recarregue o rascunho antes de salvar."}), 409
                new_version = current_version + 1
                operation = "update"

            cursor.execute(
                "INSERT INTO site_editor_draft_versions "
                "(version, operation, document_json, document_sha256, admin_id) "
                "VALUES (%s, %s, %s, %s, %s)",
                (new_version, operation, document_json, document_hash, admin_id),
            )
            cursor.execute(
                "INSERT INTO admin_audit_log (admin_id, action, entity_type, entity_id, details_json) "
                "VALUES (%s, %s, %s, %s, %s)",
                (
                    admin_id,
                    "site_editor_draft_save",
                    "site_editor_draft",
                    new_version,
                    json.dumps(
                        {
                            "operation": operation,
                            "version": new_version,
                            "sha256": document_hash,
                            "pageCount": page_count,
                            "baseVersion": base_version,
                        },
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                ),
            )
            connection.commit()
            draft = {
                "exists": True,
                "version": new_version,
                "document": document,
                "sha256": document_hash,
                "updatedBy": admin_id,
                "updatedAt": None,
            }
            return jsonify({"success": True, "operation": operation, "draft": draft})
        except Exception:
            connection.rollback()
            return jsonify({"success": False, "message": "Não foi possível salvar o rascunho."}), 500
        finally:
            cursor.close()
            connection.close()

    @blueprint.get("/api/admin/site-editor/preview")
    def list_site_editor_preview():
        _admin_id, error = admin_id_or_error()
        if error:
            return error
        connection = open_database()
        cursor = connection.cursor(dictionary=True)
        try:
            draft, document = _load_validated_draft(cursor)
            pages = [
                {
                    "file": page["file"],
                    "title": page["title"],
                    "description": page["description"],
                    "url": f"/api/admin/site-editor/preview/{page['file']}",
                }
                for page in document.get("pages", [])
            ]
            return jsonify({"success": True, "preview": {"version": draft["version"], "pages": pages}})
        except (TypeError, ValueError, json.JSONDecodeError, site_content.SiteContentError):
            return jsonify({"success": False, "message": "Rascunho armazenado está corrompido."}), 500
        finally:
            cursor.close()
            connection.close()

    @blueprint.get("/api/admin/site-editor/preview/<path:file_name>")
    def render_site_editor_preview(file_name):
        _admin_id, error = admin_id_or_error()
        if error:
            return error
        connection = open_database()
        cursor = connection.cursor(dictionary=True)
        try:
            draft, document = _load_validated_draft(cursor)
            page = next((item for item in document.get("pages", []) if item.get("file") == file_name), None)
            if page is None or file_name not in site_content.ALLOWED_PAGE_FILES:
                return jsonify({"success": False, "message": "Página de pré-visualização não encontrada."}), 404
            html = site_renderer.render_page(document, page)
            css = site_renderer.render_css(document)
            html = html.replace(
                '<link rel="stylesheet" href="./assets/site/site.css">',
                f"<style>{css}</style>",
                1,
            )
            html = html.replace('<script src="./assets/site/site.js"></script>', "", 1)
            html = _rewrite_preview_links(html, document)
            html = html.replace("<head>", '<head>\n  <base href="/">', 1)
            response = Response(html, mimetype="text/html")
            response.headers["Cache-Control"] = "no-store"
            return response
        except (TypeError, ValueError, json.JSONDecodeError, site_content.SiteContentError):
            return jsonify({"success": False, "message": "Rascunho armazenado está corrompido."}), 500
        finally:
            cursor.close()
            connection.close()

    return blueprint
