import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, client, url, **data):
        page = client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf" value="(\w+)"', page).group(1)
        return client.post(url, data={**data, "csrf": token})

    def user(self, name):
        client = self.app.test_client()
        self.post(client, "/register", username=name, password="password123")
        self.post(client, "/login", username=name, password="password123")
        return client

    def test_pages_and_private_data(self):
        alice, bob = self.user("alice"), self.user("bobby")
        self.post(alice, "/journal", content="alice secret")
        self.post(alice, "/schedule", title="exam", date="2027-01-05")
        self.post(alice, "/reminders", text="wake early")
        self.post(alice, "/reminders/1/toggle")
        for url in ("/", "/journal", "/schedule", "/reminders"):
            self.assertEqual(alice.get(url).status_code, 200)
        self.assertNotIn(b"alice secret", bob.get("/journal").data)
        self.post(bob, "/journal/1/delete")
        self.assertIn(b"alice secret", alice.get("/journal").data)
        self.post(alice, "/journal/1/delete")
        self.assertNotIn(b"alice secret", alice.get("/journal").data)

    def test_delete_removes_the_clicked_item(self):
        client = self.user("carol")
        self.post(client, "/journal", content="older-entry")
        self.post(client, "/journal", content="newer-entry")
        self.post(client, "/journal/2/delete")
        page = client.get("/journal").data
        self.assertIn(b"older-entry", page)
        self.assertNotIn(b"newer-entry", page)

    def test_protection(self):
        client = self.app.test_client()
        self.assertEqual(client.get("/journal").status_code, 302)
        self.assertEqual(client.post("/login", data={}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
