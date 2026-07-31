"""Automated tests for SupervisorLink, using only Python's built-in
unittest module (see testclient.py for the hand-rolled WSGI test client).

Each test case gets its own temporary sqlite database file so tests are
fully isolated from one another.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db as db_module
import sessions
from app import create_app

try:
    from testclient import TestClient
except ImportError:
    from tests.testclient import TestClient


class SupervisorLinkTestCase(unittest.TestCase):
    def setUp(self):
        sessions.SESSION_STORE.clear()
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.app = create_app(db_path=self.db_path)
        self.client = TestClient(self.app)

    def tearDown(self):
        os.remove(self.db_path)

    # -- helpers --

    def db(self):
        return db_module.get_connection(self.db_path)

    def register(self, email="staff@port.ac.uk", password="password123", name="Dr Test Staff", title="Dr"):
        return self.client.post_follow(
            "/register",
            data={"title": title, "name": name, "email": email, "password": password, "confirm_password": password},
        )

    def login(self, email="staff@port.ac.uk", password="password123"):
        return self.client.post_follow("/login", data={"email": email, "password": password})

    def logout(self):
        return self.client.get_follow("/logout")

    # ---------------- Home ----------------

    def test_home_page_loads(self):
        result = self.client.get("/")
        self.assertEqual(result["status"], "200 OK")
        self.assertIn(b"SupervisorLink", result["body"])

    # ---------------- Registration & login ----------------

    def test_staff_can_register_and_login(self):
        self.register()
        conn = self.db()
        user = db_module.get_user_by_email(conn, "staff@port.ac.uk")
        self.assertIsNotNone(user)

        result = self.login()
        self.assertEqual(result["status"], "200 OK")
        self.assertIn(b"Dr Test Staff", result["body"])

    def test_registration_rejects_duplicate_email(self):
        self.register()
        result = self.register()
        self.assertIn(b"already exists", result["body"])

    def test_registration_rejects_short_password(self):
        result = self.client.post_follow(
            "/register",
            data={
                "title": "Dr", "name": "Dr Short Password", "email": "short@port.ac.uk",
                "password": "123", "confirm_password": "123",
            },
        )
        self.assertIn(b"at least 6 characters", result["body"])

    def test_registration_rejects_mismatched_passwords(self):
        result = self.client.post_follow(
            "/register",
            data={
                "title": "Dr", "name": "Dr Mismatch", "email": "mismatch@port.ac.uk",
                "password": "password123", "confirm_password": "different123",
            },
        )
        self.assertIn(b"do not match", result["body"])

    def test_login_requires_correct_password(self):
        self.register()
        result = self.client.post_follow("/login", data={"email": "staff@port.ac.uk", "password": "wrongpass"})
        self.assertIn(b"Invalid email or password", result["body"])

    def test_dashboard_requires_login(self):
        result = self.client.get_follow("/staff/dashboard")
        self.assertIn(b"Please log in", result["body"])

    # ---------------- Use case: Add / Update / Delete Area of Interest ----------------

    def test_staff_can_add_area_of_interest(self):
        self.register()
        self.login()
        result = self.client.post_follow(
            "/staff/areas/add", data={"name": "Data Analysis", "description": "Working with structured data."}
        )
        self.assertIn(b"Data Analysis", result["body"])

    def test_add_area_requires_name(self):
        self.register()
        self.login()
        result = self.client.post_follow("/staff/areas/add", data={"name": "", "description": "Missing a name"})
        self.assertIn(b"required", result["body"])

    def test_staff_can_update_area_of_interest(self):
        self.register()
        self.login()
        self.client.post_follow("/staff/areas/add", data={"name": "Graph Theory", "description": "Original"})

        conn = self.db()
        area_id = conn.execute("SELECT id FROM areas_of_interest WHERE name = ?", ("Graph Theory",)).fetchone()["id"]

        result = self.client.post_follow(
            f"/staff/areas/{area_id}/edit",
            data={"name": "Graph Theory & Networks", "description": "Updated description"},
        )
        self.assertIn(b"Graph Theory &amp; Networks", result["body"])

    def test_staff_can_delete_area_of_interest(self):
        self.register()
        self.login()
        self.client.post_follow("/staff/areas/add", data={"name": "Software Maintenance", "description": ""})

        conn = self.db()
        area_id = conn.execute(
            "SELECT id FROM areas_of_interest WHERE name = ?", ("Software Maintenance",)
        ).fetchone()["id"]

        result = self.client.post_follow(f"/staff/areas/{area_id}/delete")
        self.assertIn(b"deleted", result["body"].lower())

        conn = self.db()
        self.assertIsNone(db_module.get_area(conn, area_id))

    def test_staff_cannot_edit_another_staffs_area(self):
        self.register(email="owner@port.ac.uk")
        self.login(email="owner@port.ac.uk")
        self.client.post_follow("/staff/areas/add", data={"name": "Machine Learning", "description": ""})

        conn = self.db()
        area_id = conn.execute(
            "SELECT id FROM areas_of_interest WHERE name = ?", ("Machine Learning",)
        ).fetchone()["id"]

        self.logout()
        self.register(email="intruder@port.ac.uk")
        self.login(email="intruder@port.ac.uk")

        result = self.client.post(f"/staff/areas/{area_id}/edit", data={"name": "Hacked", "description": ""})
        self.assertEqual(result["status"], "403 Forbidden")

    # ---------------- Use case: Add / Update / Delete Project Idea ----------------

    def test_staff_can_add_project_idea(self):
        self.register()
        self.login()
        result = self.client.post_follow(
            "/staff/ideas/add",
            data={"title": "Recommender System", "description": "Build a recommender system.", "area_id": ""},
        )
        self.assertIn(b"Recommender System", result["body"])

    def test_add_idea_requires_title_and_description(self):
        self.register()
        self.login()
        result = self.client.post_follow(
            "/staff/ideas/add", data={"title": "", "description": "", "area_id": ""}
        )
        self.assertIn(b"required", result["body"])

    def test_staff_can_update_project_idea(self):
        self.register()
        self.login()
        self.client.post_follow(
            "/staff/ideas/add", data={"title": "Old Title", "description": "Old description", "area_id": ""}
        )

        conn = self.db()
        idea_id = conn.execute("SELECT id FROM project_ideas WHERE title = ?", ("Old Title",)).fetchone()["id"]

        result = self.client.post_follow(
            f"/staff/ideas/{idea_id}/edit",
            data={"title": "New Title", "description": "New description", "area_id": ""},
        )
        self.assertIn(b"New Title", result["body"])

    def test_staff_can_delete_project_idea(self):
        self.register()
        self.login()
        self.client.post_follow(
            "/staff/ideas/add", data={"title": "Chatbot", "description": "Build a chatbot.", "area_id": ""}
        )

        conn = self.db()
        idea_id = conn.execute("SELECT id FROM project_ideas WHERE title = ?", ("Chatbot",)).fetchone()["id"]

        result = self.client.post_follow(f"/staff/ideas/{idea_id}/delete")
        self.assertIn(b"deleted", result["body"].lower())

        conn = self.db()
        self.assertIsNone(db_module.get_idea(conn, idea_id))

    def test_staff_cannot_delete_another_staffs_idea(self):
        self.register(email="owner2@port.ac.uk")
        self.login(email="owner2@port.ac.uk")
        self.client.post_follow(
            "/staff/ideas/add",
            data={"title": "Protected Idea", "description": "Should not be deletable by others.", "area_id": ""},
        )

        conn = self.db()
        idea_id = conn.execute("SELECT id FROM project_ideas WHERE title = ?", ("Protected Idea",)).fetchone()["id"]

        self.logout()
        self.register(email="intruder2@port.ac.uk")
        self.login(email="intruder2@port.ac.uk")

        result = self.client.post(f"/staff/ideas/{idea_id}/delete")
        self.assertEqual(result["status"], "403 Forbidden")

    def test_idea_can_be_linked_to_an_area(self):
        self.register()
        self.login()
        self.client.post_follow("/staff/areas/add", data={"name": "Cyber Security", "description": ""})

        conn = self.db()
        area_id = conn.execute("SELECT id FROM areas_of_interest WHERE name = ?", ("Cyber Security",)).fetchone()["id"]

        self.client.post_follow(
            "/staff/ideas/add",
            data={"title": "Intrusion Detection", "description": "Build an IDS.", "area_id": str(area_id)},
        )

        conn = self.db()
        idea_row = conn.execute("SELECT * FROM project_ideas WHERE title = ?", ("Intrusion Detection",)).fetchone()
        self.assertEqual(idea_row["area_id"], area_id)

    # ---------------- Use case: Browse / Search Staff Profiles ----------------

    def test_student_can_browse_staff_profiles(self):
        self.register(email="browse@port.ac.uk", name="Dr Browse Test")
        self.login(email="browse@port.ac.uk")
        self.client.post_follow("/staff/areas/add", data={"name": "Cyber Security", "description": ""})
        self.logout()

        result = self.client.get("/browse")
        self.assertEqual(result["status"], "200 OK")
        self.assertIn(b"Dr Browse Test", result["body"])

    def test_student_can_search_staff_by_area(self):
        self.register(email="search@port.ac.uk", name="Dr Search Test")
        self.login(email="search@port.ac.uk")
        self.client.post_follow("/staff/areas/add", data={"name": "Graph Theory", "description": ""})
        self.logout()

        result = self.client.get("/browse?q=Graph")
        self.assertIn(b"Dr Search Test", result["body"])

        result = self.client.get("/browse?q=Nonexistent")
        self.assertNotIn(b"Dr Search Test", result["body"])

    def test_search_also_matches_staff_name(self):
        self.register(email="named@port.ac.uk", name="Dr Uniquename")
        self.login(email="named@port.ac.uk")
        self.logout()

        result = self.client.get("/browse?q=Uniquename")
        self.assertIn(b"Dr Uniquename", result["body"])

    # ---------------- Use case: View Staff Profile Details ----------------

    def test_view_staff_profile_shows_project_ideas(self):
        self.register(email="profile@port.ac.uk", name="Dr Profile Test")
        self.login(email="profile@port.ac.uk")
        self.client.post_follow(
            "/staff/ideas/add", data={"title": "Visible Idea", "description": "Should show on profile.", "area_id": ""}
        )

        conn = self.db()
        staff_id = db_module.get_user_by_email(conn, "profile@port.ac.uk")["id"]

        self.logout()
        result = self.client.get(f"/profile/{staff_id}")
        self.assertIn(b"Visible Idea", result["body"])

    def test_view_nonexistent_profile_returns_404(self):
        result = self.client.get("/profile/9999")
        self.assertEqual(result["status"], "404 Not Found")


if __name__ == "__main__":
    unittest.main()

