import os
import tempfile
import unittest

# Використовуємо ізольовану тимчасову БД для тестів
_tmp_fd, _tmp_db_path = tempfile.mkstemp(suffix=".db")
os.close(_tmp_fd)
os.environ["AQUASHINE_DB_PATH"] = _tmp_db_path

from app import app, init_db


class AquaShineTestCase(unittest.TestCase):
    def setUp(self):
        if os.path.exists(_tmp_db_path):
            os.remove(_tmp_db_path)
        init_db()
        app.config["TESTING"] = True
        self.client = app.test_client()

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(_tmp_db_path):
            os.remove(_tmp_db_path)

    def login_admin(self):
        return self.client.post(
            "/login",
            data={"username": "admin", "password": "aquashine2026"},
            follow_redirects=True,
        )

    def test_index_page(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("AquaShine", res.get_data(as_text=True))

    def test_booking_creation(self):
        res = self.client.post(
            "/booking",
            data={
                "service_name": "Стандартна мийка",
                "car_size": "Середнє авто",
                "car_model": "BMW 320d",
                "visit_date": "2026-12-20",
                "visit_time": "10:30",
                "client_name": "Максим Василенко",
                "phone": "+380668760073",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("800 грн", res.get_data(as_text=True))

    def test_add_and_delete_review(self):
        res = self.client.post(
            "/review/add",
            data={
                "author_name": "Сергій Коваленко",
                "car_model": "Skoda Octavia",
                "rating": "5",
                "comment": "Відмінний сервіс, швидко та якісно помили авто!",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("Дякуємо за ваш відгук", html)
        self.assertIn("Сергій Коваленко", html)

        # Перевірка видалення відгуку адміністратором
        self.login_admin()
        res_del = self.client.post("/admin/review/delete/4", follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertIn("Відгук #4 видалено", res_del.get_data(as_text=True))

    def test_admin_requires_login(self):
        res = self.client.get("/admin", follow_redirects=False)
        self.assertEqual(res.status_code, 302)
        self.assertIn("/login", res.headers["Location"])

    def test_admin_edit_catalog_price_and_reflect_on_site(self):
        self.login_admin()
        res = self.client.post(
            "/admin/service/edit/1",
            data={
                "name": "Експрес-мийка",
                "duration": "30 хв",
                "description": "Оновлений опис експрес-мийки.",
                "price_small": "420",
                "price_medium": "520",
                "price_large": "620",
                "features": "Безконтактне миття кузова\nСушіння мікрофіброю",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("Каталог оновлено", res.get_data(as_text=True))

        home_html = self.client.get("/").get_data(as_text=True)
        self.assertIn("420 грн", home_html)
        self.assertIn("30 хв", home_html)

    def test_admin_add_and_delete_service(self):
        self.login_admin()
        res_add = self.client.post(
            "/admin/service/add",
            data={
                "name": "Кераміка Pro",
                "duration": "4 год",
                "description": "Захисне керамічне покриття кузова.",
                "price_small": "3500",
                "price_medium": "4000",
                "price_large": "4500",
                "features": "Полірування\nНанесення кераміки",
                "is_popular": "1",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_add.status_code, 200)
        self.assertIn("Кераміка Pro", res_add.get_data(as_text=True))

        res_del = self.client.post("/admin/service/delete/4", follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertIn("Послугу видалено з каталогу", res_del.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
