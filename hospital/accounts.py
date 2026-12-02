"""Staff login accounts.

UserAccount  - one login per staff member; the password is stored only as a salted hash
Session      - what a successful login returns; every action checks it against the staff role
AccountManager - logs people in and out; only an administrator can create or manage accounts

Patients do not get accounts: the system is used by hospital staff only.
"""
import hashlib
import hmac
import os
import re
from datetime import datetime

from .exceptions import AuthenticationError, AuthorizationError, DuplicateRecordError, ValidationError

_USERNAME = re.compile(r"^[a-z][a-z0-9._]{2,19}$")
_ITERATIONS = 100_000


def require_username(value) -> str:
    username = (value or "").strip().lower() if isinstance(value, str) else ""
    if not _USERNAME.match(username):
        raise ValidationError("username must be 3-20 characters: a letter first, then letters, digits, '.' or '_'")
    return username


def check_password_strength(password, username=""):
    if not isinstance(password, str) or not 8 <= len(password) <= 64:
        raise ValidationError("password must be 8 to 64 characters long")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValidationError("password must contain at least one letter and one digit")
    if username and username.lower() in password.lower():
        raise ValidationError("password must not contain the username")


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)


class UserAccount:
    MAX_FAILED_ATTEMPTS = 3

    def __init__(self, username, password, staff):
        from .people import StaffMember
        if not isinstance(staff, StaffMember):
            raise ValidationError("login accounts are for hospital staff only")
        self.__username = require_username(username)
        check_password_strength(password, self.__username)
        self.__salt = os.urandom(16)
        self.__hash = _hash(password, self.__salt)      # the password itself is never stored
        self.__staff = staff
        self.__active = True
        self.__locked = False
        self.__failed = 0
        self.__last_login = None

    username = property(lambda self: self.__username)
    staff = property(lambda self: self.__staff)
    is_active = property(lambda self: self.__active)
    is_locked = property(lambda self: self.__locked)
    failed_attempts = property(lambda self: self.__failed)
    last_login = property(lambda self: self.__last_login)

    def verify(self, password) -> bool:
        """Constant-time comparison, so timing does not reveal how close a guess was."""
        if not isinstance(password, str):
            return False
        return hmac.compare_digest(_hash(password, self.__salt), self.__hash)

    # state changes are package-internal: only AccountManager calls them
    def _register_failure(self):
        self.__failed += 1
        if self.__failed >= self.MAX_FAILED_ATTEMPTS:
            self.__locked = True

    def _register_success(self, at):
        self.__failed = 0
        self.__last_login = at

    def _set_password(self, new_password):
        check_password_strength(new_password, self.__username)
        self.__salt = os.urandom(16)
        self.__hash = _hash(new_password, self.__salt)
        self.__locked = False
        self.__failed = 0

    def _set_active(self, active):
        self.__active = bool(active)

    def status(self):
        if not self.__active:
            return "deactivated"
        return "locked" if self.__locked else "active"

    def __repr__(self):                                   # never print the hash or salt
        return f"UserAccount({self.__username!r}, {self.__staff.role()}, {self.status()})"


class Session:
    """Proof that someone logged in. Actions call require() with the permission they need."""

    def __init__(self, account, started_at):
        self.__account = account
        self.__started_at = started_at
        self.__open = True

    account = property(lambda self: self.__account)
    staff = property(lambda self: self.__account.staff)
    username = property(lambda self: self.__account.username)
    started_at = property(lambda self: self.__started_at)
    is_open = property(lambda self: self.__open)

    def require(self, permission, action="do that"):
        """Raise unless the session is still open and the staff member's role grants `permission`."""
        if not self.__open or not self.__account.is_active:
            raise AuthenticationError("your session has ended - please log in again")
        if not getattr(self.staff, permission, False):          # polymorphic permission check
            raise AuthorizationError(f"a {self.staff.ROLE} is not allowed to {action}")
        return self.staff

    def _close(self):
        self.__open = False


class AccountManager:
    def __init__(self, events=None, clock=datetime.now):
        self.__accounts = {}                  # username -> UserAccount
        self.__events = events
        self.__clock = clock

    @property
    def accounts(self):
        return tuple(self.__accounts.values())

    def account_for(self, staff):
        return next((a for a in self.__accounts.values() if a.staff is staff), None)

    def _publish(self, name, **payload):
        if self.__events:
            self.__events.publish(name, **payload)

    # creating accounts -----------------------------------------------------
    def check_new_account(self, staff, username, password):
        """Validate everything BEFORE anything is changed (used by Hospital.register_staff)."""
        username = require_username(username)
        check_password_strength(password, username)
        if username in self.__accounts:
            raise DuplicateRecordError(f"username {username!r} is already taken")
        if staff is not None and self.account_for(staff):
            raise DuplicateRecordError(f"{staff.name} already has a login")
        return username

    def create_first_administrator(self, admin, username, password):
        """Bootstrap: the very first account must belong to an administrator."""
        if self.__accounts:
            raise AuthorizationError("the first administrator already exists; log in as an administrator")
        if not getattr(admin, "can_manage_staff", False):
            raise AuthorizationError("the first account must belong to an Administrator")
        return self.__add(admin, username, password, created_by="system setup")

    def create_account(self, session, staff, username, password):
        session.require("can_manage_staff", "create login accounts")
        return self.__add(staff, username, password, created_by=session.username)

    def __add(self, staff, username, password, created_by):
        username = self.check_new_account(staff, username, password)
        account = UserAccount(username, password, staff)
        self.__accounts[username] = account
        self._publish("account.created", username=username, role=staff.role(), by=created_by)
        return account

    # logging in and out ----------------------------------------------------
    def login(self, username, password):
        account = self.__accounts.get((username or "").strip().lower()) if isinstance(username, str) else None
        if account is None:
            self._publish("login.failed", username=username, reason="unknown user")
            raise AuthenticationError("wrong username or password")       # same message: don't reveal which
        if not account.is_active:
            raise AuthenticationError("this account has been deactivated - contact the administrator")
        if account.is_locked:
            raise AuthenticationError("this account is locked after too many wrong passwords - "
                                      "ask the administrator to reset it")
        if not account.verify(password):
            account._register_failure()
            self._publish("login.failed", username=account.username, reason="wrong password")
            if account.is_locked:
                self._publish("account.locked", username=account.username)
                raise AuthenticationError("wrong password - the account is now locked")
            left = UserAccount.MAX_FAILED_ATTEMPTS - account.failed_attempts
            raise AuthenticationError(f"wrong username or password ({left} attempt(s) left)")
        now = self.__clock()
        account._register_success(now)
        self._publish("login.success", username=account.username, role=account.staff.role())
        return Session(account, now)

    def logout(self, session):
        if session.is_open:
            session._close()
            self._publish("logout", username=session.username)

    # managing accounts -----------------------------------------------------
    def _get(self, username):
        account = self.__accounts.get(require_username(username))
        if account is None:
            raise ValidationError(f"no account called {username!r}")
        return account

    def reset_password(self, session, username, new_password):
        session.require("can_manage_staff", "reset passwords")
        self._get(username)._set_password(new_password)
        self._publish("account.password_reset", username=username, by=session.username)

    def change_own_password(self, session, old_password, new_password):
        if not session.is_open:
            raise AuthenticationError("your session has ended - please log in again")
        if not session.account.verify(old_password):
            raise AuthenticationError("current password is wrong")
        session.account._set_password(new_password)
        self._publish("account.password_changed", username=session.username)

    def set_active(self, session, username, active):
        session.require("can_manage_staff", "activate or deactivate accounts")
        account = self._get(username)
        if account is session.account and not active:
            raise ValidationError("you cannot deactivate your own account")
        account._set_active(active)
        self._publish("account.activated" if active else "account.deactivated",
                      username=account.username, by=session.username)
