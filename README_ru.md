# kde_docs_mcp

MCP-сервер для работы с документацией KDE (develop.kde.org). Доступ к свежей документации Plasma 6, Kirigami 6, Qt 6 и другим KDE-технологиям.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

🇬🇧 [Read in English](README.md)

## Назначение

Позволяет AI-ассистенту просматривать, искать и получать документацию KDE — необходимо при разработке плазмоидов, приложений на Kirigami или работе с KDE Frameworks.

## Установка

### Из PyPI (в будущем)

```bash
pip install kde-docs-mcp
```

### Из исходников

```bash
git clone https://github.com/daydve/kde-docs-mcp.git
cd kde-docs-mcp
pip install -e .
```

### Для разработки

```bash
make dev      # установить зависимости для разработки
make test     # запустить тесты
make lint     # запустить линтер
```

## Использование

### Подключение к MCP-клиенту

Добавьте в конфигурацию:

```json
{
  "mcpServers": {
    "kde_docs": {
      "command": "python3",
      "args": ["-m", "kde_docs_mcp"]
    }
  }
}
```

Или с полным путём:

```json
{
  "mcpServers": {
    "kde_docs": {
      "command": "python3",
      "args": ["/absolute/path/to/kde-docs-mcp/"]
    }
  }
}
```

### Командная строка

```bash
python -m kde_docs_mcp
```

## Инструменты

### `list_docs`

Показать структуру документации KDE.

**Параметры:**
- `group` (необязательно) — имя группы для детализации

**Примеры:**
```
list_docs()                          → Все группы и подсекции
list_docs(group="Plasma Extensions") → Виджеты, темы, скрипты и т.д.
list_docs(group="Getting Started")   → Kirigami, Python, Rust, руководства по сборке
```

### `search_docs`

Поиск документации по ключевому слову.

**Параметры:**
- `query` (обязательно) — поисковый запрос
- `deep` (по умолчанию `false`) — искать в контенте страниц (медленнее, но точнее)
- `max_results` (по умолчанию `15`) — ограничение результатов

**Примеры:**
```
search_docs(query="ApplicationWindow")
search_docs(query="plasmoid", deep=true)
search_docs(query="Kirigami.Page", max_results=5)
```

### `fetch_doc`

Получить содержимое страницы документации.

**Параметры:**
- `url` (обязательно) — полный URL страницы

**Примеры:**
```
fetch_doc(url="https://develop.kde.org/docs/plasma/widget/")
fetch_doc(url="https://develop.kde.org/docs/plasma/widget/porting_kf6/")
```

### `validate_qml`

Проверить QML-импорты на совместимость с Plasma 6 / Kirigami 6 / Qt 6.

**Параметры:**
- `code` (обязательно) — фрагмент QML-кода

**Примеры:**
```
validate_qml(code="import QtQuick.Controls 2.5")
→ ⚠️ QtQuick.Controls 2.5 → используйте 3.0+ для Qt6

validate_qml(code="import QtQuick 6.0")
→ ✅ Все импорты совместимы
```

## Кэширование

Запросы кэшируются локально на 1 час, чтобы не нагружать сервер. Кэш хранится в `.cache/`.

## Лицензия

MIT
