"""商家後台：場館、上架與修改活動（含優惠）、上傳活動圖片、送出前的重複檢查。"""
import datetime as dt
import uuid
from typing import Annotated

import pyodbc
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel

import db
import similar
from common import (ADMIN, IMAGE_TYPES, LISTED, MAX_ID, MERCHANT, OFFLINE, PENDING, STATUS_NAMES, UPLOAD_DIR,
                    UPLOAD_MAX_BYTES, access_error_message, auto_offline, day_start, require_role)

router = APIRouter()

PRICE_MAX = 10_000_000       # 票價與優惠價上限（避免超過 Access 長整數，也擋掉多打幾個 0）
DESCRIPTION_MAX = 5000       # 活動說明字數上限，和網頁的字數提示相同
SESSIONS_MAX = 100


# 長度、金額在 check_event_body 檢查，才能回傳中文說明
class DiscountBody(BaseModel):
    discount_type_id: int
    price: int
    description: str | None = None
    start_date: dt.date | None = None
    end_date: dt.date | None = None


class SessionBody(BaseModel):
    start: dt.datetime
    end: dt.datetime | None = None


class EventBody(BaseModel):
    title: str
    category_id: int
    venue_id: int
    start_date: dt.date
    end_date: dt.date
    price: int | None = None  # 全票；0 = 免費；空值 = 未公布
    url: str | None = None
    description: str | None = None
    sale_start: dt.datetime | None = None  # 開賣時間（到時、分）；空值 = 沒有提供
    image_url: str | None = None  # 上傳後的 uploads/檔名，或外部圖片網址；空值 = 用類別插圖
    discounts: list[DiscountBody] = []
    sessions: list[SessionBody] | None = None  # 場次；None = 不變更，空清單 = 清掉


class VenueBody(BaseModel):
    name: str
    city_id: int
    address: str


def check_text(label: str, value: str | None, limit: int, required: bool = False):
    if required and not (value or "").strip():
        raise HTTPException(400, f"請輸入{label}")
    if len(value or "") > limit:
        raise HTTPException(400, f"{label}最多 {limit:,} 個字")


def check_price(label: str, price: int | None):
    if price is not None and not 0 <= price <= PRICE_MAX:
        raise HTTPException(400, f"{label}要在 0 到 {PRICE_MAX:,} 元之間")


def check_event_refs(conn, body: EventBody):
    """類別、場館、優惠類型要存在；早鳥優惠要有截止日（資料表驗證規則也會擋，這裡先給清楚的說明）。"""
    if all(c["CategoryID"] != body.category_id for c in db.run(conn, "list_categories")):
        raise HTTPException(400, "請選擇類別")
    if all(v["VenueID"] != body.venue_id for v in db.run(conn, "list_venues")):
        raise HTTPException(400, "找不到這個場館，請重新選擇")
    types = {t["DiscountTypeID"]: t["DiscountTypeName"] for t in db.run(conn, "list_discount_types")}
    for i, d in enumerate(body.discounts, 1):
        name = types.get(d.discount_type_id)
        if name is None:
            raise HTTPException(400, f"第 {i} 筆優惠：請選擇優惠類型")
        if name == "早鳥優惠" and not d.end_date:
            raise HTTPException(400, f"第 {i} 筆優惠（早鳥優惠）：請填截止日期")


def check_event_body(body: EventBody):
    check_text("活動名稱", body.title, 100, required=True)
    check_text("活動網址", body.url, 255)
    check_text("圖片網址", body.image_url, 255)
    check_text("活動說明", body.description, DESCRIPTION_MAX)
    check_price("全票價格", body.price)
    if body.end_date < body.start_date:
        raise HTTPException(400, "活動結束日期不能早於開始日期")
    if body.end_date < dt.date.today():
        raise HTTPException(400, "結束日期已經過了；活動結束後會自動下架，不需要再上架")
    if body.sale_start and body.sale_start.date() > body.end_date:
        raise HTTPException(400, "開賣時間不能晚於活動結束日期")
    if body.url and not body.url.startswith(("http://", "https://")):
        raise HTTPException(400, "活動網址要以 http:// 或 https:// 開頭")
    if body.image_url and not body.image_url.startswith(("http://", "https://", "uploads/")):
        raise HTTPException(400, "圖片網址要以 http:// 或 https:// 開頭")
    seen = {}
    for i, d in enumerate(body.discounts, 1):
        check_text(f"第 {i} 筆優惠的說明", d.description, 100)
        check_price(f"第 {i} 筆優惠價", d.price)
        if d.start_date and d.end_date and d.end_date < d.start_date:
            raise HTTPException(400, f"第 {i} 筆優惠：截止日期不能早於開始日期")
        if d.end_date and d.end_date > body.end_date:
            raise HTTPException(400, f"第 {i} 筆優惠：截止日期不能晚於活動結束日期")
        if body.price is not None and d.price > body.price:
            raise HTTPException(400, f"第 {i} 筆優惠：優惠價 NT${d.price} 比全票 NT${body.price} 還貴")
        key = (d.discount_type_id, d.price, (d.description or "").strip(), d.start_date, d.end_date)
        if key in seen:
            raise HTTPException(400, f"第 {seen[key]} 筆和第 {i} 筆優惠完全相同，請刪掉一筆")
        seen[key] = i
    if len(body.sessions or []) > SESSIONS_MAX:
        raise HTTPException(400, f"場次最多 {SESSIONS_MAX} 場")
    for i, s in enumerate(body.sessions or [], 1):
        if not body.start_date <= s.start.date() <= body.end_date:
            raise HTTPException(400, f"第 {i} 場：場次要在活動日期內")
        if s.end and (s.end.replace(tzinfo=None) < s.start.replace(tzinfo=None)):
            raise HTTPException(400, f"第 {i} 場：結束時間不能早於開始時間")
        # 跨夜場可以到活動結束日的隔天
        if s.end and s.end.date() > body.end_date + dt.timedelta(days=1):
            raise HTTPException(400, f"第 {i} 場：結束時間超出活動日期")


def session_text(sessions: list[SessionBody]) -> str | None:
    """存進 EventShowTimes 的格式：開始|結束;開始|結束（yyyy-mm-ddThh:nn），依開始時間排。"""
    rows = sorted((s.start.strftime("%Y-%m-%dT%H:%M"), (s.end or s.start).strftime("%Y-%m-%dT%H:%M")) for s in sessions)
    return ";".join(f"{a}|{b}" for a, b in rows) or None


def save_sessions(conn, event_id: int, sessions: list[SessionBody] | None):
    if sessions is not None:
        db.execute(conn, "merchant/update_show_times", event_id=event_id, show_times=session_text(sessions))


def event_params(body: EventBody) -> dict:
    return {
        "category_id": body.category_id, "venue_id": body.venue_id, "title": body.title.strip(),
        "start_date": day_start(body.start_date), "end_date": day_start(body.end_date), "price": body.price,
        "url": (body.url or "").strip() or None, "description": (body.description or "").strip() or None,
        "sale_start": body.sale_start.replace(tzinfo=None, second=0, microsecond=0) if body.sale_start else None,
        "image_url": (body.image_url or "").strip() or None,
    }


def save_discounts(conn, event_id: int, discounts: list[DiscountBody]):
    """這場活動的優惠整批換成新的（先刪再新增）。早鳥沒填截止日等錯誤會被資料表驗證規則擋下。"""
    db.execute(conn, "merchant/delete_event_discounts", event_id=event_id)
    for d in discounts:
        db.execute(conn, "insert_discount", event_id=event_id, discount_type_id=d.discount_type_id,
                   description=(d.description or "").strip() or None, price=d.price,
                   start_date=day_start(d.start_date), end_date=day_start(d.end_date))


@router.get("/api/venues")
def list_venues(_user: dict = Depends(require_role(MERCHANT, ADMIN))):
    with db.connect() as conn:
        return db.run(conn, "list_venues")


@router.post("/api/venues", status_code=201)
def create_venue(body: VenueBody, _user: dict = Depends(require_role(MERCHANT, ADMIN))):
    check_text("場館名稱", body.name, 50, required=True)
    check_text("場館地址", body.address, 100, required=True)
    with db.connect() as conn:
        if all(c["CityID"] != body.city_id for c in db.run(conn, "list_cities")):
            raise HTTPException(400, "請選擇縣市")
        try:
            db.execute(conn, "insert_venue", name=body.name.strip(), city_id=body.city_id, address=body.address.strip())
        except pyodbc.Error as exc:
            raise HTTPException(400, access_error_message(exc)) from exc
        return {"venue_id": db.last_id(conn)}


class SimilarCheckBody(BaseModel):
    title: str
    venue_id: int
    start_date: dt.date
    end_date: dt.date
    url: str | None = None
    event_id: int | None = None  # 修改活動時填，比對時排除自己


@router.post("/api/merchant/events/similar")
def merchant_similar_events(body: SimilarCheckBody, user: dict = Depends(require_role(MERCHANT))):
    """送出審核前先檢查：系統裡有沒有相似的活動（規則和管理員審核時相同，見 api/similar.py）。
    只回傳已上架的活動，和這個商家自己的活動（其他商家還在待審核的活動不公開）。"""
    with db.connect() as conn:
        venue = next((v for v in db.run(conn, "list_venues") if v["VenueID"] == body.venue_id), None)
        if venue is None:
            raise HTTPException(400, "找不到這個場館")
        candidates = db.run(conn, "admin/similar_events", event_id=body.event_id or 0,
                            start_date=day_start(body.start_date), end_date=day_start(body.end_date))
    event = {"EventTitle": body.title, "EventVenue_FK": body.venue_id, "CityName": venue["CityName"],
             "EventURL": (body.url or "").strip() or None}
    visible = [c for c in candidates if c["EventStatus_FK"] == LISTED or c["EventOrganizer_FK"] == user["UserID"]]
    return similar.find_similar(event, visible)[:5]


@router.get("/api/merchant/events")
def merchant_events(user: dict = Depends(require_role(MERCHANT))):
    """我上架的所有活動（各種審核狀態）。打開後台時順便執行自動下架。"""
    with db.connect() as conn:
        auto_offline(conn)
        return db.run(conn, "merchant/list_my_events", organizer_id=user["UserID"])


@router.get("/api/merchant/summary")
def merchant_summary(user: dict = Depends(require_role(MERCHANT))):
    """商家後台狀態分頁的場數與總收藏：我的活動依審核狀態分組（GROUP BY）。"""
    with db.connect() as conn:
        return {"by_status": db.run(conn, "merchant/my_stats_by_status", organizer_id=user["UserID"])}


@router.get("/api/merchant/venue-events")
def merchant_venue_events(venue_id: Annotated[int, Query(ge=1, le=MAX_ID)], start_date: dt.date, end_date: dt.date,
                          event_id: int = Query(default=0, ge=0, le=MAX_ID),
                          _user: dict = Depends(require_role(MERCHANT))):
    """上架表單選好場館和日期後，列出同場館、日期重疊的已上架活動（避免撞期）。"""
    if end_date < start_date:
        return []
    with db.connect() as conn:
        return db.run(conn, "merchant/venue_events_overlap", venue_id=venue_id, event_id=event_id,
                      start_date=day_start(start_date), end_date=day_start(end_date))


@router.post("/api/merchant/images", status_code=201)
async def merchant_upload_image(request: Request, _user: dict = Depends(require_role(MERCHANT))):
    """上傳活動圖片：請求內容直接是圖片檔（Content-Type 填圖片格式），5 MB 以內。
    存成 uploads/隨機檔名，回傳路徑，上架或修改活動時放在 image_url。"""
    kind = IMAGE_TYPES.get(request.headers.get("content-type", "").split(";")[0].strip().lower())
    if not kind:
        raise HTTPException(400, "只能上傳 JPG、PNG、WebP 或 GIF 圖片")
    data = await request.body()
    if not data:
        raise HTTPException(400, "沒有收到圖片")
    if len(data) > UPLOAD_MAX_BYTES:
        raise HTTPException(400, "圖片要在 5 MB 以內")
    ext, signatures = kind
    if not data.startswith(signatures) or (ext == "webp" and data[8:12] != b"WEBP"):
        raise HTTPException(400, "檔案內容不是這種格式的圖片")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    (UPLOAD_DIR / name).write_bytes(data)
    return {"url": f"uploads/{name}"}


@router.post("/api/merchant/events", status_code=201)
def merchant_create_event(body: EventBody, user: dict = Depends(require_role(MERCHANT))):
    """上架活動（含多筆優惠）。新活動一律是「待審核」，管理員通過後才會公開。"""
    check_event_body(body)
    with db.connect() as conn:  # 活動和優惠在同一個交易裡，任何一筆失敗就全部取消
        check_event_refs(conn, body)
        try:
            db.execute(conn, "merchant/insert_event", organizer_id=user["UserID"], **event_params(body))
            event_id = db.last_id(conn)
            save_discounts(conn, event_id, body.discounts)
            save_sessions(conn, event_id, body.sessions)
        except pyodbc.Error as exc:
            raise HTTPException(400, access_error_message(exc)) from exc
    return {"event_id": event_id, "status": PENDING}


@router.delete("/api/merchant/events/{event_id}")
def merchant_remove_event(event_id: int = Path(ge=1, le=MAX_ID), expect: int | None = None,
                          user: dict = Depends(require_role(MERCHANT))):
    """商家撤掉自己的活動：上架中 → 已下架；待審核、已退回沒人收藏就刪除，有人收藏改成已下架（收藏紀錄留著）。
    expect：商家畫面上看到的狀態代碼；已經變了（例如剛好被通過）就不動作。"""
    with db.connect() as conn:
        mine = db.run(conn, "merchant/list_my_events", organizer_id=user["UserID"])
        event = next((e for e in mine if e["EventID"] == event_id), None)
        if event is None:
            raise HTTPException(404, "找不到這個活動，或不是你上架的活動")
        if expect and event["EventStatus_FK"] != expect:
            raise HTTPException(409, f"這場活動剛剛變成「{STATUS_NAMES[event['EventStatus_FK']]}」，沒有{'撤回' if expect == PENDING else '變更'}")
        if event["EventStatus_FK"] == OFFLINE:
            raise HTTPException(400, "這場活動已經下架了")
        if event["EventStatus_FK"] != LISTED and event["SaveCount"] == 0:
            db.execute(conn, "admin/delete_event", event_id=event_id)
            return {"event_id": event_id, "result": "deleted"}
        db.execute(conn, "admin/update_event_status", status=OFFLINE, reason=None, event_id=event_id)
    return {"event_id": event_id, "result": "offline"}


@router.put("/api/merchant/events/{event_id}")
def merchant_update_event(body: EventBody, event_id: int = Path(ge=1, le=MAX_ID),
                          user: dict = Depends(require_role(MERCHANT))):
    """修改自己的活動與優惠；修改後回到「待審核」，管理員重新通過才會再公開。待審核（要先撤回）、已下架的不能修改。"""
    with db.connect() as conn:
        rows = db.run(conn, "event_detail", event_id=event_id)  # 先看能不能改，再檢查內容
        if not rows or rows[0]["EventOrganizer_FK"] != user["UserID"]:
            raise HTTPException(404, "找不到這個活動，或不是你上架的活動")
        if rows[0]["EventStatus_FK"] == OFFLINE:
            raise HTTPException(400, "已下架的活動不能修改，請複製成新活動")
        if rows[0]["EventStatus_FK"] == PENDING:
            raise HTTPException(400, "待審核的活動不能修改，請先撤回，改好再重新送出")
        check_event_body(body)
        check_event_refs(conn, body)
        try:
            changed = db.execute(conn, "merchant/update_event", event_id=event_id, organizer_id=user["UserID"],
                                 **event_params(body))
            if not changed:
                raise HTTPException(409, "活動狀態剛剛改變了，請重新整理")
            save_discounts(conn, event_id, body.discounts)
            save_sessions(conn, event_id, body.sessions)
        except pyodbc.Error as exc:
            raise HTTPException(400, access_error_message(exc)) from exc
    return {"event_id": event_id, "status": PENDING}
