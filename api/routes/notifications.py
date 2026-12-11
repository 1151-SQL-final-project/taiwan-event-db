"""通知：收藏的活動「即將開賣、即將開始、即將結束」（前一天通知），網頁右上角的鈴鐺。

通知不事先產生（Access 沒有排程），每次由 sql/notifications.sql 從收藏和活動日期即時算出；
已讀紀錄存在 NotificationReadTable。只有「使用者」角色有收藏，所以也只有使用者有通知。
"""
import pyodbc
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import db
from common import MAX_ID, NOTIFY_NAMES, USER, require_role

router = APIRouter()


class ReadBody(BaseModel):
    event_id: int = Field(ge=1, le=MAX_ID)
    notify_type: int  # 通知類型代碼（api/codes.py）


def load_notifications(conn, user_id: int) -> list[dict]:
    rows = db.run(conn, "notifications", user_id=user_id)
    for r in rows:
        r["IsRead"] = r.pop("ReadCount") > 0
    return rows


def mark_read(conn, user_id: int, event_id: int, notify_type: int):
    try:
        db.execute(conn, "insert_notification_read", user_id=user_id, event_id=event_id, notify_type=notify_type)
    except pyodbc.IntegrityError:
        pass  # 已經標過（複合唯一索引擋下），或活動已經被刪除，都不用處理


@router.get("/api/notifications")
def list_notifications(user: dict = Depends(require_role(USER))):
    """最近 7 天的通知（未讀的排前面），以及未讀的數量（有未讀時鈴鐺右上角顯示色點）。"""
    with db.connect() as conn:
        items = load_notifications(conn, user["UserID"])
    items.sort(key=lambda r: r["IsRead"])  # 排序是穩定的：未讀、已讀各自維持 SQL 的順序（通知日新的在前）
    return {"unread": sum(not r["IsRead"] for r in items), "items": items}


@router.post("/api/notifications/read")
def read_notification(body: ReadBody, user: dict = Depends(require_role(USER))):
    """點開一則通知：標為已讀。"""
    if body.notify_type not in NOTIFY_NAMES:
        raise HTTPException(400, "通知類型不正確")
    with db.connect() as conn:
        mark_read(conn, user["UserID"], body.event_id, body.notify_type)
    return {"read": True}


@router.post("/api/notifications/read-all")
def read_all_notifications(user: dict = Depends(require_role(USER))):
    """全部標為已讀。"""
    with db.connect() as conn:
        unread = [r for r in load_notifications(conn, user["UserID"]) if not r["IsRead"]]
        for r in unread:
            mark_read(conn, user["UserID"], r["EventID"], r["NotifyType_FK"])
    return {"read": len(unread)}
