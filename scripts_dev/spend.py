"""Total model spend across every ledger of this checkout (USD)."""
import glob, sqlite3
total = 0.0
for f in glob.glob("projects/*/ai_ledger.db") + glob.glob("library/*.db") + glob.glob("scratch_tmp/ai_ledger.db"):
    try:
        v = sqlite3.connect(f).execute("select coalesce(sum(usd),0) from calls").fetchone()[0]
    except sqlite3.Error:
        continue
    print(f"{f}: {v:.3f}"); total += v
print(f"total {total:.3f} USD")
