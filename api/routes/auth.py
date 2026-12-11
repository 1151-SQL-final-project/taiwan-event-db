"""註冊、登入、目前登入的帳號（修改名稱）。"""
import re
import time

import pyodbc
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

import db
import security
from common import MERCHANT, USER, access_error_message, current_user

router = APIRouter()


class RegisterBody(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    email: str = Field(min_length=3, max_length=50)
    password: str = Field(max_length=128)  # 長度在 check_password 檢查，錯誤訊息才是中文
    role: int = USER  # 角色代碼：1 使用者、2 商家


# 信箱：@ 前後都要有字、不能有空格，@ 後面要有「.」
EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def check_password(password: str):
    """密碼 8 到 128 個字，而且不能全部是空白。"""
    if not 8 <= len(password) <= 128:
        raise HTTPException(400, "密碼要 8 到 128 個字")
    if not password.strip():
        raise HTTPException(400, "密碼不能全部是空白")


# 同一台電腦對同一個帳號，5 分鐘內密碼錯 10 次就先擋住。記在記憶體，重開後端會歸零
LOGIN_MAX_FAILURES, LOGIN_WINDOW_SECONDS = 10, 300
_failures: dict[tuple[str, str], list[float]] = {}


class LoginBody(BaseModel):
    email: str
    password: str


@router.post("/api/auth/register", status_code=201)
def register(body: RegisterBody):
    if body.role not in (USER, MERCHANT):  # 管理員不開放註冊
        raise HTTPException(400, "身分只能選「使用者」或「商家」")
    if not body.name.strip():
        raise HTTPException(400, "名稱不能空白")
    check_password(body.password)
    email = body.email.strip().lower()
    if not EMAIL_RE.fullmatch(email):
        raise HTTPException(400, "請輸入正確的電子郵件格式（不能有空格）")
    with db.connect() as conn:
        if db.run(conn, "user_by_email", email=email):
            raise HTTPException(409, "這個信箱已經註冊過了")
        try:
            db.execute(conn, "insert_user", name=body.name.strip(), email=email,
                       password_hash=security.hash_password(body.password),
                       role=body.role)
        except pyodbc.Error as exc:  # 例如信箱格式不符合驗證規則、縣市編號不存在
            raise HTTPException(400, access_error_message(exc)) from exc
        user_id = db.last_id(conn)
    return {"token": security.make_token(user_id), "user_id": user_id, "role": body.role}


@router.post("/api/auth/login")
def login(body: LoginBody, request: Request):
    email = body.email.strip().lower()
    key = (request.client.host if request.client else "", email)
    now = time.monotonic()
    for k in [k for k, times in _failures.items() if now - times[-1] > LOGIN_WINDOW_SECONDS]:
        del _failures[k]  # 清掉過期的紀錄，不會一直變大
    recent = [t for t in _failures.get(key, []) if now - t <= LOGIN_WINDOW_SECONDS]
    if len(recent) >= LOGIN_MAX_FAILURES:
        raise HTTPException(429, "密碼錯誤太多次，請 5 分鐘後再試")
    with db.connect() as conn:
        rows = db.run(conn, "user_by_email", email=email)
    if not rows or not security.verify_password(body.password, rows[0]["UserPasswordHash"]):
        _failures[key] = [*recent, now]
        raise HTTPException(401, "信箱或密碼錯誤")
    _failures.pop(key, None)
    user = rows[0]
    return {"token": security.make_token(user["UserID"]), "user_id": user["UserID"], "role": user["UserRole_FK"]}


@router.get("/api/me")
def me(user: dict = Depends(current_user)):
    return user


class NameBody(BaseModel):
    name: str = Field(min_length=1, max_length=20)


@router.put("/api/me")
def update_my_name(body: NameBody, user: dict = Depends(current_user)):
    """修改名稱：使用者的暱稱、商家的商家名稱（活動頁顯示的商家名稱）。"""
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "名稱不能空白")
    with db.connect() as conn:
        db.execute(conn, "update_user_name", name=name, user_id=user["UserID"])
        return db.run(conn, "user_by_id", user_id=user["UserID"])[0]


# 登入頁的一鍵示範帳號：改了密碼大家就不能登入，所以不開放修改
DEMO_EMAILS = {"student@example.com", "merchant@example.com", "admin@example.com"}


class PasswordBody(BaseModel):
    old_password: str
    new_password: str


@router.put("/api/me/password")
def update_my_password(body: PasswordBody, user: dict = Depends(current_user)):
    """修改密碼：要先輸入目前的密碼。密碼錯回 400（401 會讓網頁登出）。"""
    if user["UserEmail"] in DEMO_EMAILS:
        raise HTTPException(400, "示範帳號不能修改密碼")
    check_password(body.new_password)
    with db.connect() as conn:
        rows = db.run(conn, "user_by_email", email=user["UserEmail"])
        if not rows or not security.verify_password(body.old_password, rows[0]["UserPasswordHash"]):
            raise HTTPException(400, "目前的密碼不正確")
        if body.old_password == body.new_password:
            raise HTTPException(400, "新密碼不能和目前的密碼相同")
        db.execute(conn, "update_user_password", password_hash=security.hash_password(body.new_password),
                   user_id=user["UserID"])
    return {"ok": True}
