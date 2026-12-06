"""07b: формат raw_response_payment у failed-транзакций без распознанных кодов."""
import re
from common import connect

con = connect(read_only=True)
rows = con.execute("""
SELECT raw_response_payment FROM transactions
WHERE status='failed' AND raw_response_payment IS NOT NULL AND raw_response_payment <> ''
LIMIT 2000
""").fetchall()
shown = 0
for (raw,) in rows:
    if not re.search(r'"(?:error_code|errorCode|code|reason|message|error|description|status)"\s*:\s*"', raw):
        print(repr(raw)[:700])
        print("---")
        shown += 1
        if shown >= 5:
            break
con.close()