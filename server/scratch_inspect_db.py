import sqlite3

conn = sqlite3.connect("database.db")
cursor = conn.cursor()

# Get table information
cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='documents';")
print("Table schema:")
print(cursor.fetchone()[0])

# Get indexes
cursor.execute("PRAGMA index_list('documents');")
print("\nIndexes on documents table:")
for idx in cursor.fetchall():
    print(idx)

conn.close()
