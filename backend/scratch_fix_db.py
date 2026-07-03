import sqlite3

conn = sqlite3.connect("database.db")
cursor = conn.cursor()

try:
    # Drop unique index
    cursor.execute("DROP INDEX IF EXISTS ix_documents_sha256_hash;")
    # Recreate as a regular index
    cursor.execute("CREATE INDEX ix_documents_sha256_hash ON documents (sha256_hash);")
    conn.commit()
    print("Database index successfully updated to be non-unique!")
except Exception as e:
    print("Error updating database index:", e)
finally:
    conn.close()
