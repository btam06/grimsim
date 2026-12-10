"""The site's logins: nginx's basic auth, managed from the app.

In production nginx asks for a login on every request (nginx/nginx.prod.conf)
and checks it against <auth_dir>/htpasswd - the same folder is mounted here,
so adding, removing or re-passwording a login is writing that file, live on
the next request with no reload. nginx passes who's logged in as the
X-Remote-User header (it sets it itself, so a client can't).

<auth_dir>/admins lists the logins (one a line) that may manage the others.
When it doesn't exist yet, it's made with every login there is then - the
ones made by hand on the server before this, i.e. the owner's.

Without auth_dir (locally, where there's no basic auth) there's nothing to
manage, and the Account tab says so.
"""

from __future__ import annotations

import os
import re
import tempfile
import threading
from pathlib import Path

import bcrypt

NAME = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MIN_PASSWORD = 8
MAX_PASSWORD_BYTES = 72  # (bcrypt's limit)


# (One for every Accounts: the routes make one a request.)
_LOCK = threading.Lock()


class AccountError(ValueError):
    pass


def check_name(name: str) -> None:
    if not NAME.match(name):
        raise AccountError("a name is 1-64 letters, digits, '.', '_' or '-'")


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"a password is at least {MIN_PASSWORD} characters")
    if len(password.encode()) > MAX_PASSWORD_BYTES:
        raise AccountError(f"a password is at most {MAX_PASSWORD_BYTES} bytes")


def hash_password(password: str) -> str:
    # $2y$, as htpasswd -B writes them (the same hash as $2b$).
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10)).decode()
    return "$2y$" + hashed[4:]


def verify(password: str, hashed: str) -> bool:
    if hashed.startswith("$2y$"):
        hashed = "$2b$" + hashed[4:]
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


class Accounts:
    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self.htpasswd = self.folder / "htpasswd"
        self.admins_file = self.folder / "admins"
        self._lock = _LOCK

    # --- reading ---

    def _logins(self) -> dict[str, str]:
        # name -> hash, in the file's order (comments and blank lines aside).
        found = {}
        if self.htpasswd.exists():
            for line in self.htpasswd.read_text().splitlines():
                if line.strip() and not line.startswith("#") and ":" in line:
                    name, hashed = line.split(":", 1)
                    found[name] = hashed
        return found

    def _admins(self, logins: dict[str, str]) -> set[str]:
        if not self.admins_file.exists():
            # (First use: whoever has a login now is an admin.)
            self._write(self.admins_file, "".join(f"{n}\n" for n in logins))
            return set(logins)
        return {
            line.strip()
            for line in self.admins_file.read_text().splitlines()
            if line.strip() and not line.startswith("#")
        }

    def list(self) -> list[dict]:
        with self._lock:
            logins = self._logins()
            admins = self._admins(logins)
        return [{"name": n, "admin": n in admins} for n in logins]

    def exists(self, name: str) -> bool:
        with self._lock:
            return name in self._logins()

    def is_admin(self, name: str) -> bool:
        with self._lock:
            logins = self._logins()
            return name in logins and name in self._admins(logins)

    # --- writing ---

    def _write(self, path: Path, text: str) -> None:
        # Whole, or not at all: a file beside it, then renamed over it (the
        # folder is what's mounted, so nginx sees the new file).
        self.folder.mkdir(parents=True, exist_ok=True)
        fd, staging = tempfile.mkstemp(dir=self.folder, prefix=f".{path.name}.")
        try:
            with os.fdopen(fd, "w") as out:
                out.write(text)
            os.chmod(staging, 0o644)  # (nginx's workers read it as another user)
            os.replace(staging, path)
        except BaseException:
            Path(staging).unlink(missing_ok=True)
            raise

    def _save(self, logins: dict[str, str], admins: set[str]) -> None:
        self._write(self.htpasswd, "".join(f"{n}:{h}\n" for n, h in logins.items()))
        self._write(self.admins_file, "".join(f"{n}\n" for n in logins if n in admins))

    def add(self, name: str, password: str, admin: bool = False) -> None:
        check_name(name)
        check_password(password)
        with self._lock:
            logins = self._logins()
            admins = self._admins(logins)
            if name in logins:
                raise AccountError(f"there's already a login called {name}")
            logins[name] = hash_password(password)
            if admin:
                admins.add(name)
            self._save(logins, admins)

    def set_password(self, name: str, password: str) -> None:
        check_password(password)
        with self._lock:
            logins = self._logins()
            admins = self._admins(logins)
            if name not in logins:
                raise KeyError(name)
            logins[name] = hash_password(password)
            self._save(logins, admins)

    def set_admin(self, name: str, admin: bool, by: str) -> None:
        with self._lock:
            logins = self._logins()
            admins = self._admins(logins)
            if name not in logins:
                raise KeyError(name)
            if not admin and name == by:
                raise AccountError("you can't take away your own admin")
            (admins.add if admin else admins.discard)(name)
            self._save(logins, admins)

    def remove(self, name: str, by: str) -> None:
        with self._lock:
            logins = self._logins()
            admins = self._admins(logins)
            if name not in logins:
                raise KeyError(name)
            if name == by:
                raise AccountError("you can't remove your own login")
            del logins[name]
            admins.discard(name)
            self._save(logins, admins)
