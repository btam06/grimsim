from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.services.accounts import AccountError, Accounts

# The site's logins (see app/services/accounts.py): anyone logged in sees who
# they are and changes their own password; admins manage everyone's.

router = APIRouter(prefix="/accounts", tags=["accounts"])


class Me(BaseModel):
    enabled: bool
    name: str | None = None
    admin: bool = False


class Account(BaseModel):
    name: str
    admin: bool


class NewAccount(BaseModel):
    name: str
    password: str
    admin: bool = False


class Password(BaseModel):
    password: str


class Admin(BaseModel):
    admin: bool


def _accounts() -> Accounts | None:
    return Accounts(settings.auth_dir) if settings.auth_dir else None


def _user(x_remote_user: str | None = Header(default=None)) -> tuple[Accounts, str]:
    accounts = _accounts()
    if accounts is None:
        raise HTTPException(status_code=404, detail="logins aren't managed here")
    if not x_remote_user or not accounts.exists(x_remote_user):
        raise HTTPException(status_code=403, detail="not logged in")
    return accounts, x_remote_user


def _admin(user: tuple[Accounts, str] = Depends(_user)) -> tuple[Accounts, str]:
    accounts, name = user
    if not accounts.is_admin(name):
        raise HTTPException(status_code=403, detail="only admins manage logins")
    return user


def _bad(error: AccountError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(error))


@router.get("/me", response_model=Me)
def me(x_remote_user: str | None = Header(default=None)):
    accounts = _accounts()
    if accounts is None or not x_remote_user or not accounts.exists(x_remote_user):
        return Me(enabled=False)
    return Me(enabled=True, name=x_remote_user, admin=accounts.is_admin(x_remote_user))


@router.put("/me/password", status_code=204)
def change_my_password(payload: Password, user=Depends(_user)):
    accounts, name = user
    try:
        accounts.set_password(name, payload.password)
    except AccountError as error:
        raise _bad(error) from error


@router.get("", response_model=list[Account])
def list_accounts(user=Depends(_admin)):
    return user[0].list()


@router.post("", response_model=Account, status_code=201)
def add_account(payload: NewAccount, user=Depends(_admin)):
    try:
        user[0].add(payload.name, payload.password, payload.admin)
    except AccountError as error:
        raise _bad(error) from error
    return Account(name=payload.name, admin=payload.admin)


@router.put("/{name}/password", status_code=204)
def set_password(name: str, payload: Password, user=Depends(_admin)):
    try:
        user[0].set_password(name, payload.password)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="no such login") from error
    except AccountError as error:
        raise _bad(error) from error


@router.put("/{name}/admin", response_model=Account)
def set_admin(name: str, payload: Admin, user=Depends(_admin)):
    accounts, by = user
    try:
        accounts.set_admin(name, payload.admin, by=by)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="no such login") from error
    except AccountError as error:
        raise _bad(error) from error
    return Account(name=name, admin=payload.admin)


@router.delete("/{name}", status_code=204)
def remove_account(name: str, user=Depends(_admin)):
    accounts, by = user
    try:
        accounts.remove(name, by=by)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="no such login") from error
    except AccountError as error:
        raise _bad(error) from error
