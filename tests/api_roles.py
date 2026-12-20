"""後端 API 測試：三種角色的權限，以及商家上架 → 管理員審核（含退回理由）→ 使用者收藏 → 下架的完整流程，
還有開賣時間（即將開賣、活動狀態篩選、開賣提醒）。

用法（在專案根目錄，執行時會自動建立測試用資料庫）：
    .venv\\Scripts\\python tests\\api_roles.py

- 會另外建一個含（測試）活動的資料庫給測試用（tests/test_db.py），上架、審核、收藏不會弄髒正式資料。
- 全部通過時最後印出「全部通過」，任何一項失敗會以錯誤碼結束。
"""
import datetime as dt
import csv
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import pyodbc

import test_db

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "api"))
from codes import (ADMIN, APPROVED, END_SOON, LISTED, MERCHANT, NEW_PENDING, OFFLINE, PENDING, REJECTED,  # noqa: E402
                   RETURNED, SALE_SOON, START_SOON, TAKEN_DOWN, USER)  # 審核狀態、角色、通知類型都是代碼

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = 8769
BASE = f"http://127.0.0.1:{PORT}"
DB_COPY = None  # 測試用資料庫的路徑（main() 建好後填入），測優惠截止時間時直接寫入
results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("  ✓ " if ok else "  ✗ ") + name + (f"（{detail}）" if detail else ""), flush=True)


def api(method, path, body=None, token=None):
    """回傳 (HTTP 狀態碼, JSON)。錯誤狀態也回傳，不丟例外。"""
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


# 2×2 的 PNG，測試上傳圖片用
TINY_PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000002000000020802000000fdd49a73"
                         "0000001649444154789c63dc90e0c0c0c0c0c4c0c0c0c0c00000105a0154221d87"
                         "470000000049454e44ae426082")


def upload(data, content_type, token):
    """上傳圖片：請求內容直接是檔案。回傳 (HTTP 狀態碼, JSON)。"""
    req = urllib.request.Request(BASE + "/api/merchant/images", method="POST", data=data,
                                 headers={"Content-Type": content_type, **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


def login(email):
    status, data = api("POST", "/api/auth/login", {"email": email, "password": "test1234"})
    assert status == 200, (email, data)
    return data["token"]


def search(**params):
    return api("GET", "/api/events?" + urllib.parse.urlencode({"page_size": 100, **params}, doseq=True))[1]


def start_server(db_copy):
    env = {**os.environ, "EVENT_DB_PATH": str(db_copy), "EVENT_UPLOAD_DIR": str(db_copy.parent / "uploads")}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--app-dir", "api", "--port", str(PORT)],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(BASE + "/api/health", timeout=2)
            return proc
        except Exception:
            time.sleep(0.5)
    proc.kill()
    raise RuntimeError("後端沒有啟動")


def run():
    today = dt.date.today()
    day = lambda n: (today + dt.timedelta(days=n)).isoformat()  # noqa: E731

    print("【登入與註冊】")
    admin, merchant, student = (login(f"{who}@example.com") for who in ("admin", "merchant", "student"))
    check("三種角色都能登入", all((admin, merchant, student)))
    status, data = api("GET", "/api/me", token=merchant)
    check("/api/me 回傳角色", data.get("UserRole") == MERCHANT, data.get("UserRole"))
    email = f"shop-{uuid.uuid4().hex[:6]}@example.com"
    status, data = api("POST", "/api/auth/register", {"name": "新商家", "email": email, "password": "password123", "role": MERCHANT})
    check("可以註冊成商家", status == 201 and data["role"] == MERCHANT)
    other_merchant = data["token"]
    status, _ = api("POST", "/api/auth/register",
                    {"name": "壞人", "email": f"x-{uuid.uuid4().hex[:6]}@example.com", "password": "password123", "role": ADMIN})
    check("不能自己註冊成管理員", status == 400)

    print("【偽造的登入 token】")
    bad = {"Authorization": "Bearer a.b.\xe9"}
    def status_with(path):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + path, headers=bad), timeout=60) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            return exc.code
    any_event = search()["items"][0]["EventID"]
    check("含非 ASCII 字元的 token：公開的活動詳情照常（當成沒登入）", status_with(f"/api/events/{any_event}") == 200)
    check("含非 ASCII 字元的 token：需要登入的 API 回傳 401，不是 500", status_with("/api/me") == 401)

    print("【修改名稱】")
    status, data = api("PUT", "/api/me", {"name": "光影文創有限公司"}, token=merchant)
    check("商家可以修改商家名稱", status == 200 and data["UserName"] == "光影文創有限公司")
    check("名稱不能空白", api("PUT", "/api/me", {"name": "   "}, token=merchant)[0] == 400)
    check("沒登入不能改名稱", api("PUT", "/api/me", {"name": "壞人"})[0] == 401)
    concert = search(keyword="年度巨星巡迴演唱會")["items"][0]["EventID"]
    detail = api("GET", f"/api/events/{concert}")[1]
    check("活動詳情的商家名稱跟著更新", detail["OrganizerName"] == "光影文創有限公司" and detail["OrganizerRole"] == MERCHANT)
    # 挑一場還沒結束的開放資料活動（不寫死活動名稱，資料日期過了也能測）
    with pyodbc.connect("DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + str(DB_COPY)) as conn:
        opendata = conn.execute("SELECT TOP 1 EventID FROM EventTable WHERE EventDataSource = '文化部全國藝文活動資訊系統'"
                                " AND EventStatus = ? AND EventEndDate >= Date() ORDER BY EventID", LISTED).fetchone()[0]
    check("開放資料的活動上架者是管理員（網頁不顯示商家）", api("GET", f"/api/events/{opendata}")[1]["OrganizerRole"] == ADMIN)
    api("PUT", "/api/me", {"name": "示範商家"}, token=merchant)
    status, data = api("POST", "/api/auth/register", {"name": "沒有縣市的人", "email": f"u-{uuid.uuid4().hex[:6]}@example.com",
                                                      "password": "password123", "role": USER})
    check("註冊不用填預設縣市", status == 201)

    print("【權限】")
    check("使用者不能進商家後台", api("GET", "/api/merchant/events", token=student)[0] == 403)
    check("商家不能進管理員後台", api("GET", "/api/admin/events", token=merchant)[0] == 403)
    check("沒登入不能收藏", api("POST", "/api/saves/1")[0] == 401)
    check("商家不能收藏（收藏只給使用者）", api("GET", "/api/saves", token=merchant)[0] == 403)

    print("【自動下架】")
    status, data = api("GET", "/api/admin/events?keyword=" + urllib.parse.quote("已結束的舊展覽"), token=admin)
    check("伺服器啟動時，已結束的活動自動改成已下架", data["items"] and data["items"][0]["EventStatus"] == OFFLINE,
          data["items"][0]["EventStatus"] if data["items"] else "找不到")
    check("搜尋不到已結束的活動", search(keyword="已結束的舊展覽")["total"] == 0)

    print("【搜尋】")
    total = search()["total"]
    learn = search(category_group="學習類")
    check("類別分組：學習類", 0 < learn["total"] < total and all(e["CategoryGroup"] == "學習類" for e in learn["items"]),
          f"{learn['total']}／{total} 場")
    east = search(region="東部")
    check("地區：東部（活動 → 場館 → 縣市）", all(e["CityRegion"] == "東部" for e in east["items"]), f"{east['total']} 場")
    check("待審核、已退回的活動搜尋不到",
          search(keyword="待審核的親子科學營")["total"] == 0 and search(keyword="被退回的講座")["total"] == 0)

    print("【活動圖片、場次時間、票價】")
    items = search()["items"]
    check("搜尋結果有圖片網址和官網欄位", all("EventImageURL" in e and "EventURL" in e for e in items))
    with_image = [e for e in items if e["EventImageURL"]]
    check("有活動圖片，而且都是 https、不是 OPENTIX 預設圖",
          with_image and all(e["EventImageURL"].startswith("https://") and "/default/" not in e["EventImageURL"] for e in with_image),
          f"前 100 場有 {len(with_image)} 場")
    details = [api("GET", f"/api/events/{e['EventID']}")[1] for e in items[:30]]
    timed = [d["EventShowTimes"] for d in details if d["EventShowTimes"]]
    check("活動詳情有場次時間（開始|結束）", timed and all("|" in t for t in timed), f"前 30 場有 {len(timed)} 場")
    stone = search(keyword="石的詩意")["items"]
    check("只有特定對象免票的活動不算免費（石的詩意：全票 20 元）", stone and all(e["EventOriginalPrice"] == 20 for e in stone))
    free = search(free_only="true")
    check("只看免費有活動", free["total"] > 0 and all(e["EventOriginalPrice"] == 0 for e in free["items"]), f"{free['total']} 場")

    print("【活動連結】")
    with (ROOT / "data" / "manual" / "link_fixes.csv").open(encoding="utf-8-sig", newline="") as f:
        dead = {r["OldURL"] for r in csv.DictReader(f) if not r["NewURL"]}
    links, page = [], 1
    while True:
        result = search(page=page)
        links += [e["EventURL"] for e in result["items"] if e["EventURL"]]
        if page * 100 >= result["total"]:
            break
        page += 1
    check("人工確認失效的連結不會出現在活動上", dead and not dead & set(links), f"清單 {len(dead)} 個")
    check("活動連結沒有多個網址接在一起", not [u for u in links if "；" in u or "，" in u], f"{len(links)} 個連結")

    print("【開賣時間】")
    now = dt.datetime.now().isoformat()
    status, soon = api("GET", "/api/sales/upcoming?days=14")
    check("即將開賣：14 天內開賣的活動，依開賣時間排序",
          status == 200 and soon and all(now < e["EventSaleStartDate"] for e in soon)
          and [e["EventSaleStartDate"] for e in soon] == sorted(e["EventSaleStartDate"] for e in soon)
          and any(e["EventTitle"] == "（測試）年度巨星巡迴演唱會" and e["DaysLeft"] == 2 for e in soon),
          f"{len(soon)} 場")
    check("即將開賣不含已經開賣的", not any(e["EventTitle"] == "（測試）已開賣的獨立樂團專場" for e in soon))
    today_iso = dt.date.today().isoformat()
    ongoing = search(phase="ongoing")
    check("活動狀態：進行中（已經開始）", ongoing["total"] > 0 and all(e["EventStartDate"][:10] <= today_iso for e in ongoing["items"]),
          f"{ongoing['total']} 場")
    upcoming = search(phase="upcoming", page_size=100)
    check("活動狀態：即將開始／開賣（還沒開始，或還沒開賣）",
          all(e["EventStartDate"][:10] > today_iso or (e["EventSaleStartDate"] or "") > now for e in upcoming["items"])
          and upcoming["total"] + ongoing["total"] >= search()["total"], f"{upcoming['total']} 場")
    check("即將開始／開賣包含還沒開賣的演唱會", search(phase="upcoming", keyword="年度巨星巡迴演唱會")["total"] == 1)
    bird_ids = {d["EventID"] for d in api("GET", "/api/discounts/early-bird?days=14")[1]}
    birds = search(phase="early_bird")
    check("活動狀態：早鳥即將截止（和下方區塊同一批）", {e["EventID"] for e in birds["items"]} == bird_ids, f"{birds['total']} 場")
    first = search(sort="sale")["items"][0]
    check("排序：即將開賣的優先", first["EventSaleStartDate"] == soon[0]["EventSaleStartDate"], first["EventTitle"])
    concert = search(keyword="年度巨星巡迴演唱會")["items"][0]["EventID"]
    detail = api("GET", f"/api/events/{concert}")[1]
    check("活動詳情有開賣時間、還沒開賣", detail["EventSaleStartDate"] and detail["IsOnSale"] is False)
    status, sales = api("GET", "/api/saves/sale-reminders?days=14", token=student)
    check("開賣提醒：收藏的活動即將開賣", status == 200 and any(r["EventID"] == concert for r in sales))
    check("開賣提醒只給使用者", api("GET", "/api/saves/sale-reminders", token=merchant)[0] == 403)

    print("【商家上架】")
    status, venue = api("POST", "/api/venues", {"name": f"測試展演空間{uuid.uuid4().hex[:4]}", "city_id": 1,
                                                "address": "臺北市大安區和平東路一段129號"}, token=merchant)
    check("商家新增場館", status == 201 and venue["venue_id"] > 0)
    print("【商家送出前的重複提醒】")
    # 開放資料也可能有同名的場館；測試場館比開放資料晚建立，取編號最大的那個
    huashan = max(v["VenueID"] for v in api("GET", "/api/venues", token=merchant)[1] if v["VenueName"] == "華山1914文化創意產業園區")
    copy_of_listed = {"title": "城市光影攝影展（測試）", "venue_id": huashan, "start_date": day(0), "end_date": day(10)}
    status, found = api("POST", "/api/merchant/events/similar", copy_of_listed, token=merchant)
    titles = [s["EventTitle"] for s in found]
    check("和已上架的活動相似 → 送出前提醒", status == 200 and "（測試）城市光影攝影展" in titles, "、".join(titles))
    check("自己還在待審核的活動也會提醒", "（測試）城市光影 攝影展 2026" in titles)
    found = api("POST", "/api/merchant/events/similar", copy_of_listed, token=other_merchant)[1]
    check("看不到其他商家待審核的活動（只列已上架的）",
          found and all(s["EventStatus"] == LISTED for s in found), "、".join(s["EventTitle"] for s in found))
    status, found = api("POST", "/api/merchant/events/similar", {**copy_of_listed, "title": "完全不一樣的木工課"}, token=merchant)
    check("名稱不像就不提醒", status == 200 and found == [])
    check("送出前檢查只給商家", api("POST", "/api/merchant/events/similar", copy_of_listed, token=student)[0] == 403)
    query = urllib.parse.urlencode({"venue_id": huashan, "start_date": day(0), "end_date": day(10)})
    status, overlap = api("GET", f"/api/merchant/venue-events?{query}", token=merchant)
    check("上架表單：列出同場館、日期重疊的已上架活動",
          status == 200 and "（測試）城市光影攝影展" in [o["EventTitle"] for o in overlap]
          and "（測試）城市光影 攝影展 2026" not in [o["EventTitle"] for o in overlap], "、".join(o["EventTitle"] for o in overlap))
    query = urllib.parse.urlencode({"venue_id": huashan, "start_date": day(400), "end_date": day(401)})
    check("日期不重疊就不列", api("GET", f"/api/merchant/venue-events?{query}", token=merchant)[1] == [])
    check("同場館活動只給商家", api("GET", f"/api/merchant/venue-events?{query}", token=student)[0] == 403)

    print("【商家成效摘要】")
    status, summary = api("GET", "/api/merchant/summary", token=merchant)
    mine = api("GET", "/api/merchant/events", token=merchant)[1]
    by = {r["EventStatus"]: r for r in summary["by_status"]}
    check("依審核狀態分組的場數和我的活動清單一致",
          status == 200 and all(by[s]["EventCount"] == sum(e["EventStatus"] == s for e in mine) for s in by)
          and sum(r["EventCount"] for r in by.values()) == len(mine))
    check("總收藏數 = 各活動收藏數加總", sum(r["SaveCount"] for r in by.values()) == sum(e["SaveCount"] for e in mine))
    camp = next(e for e in mine if e["EventTitle"] == "（測試）寒假天文研習營")
    check("我的活動清單附上還沒截止的早鳥截止日", camp["EarlyBirdEnd"] is not None
          and all(e["EarlyBirdEnd"] is None for e in mine if e["DiscountCount"] == 0))
    check("成效摘要只給商家", api("GET", "/api/merchant/summary", token=student)[0] == 403)

    print("【活動圖片上傳】")
    status, data = upload(TINY_PNG, "image/png", merchant)
    image_url = data.get("url", "") if status == 201 else ""
    check("商家上傳圖片，存成 uploads/檔名", status == 201 and image_url.startswith("uploads/") and image_url.endswith(".png"), image_url)
    with urllib.request.urlopen(BASE + "/" + image_url, timeout=10) as resp:
        check("上傳的圖片可以用回傳的路徑開啟", resp.status == 200 and resp.read() == TINY_PNG)
    check("不是圖片格式不能上傳", upload(b"hello", "text/plain", merchant)[0] == 400)
    check("內容和格式不符（假裝是 PNG）不能上傳", upload(b"hello world!", "image/png", merchant)[0] == 400)
    check("超過 5 MB 不能上傳", upload(TINY_PNG + bytes(5 * 1024 * 1024), "image/png", merchant)[0] == 400)
    check("只有商家可以上傳圖片", upload(TINY_PNG, "image/png", student)[0] == 403 and upload(TINY_PNG, "image/png", None)[0] == 401)

    title = f"（API 測試）學習工作坊 {uuid.uuid4().hex[:6]}"
    event = {"title": title, "category_id": 3, "venue_id": venue["venue_id"], "start_date": day(10), "end_date": day(12),
             "price": 600, "url": "https://example.com/workshop", "description": "API 測試建立的活動",
             "sale_start": f"{day(3)}T12:00", "image_url": image_url,
             "discounts": [{"discount_type_id": 1, "price": 400, "description": "學生價"},
                           {"discount_type_id": 2, "price": 500, "description": "早鳥價", "end_date": day(5)}]}
    before = len(api("GET", "/api/merchant/events", token=merchant)[1])
    bad = {**event, "discounts": [{"discount_type_id": 2, "price": 500, "description": "早鳥沒寫截止日"}]}
    status, data = api("POST", "/api/merchant/events", bad, token=merchant)
    check("早鳥優惠沒填截止日會被擋下，並標出第幾筆", status == 400 and "早鳥" in data["detail"], data.get("detail", "")[:40])
    check("擋下時活動也不會建立（同一個交易）", len(api("GET", "/api/merchant/events", token=merchant)[1]) == before)
    status, data = api("POST", "/api/merchant/events", {**event, "end_date": day(-1), "start_date": day(-3)}, token=merchant)
    check("結束日期已過不能上架", status == 400)
    status, data = api("POST", "/api/merchant/events", {**event, "sale_start": f"{day(20)}T12:00"}, token=merchant)
    check("開賣時間不能晚於活動結束日期", status == 400 and "開賣" in data["detail"])
    stu = {"discount_type_id": 1, "price": 400}
    for name, change, word in [
        ("名稱空白", {"title": "   "}, "請輸入活動名稱"), ("票價太大", {"price": 99999999999}, "全票價格"),
        ("場館不存在", {"venue_id": 999999}, "場館"), ("類別不存在", {"category_id": 9999}, "類別"),
        ("說明太長", {"description": "長" * 5001}, "活動說明"),
        ("優惠截止晚於活動結束", {"discounts": [{**stu, "end_date": day(13)}]}, "不能晚於活動結束"),
        ("優惠重複", {"discounts": [stu, stu]}, "完全相同"),
        ("場次不在活動日期內", {"sessions": [{"start": f"{day(20)}T19:00"}]}, "場次"),
    ]:
        status, data = api("POST", "/api/merchant/events", {**event, **change}, token=merchant)
        check(f"白話錯誤：{name}", status == 400 and word in data["detail"], str(data.get("detail"))[:40])
    check("場館名稱空白會被擋下", api("POST", "/api/venues", {"name": " ", "city_id": 1, "address": "x"}, token=merchant)[0] == 400)
    check("擋下的活動都沒有建立", len(api("GET", "/api/merchant/events", token=merchant)[1]) == before)
    check("日期順序錯誤會被擋下", api("GET", f"/api/events?date_from={day(5)}&date_to={day(1)}")[0] == 400)
    event["sessions"] = [{"start": f"{day(11)}T19:00", "end": f"{day(11)}T21:00"}, {"start": f"{day(10)}T14:00"}]
    status, data = api("POST", "/api/merchant/events", event, token=merchant)
    check("上架活動（含 2 筆優惠）→ 待審核", status == 201 and data["status"] == PENDING)
    event_id = data["event_id"]
    check("審核前搜尋不到", search(keyword=title)["total"] == 0)
    check("審核前一般人看不到詳情", api("GET", f"/api/events/{event_id}")[0] == 404)
    status, detail = api("GET", f"/api/events/{event_id}", token=merchant)
    check("上架的商家可以預覽", status == 200 and len(detail["Discounts"]) == 2)
    times = f"{day(10)}T14:00|{day(10)}T14:00;{day(11)}T19:00|{day(11)}T21:00"
    check("場次存進資料庫", detail["EventShowTimes"] == times, detail["EventShowTimes"])
    same = {"title": title, "venue_id": venue["venue_id"], "start_date": day(10), "end_date": day(12), "event_id": event_id}
    check("修改自己的活動時不會和自己比對", api("POST", "/api/merchant/events/similar", same, token=merchant)[1] == [])
    check("開賣時間存進資料庫", detail["EventSaleStartDate"] == f"{day(3)}T12:00:00", detail["EventSaleStartDate"])
    check("活動圖片存進資料庫", detail["EventImageURL"] == image_url, detail["EventImageURL"])
    status, data = api("POST", "/api/merchant/events", {**event, "image_url": "javascript:alert(1)"}, token=merchant)
    check("圖片網址要是 http(s) 或上傳後的路徑", status == 400 and "圖片" in data["detail"])
    check("審核前不能收藏", api("POST", f"/api/saves/{event_id}", token=student)[0] == 404)

    print("【管理員審核】")
    status, data = api("GET", f"/api/admin/events?status={PENDING}", token=admin)
    check("待審核清單有這場活動", any(e["EventID"] == event_id for e in data["items"]), f"共 {data['total']} 場待審核")
    pending = {e["EventTitle"]: e for e in data["items"]}
    dup = pending.get("（測試）城市光影 攝影展 2026", {}).get("Similar", [])
    check("重複提醒：名稱相似＋同場館＋日期重疊 → 很可能重複",
          dup and dup[0]["EventTitle"] == "（測試）城市光影攝影展" and dup[0]["Level"] == "很可能重複",
          "、".join(dup[0]["Reasons"]) if dup else "沒有提醒")
    check("重複提醒：不像的活動不會被提醒",
          pending["（測試）待審核的親子科學營"]["Similar"] == [] and pending[title]["Similar"] == [])
    check("重複提醒只給管理員", api("GET", f"/api/admin/events/{event_id}/similar", token=merchant)[0] == 403)
    status, review = api("GET", f"/api/admin/events/{pending['（測試）城市光影 攝影展 2026']['EventID']}/review", token=admin)
    history = {r["EventStatus"]: r["EventCount"] for r in review["organizer_history"]}
    check("審核畫面：活動詳情、重複提醒、上架者紀錄一次拿到", status == 200
          and review["event"]["EventTitle"] == "（測試）城市光影 攝影展 2026" and "Discounts" in review["event"]
          and review["similar"] and review["similar"][0]["EventTitle"] == "（測試）城市光影攝影展"
          and history.get(LISTED, 0) >= 1, str(history))
    check("審核畫面只給管理員", api("GET", f"/api/admin/events/{event_id}/review", token=merchant)[0] == 403)
    status, data = api("POST", f"/api/admin/events/{event_id}/status", {"status": LISTED}, token=admin)
    check("通過審核 → 上架中", status == 200 and data["action"] == "通過審核")
    found = search(keyword=title)
    check("通過後搜尋得到，帶著所有優惠中的最低價（卡片上標的價格）", found["total"] == 1
          and found["items"][0]["BestDiscountPrice"] == 400)
    check("關鍵字用空格分開也找得到", search(keyword=f"{title[-6:]} 學習工作坊")["total"] == 1)
    check("通過後一般人看得到詳情", api("GET", f"/api/events/{event_id}")[0] == 200)
    status, copy = api("POST", "/api/merchant/events", {**event, "title": title + "（加場）"}, token=merchant)
    status, similar = api("GET", f"/api/admin/events/{copy['event_id']}/similar", token=admin)
    check("商家再上架一次同一場活動 → 審核時提醒已上架的那一場",
          status == 200 and similar and similar[0]["EventID"] == event_id and similar[0]["EventStatus"] == LISTED,
          similar[0]["Level"] if similar else "沒有提醒")
    api("POST", f"/api/admin/events/{copy['event_id']}/status", {"status": REJECTED, "reason": "重複上架"}, token=admin)

    print("【使用者收藏】")
    check("收藏", api("POST", f"/api/saves/{event_id}", token=student)[0] == 201)
    check("重複收藏 → 409（複合唯一索引）", api("POST", f"/api/saves/{event_id}", token=student)[0] == 409)

    print("【商家修改 → 重新審核】")
    status, data = api("PUT", f"/api/merchant/events/{event_id}", {**event, "price": 650, "discounts": event["discounts"][:1], "sessions": None},
                       token=merchant)
    check("修改後回到待審核", status == 200 and data["status"] == PENDING)
    check("修改後暫時搜尋不到", search(keyword=title)["total"] == 0)
    saves = api("GET", "/api/saves", token=student)[1]
    check("收藏清單顯示「待審核」", any(s["EventID"] == event_id and s["EventStatus"] == PENDING for s in saves))
    status, detail = api("GET", f"/api/events/{event_id}", token=merchant)
    check("優惠整批更新（2 筆 → 1 筆）", len(detail["Discounts"]) == 1 and detail["EventOriginalPrice"] == 650)
    check("沒有送場次就不變更", detail["EventShowTimes"] == times)
    check("修改時圖片照樣保留", detail["EventImageURL"] == image_url)
    status, data = api("GET", "/api/admin/events?keyword=" + urllib.parse.quote("恐龍化石"), token=admin)
    other = data["items"][0]["EventID"]
    check("商家不能修改別人的活動", api("PUT", f"/api/merchant/events/{other}", event, token=merchant)[0] == 404)

    print("【退回、違規下架、重新上架】")
    status, data = api("POST", f"/api/admin/events/{event_id}/status", {"status": REJECTED}, token=admin)
    check("退回一定要有理由", status == 400 and "理由" in data["detail"])
    reason = "票價或優惠資訊有誤；補充：學生價請附證明"
    status, _ = api("POST", f"/api/admin/events/{event_id}/status", {"status": REJECTED, "reason": reason}, token=admin)
    check("退回 → 已退回", status == 200)
    mine = {e["EventID"]: e for e in api("GET", "/api/merchant/events", token=merchant)[1]}
    check("商家後台看得到退回理由", mine[event_id]["EventRejectReason"] == reason)
    status, _ = api("POST", f"/api/admin/events/{event_id}/status", {"status": LISTED}, token=admin)
    check("已退回不能直接上架（要商家修改後重新送審）", status == 400)
    api("PUT", f"/api/merchant/events/{event_id}", event, token=merchant)
    status, detail = api("GET", f"/api/events/{event_id}", token=merchant)
    check("商家修改送審後清掉退回理由", detail["EventStatus"] == PENDING and detail["EventRejectReason"] is None)
    api("POST", f"/api/admin/events/{event_id}/status", {"status": LISTED, "reason": "不該存進去"}, token=admin)
    status, detail = api("GET", f"/api/events/{event_id}", token=admin)
    check("不是退回時不記理由", detail["EventRejectReason"] is None)
    check("違規下架一定要有理由", api("POST", f"/api/admin/events/{event_id}/status", {"status": OFFLINE}, token=admin)[0] == 400)
    status, _ = api("POST", f"/api/admin/events/{event_id}/status", {"status": OFFLINE, "reason": "重複上架"}, token=admin)
    mine = {e["EventID"]: e for e in api("GET", "/api/merchant/events", token=merchant)[1]}
    check("商家看得到違規下架的理由", mine[event_id]["EventRejectReason"] == "重複上架")
    status_put, data_put = api("PUT", f"/api/merchant/events/{event_id}", event, token=merchant)
    check("已下架的活動不能修改", status_put == 400 and "已下架" in data_put["detail"])
    check("違規下架 → 已下架", status == 200 and search(keyword=title)["total"] == 0)
    status, _ = api("POST", f"/api/admin/events/{event_id}/status", {"status": LISTED}, token=admin)
    check("重新上架 → 上架中", status == 200 and search(keyword=title)["total"] == 1)
    check("重新上架後清掉下架理由", api("GET", f"/api/events/{event_id}", token=admin)[1]["EventRejectReason"] is None)
    status, data = api("GET", "/api/admin/events?keyword=" + urllib.parse.quote("已結束的舊展覽"), token=admin)
    ended = data["items"][0]["EventID"]
    status, data = api("POST", f"/api/admin/events/{ended}/status", {"status": LISTED}, token=admin)
    check("已結束的活動不能重新上架", status == 400, data.get("detail"))

    print("【商家下架、撤回、刪除】")
    remove = lambda i, who=merchant: api("DELETE", f"/api/merchant/events/{i}", token=who)
    check("不能撤掉別人的活動", remove(event_id, other_merchant)[0] == 404)
    check("只有商家能撤", remove(event_id, student)[0] == 403)
    check("上架中 → 已下架", remove(event_id)[1].get("result") == "offline" and search(keyword=title)["total"] == 0)
    check("已下架不能再撤一次", remove(event_id)[0] == 400)
    new = api("POST", "/api/merchant/events", {**event, "title": title + "（撤回）"}, token=merchant)[1]["event_id"]
    status, data = api("PUT", f"/api/merchant/events/{new}", {**event, "title": "偷換的標題"}, token=merchant)
    check("待審核不能修改", status == 400 and "撤回" in data["detail"]
          and api("GET", f"/api/events/{new}", token=merchant)[1]["EventTitle"] == title + "（撤回）")
    check("畫面狀態過期時不會誤撤", api("DELETE", f"/api/merchant/events/{new}?expect={LISTED}", token=merchant)[0] == 409)
    check("待審核、沒人收藏 → 刪除", remove(new)[1].get("result") == "deleted"
          and api("GET", f"/api/events/{new}", token=merchant)[0] == 404)
    api("POST", f"/api/admin/events/{event_id}/status", {"status": LISTED}, token=admin)
    api("PUT", f"/api/merchant/events/{event_id}", event, token=merchant)
    check("待審核、有人收藏 → 改成已下架，收藏留著", remove(event_id)[1].get("result") == "offline"
          and any(s["EventID"] == event_id for s in api("GET", "/api/saves", token=student)[1]))

    print("【修改密碼】")
    email = f"pw{uuid.uuid4().hex[:8]}@example.org"
    user_token = api("POST", "/api/auth/register", {"name": "改密碼", "email": email, "password": "oldpass12"})[1]["token"]
    change = lambda old, new, t=user_token: api("PUT", "/api/me/password", {"old_password": old, "new_password": new}, token=t)[0]
    check("目前密碼錯 → 400", change("wrongpass", "newpass12") == 400)
    check("新密碼太短 → 400", change("oldpass12", "short") == 400)
    check("改密碼成功，只能用新密碼登入", change("oldpass12", "newpass12") == 200
          and api("POST", "/api/auth/login", {"email": email, "password": "newpass12"})[0] == 200
          and api("POST", "/api/auth/login", {"email": email, "password": "oldpass12"})[0] == 401)
    check("示範帳號不能改密碼", change("test1234", "newpass12", merchant) == 400)
    check("沒登入不能改密碼", change("a", "newpass12", None) == 401)

    print("【搜尋的特殊字元、台／臺、太大的編號】")
    total = search()["total"]
    for word in ("[", "%", "_"):
        status, data = api("GET", "/api/events?keyword=" + urllib.parse.quote(word))
        check(f"搜尋 {word} 當一般文字，不會出錯也不會列出全部", status == 200 and data["total"] < total)
        status, data = api("GET", "/api/admin/events?keyword=" + urllib.parse.quote(word), token=admin)
        check(f"活動管理搜尋 {word} 不會出錯", status == 200)
    check("搜尋「台北」和「臺北」結果一樣", search(keyword="台北")["total"] == search(keyword="臺北")["total"])
    check("編號太大回傳 404，不是 500", api("GET", "/api/events/99999999999")[0] == 404
          and api("GET", "/api/admin/events/99999999999/review", token=admin)[0] == 404
          and api("POST", "/api/saves/99999999999", token=student)[0] == 404)
    city_hits = search(keyword="高雄市")["items"]
    check("關鍵字也比對縣市和地址", city_hits and all(e["CityName"] == "高雄市" or "高雄" in e["EventTitle"] + e["VenueName"]
                                                   for e in city_hits), f"{len(city_hits)} 場")
    check("縣市編號太大、年份太小回傳 422，不是 500", api("GET", "/api/events?city_id=99999999999")[0] == 422
          and api("GET", "/api/events?date_from=0002-01-01")[0] == 422)

    print("【活動管理的篩選、管理員統計】")
    get = lambda q: api("GET", "/api/admin/events?page_size=200&" + q, token=admin)
    status, data = get("source=merchant")
    check("依來源篩選：只有商家上架的", status == 200 and data["items"] and all(e["OrganizerRole"] == MERCHANT for e in data["items"]))
    sample = data["items"][0]
    city = next(c for c in api("GET", "/api/options")[1]["cities"] if c["CityName"] == sample["CityName"])
    check("依縣市篩選", all(e["CityName"] == sample["CityName"] for e in get(f"city_id={city['CityID']}")[1]["items"]))
    category = next(c for c in api("GET", "/api/options")[1]["categories"] if c["CategoryName"] == sample["CategoryName"])
    check("依類別篩選", all(e["CategoryName"] == sample["CategoryName"] for e in get(f"category_id={category['CategoryID']}")[1]["items"]))
    starts = [e["EventStartDate"] for e in get("sort=start")[1]["items"]]
    check("依開始日排序", starts == sorted(starts))
    today = dt.date.today().isoformat()
    check("依日期篩選", all(e["EventStartDate"][:10] <= today <= e["EventEndDate"][:10] for e in get(f"date_from={today}&date_to={today}")[1]["items"]))
    check("日期順序錯誤回傳 400", get("date_from=2026-12-31&date_to=2026-12-01")[0] == 400)
    status, data = api("GET", "/api/admin/stats", token=admin)
    check("管理員統計有各審核狀態和各縣市", status == 200 and data["statuses"] and data["cities"])
    check("商家不能看管理員統計", api("GET", "/api/admin/stats", token=merchant)[0] == 403)

    print("【註冊的信箱與密碼】")
    reg = lambda **kw: api("POST", "/api/auth/register", {"name": "檢查", "email": f"c{uuid.uuid4().hex[:8]}@example.com",
                                                         "password": "password123", **kw})
    status, data = reg(email="a b@example.com")
    check("信箱有空格不能註冊", status == 400 and "空格" in data["detail"], data.get("detail"))
    status, data = reg(password=" " * 10)
    check("密碼全部是空白不能註冊", status == 400 and "空白" in data["detail"], data.get("detail"))
    status, data = reg(password="short")
    check("密碼太短：中文錯誤訊息", status == 400 and data["detail"] == "密碼要 8 到 128 個字", data.get("detail"))

    print("【優惠截止時間】")
    sample_id = search()["items"][0]["EventID"]
    now = dt.datetime.now().replace(second=0, microsecond=0)
    with pyodbc.connect("DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + str(DB_COPY), autocommit=True) as conn:
        for text, end in [("（測試）已過截止時間", now - dt.timedelta(minutes=1)), ("（測試）今天稍晚截止", now + dt.timedelta(minutes=5)),
                          ("（測試）只有日期，今天截止", dt.datetime.combine(dt.date.today(), dt.time.min))]:
            conn.execute("INSERT INTO DiscountTable (DiscountEvent_FK, DiscountType_FK, DiscountDescription, DiscountPrice, DiscountEndDate)"
                         " VALUES (?, 4, ?, 1, ?)", sample_id, text, end)
    time.sleep(6)  # Access 會把寫入暫留一下，後端（另一個程式）最多約 5 秒後才讀得到
    valid = {d["DiscountDescription"]: d["IsValidNow"] for d in api("GET", f"/api/events/{sample_id}")[1]["Discounts"]}
    check("有寫時間的優惠，過了時間就失效；只有日期的當天都有效",
          valid.get("（測試）已過截止時間") is False and valid.get("（測試）今天稍晚截止") is True
          and valid.get("（測試）只有日期，今天截止") is True, str(valid))

    print("【通知：收藏的活動即將開賣、開始、結束（前一天通知）】")
    tomorrow = dt.datetime.combine(dt.date.today() + dt.timedelta(days=1), dt.time.min)
    two_weeks_ago = now - dt.timedelta(days=14)
    with pyodbc.connect("DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + str(DB_COPY), autocommit=True) as conn:
        # 明天開始、明天 10:00 開賣的單日活動（複製講座的類別、場館、上架者）
        conn.execute("INSERT INTO EventTable (EventCategory_FK, EventVenue_FK, EventTitle, EventStartDate, EventEndDate,"
                     " EventDataSource, EventOrganizer_FK, EventStatus, EventSaleStartDate)"
                     " SELECT EventCategory_FK, EventVenue_FK, '（測試）明天開始的講座', ?, ?, '測試資料', EventOrganizer_FK, ?, ?"
                     " FROM EventTable WHERE EventTitle = '（測試）AI 與資料素養講座'",
                     tomorrow, tomorrow, LISTED, tomorrow + dt.timedelta(hours=10))
        # 兩週前收藏：明天開始的講座、今天結束的多天市集
        for title in ("（測試）明天開始的講座", "（測試）週末文創市集"):
            conn.execute("INSERT INTO SaveTable (SaveUser_FK, SaveEvent_FK, SaveDate)"
                         " SELECT u.UserID, e.EventID, ? FROM UserTable AS u, EventTable AS e"
                         " WHERE u.UserEmail = 'student@example.com' AND e.EventTitle = ?", two_weeks_ago, title)
    time.sleep(6)
    ids = {t: search(keyword=t)["items"][0]["EventID"] for t in ("明天開始的講座", "週末文創市集")}
    status, data = api("GET", "/api/notifications", token=student)
    got = {(n["EventID"], n["NotifyType"]): n for n in data.get("items", [])} if status == 200 else {}
    check("明天開賣、明天開始的活動：前一天就有通知",
          (ids["明天開始的講座"], SALE_SOON) in got and (ids["明天開始的講座"], START_SOON) in got, str(list(got)))
    check("單日活動不會再通知「即將結束」", (ids["明天開始的講座"], END_SOON) not in got)
    check("多天的活動：結束前一天通知「即將結束」", (ids["週末文創市集"], END_SOON) in got)
    check("還沒到前一天的不通知（兩天後才開賣的演唱會）", (concert, SALE_SOON) not in got)
    check("新的通知是未讀，鈴鐺有色點（unread > 0）", data.get("unread", 0) >= 3 and not got[(ids["明天開始的講座"], SALE_SOON)]["IsRead"],
          f"未讀 {data.get('unread')}")
    before = data["unread"]
    lecture = ids["明天開始的講座"]
    status, _ = api("POST", "/api/notifications/read", {"event_id": lecture}, token=student)
    data = api("GET", "/api/notifications", token=student)[1]
    mine = [n for n in data["items"] if n["EventID"] == lecture]
    check("點開通知 → 這場活動的通知都變已讀（記在收藏的通知已讀時間），未讀少 2",
          status == 200 and all(n["IsRead"] for n in mine) and data["unread"] == before - 2, f"{before} → {data['unread']}")
    check("其他活動的通知還是未讀", any(not n["IsRead"] for n in data["items"] if n["EventID"] == ids["週末文創市集"]))
    check("未讀的排在已讀前面", [n["IsRead"] for n in data["items"]] == sorted(n["IsRead"] for n in data["items"]))
    check("同一則重複標已讀不會出錯", api("POST", "/api/notifications/read", {"event_id": lecture}, token=student)[0] == 200)
    check("沒收藏的活動標已讀：不會出錯，也沒有改到任何收藏",
          api("POST", "/api/notifications/read", {"event_id": 999999}, token=student) == (200, {"read": False}))
    status, _ = api("POST", "/api/notifications/read-all", token=student)
    check("全部標為已讀 → 沒有未讀（色點消失）", status == 200 and api("GET", "/api/notifications", token=student)[1]["unread"] == 0)
    check("沒登入沒有通知", api("GET", "/api/notifications")[0] == 401)

    print("【商家、管理員的通知（不另外建表：審核狀態更新時間＋帳號的通知已讀時間）】")
    notes = lambda who: api("GET", "/api/notifications", token=who)[1]  # noqa: E731
    about = lambda data, i: [n["NotifyType"] for n in data["items"] if n["EventID"] == i]  # noqa: E731
    wait = lambda: time.sleep(1.2)  # noqa: E731  Access 的時間只記到秒：已讀和下一次狀態改變要差一秒以上
    check("新註冊的商家還沒有通知", notes(other_merchant) == {"unread": 0, "items": []})
    api("POST", "/api/notifications/read-all", token=admin)
    check("管理員全部標為已讀 → 沒有未讀", notes(admin)["unread"] == 0)
    wait()
    status, data = api("POST", "/api/merchant/events", {**event, "title": "（測試）通知用的活動"}, token=other_merchant)
    noted = data.get("event_id")
    data = notes(admin)
    check("商家送審 → 管理員收到「待審核」通知（未讀）", status == 201 and about(data, noted) == [NEW_PENDING]
          and data["unread"] == 1, str(data["unread"]))
    api("POST", "/api/notifications/read", {"event_id": noted}, token=admin)
    data = notes(admin)
    check("管理員點開通知 → 全部已讀，待審核的活動還列著", data["unread"] == 0 and about(data, noted) == [NEW_PENDING])
    wait()
    api("POST", f"/api/admin/events/{noted}/status", {"status": REJECTED, "reason": "資料不完整"}, token=admin)
    data = notes(other_merchant)
    item = next((n for n in data["items"] if n["EventID"] == noted), {})
    check("退回 → 商家收到「被退回」通知，附上理由", item.get("NotifyType") == RETURNED
          and item.get("NotifyReason") == "資料不完整" and data["unread"] == 1, str(item))
    check("退回後管理員的待審核通知消失", about(notes(admin), noted) == [])
    check("別的商家看不到這則通知", about(notes(merchant), noted) == [])
    api("POST", "/api/notifications/read-all", token=other_merchant)
    check("商家全部標為已讀 → 沒有未讀", notes(other_merchant)["unread"] == 0)
    wait()
    api("PUT", f"/api/merchant/events/{noted}", {**event, "title": "（測試）通知用的活動"}, token=other_merchant)
    data = notes(admin)
    check("商家修改後重送 → 管理員又收到未讀的待審核通知", about(data, noted) == [NEW_PENDING]
          and not next(n for n in data["items"] if n["EventID"] == noted)["IsRead"])
    check("待審核時商家沒有這場的通知", about(notes(other_merchant), noted) == [])
    wait()
    api("POST", f"/api/admin/events/{noted}/status", {"status": LISTED}, token=admin)
    data = notes(other_merchant)
    check("通過 → 商家收到「通過上架」通知（未讀）", about(data, noted) == [APPROVED] and data["unread"] == 1)
    wait()
    api("POST", f"/api/admin/events/{noted}/status", {"status": OFFLINE, "reason": "重複上架"}, token=admin)
    item = next((n for n in notes(other_merchant)["items"] if n["EventID"] == noted), {})
    check("違規下架 → 商家收到「違規下架」通知，附上理由", item.get("NotifyType") == TAKEN_DOWN
          and item.get("NotifyReason") == "重複上架", str(item))
    api("POST", f"/api/admin/events/{noted}/status", {"status": LISTED}, token=admin)
    api("DELETE", f"/api/merchant/events/{noted}", token=other_merchant)
    check("商家自己下架不會通知自己", about(notes(other_merchant), noted) == [])

    print("【密碼錯太多次】")
    wrong = [api("POST", "/api/auth/login", {"email": "nobody@example.com", "password": "x"})[0] for _ in range(11)]
    check("同一個帳號錯 10 次後回傳 429", wrong == [401] * 10 + [429], str(wrong[-2:]))
    check("不影響其他帳號登入", bool(login("student@example.com")))

    print("【各審核狀態場數】")
    status, data = api("GET", "/api/admin/events?page_size=1", token=admin)
    check("活動管理的狀態分頁有各審核狀態場數（GROUP BY），加起來等於全部",
          set(data["counts"]) == {str(c) for c in (PENDING, LISTED, REJECTED, OFFLINE)} and sum(data["counts"].values()) == data["total"],
          json.dumps(data["counts"], ensure_ascii=False))


def main():
    global DB_COPY
    tmp = pathlib.Path(tempfile.mkdtemp())
    db_copy = DB_COPY = test_db.build(tmp / "api.accdb")
    server = start_server(db_copy)
    try:
        run()
    except Exception as exc:
        check("測試流程沒有中斷", False, f"{type(exc).__name__}: {str(exc)[:300]}")
    finally:
        server.terminate()
        server.wait(timeout=10)
        shutil.rmtree(tmp, ignore_errors=True)
    failed = results.count(False)
    print(f"\n{len(results) - failed}／{len(results)} 項通過" + ("，全部通過" if not failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
