"""Configure the dashboard account on this computer."""
import json
from getpass import getpass
from pathlib import Path
from werkzeug.security import generate_password_hash


def main():
    username = input("Choose your dashboard username: ").strip()
    while True:
        password = getpass("Choose your dashboard password: ")
        if password and password == getpass("Confirm password: ") and username:
            break
        if not username:
            username = input("Enter a username: ").strip()
        print("Enter matching, nonempty passwords.")
    folder = Path(__file__).resolve().parent / "dashboard_login"
    folder.mkdir(exist_ok=True)
    (folder / "secrets.json").write_text(
        json.dumps({"username": username, "hash": generate_password_hash(password)}),
        encoding="utf-8",
    )
    print("Dashboard login saved.")


if __name__ == "__main__":
    main()
