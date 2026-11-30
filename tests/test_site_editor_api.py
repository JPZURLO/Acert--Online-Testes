import hashlib
import json
import unittest
from datetime import datetime
from pathlib import Path

os_env = __import__("os")
os_env.environ.setdefault("JWT_SECRET", "test_jwt_secret_32_bytes_minimum_string")
os_env.environ.setdefault("APP_ENV", "development")
os_env.environ.setdefault("DB_USER", "test")
os_env.environ.setdefault("DB_PASSWORD", "test")

from flask import Flask, jsonify

import site_content
from site_editor_api import create_site_editor_blueprint


ROOT = Path(__file__).resolve().parents[1]
FRONT_END = ROOT / "front-end"
PILOT_PAGES = ("index.html", "QuemSomos.html", "solucoes.html")


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self._result = None
        self.rowcount = 0
        self.lastrowid = None
        self.closed = False

    def execute(self, sql, params=()):
        normalized = " ".join(sql.split())
        self._result = None
        self.rowcount = 0
        self.lastrowid = None
        if "FROM site_editor_drafts" in normalized and "FOR UPDATE" in normalized:
            self._result = {"version": self.db["draft"]["version"]} if self.db["draft"] else None
        elif "SELECT document_json" in normalized and "FROM site_editor_drafts" in normalized:
            self._result = dict(self.db["draft"]) if self.db["draft"] else None
        elif "INSERT INTO site_editor_drafts" in normalized:
            _draft_id, document_json, document_hash, version, admin_id = params
            self.db["draft"] = {
                "document_json": document_json,
                "document_sha256": document_hash,
                "version": version,
                "updated_by": admin_id,
                "updated_at": datetime(2026, 1, 1, 12, 0, 0),
            }
            self.rowcount = 1
        elif "UPDATE site_editor_drafts" in normalized:
            document_json, document_hash, new_version, admin_id, _draft_id, expected_version = params
            if self.db["draft"] and self.db["draft"]["version"] == expected_version:
                self.db["draft"].update({
                    "document_json": document_json,
                    "document_sha256": document_hash,
                    "version": new_version,
                    "updated_by": admin_id,
                    "updated_at": datetime(2026, 1, 1, 12, 30, 0),
                })
                self.rowcount = 1
        elif "INSERT INTO site_editor_draft_versions" in normalized:
            version, operation, document_json, document_hash, admin_id = params
            self.db["versions"].append({
                "version": version,
                "operation": operation,
                "document_json": document_json,
                "document_sha256": document_hash,
                "admin_id": admin_id,
                "created_at": datetime(2026, 1, 1, 12, 30, 0),
            })
            self.lastrowid = len(self.db["versions"])
            self.rowcount = 1
        elif "INSERT INTO admin_audit_log" in normalized:
            admin_id, action, entity_type, entity_id, details_json = params
            self.db["audit"].append({
                "admin_id": admin_id,
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "details_json": details_json,
            })
            self.rowcount = 1
        return None

    def fetchone(self):
        return self._result

    def fetchall(self):
        return []

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, db):
        self.db = db
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self, dictionary=False):
        return FakeCursor(self.db)

    def start_transaction(self):
        pass

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def admin_token_payload(_expected):
    return {"sub": "1", "account_type": "admin"}, None


def forbidden_token_payload(_expected):
    return None, (jsonify({"success": False, "message": "Acesso não autorizado."}), 403)


class SiteEditorApiTests(unittest.TestCase):
    def make_app(self, db=None, token_payload=admin_token_payload, open_database=None):
        app = Flask(__name__)
        state = db if db is not None else {"draft": None, "versions": [], "audit": []}
        opener = open_database or (lambda: FakeConnection(state))
        app.register_blueprint(create_site_editor_blueprint(opener, token_payload))
        return app.test_client(), state

    def test_get_empty_draft_returns_default_document(self):
        client, _state = self.make_app()
        response = client.get("/api/admin/site-editor/draft")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["success"])
        draft = payload["draft"]
        self.assertFalse(draft["exists"])
        self.assertEqual(draft["version"], 0)
        self.assertEqual([page["file"] for page in draft["document"]["pages"]], list(PILOT_PAGES))

    def test_put_creates_then_updates_draft_with_history_and_audit(self):
        client, state = self.make_app()
        document = site_content.default_document()
        document["pages"][0]["sections"][0]["title"] = "Título editado pelo admin"

        create = client.put("/api/admin/site-editor/draft", json={"document": document, "baseVersion": 0})
        self.assertEqual(create.status_code, 200)
        created = create.get_json()
        self.assertTrue(created["success"])
        self.assertEqual(created["operation"], "create")
        self.assertEqual(created["draft"]["version"], 1)

        document["pages"][0]["sections"][0]["title"] = "Segundo título"
        update = client.put("/api/admin/site-editor/draft", json={"document": document, "baseVersion": 1})
        self.assertEqual(update.status_code, 200)
        updated = update.get_json()
        self.assertEqual(updated["operation"], "update")
        self.assertEqual(updated["draft"]["version"], 2)

        loaded = client.get("/api/admin/site-editor/draft").get_json()["draft"]
        self.assertTrue(loaded["exists"])
        self.assertEqual(loaded["version"], 2)
        self.assertEqual(loaded["document"]["pages"][0]["sections"][0]["title"], "Segundo título")
        self.assertEqual(len(state["versions"]), 2)
        self.assertEqual([item["operation"] for item in state["versions"]], ["create", "update"])
        self.assertEqual(len(state["audit"]), 2)
        self.assertTrue(all(item["action"] == "site_editor_draft_save" for item in state["audit"]))

    def test_put_rejects_invalid_document_before_database(self):
        def should_not_open():
            raise AssertionError("documento inválido não deve abrir o banco")

        client, _state = self.make_app(open_database=should_not_open)
        document = site_content.default_document()
        document["theme"]["colors"]["primary"] = "javascript:alert(1)"
        response = client.put("/api/admin/site-editor/draft", json={"document": document, "baseVersion": 0})
        self.assertEqual(response.status_code, 400)
        payload = response.get_json()
        self.assertFalse(payload["success"])
        self.assertIn("errors", payload)

    def test_put_requires_base_version_and_document(self):
        client, _state = self.make_app()
        self.assertEqual(client.put("/api/admin/site-editor/draft", json={"baseVersion": 0}).status_code, 400)
        self.assertEqual(client.put("/api/admin/site-editor/draft", json={"document": site_content.default_document()}).status_code, 400)

    def test_stale_base_version_returns_conflict(self):
        client, state = self.make_app()
        document = site_content.default_document()
        self.assertEqual(client.put("/api/admin/site-editor/draft", json={"document": document, "baseVersion": 0}).status_code, 200)
        document["site"]["name"] = "Online Teste Editado"
        conflict = client.put("/api/admin/site-editor/draft", json={"document": document, "baseVersion": 0})
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(state["draft"]["version"], 1)
        self.assertEqual(len(state["versions"]), 1)
        self.assertEqual(len(state["audit"]), 1)

    def test_non_admin_cannot_access_draft_or_preview(self):
        client, _state = self.make_app(token_payload=forbidden_token_payload)
        self.assertEqual(client.get("/api/admin/site-editor/draft").status_code, 403)
        self.assertEqual(client.put("/api/admin/site-editor/draft", json={"document": site_content.default_document(), "baseVersion": 0}).status_code, 403)
        self.assertEqual(client.get("/api/admin/site-editor/preview").status_code, 403)
        self.assertEqual(client.get("/api/admin/site-editor/preview/index.html").status_code, 403)

    def test_app_guard_blocks_write_without_csrf_and_preview_without_token(self):
        import server

        client = server.app.test_client()
        client.set_cookie(server.JWT_COOKIE_NAME, "invalid-but-present")
        blocked = client.put(
            "/api/admin/site-editor/draft",
            json={"document": site_content.default_document(), "baseVersion": 0},
        )
        self.assertEqual(blocked.status_code, 403)

        public_client = server.app.test_client()
        self.assertEqual(public_client.get("/api/admin/site-editor/preview").status_code, 401)
        self.assertEqual(public_client.get("/api/admin/site-editor/preview/index.html").status_code, 401)

    def test_preview_lists_and_renders_draft_without_touching_front_end(self):
        client, _state = self.make_app()
        document = site_content.default_document()
        document["pages"][0]["sections"][0]["title"] = "Preview <b>não executa</b>"
        self.assertEqual(client.put("/api/admin/site-editor/draft", json={"document": document, "baseVersion": 0}).status_code, 200)

        before = {page: file_hash(FRONT_END / page) for page in PILOT_PAGES}
        listing = client.get("/api/admin/site-editor/preview")
        self.assertEqual(listing.status_code, 200)
        preview = listing.get_json()["preview"]
        self.assertEqual(preview["version"], 1)
        self.assertEqual([page["file"] for page in preview["pages"]], list(PILOT_PAGES))

        response = client.get("/api/admin/site-editor/preview/index.html")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "text/html; charset=utf-8")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        html = response.get_data(as_text=True)
        self.assertIn("Preview &lt;b&gt;não executa&lt;/b&gt;", html)
        self.assertNotIn("Preview <b>não executa</b>", html)
        self.assertIn('<base href="/">', html)
        self.assertNotIn("./assets/site/site.js", html)
        self.assertIn("public-page", html)
        self.assertIn('href="/api/admin/site-editor/preview/QuemSomos.html"', html)
        self.assertIn('href="/api/admin/site-editor/preview/solucoes.html"', html)
        self.assertIn('href="/api/admin/site-editor/preview/NossosPlanos.html"', html)
        self.assertIn('href="/login.html"', html)
        self.assertIn("api.whatsapp.com/send?phone=5511970822573", html)
        self.assertIn('src="./js/public-navigation.js?v=3"', html)
        self.assertIn('href="./css/public-navigation.css?v=5"', html)
        self.assertNotIn('href="QuemSomos.html"', html)
        self.assertNotIn('href="./QuemSomos.html"', html)
        after = {page: file_hash(FRONT_END / page) for page in PILOT_PAGES}
        self.assertEqual(before, after)

    def test_preview_unknown_page_returns_404(self):
        client, _state = self.make_app()
        self.assertEqual(client.get("/api/admin/site-editor/preview/login.html").status_code, 404)
        self.assertEqual(client.get("/api/admin/site-editor/preview/NossosPlanos.html").status_code, 404)


if __name__ == "__main__":
    unittest.main()
