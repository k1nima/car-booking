import os
import re
import sqlite3
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from services_data import (
    INITIAL_SERVICES,
    PRICING_TABLE,
    HOW_IT_WORKS,
    REVIEWS,
    CAR_TYPE_SURCHARGE,
    BOOKING_STATUSES,
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "aquashine.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "aquashine-carwash-secret-2026")

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
PHONE_RE = re.compile(r"^\+?380\d{9}$")


# --- Робота з базою даних SQLite ---
def get_db():
    """Відкриває з'єднання з базою даних SQLite."""
    conn = sqlite3.connect(app.config.get("DATABASE", DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Створює таблиці зі schema.sql та додає початкові дані, якщо БД порожня."""
    conn = get_db()
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    # Додаємо адміністратора з хешованим паролем, якщо користувачів ще немає
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            ("admin", generate_password_hash("aquashine2026"), "admin"),
        )

    # Додаємо базові послуги, якщо таблиця порожня
    if conn.execute("SELECT COUNT(*) FROM services").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO services (code, title, description, price_from, duration, popular, features) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            INITIAL_SERVICES,
        )

    # Додаємо 2 тестові заявки для демонстрації панелі адміністратора
    if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO bookings (service_id, client_name, phone, car_model, car_type, visit_date, visit_time, total_price, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (2, "Іван Петренко", "+380671234567", "Toyota Camry", "Середнє авто", "2026-12-16", "10:00", 800, "Підтверджено"),
        )
        conn.execute(
            "INSERT INTO bookings (service_id, client_name, phone, car_model, car_type, visit_date, visit_time, total_price, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (1, "Олена Сидоренко", "+380509876543", "Kia Sportage", "Середнє авто", "2026-12-16", "11:30", 500, "Нова"),
        )

    conn.commit()
    conn.close()


def fetch_services(conn):
    """Повертає список послуг із БД у зручному форматі для шаблонів."""
    rows = conn.execute("SELECT * FROM services ORDER BY id").fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["popular"] = bool(item["popular"])
        item["features"] = item["features"].split("|")
        result.append(item)
    return result


# --- Декоратор захисту маршрутів ---
def login_required(view_func):
    """Перевіряє, чи авторизований адміністратор у поточній сесії."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if "admin_user" not in session:
            flash("Будь ласка, увійдіть у систему для доступу до панелі записів.", "error")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)
    return wrapped


# --- Допоміжна функція валідації заявки ---
def validate_booking_form(form, conn, exclude_id=None):
    errors = {}
    service_id = form.get("service_id", "").strip()
    car_type = form.get("car_type", "Середнє авто").strip()
    car_model = form.get("car_model", "").strip()
    visit_date = form.get("date", "").strip()
    visit_time = form.get("time", "10:00").strip()
    client_name = form.get("client_name", "").strip()
    phone = form.get("phone", "").strip()

    service = conn.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
    if not service:
        errors["service_id"] = "Оберіть коректний пакет послуг."
    if car_type not in CAR_TYPE_SURCHARGE:
        errors["car_type"] = "Оберіть клас автомобіля зі списку."
    if len(car_model) < 2 or len(car_model) > 50:
        errors["car_model"] = "Модель авто має містити від 2 до 50 символів."
    if not visit_date:
        errors["date"] = "Оберіть дату візиту."
    if len(client_name) < 3 or len(client_name) > 60:
        errors["client_name"] = "Ім'я клієнта має містити від 3 до 60 символів."
    if not PHONE_RE.match(phone):
        errors["phone"] = "Формат телефону: +380XXXXXXXXX (наприклад, +380671234567)."

    # Перевірка, чи не зайнятий обраний час
    if not errors:
        query = "SELECT id FROM bookings WHERE visit_date = ? AND visit_time = ? AND status != 'Скасовано'"
        params = [visit_date, visit_time]
        if exclude_id is not None:
            query += " AND id != ?"
            params.append(exclude_id)
        if conn.execute(query, params).fetchone():
            errors["date"] = f"Час {visit_date} о {visit_time} вже зайнятий. Оберіть інший слот."

    total_price = 0
    if service and car_type in CAR_TYPE_SURCHARGE:
        total_price = service["price_from"] + CAR_TYPE_SURCHARGE[car_type]

    cleaned = {
        "service_id": int(service["id"]) if service else 1,
        "car_type": car_type,
        "car_model": car_model,
        "date": visit_date,
        "time": visit_time,
        "client_name": client_name,
        "phone": phone,
        "total_price": total_price,
    }
    return errors, cleaned


# --- Маршрути веб-додатку ---
@app.route("/")
def index():
    conn = get_db()
    services = fetch_services(conn)
    conn.close()
    return render_template(
        "index.html",
        services=services,
        pricing_table=PRICING_TABLE,
        how_it_works=HOW_IT_WORKS,
        reviews=REVIEWS,
    )


@app.route("/booking", methods=["GET", "POST"])
def booking():
    conn = get_db()
    services = fetch_services(conn)
    errors = {}
    form_data = {
        "service_id": str(services[0]["id"]) if services else "1",
        "car_type": "Середнє авто",
        "car_model": "",
        "date": "2026-12-16",
        "time": "10:30",
        "client_name": "",
        "phone": "",
    }

    if request.method == "POST":
        form_data = {
            "service_id": request.form.get("service_id", "1"),
            "car_type": request.form.get("car_type", "Середнє авто"),
            "car_model": request.form.get("car_model", "").strip(),
            "date": request.form.get("date", "").strip(),
            "time": request.form.get("time", "10:30").strip(),
            "client_name": request.form.get("client_name", "").strip(),
            "phone": request.form.get("phone", "").strip(),
        }
        errors, cleaned = validate_booking_form(request.form, conn)
        if not errors:
            conn.execute(
                "INSERT INTO bookings (service_id, client_name, phone, car_model, car_type, visit_date, visit_time, total_price, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    cleaned["service_id"],
                    cleaned["client_name"],
                    cleaned["phone"],
                    cleaned["car_model"],
                    cleaned["car_type"],
                    cleaned["date"],
                    cleaned["time"],
                    cleaned["total_price"],
                    "Нова",
                ),
            )
            conn.commit()
            conn.close()
            flash(
                f"Запис успішно створено! Чекаємо вас {cleaned['date']} о {cleaned['time']}. "
                f"Орієнтовна сума: {cleaned['total_price']} грн.",
                "success",
            )
            return redirect(url_for("booking"))

    conn.close()
    return render_template("booking.html", services=services, errors=errors, form_data=form_data)


@app.route("/subscribe", methods=["POST"])
def subscribe():
    email = request.form.get("email", "").strip().lower()
    if not email:
        flash("Введіть адресу електронної пошти.", "error")
    elif len(email) > 120 or not EMAIL_RE.match(email):
        flash("Некоректний формат email (приклад: name@example.com).", "error")
    else:
        conn = get_db()
        conn.execute("INSERT OR IGNORE INTO subscribers (email) VALUES (?)", (email,))
        conn.commit()
        conn.close()
        session["subscribed_email"] = email
        flash(f"Підписку для {email} успішно оформлено!", "success")
    return redirect(url_for("index") + "#footer-subscribe")


@app.route("/unsubscribe", methods=["POST"])
def unsubscribe():
    email = session.pop("subscribed_email", None)
    if email:
        conn = get_db()
        conn.execute("DELETE FROM subscribers WHERE email = ?", (email,))
        conn.commit()
        conn.close()
        flash(f"Підписку для {email} скасовано.", "success")
    return redirect(url_for("index") + "#footer-subscribe")


@app.route("/login", methods=["GET", "POST"])
def login():
    if "admin_user" in session:
        return redirect(url_for("admin"))

    errors = {}
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if len(username) < 3:
            errors["username"] = "Логін має містити щонайменше 3 символи."
        if len(password) < 6:
            errors["password"] = "Пароль має містити щонайменше 6 символів."

        if not errors:
            conn = get_db()
            user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            conn.close()
            if user and check_password_hash(user["password_hash"], password):
                session["admin_user"] = user["username"]
                flash(f"Вітаємо, {user['username']}! Сесію адміністратора розпочато.", "success")
                return redirect(url_for("admin"))
            errors["form"] = "Невірний логін або пароль адміністратора."

    return render_template("login.html", errors=errors, username=username)


@app.route("/logout", methods=["POST"])
def logout():
    session.pop("admin_user", None)
    flash("Ви успішно вийшли із системи.", "success")
    return redirect(url_for("login"))


@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    conn = get_db()
    services = fetch_services(conn)
    errors = {}
    form_data = {
        "client_name": "",
        "phone": "",
        "car_model": "",
        "car_type": "Середнє авто",
        "service_id": str(services[0]["id"]) if services else "1",
        "date": "2026-12-16",
        "time": "12:00",
    }

    if request.method == "POST":
        action = request.form.get("action")

        if action == "delete":
            booking_id = request.form.get("booking_id")
            conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
            conn.commit()
            conn.close()
            flash(f"Запис #{booking_id} видалено з бази даних.", "success")
            return redirect(url_for("admin"))

        if action == "create":
            form_data = {
                "client_name": request.form.get("client_name", "").strip(),
                "phone": request.form.get("phone", "").strip(),
                "car_model": request.form.get("car_model", "").strip(),
                "car_type": request.form.get("car_type", "Середнє авто"),
                "service_id": request.form.get("service_id", "1"),
                "date": request.form.get("date", "2026-12-16"),
                "time": request.form.get("time", "12:00"),
            }
            errors, cleaned = validate_booking_form(request.form, conn)
            if not errors:
                conn.execute(
                    "INSERT INTO bookings (service_id, client_name, phone, car_model, car_type, visit_date, visit_time, total_price, status) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        cleaned["service_id"],
                        cleaned["client_name"],
                        cleaned["phone"],
                        cleaned["car_model"],
                        cleaned["car_type"],
                        cleaned["date"],
                        cleaned["time"],
                        cleaned["total_price"],
                        "Нова",
                    ),
                )
                conn.commit()
                conn.close()
                flash("Новий запис додано в базу даних.", "success")
                return redirect(url_for("admin"))

    # Фільтрація та пошук (Read)
    status_filter = request.args.get("status", "").strip()
    search_query = request.args.get("q", "").strip()

    sql = (
        "SELECT b.*, s.title AS service_title "
        "FROM bookings b JOIN services s ON b.service_id = s.id WHERE 1=1"
    )
    params = []
    if status_filter in BOOKING_STATUSES:
        sql += " AND b.status = ?"
        params.append(status_filter)
    if search_query:
        sql += " AND (b.client_name LIKE ? OR b.car_model LIKE ? OR b.phone LIKE ?)"
        like = f"%{search_query}%"
        params.extend([like, like, like])
    sql += " ORDER BY b.id DESC"

    bookings = conn.execute(sql, params).fetchall()
    conn.close()

    return render_template(
        "admin.html",
        admin_user=session["admin_user"],
        bookings=bookings,
        services=services,
        statuses=BOOKING_STATUSES,
        status_filter=status_filter,
        search_query=search_query,
        errors=errors,
        form_data=form_data,
    )


@app.route("/admin/edit/<int:booking_id>", methods=["GET", "POST"])
@login_required
def edit_booking(booking_id):
    conn = get_db()
    record = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if not record:
        conn.close()
        return render_template("404.html"), 404

    services = fetch_services(conn)
    errors = {}
    form_data = {
        "client_name": record["client_name"],
        "phone": record["phone"],
        "car_model": record["car_model"],
        "car_type": record["car_type"],
        "service_id": str(record["service_id"]),
        "date": record["visit_date"],
        "time": record["visit_time"],
        "status": record["status"],
    }

    if request.method == "POST":
        form_data = {
            "client_name": request.form.get("client_name", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "car_model": request.form.get("car_model", "").strip(),
            "car_type": request.form.get("car_type", "Середнє авто"),
            "service_id": request.form.get("service_id", "1"),
            "date": request.form.get("date", "").strip(),
            "time": request.form.get("time", "10:00").strip(),
            "status": request.form.get("status", "Нова").strip(),
        }
        errors, cleaned = validate_booking_form(request.form, conn, exclude_id=booking_id)
        if form_data["status"] not in BOOKING_STATUSES:
            errors["status"] = "Оберіть коректний статус."

        if not errors:
            conn.execute(
                "UPDATE bookings SET service_id = ?, client_name = ?, phone = ?, car_model = ?, "
                "car_type = ?, visit_date = ?, visit_time = ?, total_price = ?, status = ? WHERE id = ?",
                (
                    cleaned["service_id"],
                    cleaned["client_name"],
                    cleaned["phone"],
                    cleaned["car_model"],
                    cleaned["car_type"],
                    cleaned["date"],
                    cleaned["time"],
                    cleaned["total_price"],
                    form_data["status"],
                    booking_id,
                ),
            )
            conn.commit()
            conn.close()
            flash(f"Запис #{booking_id} успішно оновлено.", "success")
            return redirect(url_for("admin"))

    conn.close()
    return render_template(
        "edit_booking.html",
        booking_id=booking_id,
        services=services,
        statuses=BOOKING_STATUSES,
        errors=errors,
        form_data=form_data,
    )


# --- Сторінки помилок HTTP ---
@app.errorhandler(404)
def page_not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(500)
def internal_error(e):
    return render_template("500.html"), 500


# Ініціалізуємо БД при запуску модуля
init_db()

if __name__ == "__main__":
    app.run(debug=True)
