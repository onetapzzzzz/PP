#!/usr/bin/env python3
"""
main.py — точка входа АРМ Сотрудника СИЗО
"""
import sys
from pathlib import Path

# Добавить директорию проекта в путь (на случай запуска из другого места)
sys.path.insert(0, str(Path(__file__).parent))

import database as db
from app import SIZOApp


def main():
    # Инициализировать базу данных (создаёт схему + триггеры + демо-данные)
    db.init_db()

    # Запустить приложение
    app = SIZOApp()
    app.mainloop()


if __name__ == "__main__":
    main()
