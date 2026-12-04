"""把舊的 events.accdb 更新成目前的資料表規則，資料都會保留（不用重建資料庫）。

用法（在專案根目錄，先關掉網站和 Access）：
    .venv\\Scripts\\python db\\upgrade_db.py

目前更新的規則：EventTable 的「理由」，已退回和違規下架（已下架）的活動都可以填。
雙擊「啟動探點.bat」時會自動執行；已經是新規則就不會改任何東西。
"""
import pathlib
import sys

import win32com.client

from schema import TABLES

DEFAULT = pathlib.Path(__file__).with_name("events.accdb")


def upgrade(path: pathlib.Path) -> bool:
    """有更新回傳 True，本來就是新規則回傳 False。"""
    rule, text = TABLES["EventTable"]["table_rule"]
    engine = win32com.client.Dispatch("DAO.DBEngine.120")
    db = engine.OpenDatabase(str(path.resolve()))
    try:
        table = db.TableDefs("EventTable")
        if "'已下架'" in table.ValidationRule:
            return False
        table.ValidationRule = rule
        table.ValidationText = text
        return True
    finally:
        db.Close()


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    target = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    print("✓ 資料庫規則已更新" if upgrade(target) else "✓ 資料庫已經是最新的規則")
