# NekoBox Backup

Приложение переносит группы и подключения VLESS из NekoBox для ПК в JSON-бэкап для NekoBox на Android.

## Зависимости и запуск

Нужны Python 3.12 и PySide6 Essentials. В PowerShell из папки проекта выполните:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\pc2android_gui.py
```

Укажите папку NekoBox или её подпапку `settings` и отметьте нужные группы и подключения. Если хотите включить правила маршрутизации и настройки из существующего Android-бэкапа, выберите его как шаблон. Сохраните полученный JSON и откройте его через восстановление из бэкапа в NekoBox на Android.
