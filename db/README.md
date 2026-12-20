# db

Access 資料庫與產生資料庫的程式。資料庫檔案都由程式產生，不要手動改結構（要改表或加欄位，改 `schema.py` 再重新產生）。

| 檔案 | 內容 |
|---|---|
| `events.accdb` | 正式資料庫（後端）：8 張資料表、52 個查詢，網站和 Access 後台都連這一份。由 `build_db.py` 產生 |
| `schema.py` | 8 張資料表的欄位、關聯、驗證規則（設計說明見 [docs/schema.md](../docs/schema.md)） |
| `build_db.py` | 從 `data/clean/`、`data/manual/` 的 CSV 產生 `events.accdb`，加上示範帳號、示範收藏，並把 `sql/` 的查詢存進 Access |
| `demo_events.py` | 示範商家上架的活動（即將開賣、早鳥即將截止、待審核、已退回等情境），`build_db.py` 會用到 |
| `upgrade_db.py` | 把舊的 `events.accdb` 更新成目前的結構，資料保留；一鍵環境建置啟動網站時會自動執行。更新前會備份成 `events.before-upgrade-日期.accdb` |
| `build_admin_frontend.py` | 產生 Access 管理後台 `後台.accdb`（前端，只放表單，資料表連結到 `events.accdb`），做法見 [docs/access-form-guide.md](../docs/access-form-guide.md) |
| `build_test_db.py` | 產生少量假資料的 `test_events.accdb`（見下面） |

## 重新產生正式資料庫

```powershell
.venv\Scripts\python db\build_db.py
```

每次執行都會**整個重建** `events.accdb`（網站上新增的帳號、收藏、活動會清除），執行前先關掉網站和 Access。

## 測試用資料庫

`build_test_db.py` 會產生 `test_events.accdb`：照 [docs/schema.md](../docs/schema.md) 的 8 張表建表（結構在 `schema.py`），塞少量假資料（三種角色的帳號、四種審核狀態的活動）。還沒有 `events.accdb` 時，後端會改連這一份。

```powershell
.venv\Scripts\python db\build_test_db.py
```

- 每次執行都會**整個重建**，測試時改壞了資料，重跑一次就好。
- `test_events.accdb`、`後台.accdb`、`events.before-upgrade-*.accdb` 不會上傳（已列在 `.gitignore`），每個人自己產生。
- 自動測試（`tests/`）會自己另外建一個資料庫，不會用到這兩份。
