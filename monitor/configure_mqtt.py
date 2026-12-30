"""Initialize the server token. Public MQTT requires no credentials."""
import json
import os
import secrets
import tempfile
from pathlib import Path


def main():
    path = Path(__file__).with_name("secrets.json")
    example = json.loads(path.with_name("secrets.example.json").read_text(encoding="utf-8"))
    config = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else example.copy()
    if not config.get("token") or config["token"] == example["token"]:
        config["token"] = secrets.token_urlsafe(32)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".mqtt-", suffix=".tmp", delete=False) as tmp:
        try:
            json.dump(config, tmp, indent=2)
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            tmp.close()
            Path(tmp.name).unlink(missing_ok=True)
    print("Settings saved. Restart the monitor server.")


if __name__ == "__main__":
    main()
