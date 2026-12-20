"""通知：網頁右上角的鈴鐺。三種角色的通知不同，都不事先產生（Access 沒有排程），打開網站時由 SQL 即時算出：
- 使用者：收藏的活動「即將開賣、即將開始、即將結束」（前一天通知），sql/notifications.sql；
  已讀記在收藏的「通知已讀時間」（SaveTable.SaveNotifyReadDate），可以一場一場標已讀。
- 商家：自己的活動「通過上架、被退回、違規下架」，sql/merchant/notifications.sql；
- 管理員：有活動在等審核，sql/admin/notifications.sql。
  商家、管理員看活動的「審核狀態更新時間」（EventTable.EventStatusDate），已讀記在帳號的「通知已讀時間」
  （UserTable.UserNotifyReadDate），點開任一則就全部標為已讀。都不另外建表。
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

import db
from common import ADMIN, MAX_ID, MERCHANT, USER, current_user

router = APIRouter()

NOTIFY_SQL = {USER: "notifications", MERCHANT: "merchant/notifications", ADMIN: "admin/notifications"}


class ReadBody(BaseModel):
    event_id: int = Field(ge=1, le=MAX_ID)


@router.get("/api/notifications")
def list_notifications(user: dict = Depends(current_user)):
    """目前的通知（未讀的排前面），以及未讀的數量（有未讀時鈴鐺右上角顯示色點）。"""
    with db.connect() as conn:
        items = db.run(conn, NOTIFY_SQL[user["UserRole"]], user_id=user["UserID"])
    for n in items:
        n["IsRead"] = bool(n["IsRead"])
    items.sort(key=lambda n: n["IsRead"])  # 排序是穩定的：未讀、已讀各自維持 SQL 的順序（新的在前）
    return {"unread": sum(not n["IsRead"] for n in items), "items": items}


@router.post("/api/notifications/read")
def read_notification(body: ReadBody, user: dict = Depends(current_user)):
    """點開一則通知。使用者：這場收藏活動目前的通知都標為已讀；商家、管理員：全部標為已讀（已讀時間記在帳號上）。"""
    with db.connect() as conn:
        if user["UserRole"] != USER:
            db.execute(conn, "mark_user_notifications_read", user_id=user["UserID"])
            return {"read": True}
        count = db.execute(conn, "mark_notification_read", user_id=user["UserID"], event_id=body.event_id)
    return {"read": count > 0}


@router.post("/api/notifications/read-all")
def read_all_notifications(user: dict = Depends(current_user)):
    """全部標為已讀。"""
    with db.connect() as conn:
        db.execute(conn, "mark_all_notifications_read" if user["UserRole"] == USER else "mark_user_notifications_read",
                   user_id=user["UserID"])
    return {"read": True}
