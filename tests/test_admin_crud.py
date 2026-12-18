"""
tests/test_admin_crud.py - Local CRUD & security tests for Local JSON Demo Mode.

Run with:
    python -m unittest discover -s tests -v
"""

import json
import os
import re
import shutil
import tempfile
import unittest

from werkzeug.security import generate_password_hash

from app import create_app


class AdminCrudTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        source_json = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data",
            "jewellery.json",
        )
        self.temp_json = os.path.join(self.temp_dir.name, "jewellery.json")
        shutil.copyfile(source_json, self.temp_json)

        self.test_password = "unit-test-only-password"
        self.app = create_app(
            {
                "TESTING": True,
                "STORAGE_MODE": "json",
                "JSON_DATA_FILE": self.temp_json,
                "SECRET_KEY": "unit-test-session-secret",
                "ADMIN_PASSWORD_HASH": generate_password_hash(self.test_password),
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _extract_csrf(self, html_bytes):
        html = html_bytes.decode("utf-8")
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        self.assertIsNotNone(match, "Expected csrf_token hidden input in HTML form")
        return match.group(1)

    def _login(self):
        login_page = self.client.get("/admin/login")
        self.assertEqual(login_page.status_code, 200)
        token = self._extract_csrf(login_page.data)
        resp = self.client.post(
            "/admin/login",
            data={"csrf_token": token, "password": self.test_password},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Admin Jewellery Dashboard", resp.data)
        return self._extract_csrf(resp.data)

    def test_requires_login_for_admin_pages(self):
        resp = self.client.get("/admin/", follow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/admin/login", resp.headers["Location"])

    def test_wrong_password_is_rejected(self):
        login_page = self.client.get("/admin/login")
        token = self._extract_csrf(login_page.data)
        resp = self.client.post(
            "/admin/login",
            data={"csrf_token": token, "password": "wrong-password"},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Incorrect password", resp.data)

    def test_csrf_is_enforced(self):
        resp = self.client.post(
            "/admin/login",
            data={"csrf_token": "invalid-token", "password": self.test_password},
        )
        self.assertEqual(resp.status_code, 400)

    def test_full_crud_lifecycle_in_json_mode(self):
        csrf = self._login()

        # CREATE
        add_page = self.client.get("/admin/add")
        self.assertEqual(add_page.status_code, 200)
        add_resp = self.client.post(
            "/admin/add",
            data={
                "csrf_token": csrf,
                "name": "Ruby Kemp Bridal Choker",
                "category": "Necklaces",
                "price": "142000",
                "image": "necklace.svg",
                "description": "Handcrafted antique choker with Kemp stones.",
                "featured": "true",
            },
            follow_redirects=True,
        )
        self.assertEqual(add_resp.status_code, 200)
        self.assertIn(b"Ruby Kemp Bridal Choker", add_resp.data)

        with open(self.temp_json, "r", encoding="utf-8") as f:
            items = json.load(f)
        created = next(i for i in items if i["name"] == "Ruby Kemp Bridal Choker")
        item_id = created["id"]

        # READ (public search + admin edit page)
        search_resp = self.client.get("/search?q=Choker&category=Necklaces")
        self.assertEqual(search_resp.status_code, 200)
        self.assertIn(b"Ruby Kemp Bridal Choker", search_resp.data)

        edit_page = self.client.get(f"/admin/edit/{item_id}")
        self.assertEqual(edit_page.status_code, 200)
        self.assertIn(b"142000", edit_page.data)

        # UPDATE
        edit_resp = self.client.post(
            f"/admin/edit/{item_id}",
            data={
                "csrf_token": csrf,
                "name": "Ruby Kemp Royal Choker",
                "category": "Necklaces",
                "price": "155000",
                "image": "necklace.svg",
                "description": "Updated antique bridal choker.",
            },
            follow_redirects=True,
        )
        self.assertEqual(edit_resp.status_code, 200)
        self.assertIn(b"Ruby Kemp Royal Choker", edit_resp.data)

        # DELETE
        del_resp = self.client.post(
            f"/admin/delete/{item_id}",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        self.assertEqual(del_resp.status_code, 200)
        self.assertNotIn(b"Ruby Kemp Royal Choker", del_resp.data)

        # LOGOUT
        logout_resp = self.client.post(
            "/admin/logout",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        self.assertEqual(logout_resp.status_code, 200)
        after_logout = self.client.get("/admin/", follow_redirects=False)
        self.assertEqual(after_logout.status_code, 302)


if __name__ == "__main__":
    unittest.main()
