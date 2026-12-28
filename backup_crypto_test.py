import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp(prefix="sc-enc-")
sys.path.insert(0, os.path.dirname(__file__))
from providers import backup, store
store.set_workspace("shared", legacy=True)
store.save_snapshot({"activeProfile": "shared", "posts": [{"title": "x"}],
                     "publishers": {"facebook": {"token": "plain:SECRETTOKEN123456"}}})
assert backup.create_encrypted("short", True)["ok"] is False
assert backup.create_encrypted("long-password-1", False)["needsConfirmation"]
made = backup.create_encrypted("long-password-1", True)
assert made["ok"] and made["secretsIncluded"] is False, made
raw = open(made["path"], "rb").read()
assert b"SECRETTOKEN" not in raw and b"plain:" not in raw
assert backup.restore_encrypted(made["path"], "wrong-password", True)["ok"] is False
store.save_snapshot({"activeProfile": "shared", "posts": []})
done = backup.restore_encrypted(made["path"], "long-password-1", True)
assert done["ok"], done
assert store.load_snapshot()["posts"][0]["title"] == "x"
print("backup_crypto_test: PASS")
