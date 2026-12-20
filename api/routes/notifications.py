"""通知：收藏的活動「即將開賣、即將開始、即將結束」（前一天通知），網頁右上角的鈴鐺。

通知不事先產生（Access 沒有排程），每次由 sql/notifications.sql 從收藏和活動日期即時算出；
已讀不另外建表，記在收藏的「通知已讀時間」（SaveTable.SaveNotifyReadDate）。
只有「使用者」角色有收藏，所以也只有使用者有通知。
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

import db
from common import MAX_ID, USER, require_role

router = APIRouter()


class ReadBody(BaseModel):
    event_id: int = Field(ge=1, le=MAX_ID)


@router.get("/api/notifications")
def list_notifications(user: dict = Depends(require_role(USER))):
    """最近 7 天的通知（未讀的排前面），以及未讀的數量（有未讀時鈴鐺右上角顯示色點）。"""
    with db.connect() as conn:
        items = db.run(conn, "notifications", user_id=user["UserID"])
    for n in items:
        n["IsRead"] = bool(n["IsRead"])
    items.sort(key=lambda n: n["IsRead"])  # 排序是穩定的：未讀、已讀各自維持 SQL 的順序（通知日新的在前）
    return {"unread": sum(not n["IsRead"] for n in items), "items": items}


@router.post("/api/notifications/read")
def read_notification(body: ReadBody, user: dict = Depends(require_role(USER))):
    """點開一則通知：這場收藏活動目前的通知都標為已讀。"""
    with db.connect() as conn:
        count = db.execute(conn, "mark_notification_read", user_id=user["UserID"], event_id=body.event_id)
    return {"read": count > 0}


@router.post("/api/notifications/read-all")
def read_all_notifications(user: dict = Depends(require_role(USER))):
    """全部標為已讀。"""
    with db.connect() as conn:
        db.execute(conn, "mark_all_notifications_read", user_id=user["UserID"])
    return {"read": True}
