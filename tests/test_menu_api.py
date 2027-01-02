import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import database


class MenuApiTests(unittest.TestCase):

  def setUp(self):
    self.temp_dir = tempfile.TemporaryDirectory()
    self.previous_cwd = os.getcwd()
    os.chdir(self.temp_dir.name)
    self.database_url_patch = patch.object(database, "DATABASE_URL", None)
    self.database_url_patch.start()
    database.init_db()
    database.seed_sample_businesses_and_menus()
    self.client = TestClient(app)

  def tearDown(self):
    self.database_url_patch.stop()
    os.chdir(self.previous_cwd)
    self.temp_dir.cleanup()

  def test_get_existing_business_menu_returns_items(self):
    response = self.client.get("/businesses/101/menu")
    self.assertEqual(response.status_code, 200)
    data = response.json()
    self.assertEqual(len(data), 2)
    self.assertEqual(data[0]["name"], "Chocolate Cake")
    self.assertEqual(data[0]["price"], 800.0)

  def test_get_business_with_empty_menu_returns_empty_list(self):
    conn = database.get_connection()
    try:
      cursor = conn.cursor()
      cursor.execute(
          "INSERT INTO businesses (id, name, business_type) VALUES (?, ?, ?)",
          (303, "Empty Cafe", "cafe"),
      )
      conn.commit()
    finally:
      conn.close()

    response = self.client.get("/businesses/303/menu")
    self.assertEqual(response.status_code, 200)
    self.assertEqual(response.json(), [])

  def test_get_nonexistent_business_returns_404(self):
    response = self.client.get("/businesses/9999/menu")
    self.assertEqual(response.status_code, 404)
    self.assertEqual(response.json()["detail"], "Business not found")

  def test_invalid_business_id_returns_422(self):
    response = self.client.get("/businesses/abc/menu")
    self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
  unittest.main()
