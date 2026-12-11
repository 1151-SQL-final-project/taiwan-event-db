"""把舊的 events.accdb 更新成目前的資料表結構，資料都會保留（不用重建資料庫）。

用法（在專案根目錄，先關掉網站和 Access）：
    .venv\\Scripts\\python db\\upgrade_db.py

目前會做的更新（已經是新結構的部分會跳過，所以重複執行也沒關係）：
1. 12/11：審核狀態、使用者角色從文字改成代碼——新增 EventStatusTable、UserRoleTable，
   EventTable.EventStatus → EventStatus_FK、UserTable.UserRole → UserRole_FK（原本的值換成對應的代碼）；
   新增通知用的 NotifyTypeTable、NotificationReadTable，以及這些表的關聯
2. EventTable 的「理由」驗證規則：已退回和違規下架（已下架）的活動都可以填
3. Access 裡存的「查詢」換成 sql/ 資料夾目前的內容
改結構前會先備份成 events.before-upgrade-日期.accdb。
雙擊「啟動探點.bat」時會自動執行。
"""
import datetime as dt
import pathlib
import shutil
import sys

import win32com.client

import schema
from schema import (DB_INTEGER, DB_TEXT, NOTIFY_NAMES, RELATIONS, ROLE_NAMES, STATUS_NAMES, TABLES, add_property,
                    create_relation, create_table, insert_codes)

DEFAULT = pathlib.Path(__file__).with_name("events.accdb")

# 舊的文字欄位 → (新的代碼欄位, 代碼表的 {名稱: 代碼})
CODE_COLUMNS = {
    "EventTable": ("EventStatus", "EventStatus_FK", {v: k for k, v in STATUS_NAMES.items()}),
    "UserTable": ("UserRole", "UserRole_FK", {v: k for k, v in ROLE_NAMES.items()}),
}
CODE_TABLES = {"EventStatusTable": STATUS_NAMES, "UserRoleTable": ROLE_NAMES, "NotifyTypeTable": NOTIFY_NAMES}


def table_names(db) -> set[str]:
    return {db.TableDefs(i).Name for i in range(db.TableDefs.Count)}


def field_names(db, table: str) -> set[str]:
    fields = db.TableDefs(table).Fields
    return {fields(i).Name for i in range(fields.Count)}


def index_names(db, table: str) -> set[str]:
    indexes = db.TableDefs(table).Indexes
    return {indexes(i).Name for i in range(indexes.Count)}


def field_spec(table: str, name: str):
    return next(f for f in TABLES[table]["fields"] if f[0] == name)


def set_code_field(db, table: str, name: str):
    """新加的代碼欄位：必填、預設值、欄位標題、查閱欄位（和 schema.create_table 建出來的一樣）。"""
    _name, _type, _size, opts = field_spec(table, name)
    fld = db.TableDefs(table).Fields(name)
    fld.Required = True
    fld.DefaultValue = opts["default"]
    add_property(fld, "Caption", DB_TEXT, opts["caption"])
    lookup_table, key, label = opts["lookup"]
    add_property(fld, "DisplayControl", DB_INTEGER, schema.AC_COMBOBOX)
    add_property(fld, "RowSourceType", DB_TEXT, "Table/Query")
    add_property(fld, "RowSource", DB_TEXT, f"SELECT [{key}], [{label}] FROM [{lookup_table}] ORDER BY [{key}];")
    add_property(fld, "BoundColumn", DB_INTEGER, 1)
    add_property(fld, "ColumnCount", DB_INTEGER, 2)
    add_property(fld, "ColumnWidths", DB_TEXT, "0;2880")
    add_property(fld, "LimitToList", schema.DB_BOOLEAN, True)


def migrate_codes(db) -> bool:
    """文字欄位改成代碼、補上新的資料表與關聯。有改回傳 True。"""
    changed = False
    existing = table_names(db)
    for table, names in CODE_TABLES.items():
        if table not in existing:
            create_table(db, table, TABLES[table])
            insert_codes(db, table, names)
            changed = True
    if "NotificationReadTable" not in existing:
        create_table(db, "NotificationReadTable", TABLES["NotificationReadTable"])
        changed = True

    for table, (old, new, codes) in CODE_COLUMNS.items():
        if old not in field_names(db, table):
            continue
        changed = True
        db.Execute(f"ALTER TABLE {table} ADD COLUMN {new} LONG")
        db.TableDefs.Refresh()  # 用 SQL 改結構後，DAO 的資料表清單要重新整理才看得到新欄位
        db.TableDefs(table).Fields.Refresh()
        for name, code in codes.items():
            db.Execute(f"UPDATE {table} SET {new} = {code} WHERE {old} = '{name}'")
        if table == "EventTable":  # 資料表驗證規則用到舊欄位，要先換成新規則才能刪掉舊欄位
            td = db.TableDefs(table)
            td.ValidationRule, td.ValidationText = TABLES[table]["table_rule"]
        if f"IX_{old}" in index_names(db, table):
            db.Execute(f"DROP INDEX IX_{old} ON {table}")
        db.Execute(f"ALTER TABLE {table} DROP COLUMN {old}")
        db.TableDefs.Refresh()
        db.TableDefs(table).Fields.Refresh()
        set_code_field(db, table, new)
        db.Execute(f"CREATE INDEX IX_{new} ON {table} ({new})")

    relations = {db.Relations(i).Name for i in range(db.Relations.Count)}
    for parent, parent_key, child, child_key, cascade in RELATIONS:
        if f"{parent}{child}_{child_key}" not in relations:
            create_relation(db, parent, parent_key, child, child_key, cascade)
            changed = True
    return changed


def upgrade_reason_rule(db) -> bool:
    """舊的資料表驗證規則只允許已退回的活動填理由；換成目前的規則。"""
    table = db.TableDefs("EventTable")
    rule, text = TABLES["EventTable"]["table_rule"]
    if table.ValidationRule == rule:
        return False
    table.ValidationRule = rule
    table.ValidationText = text
    return True


def refresh_queries(db):
    """Access 裡存的查詢（sql/ 的內容）全部重建，換成用代碼的新版本。"""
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
        old_columns = any(old in field_names(db, table) for table, (old, _new, _codes) in CODE_COLUMNS.items())
        return (old_columns or "NotificationReadTable" not in table_names(db)
                or db.TableDefs("EventTable").ValidationRule != TABLES["EventTable"]["table_rule"][0])
    finally:
        db.Close()


def upgrade(path: pathlib.Path) -> bool:
    """有更新回傳 True，本來就是新結構回傳 False。"""
    if not needs_upgrade(path):
        return False
    backup = path.with_name(f"{path.stem}.before-upgrade-{dt.date.today():%Y%m%d}.accdb")
    if not backup.exists():
        shutil.copy2(path, backup)
        print(f"已備份舊的資料庫：{backup.name}")
    engine = win32com.client.Dispatch("DAO.DBEngine.120")
    db = engine.OpenDatabase(str(path.resolve()), True)  # 獨佔開啟：改結構時不能有別人在用
    try:
        structure_changed = migrate_codes(db)
        upgrade_reason_rule(db)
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
