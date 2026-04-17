#!/bin/bash
# Запуск АРМ Сотрудника СИЗО
cd "$(dirname "$0")"

# Попробовать python3.12, затем python3.11, затем python3
for PY in python3.12 python3.11 python3.10 python3; do
    if $PY -c "import tkinter, customtkinter" 2>/dev/null; then
        echo "Запуск на $PY..."
        $PY main.py
        exit $?
    fi
done

echo "Ошибка: не найдена Python с tkinter и customtkinter."
echo "Установите: pip install customtkinter"
exit 1
