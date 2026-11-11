"""Local pointer to a user-supplied library; never modify or copy the library."""
from pathlib import Path
from contextlib import closing
import json, os, sqlite3, tempfile

PREF = "library-location.json"
COLUMNS = set("id asset_id rowid_source name family category keywords source_map source_object size_json available error model_file textures_json layer".split())

def effective(home, environ):
    explicit = environ.get("BFMB_LIBRARY", "").strip()
    if explicit:
        return str(Path(explicit).expanduser().resolve()), "BFMB_LIBRARY"
    try:
        obj = json.loads((Path(home) / PREF).read_text("utf-8"))
        dest = obj["library"]
        if obj["schema"] == 1 and isinstance(dest, str) and dest and Path(dest).is_absolute():
            return dest, "saved"
    except (ValueError, KeyError, TypeError, OSError):
        pass
    return str((Path(home) / "ObjectLibrary").resolve()), "default"

def inspect(raw):
    if not raw or not Path(raw).is_dir():
        raise ValueError("請選資料夾，不是 ZIP、單一資料庫或執行檔。")
    p = Path(raw).resolve()
    if not (p / "catalogue.sqlite").is_file():
        if (p / "Packs").is_dir() or p.name.casefold()=="packs":
            raise ValueError("這是遊戲來源，不是離線物件庫。請看「只有遊戲資料夾」。")
        raise ValueError("這一層找不到 catalogue.sqlite。請選它所在的資料夾，不要選外層或 models 子目錄。")
    for folder in ("models","textures"):
        if not (p/folder).is_dir():
            raise ValueError("缺少 "+folder+"/。請使用完整物件庫，不要只搬索引。")
    try:
        with closing(sqlite3.connect((p/"catalogue.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True)) as con:
            con.execute("PRAGMA trusted_schema=OFF")
            if con.execute("SELECT type FROM sqlite_master WHERE name='entries'").fetchone()!=("table",):
                raise ValueError("不是相容的 Map Builder 物件庫：缺少 entries 資料表。")
            cols={r[1] for r in con.execute("PRAGMA table_info(entries)")}
            if not COLUMNS.issubset(cols):
                raise ValueError("索引格式不相容；請使用附完整欄位的 Map Builder 離線物件庫。")
            row=con.execute("SELECT id, model_file FROM entries WHERE available=1 AND id LIKE 'UL%' ORDER BY rowid LIMIT 1").fetchone()
            if not row:
                raise ValueError("沒有可直接預覽的原生物件。請選擇至少含一筆就緒模型的完整庫。")
            sample=(p / row[1]).resolve() if isinstance(row[1],str) else p
            if not sample.is_relative_to((p/"models").resolve()) or not sample.is_relative_to(p) or not sample.is_file():
                raise ValueError("索引的範例模型檔不在庫內或已遺失；請重新確認索引與 models 是同一份庫。")
            return {"library":str(p),"sample":row[0]}
    except sqlite3.DatabaseError as exc:
        raise ValueError("索引無法讀取；請確認是完整的 catalogue.sqlite，不是損毀檔。") from exc

def remember(raw, home):
    result=inspect(raw)
    home=Path(home).resolve();library=Path(result["library"])
    if home.is_relative_to(library):
        raise ValueError("編輯器個人資料夾不可設在來源物件庫內。")
    home.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=home,delete=False) as tmp:
        tmp_path=Path(tmp.name)
        try:json.dump({"schema":1,"library":str(library)},tmp,ensure_ascii=False)
        except BaseException:
            tmp.close();tmp_path.unlink(missing_ok=True);raise
    try:os.replace(tmp_path,home/PREF)
    finally:tmp_path.unlink(missing_ok=True)
    return result
