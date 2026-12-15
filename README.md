# AquaShine - Веб-сайт для онлайн-бронювання послуг автомийки

Курсовий проєкт з дисципліни «WEB-технології та WEB-дизайн».
Студент: Максим Василенко (гр. ПР-24), Дніпровський політехнічний фаховий коледж.

## Технології
- Python 3 + Flask + Jinja2
- SQLite3 (реляційна БД із параметризованими запитами)
- HTML5, адаптивний CSS3, чистий JavaScript (ES6+)

## Локальний запуск (Windows PowerShell)
```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

## Запуск автотестів
```powershell
.\venv\Scripts\python.exe test_app.py
```

Тестовий вхід в адмін-панель (`/login`): `admin` / `aquashine2026`.
