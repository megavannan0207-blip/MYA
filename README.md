# MYA - Make Your Attendance v7.2
Runs on Vercel with Postgres (Neon). Locally it still works with a SQLite file.

## Vercel
Environment variables: `DATABASE_URL` (Postgres link) and `SECRET_KEY` (long random text).
Tables are created automatically. First login: admin / admin@123 (change it in the admin page).

## Copy your old data (optional)
Run once from your PC, with your old attendance.db:
    pip install "psycopg[binary]"
    $env:DATABASE_URL="postgresql://..."; python migrate_sqlite_to_pg.py "C:\path\to\attendance.db"
This REPLACES everything in the Postgres tables.

## Local
`python app.py` then open http://127.0.0.1:5000
