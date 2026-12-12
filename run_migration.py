import sys
import os

# Add backend/app to path
sys.path.insert(0, r'D:\KEYRA V3\backend\app')
os.chdir(r'D:\KEYRA V3\backend\app')

import config
config.ensure_storage()

import sqlite3
db_path = config.get_db_path()
with sqlite3.connect(str(db_path), timeout=15.0) as con:
    cols = {r[1] for r in con.execute('PRAGMA table_info(users)').fetchall()}
    to_drop_users = [c for c in ('otp_hash', 'otp_expires', 'otp_attempts') if c in cols]
    for col in to_drop_users:
        print(f'Dropping users.{col}')
        con.execute(f'ALTER TABLE users DROP COLUMN {col}')
    cols_tasks = {r[1] for r in con.execute('PRAGMA table_info(tasks)').fetchall()}
    if 'outlook_sync_state' in cols_tasks:
        print('Dropping tasks.outlook_sync_state')
        con.execute('ALTER TABLE tasks DROP COLUMN outlook_sync_state')
    con.commit()
    print('Migration complete.')