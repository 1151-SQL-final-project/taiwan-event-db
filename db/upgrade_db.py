"""把舊的 events.accdb 更新成目前的資料表結構，資料都會保留（不用重建資料庫）。

用法（在專案根目錄，先關掉網站和 Access）：
    .venv\\Scripts\\python db\\upgrade_db.py

目前會做的更新（已經是新結構的部分會跳過，所以重複執行也沒關係）：
1. 審核狀態、使用者角色改存代碼（依 12/11 老師回饋），維持 8 張表：
   - 最早的版本存文字（「上架中」）：換成代碼（2）；
   - 12/11 的版本另外建了代碼對照表（EventStatusTable、UserRoleTable、NotifyTypeTable）和
     NotificationReadTable：代碼搬回 EventStatus、UserRole 欄位，已讀紀錄換成收藏的通知已讀時間，
     再刪掉這 4 張表。
   兩種都會設好驗證規則（只能填代碼）和值清單查閱欄位（Access 裡顯示名稱）。
2. SaveTable 加上「通知已讀時間」SaveNotifyReadDate（收藏通知用）；
   EventTable 加上「審核狀態更新時間」EventStatusDate、UserTable 加上「通知已讀時間」UserNotifyReadDate
   （商家、管理員的通知用；舊資料裡待審核的活動，審核狀態更新時間設成升級當下）
3. EventTable 的「理由」驗證規則：已退回和違規下架（已下架）的活動都可以填
4. Access 裡存的「查詢」換成 sql/ 資料夾目前的內容
改結構前會先備份成 events.before-upgrade-日期.accdb。
雙擊「一鍵環境建置.bat」（啟動網站）時會自動執行。
"""
import datetime as dt
import pathlib
import shutil
import sys

import win32com.client

# Python 免安裝版（.python）不會自動把程式所在的資料夾加進搜尋路徑，自己加
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from schema import (DB_TEXT, RELATIONS, ROLE_NAMES, STATUS_NAMES, TABLES, code_rule, create_relation, set_code_lookup,
                    set_property)

DEFAULT = pathlib.Path(__file__).with_name("events.accdb")
DB_TEXT_TYPE = 10  # DAO 欄位型態：文字

# 代碼欄位：(資料表, 欄位, 12/11 版的欄位名稱, {代碼: 名稱})
CODE_COLUMNS = [
    ("EventTable", "EventStatus", "EventStatus_FK", STATUS_NAMES),
    ("UserTable", "UserRole", "UserRole_FK", ROLE_NAMES),
]
# 通知用的時間欄位：(資料表, 欄位, 標題, 預設值)
NOTIFY_COLUMNS = [
    ("SaveTable", "SaveNotifyReadDate", "通知已讀時間", None),
    ("EventTable", "EventStatusDate", "審核狀態更新時間", "Now()"),
    ("UserTable", "UserNotifyReadDate", "通知已讀時間", None),
]
EXTRA_TABLES = ["NotificationReadTable", "NotifyTypeTable", "EventStatusTable", "UserRoleTable"]  # 12/11 版多出來的表


def table_names(db) -> set[str]:
    return {db.TableDefs(i).Name for i in range(db.TableDefs.Count)}


def fields(db, table: str) -> dict:
    """{欄位名稱: DAO 型態}"""
    fs = db.TableDefs(table).Fields
    return {fs(i).Name: fs(i).Type for i in range(fs.Count)}


def index_names(db, table: str) -> set[str]:
    indexes = db.TableDefs(table).Indexes
    return {indexes(i).Name for i in range(indexes.Count)}


def refresh(db, table: str):
    """用 SQL 改結構後，DAO 的清單要重新整理才看得到新的欄位。"""
    db.TableDefs.Refresh()
    db.TableDefs(table).Fields.Refresh()
    db.TableDefs(table).Indexes.Refresh()


def drop_index(db, table: str, name: str):
    if name in index_names(db, table):
        db.Execute(f"DROP INDEX [{name}] ON [{table}]")


def code_column_ok(db, table: str, column: str) -> bool:
    return fields(db, table).get(column) not in (None, DB_TEXT_TYPE)


def migrate_code_column(db, table: str, column: str, fk_column: str, codes: dict) -> bool:
    """文字欄位或 12/11 版的 _FK 欄位 → 存代碼的欄位（同名、長整數），有改回傳 True。"""
    cols = fields(db, table)
    if fk_column not in cols and cols.get(column) != DB_TEXT_TYPE:
        return False
    if table == "EventTable":  # 資料表驗證規則用到舊欄位，先拿掉，等欄位改好再設新規則（upgrade_table_rule）
        db.TableDefs(table).ValidationRule = ""
        db.TableDefs(table).ValidationText = ""
    if fk_column in cols:  # 12/11 版：代碼已經是數字，只要改名
        drop_index(db, table, f"IX_{fk_column}")
        db.TableDefs(table).Fields(fk_column).Name = column
    elif cols.get(column) == DB_TEXT_TYPE:  # 最早的版本：文字換成代碼
        db.Execute(f"ALTER TABLE [{table}] ADD COLUMN [{column}_new] LONG")
        refresh(db, table)
        for code, name in codes.items():
            db.Execute(f"UPDATE [{table}] SET [{column}_new] = {code} WHERE [{column}] = '{name}'")
        drop_index(db, table, f"IX_{column}")
        db.Execute(f"ALTER TABLE [{table}] DROP COLUMN [{column}]")
        refresh(db, table)
        db.TableDefs(table).Fields(f"{column}_new").Name = column
    refresh(db, table)
    fld = db.TableDefs(table).Fields(column)
    fld.Required = True
    fld.DefaultValue = "1"
    caption = next(o for name, _t, _s, o in TABLES[table]["fields"] if name == column)["caption"]
    fld.ValidationRule, fld.ValidationText = code_rule(caption, codes)
    set_property(fld, "Caption", DB_TEXT, caption)
    set_code_lookup(fld, codes)
    if f"IX_{column}" not in index_names(db, table):
        db.Execute(f"CREATE INDEX [IX_{column}] ON [{table}] ([{column}])")
    return True


def migrate(db) -> bool:
    """改成目前的 8 張表結構，有改回傳 True。"""
    changed = False
    existing = table_names(db)
    # 12/11 版的關聯先拆掉（代碼表、已讀紀錄表），才能改欄位、刪表
    for name in [db.Relations(i).Name for i in range(db.Relations.Count)]:
        rel = db.Relations(name)
        if rel.Table in EXTRA_TABLES or rel.ForeignTable in EXTRA_TABLES:
            db.Relations.Delete(name)
            changed = True

    # 通知用的時間欄位：收藏的通知已讀時間、活動的審核狀態更新時間、商家與管理員的通知已讀時間
    for table, column, caption, default in NOTIFY_COLUMNS:
        if column not in fields(db, table):
            db.Execute(f"ALTER TABLE {table} ADD COLUMN {column} DATETIME")
            refresh(db, table)
            fld = db.TableDefs(table).Fields(column)
            set_property(fld, "Caption", DB_TEXT, caption)
            set_property(fld, "Format", DB_TEXT, "yyyy/mm/dd hh:nn")
            if default:
                fld.DefaultValue = default
            if column == "EventStatusDate":  # 還在等審核的活動，管理員要收到通知
                db.Execute("UPDATE EventTable SET EventStatusDate = Now() WHERE EventStatus = 1")
            changed = True
    if "NotificationReadTable" in existing:  # 12/11 版的已讀紀錄 → 收藏的通知已讀時間（同一場活動取最後一次）
        rs = db.OpenRecordset("SELECT ReadUser_FK, ReadEvent_FK, MAX(ReadDate) AS LastRead FROM NotificationReadTable"
                              " GROUP BY ReadUser_FK, ReadEvent_FK")
        while not rs.EOF:
            last = rs.Fields("LastRead").Value
            db.Execute(f"UPDATE SaveTable SET SaveNotifyReadDate = #{last:%Y/%m/%d %H:%M:%S}#"
                       f" WHERE SaveUser_FK = {rs.Fields('ReadUser_FK').Value}"
                       f" AND SaveEvent_FK = {rs.Fields('ReadEvent_FK').Value}")
            rs.MoveNext()
        rs.Close()

    for table, column, fk_column, codes in CODE_COLUMNS:
        changed |= migrate_code_column(db, table, column, fk_column, codes)

    for table in EXTRA_TABLES:
        if table in table_names(db):
            db.TableDefs.Delete(table)
            changed = True

    relations = {db.Relations(i).Name for i in range(db.Relations.Count)}
    for parent, parent_key, child, child_key, cascade in RELATIONS:
        if f"{parent}{child}_{child_key}" not in relations:
            create_relation(db, parent, parent_key, child, child_key, cascade)
            changed = True
    return changed


def upgrade_table_rule(db) -> bool:
    """資料表驗證規則換成目前的版本（理由只有已退回、已下架的活動能填）。"""
    table = db.TableDefs("EventTable")
    rule, text = TABLES["EventTable"]["table_rule"]
    if table.ValidationRule == rule:
        return False
    table.ValidationRule = rule
    table.ValidationText = text
    return True


def refresh_queries(db):
    """Access 裡存的查詢（sql/ 的內容）全部重建，換成目前的版本。"""
    import build_db  # 只在需要時匯入（會讀 CSV 設定等，比較慢）
    for name in [db.QueryDefs(i).Name for i in range(db.QueryDefs.Count)]:
        if not name.startswith("~"):  # ~ 開頭是 Access 自己的暫存查詢
            db.QueryDefs.Delete(name)
    build_db.errors.clear()
    build_db.add_saved_queries(db)
    for e in build_db.errors:
        print(f"  ！查詢沒有存進 Access：{e['Source']}：{e['Error']}")


def needs_upgrade(path: pathlib.Path) -> bool:
    engine = win32com.client.Dispatch("DAO.DBEngine.120")
    db = engine.OpenDatabase(str(path.resolve()), False, True)  # 唯讀開啟，只檢查
    try:
        return (any(not code_column_ok(db, t, c) for t, c, _fk, _codes in CODE_COLUMNS)
                or any(t in table_names(db) for t in EXTRA_TABLES)
                or any(column not in fields(db, table) for table, column, _c, _d in NOTIFY_COLUMNS)
                or db.TableDefs("EventTable").ValidationRule != TABLES["EventTable"]["table_rule"][0])
    finally:
        db.Close()


def upgrade(path: pathlib.Path) -> bool:
    """有更新回傳 True，本來就是新結構回傳 False。"""
    if not needs_upgrade(path):
        return False
    backup = path.with_name(f"{path.stem}.before-upgrade-{dt.date.today():%Y%m%d}.accdb")
    if backup.exists():  # 同一天已經備份過，另外存一份，不蓋掉
        backup = path.with_name(f"{path.stem}.before-upgrade-{dt.datetime.now():%Y%m%d-%H%M%S}.accdb")
    shutil.copy2(path, backup)
    print(f"已備份舊的資料庫：{backup.name}")
    engine = win32com.client.Dispatch("DAO.DBEngine.120")
    db = engine.OpenDatabase(str(path.resolve()), True)  # 獨佔開啟：改結構時不能有別人在用
    try:
        structure_changed = migrate(db)
        upgrade_table_rule(db)
        if structure_changed:
            refresh_queries(db)
        return True
    finally:
        db.Close()


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    target = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    print("✓ 資料庫已更新成目前的結構（資料保留）" if upgrade(target) else "✓ 資料庫已經是最新的結構")
