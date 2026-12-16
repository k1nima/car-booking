import os
import re
import sqlite3
from functools import wraps
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from services_data import AVAILABLE_TIMES, CAR_SIZES, DEFAULT_SERVICES

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "aquashine-secret-key-2026")


def get_db_path():
    return os.environ.get("AQUASHINE_DB_PATH", os.path.join(BASE_DIR, "aquashine.db"))


def get_db_connection():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    schema_path = os.path.join(BASE_DIR, "schema.sql")
    conn = get_db_connection()
    with open(schema_path, "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    # Створення адміністратора за замовчуванням
    admin_exists = conn.execute("SELECT id FROM admins WHERE username = ?", ("admin",)).fetchone()
    if not admin_exists:
        conn.execute(
            "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
            ("admin", generate_password_hash("aquashine2026")),
        )

    # Початкове наповнення каталогу послуг
    services_count = conn.execute("SELECT COUNT(*) FROM services").fetchone()[0]
    if services_count == 0:
        for srv in DEFAULT_SERVICES:
            conn.execute(
                """INSERT INTO services
                   (name, duration, description, price_small, price_medium, price_large, features, is_popular)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    srv["name"],
                    srv["duration"],
                    srv["description"],
                    srv["price_small"],
                    srv["price_medium"],
                    srv["price_large"],
                    "\n".join(srv["features"]),
                    srv["is_popular"],
                ),
            )

    # Демонстраційні записи в журналі бронювань
    bookings_count = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
    if bookings_count == 0:
        demo_bookings = [
            ("Стандартна мийка", "Середнє авто", "Toyota Camry", "2026-12-12", "10:00", "Іван Петренко", "+380671234567", 800, "Підтверджено"),
            ("Експрес-мийка", "Середнє авто", "Kia Sportage", "2026-12-12", "11:30", "Олена Сидоренко", "+380509876543", 450, "Очікує"),
        ]
        conn.executemany(
            """INSERT INTO bookings
               (service_name, car_size, car_model, visit_date, visit_time, client_name, phone, price, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            demo_bookings,
        )

    # Початкові відгуки клієнтів
    reviews_count = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
    if reviews_count == 0:
        demo_reviews = [
            (
                "Олександр Кравченко",
                "BMW X5",
                5,
                "Робив преміум-детейлінг перед продажем авто — кузов блищить як із салону, шкіра очищена без розводів. Записався онлайн без черг.",
            ),
            (
                "Марина Бондаренко",
                "Mazda CX-5",
                5,
                "Зручно, що одразу на сайті видно точну ціну під кросовер. Стандартну мийку виконали за 45 хвилин, результатом повністю задоволена.",
            ),
            (
                "Дмитро Ткаченко",
                "Volkswagen Passat",
                4,
                "Швидка експрес-мийка, ретельно висушили кузов і колісні диски. Зручний заїзд з проспекту Яворницького.",
            ),
        ]
        conn.executemany(
            "INSERT INTO reviews (author_name, car_model, rating, comment) VALUES (?, ?, ?, ?)",
            demo_reviews,
        )

    conn.commit()
    conn.close()


def serialize_service(row):
    features_list = [line.strip() for line in row["features"].splitlines() if line.strip()]
    return {
        "id": row["id"],
        "name": row["name"],
        "duration": row["duration"],
        "description": row["description"],
        "price_small": row["price_small"],
        "price_medium": row["price_medium"],
        "price_large": row["price_large"],
        "features": features_list,
        "features_raw": row["features"],
        "is_popular": bool(row["is_popular"]),
        "prices": {
            "Мале авто": row["price_small"],
            "Середнє авто": row["price_medium"],
            "Велике авто": row["price_large"],
        },
    }


def get_all_services(conn):
    rows = conn.execute("SELECT * FROM services ORDER BY id ASC").fetchall()
    return [serialize_service(r) for r in rows]


def calculate_price(conn, service_name, car_size):
    row = conn.execute("SELECT * FROM services WHERE name = ?", (service_name,)).fetchone()
    if not row:
        row = conn.execute("SELECT * FROM services ORDER BY id ASC LIMIT 1").fetchone()
    if not row:
        return 0
    if car_size == "Мале авто":
        return int(row["price_small"])
    if car_size == "Велике авто":
        return int(row["price_large"])
    return int(row["price_medium"])


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("admin_user"):
            flash("Увійдіть як адміністратор для доступу до панелі.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


@app.route("/")
def index():
    conn = get_db_connection()
    services = get_all_services(conn)
    reviews = conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()
    conn.close()

    reviews_count = len(reviews)
    avg_rating = round(sum(r["rating"] for r in reviews) / reviews_count, 1) if reviews_count else 5.0
    return render_template(
        "index.html",
        services=services,
        car_sizes=CAR_SIZES,
        reviews=reviews,
        reviews_count=reviews_count,
        avg_rating=avg_rating,
    )


@app.route("/review/add", methods=["POST"])
def add_review():
    author_name = request.form.get("author_name", "").strip()
    car_model = request.form.get("car_model", "").strip()
    comment = request.form.get("comment", "").strip()

    try:
        rating = int(request.form.get("rating", 5))
    except ValueError:
        rating = 0

    if len(author_name) < 2 or len(author_name) > 60 or len(comment) < 5 or len(comment) > 600 or rating < 1 or rating > 5:
        flash("Вкажіть ваше ім’я (від 2 символів), оцінку від 1 до 5 та текст відгуку.", "error")
        return redirect(url_for("index") + "#reviews")

    conn = get_db_connection()
    conn.execute(
        "INSERT INTO reviews (author_name, car_model, rating, comment) VALUES (?, ?, ?, ?)",
        (author_name, car_model, rating, comment),
    )
    conn.commit()
    conn.close()
    flash("Дякуємо за ваш відгук! Його опубліковано на сайті.", "success")
    return redirect(url_for("index") + "#reviews")


@app.route("/booking", methods=["GET", "POST"])
def booking():
    conn = get_db_connection()
    services = get_all_services(conn)
    valid_service_names = {s["name"] for s in services}
    valid_car_sizes = {c["name"] for c in CAR_SIZES}

    if request.method == "POST":
        service_name = request.form.get("service_name", "").strip()
        car_size = request.form.get("car_size", "").strip()
        car_model = request.form.get("car_model", "").strip()
        visit_date = request.form.get("visit_date", "").strip()
        visit_time = request.form.get("visit_time", "").strip()
        client_name = request.form.get("client_name", "").strip()
        phone = request.form.get("phone", "").strip()

        if (
            not service_name
            or service_name not in valid_service_names
            or car_size not in valid_car_sizes
            or not car_model
            or not visit_date
            or not visit_time
            or not client_name
            or not re.match(r"^\+?[0-9\s\-\(\)]{9,18}$", phone)
        ):
            conn.close()
            flash("Будь ласка, коректно заповніть усі обов’язкові поля форми.", "error")
            return redirect(url_for("booking"))

        price = calculate_price(conn, service_name, car_size)
        cur = conn.execute(
            """INSERT INTO bookings
               (service_name, car_size, car_model, visit_date, visit_time, client_name, phone, price, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (service_name, car_size, car_model, visit_date, visit_time, client_name, phone, price, "Новий"),
        )
        booking_id = cur.lastrowid
        conn.commit()
        conn.close()
        flash(f"Запис #{booking_id} успішно створено! Вартість послуги: {price} грн.", "success")
        return redirect(url_for("booking"))

    selected_service = request.args.get("service", "")
    if selected_service not in valid_service_names and services:
        selected_service = services[0]["name"]

    conn.close()
    return render_template(
        "booking.html",
        services=services,
        car_sizes=CAR_SIZES,
        times=AVAILABLE_TIMES,
        selected_service=selected_service,
    )


@app.route("/subscribe", methods=["POST"])
def subscribe():
    email = request.form.get("email", "").strip().lower()
    if not email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        flash("Введіть коректну адресу електронної пошти.", "error")
        return redirect(request.referrer or url_for("index"))

    conn = get_db_connection()
    conn.execute("INSERT OR IGNORE INTO subscribers (email) VALUES (?)", (email,))
    conn.commit()
    conn.close()
    session["subscribed_email"] = email
    flash(f"Дякуємо! Адресу {email} підписано на акції та знижки.", "success")
    return redirect(request.referrer or url_for("index"))


@app.route("/unsubscribe", methods=["POST"])
def unsubscribe():
    email = session.pop("subscribed_email", None)
    if email:
        conn = get_db_connection()
        conn.execute("DELETE FROM subscribers WHERE email = ?", (email,))
        conn.commit()
        conn.close()
    flash("Підписку на розсилку скасовано.", "success")
    return redirect(request.referrer or url_for("index"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db_connection()
        user = conn.execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session["admin_user"] = user["username"]
            flash(f"Вітаємо, {user['username']}! Сесію адміністратора розпочато.", "success")
            return redirect(url_for("admin"))
        flash("Невірний логін або пароль адміністратора.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.pop("admin_user", None)
    flash("Сесію адміністратора завершено.", "success")
    return redirect(url_for("index"))


@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    conn = get_db_connection()
    services = get_all_services(conn)

    if request.method == "POST":
        client_name = request.form.get("client_name", "").strip()
        phone = request.form.get("phone", "").strip()
        car_model = request.form.get("car_model", "").strip()
        service_name = request.form.get("service_name", "").strip()
        car_size = request.form.get("car_size", "Середнє авто").strip() or "Середнє авто"
        visit_date = request.form.get("visit_date", "").strip()
        visit_time = request.form.get("visit_time", "12:00").strip() or "12:00"

        if not client_name or not phone or not car_model or not service_name or not visit_date:
            conn.close()
            flash("Заповніть усі поля для додавання запису.", "error")
            return redirect(url_for("admin"))

        price = calculate_price(conn, service_name, car_size)
        conn.execute(
            """INSERT INTO bookings
               (service_name, car_size, car_model, visit_date, visit_time, client_name, phone, price, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (service_name, car_size, car_model, visit_date, visit_time, client_name, phone, price, "Новий"),
        )
        conn.commit()
        conn.close()
        flash("Новий запис додано в журнал.", "success")
        return redirect(url_for("admin"))

    bookings = conn.execute("SELECT * FROM bookings ORDER BY id DESC").fetchall()
    reviews = conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("admin.html", bookings=bookings, services=services, car_sizes=CAR_SIZES, reviews=reviews)


@app.route("/admin/edit/<int:booking_id>", methods=["GET", "POST"])
@login_required
def edit_booking(booking_id):
    conn = get_db_connection()
    services = get_all_services(conn)
    item = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if not item:
        conn.close()
        flash("Запис не знайдено.", "error")
        return redirect(url_for("admin"))

    if request.method == "POST":
        client_name = request.form.get("client_name", "").strip()
        phone = request.form.get("phone", "").strip()
        car_size = request.form.get("car_size", "").strip()
        car_model = request.form.get("car_model", "").strip()
        service_name = request.form.get("service_name", "").strip()
        visit_date = request.form.get("visit_date", "").strip()
        visit_time = request.form.get("visit_time", "").strip()
        status = request.form.get("status", "Новий").strip()

        if not client_name or not phone or not car_model or not service_name or not visit_date:
            conn.close()
            flash("Усі поля мають бути заповнені.", "error")
            return redirect(url_for("edit_booking", booking_id=booking_id))

        price = calculate_price(conn, service_name, car_size)
        conn.execute(
            """UPDATE bookings
               SET client_name = ?, phone = ?, car_size = ?, car_model = ?,
                   service_name = ?, visit_date = ?, visit_time = ?, price = ?, status = ?
               WHERE id = ?""",
            (client_name, phone, car_size, car_model, service_name, visit_date, visit_time, price, status, booking_id),
        )
        conn.commit()
        conn.close()
        flash(f"Запис #{booking_id} оновлено.", "success")
        return redirect(url_for("admin"))

    conn.close()
    return render_template(
        "edit_booking.html",
        booking=item,
        services=services,
        car_sizes=CAR_SIZES,
        times=AVAILABLE_TIMES,
    )


@app.route("/admin/delete/<int:booking_id>", methods=["POST"])
@login_required
def delete_booking(booking_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
    conn.commit()
    conn.close()
    flash(f"Запис #{booking_id} видалено.", "success")
    return redirect(url_for("admin"))


# ==============================================================================
# КЕРУВАННЯ КАТАЛОГОМ ПОСЛУГ ТА ЦІНАМИ (ADMIN)
# ==============================================================================
@app.route("/admin/service/add", methods=["POST"])
@login_required
def add_service():
    name = request.form.get("name", "").strip()
    duration = request.form.get("duration", "").strip()
    description = request.form.get("description", "").strip()
    features = request.form.get("features", "").strip()
    is_popular = 1 if request.form.get("is_popular") else 0

    try:
        price_small = int(request.form.get("price_small", 0))
        price_medium = int(request.form.get("price_medium", 0))
        price_large = int(request.form.get("price_large", 0))
    except ValueError:
        flash("Ціни мають бути цілими числами.", "error")
        return redirect(url_for("admin"))

    if not name or not duration or not description or not features or min(price_small, price_medium, price_large) <= 0:
        flash("Заповніть усі поля нової послуги та вкажіть коректні ціни.", "error")
        return redirect(url_for("admin"))

    conn = get_db_connection()
    try:
        conn.execute(
            """INSERT INTO services
               (name, duration, description, price_small, price_medium, price_large, features, is_popular)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, duration, description, price_small, price_medium, price_large, features, is_popular),
        )
        conn.commit()
        flash(f"Послугу «{name}» додано до каталогу.", "success")
    except sqlite3.IntegrityError:
        flash("Послуга з такою назвою вже існує в каталозі.", "error")
    finally:
        conn.close()
    return redirect(url_for("admin"))


@app.route("/admin/service/edit/<int:service_id>", methods=["GET", "POST"])
@login_required
def edit_service(service_id):
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
    if not row:
        conn.close()
        flash("Послугу не знайдено.", "error")
        return redirect(url_for("admin"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        duration = request.form.get("duration", "").strip()
        description = request.form.get("description", "").strip()
        features = request.form.get("features", "").strip()
        is_popular = 1 if request.form.get("is_popular") else 0

        try:
            price_small = int(request.form.get("price_small", 0))
            price_medium = int(request.form.get("price_medium", 0))
            price_large = int(request.form.get("price_large", 0))
        except ValueError:
            conn.close()
            flash("Ціни мають бути цілими числами.", "error")
            return redirect(url_for("edit_service", service_id=service_id))

        if not name or not duration or not description or not features or min(price_small, price_medium, price_large) <= 0:
            conn.close()
            flash("Заповніть усі поля послуги та вкажіть ціни більші за 0.", "error")
            return redirect(url_for("edit_service", service_id=service_id))

        old_name = row["name"]
        try:
            conn.execute(
                """UPDATE services
                   SET name = ?, duration = ?, description = ?,
                       price_small = ?, price_medium = ?, price_large = ?,
                       features = ?, is_popular = ?
                   WHERE id = ?""",
                (name, duration, description, price_small, price_medium, price_large, features, is_popular, service_id),
            )
            if old_name != name:
                conn.execute("UPDATE bookings SET service_name = ? WHERE service_name = ?", (name, old_name))
            conn.commit()
            flash(f"Каталог оновлено: послугу «{name}» збережено.", "success")
            conn.close()
            return redirect(url_for("admin"))
        except sqlite3.IntegrityError:
            conn.close()
            flash("Послуга з такою назвою вже існує.", "error")
            return redirect(url_for("edit_service", service_id=service_id))

    service = serialize_service(row)
    conn.close()
    return render_template("edit_service.html", service=service)


@app.route("/admin/service/delete/<int:service_id>", methods=["POST"])
@login_required
def delete_service(service_id):
    conn = get_db_connection()
    count = conn.execute("SELECT COUNT(*) FROM services").fetchone()[0]
    if count <= 1:
        conn.close()
        flash("Неможливо видалити останню послугу з каталогу.", "error")
        return redirect(url_for("admin"))

    conn.execute("DELETE FROM services WHERE id = ?", (service_id,))
    conn.commit()
    conn.close()
    flash("Послугу видалено з каталогу.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/review/delete/<int:review_id>", methods=["POST"])
@login_required
def delete_review(review_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
    conn.commit()
    conn.close()
    flash(f"Відгук #{review_id} видалено.", "success")
    return redirect(url_for("admin"))


init_db()

if __name__ == "__main__":
    app.run(debug=True)
