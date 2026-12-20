# api

後端程式（晨嬡負責），負責連接網頁與 Access 資料庫。

| 檔案 | 內容 |
|---|---|
| `main.py` | 啟動入口：建立 FastAPI、啟動時自動下架已結束的活動、組合 `routes/`、提供網頁與上傳的圖片 |
| `codes.py` | 代碼：審核狀態（1 待審核、2 上架中、3 已退回、4 已下架）、角色（1 使用者、2 商家、3 管理員）、通知類型（1 即將開賣、2 即將開始、3 即將結束、4 通過上架、5 被退回、6 違規下架、7 待審核）；資料庫建表也讀這裡 |
| `common.py` | 共用：地區、退回理由等常數（代碼從 `codes.py` 匯入）；登入與角色檢查（`require_role`）；活動詳情 |
| `routes/public.py` | 不用登入：選單資料、活動搜尋與詳情、數據、即將開賣、早鳥即將截止 |
| `routes/auth.py` | 註冊、登入、修改名稱、修改密碼 |
| `routes/saves.py` | 使用者的收藏與提醒 |
| `routes/notifications.py` | 通知鈴鐺：使用者收藏的活動即將開賣、開始、結束（前一天通知）；商家的活動通過、被退回、違規下架；管理員有活動待審核；標為已讀 |
| `routes/merchant.py` | 商家後台：場館、上架、修改、下架活動、上傳圖片、送出前的重複檢查 |
| `routes/admin.py` | 管理員後台：活動清單、審核面板、改變審核狀態、數據頁的管理員統計 |
| `db.py`、`security.py`、`similar.py` | 連線 Access 與執行 `sql/`、密碼與登入 token、相似活動比對 |

啟動指令不變：`.venv\Scripts\python -m uvicorn main:app --app-dir api --reload`
