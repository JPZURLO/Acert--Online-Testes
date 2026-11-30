import json
import re
import tempfile
import unittest
from pathlib import Path

import site_content
import site_renderer


ROOT = Path(__file__).resolve().parents[1]
FRONT_END = ROOT / "front-end"
PILOT_PAGES = ("index.html", "QuemSomos.html", "solucoes.html")


class SiteContentSchemaTests(unittest.TestCase):
    def test_default_document_validates_pilot_pages(self):
        document = site_content.validate_document(site_content.default_document())
        self.assertEqual(document["version"], site_content.SCHEMA_VERSION)
        self.assertEqual([page["file"] for page in document["pages"]], list(PILOT_PAGES))
        self.assertTrue(all(page["sections"] for page in document["pages"]))

    def test_rejects_non_object_and_wrong_schema_version(self):
        with self.assertRaises(site_content.SiteContentError):
            site_content.validate_document([])
        document = site_content.default_document()
        document["version"] = 99
        with self.assertRaises(site_content.SiteContentError):
            site_content.validate_document(document)

    def test_rejects_invalid_theme_unknown_fields_and_bad_color(self):
        document = site_content.default_document()
        document["theme"]["colors"]["primary"] = "javascript:alert(1)"
        document["theme"]["unknown"] = True
        with self.assertRaises(site_content.SiteContentError) as ctx:
            site_content.validate_document(document)
        message = " ".join(ctx.exception.errors)
        self.assertIn("colors.primary", message)
        self.assertIn("não permitidos", message)

    def test_rejects_disallowed_page_file_and_duplicate_pages(self):
        document = site_content.default_document()
        document["pages"][0]["file"] = "login.html"
        with self.assertRaises(site_content.SiteContentError):
            site_content.validate_document(document)

        document = site_content.default_document()
        document["pages"].append(dict(document["pages"][0]))
        with self.assertRaises(site_content.SiteContentError):
            site_content.validate_document(document)

    def test_rejects_duplicate_section_ids_across_pages(self):
        document = site_content.default_document()
        document["pages"][1]["sections"][0]["id"] = document["pages"][0]["sections"][0]["id"]
        with self.assertRaises(site_content.SiteContentError) as ctx:
            site_content.validate_document(document)
        self.assertTrue(any("id de seção duplicado" in error for error in ctx.exception.errors))

    def test_rejects_unsupported_section_and_invalid_icon_or_href(self):
        document = site_content.default_document()
        document["pages"][0]["sections"].append({"type": "script", "enabled": True})
        with self.assertRaises(site_content.SiteContentError):
            site_content.validate_document(document)

        document = site_content.default_document()
        document["pages"][0]["sections"][1]["items"][0]["icon"] = "<script>alert(1)</script>"
        document["pages"][0]["sections"][2]["button"]["href"] = "javascript:alert(1)"
        with self.assertRaises(site_content.SiteContentError) as ctx:
            site_content.validate_document(document)
        message = " ".join(ctx.exception.errors)
        self.assertIn("ícone Font Awesome inválido", message)
        self.assertIn("esquema não permitido", message)

    def test_validate_href_blocks_unsafe_schemes_and_paths(self):
        errors = []
        for href in (
            "javascript:alert(1)",
            "data:text/html;base64,AAAA",
            "//evil.example/path",
            "http://example.com",
            "../private/file",
            "",
        ):
            site_content.validate_href(href, "test.href", errors)
        self.assertTrue(errors)
        self.assertEqual(site_content.validate_href("https://example.com/x", "ok", []), "https://example.com/x")
        self.assertEqual(site_content.validate_href("index.html", "rel", []), "index.html")

    def test_validate_media_path_blocks_external_traversal_and_bad_extension(self):
        errors = []
        for media_path in (
            "https://evil.example/x.png",
            "../assets/images/logo.png",
            "assets/../secret.png",
            "assets/images/logo.svg",
            "front-end/assets/images/logo.png",
            "/assets/images/logo.png",
        ):
            site_content.validate_media_path(media_path, "test.media", errors)
        self.assertTrue(errors)
        self.assertEqual(
            site_content.validate_media_path("assets/images/logo.png", "ok", []),
            "assets/images/logo.png",
        )


class SiteRendererTests(unittest.TestCase):
    def test_render_page_escapes_content_and_has_no_inline_scripts(self):
        document = site_content.default_document()
        page = document["pages"][0]
        page["title"] = 'Título <script>alert("x")</script> "aspas"'
        page["sections"][0]["title"] = "Hero <img src=x onerror=alert(1)>"
        page["sections"][1]["items"][0]["text"] = "Texto & <b>negrito</b> 'aspas'"

        html = site_renderer.render_page(document, page)
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", html)
        self.assertIn("Hero &lt;img src=x onerror=alert(1)&gt;", html)
        self.assertIn("Texto &amp; &lt;b&gt;negrito&lt;/b&gt; &#x27;aspas&#x27;", html)
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("javascript:", html)
        self.assertNotIn("data:", html)
        for tag in re.findall(r"<script\b[^>]*>", html):
            self.assertIn("src=", tag)

    def test_render_page_matches_public_contract_and_contact_script_only_on_index(self):
        document = site_content.default_document()
        index_html = site_renderer.render_page(document, document["pages"][0])
        about_html = site_renderer.render_page(document, document["pages"][1])

        for html in (index_html, about_html):
            self.assertIn('href="./css/public-navigation.css?v=5"', html)
            self.assertIn('href="./css/public-site.css?v=4"', html)
            self.assertIn('href="./css/public-i18n.css?v=1"', html)
            self.assertIn('src="./js/public-navigation.js?v=3"', html)
            self.assertIn('src="./js/public-i18n.js?v=1"', html)
            self.assertIn('src="./assets/site/site.js"', html)
            self.assertIn("font-awesome/6.5.2/css/all.min.css", html)
            self.assertIn('class="public-page"', html)
        self.assertIn('src="./js/public-contact.js?v=1"', index_html)
        self.assertNotIn("public-contact.js", about_html)
        self.assertIn("assets/site/site.css", index_html)

    def test_render_release_creates_isolated_files_and_manifest(self):
        document = site_content.default_document()
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "release-v1"
            result = site_renderer.render_release(document, output_dir)

            self.assertEqual(result["outputDir"], str(output_dir.resolve()))
            for page_file in PILOT_PAGES:
                self.assertTrue((output_dir / page_file).is_file())
            self.assertTrue((output_dir / "assets" / "site" / "site.css").is_file())
            self.assertTrue((output_dir / "assets" / "site" / "site.js").is_file())
            manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["schemaVersion"], site_content.SCHEMA_VERSION)
            self.assertEqual(manifest["site"], "Online Teste")
            paths = {item["path"] for item in manifest["files"]}
            self.assertTrue(set(PILOT_PAGES).issubset(paths))
            self.assertIn("assets/site/site.css", paths)
            self.assertIn("assets/site/site.js", paths)
            self.assertTrue(all(len(item["sha256"]) == 64 for item in manifest["files"]))
            self.assertEqual(len(manifest["documentSha256"]), 64)

    def test_render_release_refuses_front_end_and_non_empty_dirs(self):
        document = site_content.default_document()
        with self.assertRaises(site_renderer.SiteRenderError):
            site_renderer.render_release(document, FRONT_END / "site-editor-release-test")

        with tempfile.TemporaryDirectory() as tmp:
            occupied = Path(tmp) / "occupied"
            occupied.mkdir()
            (occupied / "existing.txt").write_text("occupied", encoding="utf-8")
            with self.assertRaises(site_renderer.SiteRenderError):
                site_renderer.render_release(document, occupied)
            self.assertEqual((occupied / "existing.txt").read_text(encoding="utf-8"), "occupied")

    def test_render_release_does_not_modify_front_end_pilot_files(self):
        document = site_content.default_document()
        before = {name: (FRONT_END / name).read_bytes() for name in PILOT_PAGES}
        with tempfile.TemporaryDirectory() as tmp:
            site_renderer.render_release(document, Path(tmp) / "release")
        after = {name: (FRONT_END / name).read_bytes() for name in PILOT_PAGES}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
