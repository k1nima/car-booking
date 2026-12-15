import os
import tempfile
from app import app, init_db


def run_tests():
    # Створюємо тимчасову БД для тестів, щоб не змінювати основну aquashine.db
    fd, temp_db = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    app.config["DATABASE"] = temp_db
    init_db()

    try:
        client = app.test_client()

        # 1. Головна сторінка та 404
        assert client.get("/").status_code == 200
        assert client.get("/nonexistent-page").status_code == 404

        # 2. Захист /admin без сесії
        resp = client.get("/admin")
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

        # 3. Створення запису на /booking та захист від дублювання часу
        booking_payload = {
            "service_id": "2",
            "car_type": "Середнє авто",
            "car_model": "Honda Accord",
            "date": "2026-12-20",
            "time": "13:00",
            "client_name": "Тестовий Клієнт",
            "phone": "+380671112233",
        }
        r1 = client.post("/booking", data=booking_payload, follow_redirects=True)
        assert "Запис успішно створено" in r1.get_data(as_text=True)

        r2 = client.post("/booking", data=booking_payload, follow_redirects=True)
        assert "вже зайнятий" in r2.get_data(as_text=True)

        # 4. Вхід адміністратора (перевірка хешу пароля)
        r_login = client.post("/login", data={"username": "admin", "password": "aquashine2026"}, follow_redirects=True)
        assert "Сесію адміністратора розпочато" in r_login.get_data(as_text=True)
        assert "Honda Accord" in r_login.get_data(as_text=True)

        # 5. Редагування запису (Update)
        r_edit = client.post(
            "/admin/edit/3",
            data={**booking_payload, "status": "Виконано"},
            follow_redirects=True,
        )
        assert "успішно оновлено" in r_edit.get_data(as_text=True)

        # 6. Видалення запису (Delete)
        r_del = client.post("/admin", data={"action": "delete", "booking_id": "3"}, follow_redirects=True)
        assert "видалено з бази даних" in r_del.get_data(as_text=True)

        # 7. Підписка та відписка
        r_sub = client.post("/subscribe", data={"email": "test@aquashine.dp.ua"}, follow_redirects=True)
        assert "test@aquashine.dp.ua" in r_sub.get_data(as_text=True)
        r_unsub = client.post("/unsubscribe", follow_redirects=True)
        assert "скасовано" in r_unsub.get_data(as_text=True)

        print("ALL TESTS PASSED SUCCESSFULLY!")
    finally:
        if os.path.exists(temp_db):
            os.remove(temp_db)


if __name__ == "__main__":
    run_tests()
