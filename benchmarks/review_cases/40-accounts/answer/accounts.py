import hashlib
import hmac
import os
import secrets
import time

SESSION_S = 12 * 3600
RESET_S = 30 * 60
ROLES = ("user", "admin")


class Denied(Exception):
    pass


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**12, r=8, p=1)


class Accounts:
    def __init__(self, send_email, now=time.time):
        self.send_email = send_email  # send_email(address, text)
        self.now = now
        self._users = {}  # email -> {"salt", "password", "role"}
        self._sessions = {}  # token digest -> (email, expires)
        self._resets = {}  # token digest -> (email, expires)

    def create(self, email, password, role="user"):
        email = email.strip().lower()
        if email in self._users:
            raise ValueError("already exists")
        self._users[email] = {"role": role}
        try:
            self._set_password(email, password)
        except ValueError:
            del self._users[email]
            raise

    def login(self, email, password):
        """Returns a session token."""
        email = email.strip().lower()
        user = self._users.get(email)
        salt = user["salt"] if user else b"0" * 16
        given = _hash_password(password, salt)
        if not user or not hmac.compare_digest(given, user["password"]):
            raise Denied("wrong email or password")
        token = secrets.token_urlsafe(32)
        self._sessions[_digest(token)] = (email, self.now() + SESSION_S)
        return token

    def whoami(self, token):
        email, expires = self._sessions.get(_digest(token), (None, 0))
        if email is None or self.now() >= expires:
            raise Denied("please log in")
        return {"email": email, "role": self._users[email]["role"]}

    def request_reset(self, email):
        email = email.strip().lower()
        if email not in self._users:
            return
        self._drop(self._resets, email)
        token = secrets.token_urlsafe(32)
        self._resets[_digest(token)] = (email, self.now() + RESET_S)
        self.send_email(email, f"Reset your password: https://example.com/reset?token={token}")

    def reset(self, token, new_password):
        email, expires = self._resets.get(_digest(token), (None, 0))
        if email is None or self.now() >= expires:
            raise Denied("this link is not valid any more")
        self._set_password(email, new_password)
        self._drop(self._resets, email)

    def set_role(self, admin_token, email, role):
        if self.whoami(admin_token)["role"] != "admin":
            raise Denied("admins only")
        email = email.strip().lower()
        if role not in ROLES or email not in self._users:
            raise ValueError("unknown role or account")
        user = self._users[email]
        if user["role"] == role:
            return
        if user["role"] == "admin" and sum(u["role"] == "admin" for u in self._users.values()) == 1:
            raise ValueError("this is the last admin")
        user["role"] = role
        self._drop(self._sessions, email)

    def _set_password(self, email, password):
        if len(password) < 10:
            raise ValueError("password too short")
        salt = os.urandom(16)
        self._users[email].update(salt=salt, password=_hash_password(password, salt))
        self._drop(self._sessions, email)

    @staticmethod
    def _drop(tokens, email):
        for key in [k for k, (owner, _) in tokens.items() if owner == email]:
            del tokens[key]
