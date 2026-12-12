import sqlite3
con = sqlite3.connect(r'D:\GlenmarieV3Data\keyra_v3.db')
print('Tables:', [r[0] for r in con.execute('SELECT name FROM sqlite_master WHERE type="table"')])
print('Users:', con.execute('SELECT COUNT(*) FROM users').fetchone()[0])
print('Properties:', con.execute('SELECT COUNT(*) FROM properties').fetchone()[0])
print('Units:', con.execute('SELECT COUNT(*) FROM units').fetchone()[0])
print('Leases:', con.execute('SELECT COUNT(*) FROM leases').fetchone()[0])
print('Audit log:', con.execute('SELECT COUNT(*) FROM audit_log').fetchone()[0])
print('Integrity:', con.execute('PRAGMA integrity_check').fetchone()[0])