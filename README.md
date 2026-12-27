# Sardoba Warehouse Platform

Telegram bot + FastAPI backend + Material UI admin panel for warehouse operations.

## Stack

- Python 3.11+
- `aiogram 3.x`
- `FastAPI`
- `asyncpg`
- PostgreSQL
- React + TypeScript + Vite + Material UI

## What is included

- Telegram bot with mandatory phone share on first start
- two bot flows: `Приход` and `Акт разбора`
- static seeded branches
- four static warehouses with per-warehouse Telegram notification routing
- rich operation model: product, quantity, info text, comment, photos, supplier, date
- operation notification status: `sent` / `failed`
- admin authentication with login/password and JWT
- Russian-only admin UI
- dashboard, users, operations, arrivals, act razbora, warehouses, branches, analytics, audit, profile pages
- CSV export for users, operations, and audit logs
- audit trail for bot/admin/system actions
- media preview endpoints for operation photos and user avatars
- SQL migrations + seed data

## Static branches

Seeded automatically in this order:

1. `Geofizika` / code `139235`
2. `Gijdivon` / code `157757`
3. `Severniy` / code `139350`
4. `Mk5` / code `139458`

The bot shows bot labels, while admin API/UI uses Russian admin labels.

## Static warehouses

- `Бар`
- `Кухня`
- `Средства`
- `Мясо`

These warehouses are fixed by the system. The admin panel exposes them in read-only mode and the bot uses only these four options.

## Group binding

Warehouse Telegram groups are normally linked directly from Telegram, not from `.env`.

1. Add the bot to the target group.
2. Make the bot or the user who runs the command an administrator of that group.
3. In the group run one of:
   - `/setgroup bar`
   - `/setgroup kitchen`
   - `/setgroup supplies`
   - `/setgroup meat`
   - `/setgroup aktrazbora`
   - `/setgroup aktspisaniya`

The bot stores `chat_id` in the database and starts using that group for matching notifications. Warehouse commands bind warehouse reports; `/setgroup aktrazbora` binds `Акт разбора` reports to that group, `/setgroup aktspisaniya` binds `Акт списания` reports.

## Backend API groups

- `/api/v1/auth/*`
- `/api/v1/dashboard/*`
- `/api/v1/users/*`
- `/api/v1/operations/*`
- `/api/v1/warehouses*`
- `/api/v1/branches*`
- `/api/v1/analytics/*`
- `/api/v1/audit`
- `/api/v1/media/*`

Export endpoints:

- `/api/v1/users/export`
- `/api/v1/operations/export`
- `/api/v1/audit/export`

Legacy minimal endpoints are still available under `/admin/*`.

## Database migrations

SQL migrations live in:

- `app/db/migrations/`

They are applied automatically when `AUTO_MIGRATE=true`.

Main schema snapshot:

- `app/db/schema.sql`

## Environment

Copy `.env.example` to `.env`.

Important variables:

- `BOT_TOKEN`
- `DATABASE_URL`
- `JWT_SECRET`
- `ADMIN_SEED_LOGIN`
- `ADMIN_SEED_PASSWORD`
- `ADMIN_SEED_NAME`
- `FRONTEND_ORIGIN`
- `WAREHOUSE_BAR_CHAT_ID`
- `WAREHOUSE_KITCHEN_CHAT_ID`
- `WAREHOUSE_SUPPLIES_CHAT_ID`
- `WAREHOUSE_MEAT_CHAT_ID`
- `DEFAULT_REPORT_CHAT_ID` optional fallback
- `ROUTING_MAP_JSON` optional legacy Telegram routing map

Normally the `WAREHOUSE_*_CHAT_ID` variables are not required because group binding is stored in the database via `/setgroup`. They remain only as compatibility fallback.

## Admin auth rules

Login:

- minimum 8 characters
- minimum 1 uppercase Latin letter
- minimum 5 lowercase Latin letters
- minimum 2 digits
- only Latin letters and digits

Password:

- minimum 8 characters
- only Latin letters and digits
- stored only as hash

## Run backend

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m app.main
```

Backend URLs:

- API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`

## Run frontend in dev

```bash
cd frontend
npm install
npm run dev
```

Dev URL:

- `http://localhost:5173/panel`

## Build frontend

```bash
cd frontend
npm run build
```

If `frontend/dist` exists, FastAPI serves the admin panel at:

- `http://localhost:8000/panel`

## Product check and live search

The bot checks every product name in `Приход` and `Акт разбора` against the product catalog (iiko nomenclature):

- exact name or a known spelling: accepted, the report shows the catalog name;
- a typo: «… у нас нет. Вы имеете в виду:» with buttons for the closest products (volume such as 0.5 / 0.7 / 1.5 л is never swapped);
- `🔎 Найти товар` opens Telegram's live search: the list updates as you type.

Setup:

1. In @BotFather: `/setinline` → choose the bot → placeholder text, e.g. `Название товара…`. Without this the search button does nothing.
2. Load the catalog. The iiko «Товары» export (saved in the repo as `app/db/seeds/iiko_nomenclature.xlsx`, columns «Код», «Наименование», «Ед. изм.») is read as is:

```bash
python -m app.tools.import_products app/db/seeds/iiko_nomenclature.xlsx --source iiko --deactivate-missing
```

Re-run the same command after iiko changes: products are matched by «Код», new ones are added, and with `--deactivate-missing` removed ones are hidden.
The iiko export has no warehouse column, so its products apply to every warehouse. A file with a «Склад» column limits products to that warehouse.

Products and suppliers come only from the catalog: the bot has no «not in the list» option, so a name outside the list cannot be sent. New products and suppliers are added in the admin panel or by the import. With an empty catalog the bot does not take typed names and asks to contact the administrator, so load both lists before people use the bot.
Older operations saved with a name outside the list keep their «⚠️ нет в iiko» mark in reports.
Picking a suggestion remembers the typed spelling (`product_aliases`), so it matches exactly next time.
Pickers show plain names (no emoji, no thumbnail picture). `PICKER_SHOW_ICONS=true` turns the icons back on.

### Product search and pictures

The «🔎 Mahsulot qidirish» button opens the inline search. Opened empty, it lists every product of the warehouse chosen in the flow (most used first, then A–Z, 50 per page, scroll for more); products without a warehouse come last. Typing searches all warehouses: a bar arrival can still find «помидор», only the order prefers the chosen warehouse. A product's warehouse is its «Склад» value, or one guessed from its name (`app/core/product_icons.py`).

Each product type has a drawn picture: SVG sources in `app/static/product-icons/svg/`, 256px PNGs in `app/static/product-icons/png/`, served at `/static/product-icons/<type>.png`. Telegram downloads thumbnails itself, so they are only shown when the server is reachable from the internet: set `PUBLIC_BASE_URL=https://your-domain` (no trailing slash). Without it the search shows an emoji picture instead. Redraw with:

```bash
python -m app.tools.render_product_icons --preview product-icons-preview.html
```

## Developer notes

- Telegram users are upserted by `telegram_id`, so duplicates are not created on re-entry.
- Bot photos are stored as Telegram file ids + metadata in `request_photos`.
- User avatar is fetched from Telegram profile photos when possible and exposed through backend media endpoints.
- Operations receive unique codes like `PRI-YYYYMMDD-000001` and `AKT-YYYYMMDD-000001`.
- Each operation stores `notification_status`, while Telegram delivery failures are preserved in audit/system logs and do not roll back the saved operation.
- Dashboard/analytics cards in the frontend are backed by real backend endpoints, no mock data is used.
