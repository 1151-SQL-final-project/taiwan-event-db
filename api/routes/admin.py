"""管理員後台：活動清單、審核面板、重複提醒、改變審核狀態（通過、退回、違規下架、重新上架）。"""
import datetime as dt

import pyodbc
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, Field

import db
import similar
from common import (ADMIN, LISTED, MAX_ID, MERCHANT, OFFLINE, PENDING, REJECTED, STATUS_NAMES, STATUSES, auto_offline,
                    day_start, like_pattern, load_event, require_role)

router = APIRouter()


class StatusBody(BaseModel):
    status: int  # 審核狀態代碼（api/codes.py）
    reason: str | None = Field(default=None, max_length=255)  # 退回、違規下架時必填：勾選的理由＋補充說明


# 管理員可以做的狀態變更：(原本的狀態, 新狀態)。被退回的活動要由商家修改後重新送審
ALLOWED_CHANGES = {
    (PENDING, LISTED): "通過審核",
    (PENDING, REJECTED): "退回",
    (LISTED, OFFLINE): "違規下架",
    (OFFLINE, LISTED): "重新上架",
}


@router.get("/api/admin/events")
def admin_events(
    status: int | None = None,
    keyword: str | None = None,
    category_id: int | None = Query(default=None, ge=1, le=MAX_ID),
    city_id: int | None = Query(default=None, ge=1, le=MAX_ID),
    source: str | None = Query(default=None, pattern="^(merchant|other)$"),
    date_from: dt.date | None = Query(default=None, ge=dt.date(1900, 1, 1)),
    date_to: dt.date | None = Query(default=None, ge=dt.date(1900, 1, 1)),
    sort: str = Query(default="new", pattern="^(new|start|end)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=200),
    _user: dict = Depends(require_role(ADMIN)),
):
    """所有活動，可依審核狀態（代碼）、關鍵字、類別、縣市、來源（商家上架／其他）、日期篩選。
    排序 sort：new 最新的排前面（只看待審核時，最早送出的排前面）；start 開始日早的排前面；end 結束日早的排前面。
    打開後台時先執行自動下架，回傳 auto_offlined 是這次下架的筆數。"""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(400, "開始日期不能晚於結束日期")
    sql, _ = db.load_sql("admin/list_events")
    conditions, params = [], []
    if status:
        if status not in STATUSES:
            raise HTTPException(400, "審核狀態不正確")
        conditions.append("e.EventStatus = ?")
        params.append(status)
    if keyword:
        conditions.append("(e.EventTitle LIKE ? OR u.UserName LIKE ?)")
        params += [like_pattern(keyword)] * 2
    if category_id is not None:
        conditions.append("e.EventCategory_FK = ?")
        params.append(category_id)
    if city_id is not None:
        conditions.append("v.VenueCity_FK = ?")
        params.append(city_id)
    if source:
        conditions.append("u.UserRole = ?" if source == "merchant" else "u.UserRole <> ?")
        params.append(MERCHANT)
    if date_from:
        conditions.append("e.EventEndDate >= ?")
        params.append(day_start(date_from))
    if date_to:
        conditions.append("e.EventStartDate <= ?")
        params.append(dt.datetime.combine(date_to, dt.time.max))
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    newest = "e.EventID" if status == PENDING else "e.EventID DESC"
    sql += " ORDER BY " + {"new": newest, "start": "e.EventStartDate, e.EventID", "end": "e.EventEndDate, e.EventID"}[sort]
    with db.connect() as conn:
        offlined = auto_offline(conn)
        rows = db.query(conn, sql, params)
        counts = {r["EventStatus"]: r["EventCount"] for r in db.run(conn, "admin/stats_events_by_status")}
        items = rows[(page - 1) * page_size: page * page_size]
        for item in items:  # 待審核的活動附上可能重複的活動，審核時提醒管理員
            if item["EventStatus"] == PENDING:
                item["Similar"] = find_similar_events(conn, item["EventID"])
    return {"total": len(rows), "page": page, "page_size": page_size, "auto_offlined": offlined,
            "counts": {s: counts.get(s, 0) for s in STATUSES}, "items": items}


@router.get("/api/admin/stats")
def admin_stats(_user: dict = Depends(require_role(ADMIN))):
    """數據頁的管理員區塊：各審核狀態的活動數、各縣市上架中的活動數。"""
    with db.connect() as conn:
        statuses = db.run(conn, "admin/stats_events_by_status")
        for r in statuses:
            r["EventStatusName"] = STATUS_NAMES[r["EventStatus"]]  # 資料庫只存代碼，名稱在 api/codes.py
        return {"statuses": statuses, "cities": db.run(conn, "stats_events_by_city")}


def find_similar_events(conn, event_id: int) -> list[dict]:
    """和這場活動日期重疊、名稱相似（加上場館、縣市）的其他已上架或待審核活動。"""
    rows = db.run(conn, "event_detail", event_id=event_id)
    if not rows:
        raise HTTPException(404, "找不到這個活動")
    event = rows[0]
    candidates = db.run(conn, "admin/similar_events", event_id=event_id,
                        start_date=event["EventStartDate"], end_date=event["EventEndDate"])
    return similar.find_similar(event, candidates)[:5]


@router.get("/api/admin/events/{event_id}/similar")
def admin_similar_events(event_id: int = Path(ge=1, le=MAX_ID), _user: dict = Depends(require_role(ADMIN))):
    """可能重複上架的活動（名稱相似、日期重疊，加上同場館或同縣市），最多 5 筆。"""
    with db.connect() as conn:
        return find_similar_events(conn, event_id)


@router.get("/api/admin/events/{event_id}/review")
def admin_review_event(event_id: int = Path(ge=1, le=MAX_ID), _user: dict = Depends(require_role(ADMIN))):
    """審核畫面一次要的資料：活動詳情（含優惠）、可能重複的活動（待審核才查）、上架者其他活動各狀態的場數。"""
    with db.connect() as conn:
        event = load_event(conn, event_id)
        return {
            "event": event,
            "similar": find_similar_events(conn, event_id) if event["EventStatus"] == PENDING else [],
            "organizer_history": db.run(conn, "admin/organizer_history",
                                        organizer_id=event["EventOrganizer_FK"], event_id=event_id),
        }


@router.post("/api/admin/events/{event_id}/status")
def admin_set_status(body: StatusBody, event_id: int = Path(ge=1, le=MAX_ID), _user: dict = Depends(require_role(ADMIN))):
    """審核（待審核 → 上架中／已退回）、違規下架（上架中 → 已下架）、重新上架（已下架 → 上架中）。
    退回、違規下架要附上理由（reason），商家在後台看得到；其他狀態不記理由。"""
    if body.status not in STATUSES:
        raise HTTPException(400, "審核狀態不正確")
    reason = (body.reason or "").strip() or None
    if body.status == REJECTED and not reason:
        raise HTTPException(400, "請選擇退回理由")
    if body.status == OFFLINE and not reason:
        raise HTTPException(400, "請選擇下架理由")
    with db.connect() as conn:
        rows = db.run(conn, "event_detail", event_id=event_id)
        if not rows:
            raise HTTPException(404, "找不到這個活動")
        event = rows[0]
        action = ALLOWED_CHANGES.get((event["EventStatus"], body.status))
        if not action:
            raise HTTPException(400, f"「{STATUS_NAMES[event['EventStatus']]}」的活動不能改成「{STATUS_NAMES[body.status]}」")
        if body.status == LISTED and event["EventEndDate"].date() < dt.date.today():
            raise HTTPException(400, "這場活動已經結束，不能上架")
        try:
            db.execute(conn, "admin/update_event_status", status=body.status,
                       reason=reason if body.status in (REJECTED, OFFLINE) else None, event_id=event_id)
        except pyodbc.Error as exc:  # 舊的資料庫還不能在已下架的活動記理由
            if body.status != OFFLINE:
                raise
            raise HTTPException(400, "資料庫規則還沒更新，請關掉網站後執行 db\\upgrade_db.py") from exc
    return {"event_id": event_id, "status": body.status, "action": action}
