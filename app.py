import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import streamlit as st

DB_PATH = Path(__file__).with_name("metadata_registry.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_file TEXT UNIQUE,
            start_time TEXT,
            end_time TEXT,
            recorded_by TEXT,
            location TEXT,
            device TEXT,
            background_devices TEXT,
            notes TEXT,
            primary_microphone_name TEXT,
            primary_microphone_id TEXT,
            primary_microphone_sample_rate TEXT,
            primary_microphone_channels TEXT,
            secondary_microphone_name TEXT,
            secondary_microphone_id TEXT,
            secondary_microphone_sample_rate TEXT,
            secondary_microphone_channels TEXT,
            anomaly TEXT,
            labels TEXT,
            total_seconds REAL,
            period_seconds REAL,
            raw_json TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS record_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_source_file TEXT,
            file_type TEXT,
            file_path TEXT,
            UNIQUE(record_source_file, file_type, file_path)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_records_device ON records(device)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_records_recorded_by ON records(recorded_by)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_records_location ON records(location)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_records_primary_microphone ON records(primary_microphone_name)")
    conn.commit()


def parse_json_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str):
        return [value]
    return [str(value)]


def parse_saved_files(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def normalize_record(raw: dict[str, Any], source_file: str) -> tuple[dict[str, Any], list[dict[str, str]]]:
    primary = raw.get("birincil_mikrofon") or raw.get("primary_microphone") or {}
    secondary = raw.get("ikincil_mikrofon") or raw.get("secondary_microphone") or {}

    record = {
        "source_file": source_file,
        "start_time": str(raw.get("start_time") or raw.get("baslangic_zamani") or ""),
        "end_time": str(raw.get("end_time") or raw.get("bitis_zamani") or ""),
        "recorded_by": str(raw.get("kayıt_eden") or raw.get("recorded_by") or ""),
        "location": str(raw.get("konum") or raw.get("location") or ""),
        "device": str(raw.get("cihaz") or raw.get("device") or ""),
        "background_devices": json.dumps(parse_json_list(raw.get("arkaplan_cihazlar") or raw.get("background_devices")), ensure_ascii=False),
        "notes": str(raw.get("notlar") or raw.get("notes") or ""),
        "primary_microphone_name": str(primary.get("name") or primary.get("microphone_name") or ""),
        "primary_microphone_id": str(primary.get("id") or primary.get("microphone_id") or ""),
        "primary_microphone_sample_rate": str(primary.get("sample_rate") or primary.get("sampleRate") or ""),
        "primary_microphone_channels": str(primary.get("channels") or primary.get("channel_count") or ""),
        "secondary_microphone_name": str(secondary.get("name") or secondary.get("microphone_name") or ""),
        "secondary_microphone_id": str(secondary.get("id") or secondary.get("microphone_id") or ""),
        "secondary_microphone_sample_rate": str(secondary.get("sample_rate") or secondary.get("sampleRate") or ""),
        "secondary_microphone_channels": str(secondary.get("channels") or secondary.get("channel_count") or ""),
        "anomaly": str(raw.get("anomali") or raw.get("anomaly") or ""),
        "labels": json.dumps(parse_json_list(raw.get("etiketler") or raw.get("labels")), ensure_ascii=False),
        "total_seconds": float(raw.get("total_seconds") or 0),
        "period_seconds": float(raw.get("period_seconds") or 0),
    }

    files: list[dict[str, str]] = []
    for item in parse_saved_files(raw.get("saved_files")):
        for file_kind in ("near", "far"):
            file_path = str(item.get(file_kind) or item.get(file_kind.upper()) or "").strip()
            if file_path:
                files.append({"file_type": file_kind, "file_path": file_path})

    return record, files


def insert_record(conn: sqlite3.Connection, record: dict[str, Any], file_rows: list[dict[str, str]]) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO records (
            source_file,
            start_time,
            end_time,
            recorded_by,
            location,
            device,
            background_devices,
            notes,
            primary_microphone_name,
            primary_microphone_id,
            primary_microphone_sample_rate,
            primary_microphone_channels,
            secondary_microphone_name,
            secondary_microphone_id,
            secondary_microphone_sample_rate,
            secondary_microphone_channels,
            anomaly,
            labels,
            total_seconds,
            period_seconds,
            raw_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            record["source_file"],
            record["start_time"],
            record["end_time"],
            record["recorded_by"],
            record["location"],
            record["device"],
            record["background_devices"],
            record["notes"],
            record["primary_microphone_name"],
            record["primary_microphone_id"],
            record["primary_microphone_sample_rate"],
            record["primary_microphone_channels"],
            record["secondary_microphone_name"],
            record["secondary_microphone_id"],
            record["secondary_microphone_sample_rate"],
            record["secondary_microphone_channels"],
            record["anomaly"],
            record["labels"],
            record["total_seconds"],
            record["period_seconds"],
            json.dumps(record, ensure_ascii=False),
        ),
    )
    for item in file_rows:
        conn.execute(
            "INSERT OR REPLACE INTO record_files (record_source_file, file_type, file_path) VALUES (?,?,?)",
            (record["source_file"], item["file_type"], item["file_path"]),
        )

def load_payloads_to_db(payloads: list[dict[str, Any]], source_names: list[str]) -> int:
    conn = get_connection()
    init_db(conn)
    conn.execute("DELETE FROM record_files")
    conn.execute("DELETE FROM records")

    inserted_count = 0
    for payload, source_name in zip(payloads, source_names):
        if not isinstance(payload, dict):
            continue

        record, file_rows = normalize_record(payload, source_name)
        if not any(record.get(column) for column in ["device", "recorded_by", "location", "start_time"]):
            continue

        insert_record(conn, record, file_rows)
        inserted_count += 1

    conn.commit()
    conn.close()
    return inserted_count


def load_json_from_folders(folder_paths: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    payloads: list[dict[str, Any]] = []
    source_names: list[str] = []
    for folder_path in folder_paths:
        if not folder_path:
            continue
        root = Path(folder_path).expanduser()
        if not root.exists():
            continue
        for json_file in sorted(p for p in root.rglob("*.json") if p.is_file()):
            try:
                with json_file.open("r", encoding="utf-8-sig") as handle:
                    payload = json.load(handle)
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                continue
            if isinstance(payload, dict):
                payloads.append(payload)
                source_names.append(str(json_file))
    return payloads, source_names


def load_folder_to_db(folder_path: str) -> tuple[int, int]:
    root = Path(folder_path).expanduser()
    if not root.exists():
        raise FileNotFoundError(f"Klasör bulunamadı: {root}")

    payloads, source_names = load_json_from_folders([str(root)])
    if not payloads:
        raise FileNotFoundError(f"Bu klasör içinde okunabilir .json metadata dosyası bulunamadı: {root}")

    inserted_count = load_payloads_to_db(payloads, source_names)
    return inserted_count, len(payloads)


def fetch_dimension_values(conn: sqlite3.Connection, column: str) -> list[str]:
    rows = conn.execute(
        f"SELECT DISTINCT {column} FROM records WHERE {column} IS NOT NULL AND {column} != '' ORDER BY {column} ASC"
    ).fetchall()
    return [row[0] for row in rows if row[0]]


def build_filter_query(filters: dict[str, Any]) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if filters.get("device"):
        placeholders = ", ".join("?" for _ in filters["device"])
        clauses.append(f"device IN ({placeholders})")
        params.extend(filters["device"])

    if filters.get("recorded_by"):
        clauses.append("recorded_by LIKE ?")
        params.append(f"%{filters['recorded_by']}%")

    if filters.get("location"):
        clauses.append("location LIKE ?")
        params.append(f"%{filters['location']}%")

    if filters.get("primary_microphone"):
        clauses.append("primary_microphone_name LIKE ?")
        params.append(f"%{filters['primary_microphone']}%")

    if filters.get("secondary_microphone"):
        clauses.append("secondary_microphone_name LIKE ?")
        params.append(f"%{filters['secondary_microphone']}%")

    if filters.get("anomaly"):
        clauses.append("anomaly LIKE ?")
        params.append(f"%{filters['anomaly']}%")

    if filters.get("search_text"):
        clauses.append(
            "(device LIKE ? OR recorded_by LIKE ? OR location LIKE ? OR notes LIKE ? OR labels LIKE ? OR primary_microphone_name LIKE ? OR secondary_microphone_name LIKE ? OR anomaly LIKE ?)"
        )
        needle = f"%{filters['search_text']}%"
        params.extend([needle] * 8)

    if filters.get("start_after"):
        clauses.append("start_time >= ?")
        params.append(filters["start_after"])

    if filters.get("start_before"):
        clauses.append("start_time <= ?")
        params.append(filters["start_before"])

    sql = "SELECT * FROM records"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY start_time DESC, device ASC"
    return sql, params


def format_dir_path(file_path: str) -> str:
    path = Path(file_path)
    resolved = path.parent.as_posix() if path.parent else ""
    return resolved.replace("\\", "/")


def get_record_directory_list(conn: sqlite3.Connection, source_file: str) -> list[str]:
    rows = conn.execute(
        "SELECT file_path FROM record_files WHERE record_source_file = ? ORDER BY file_type ASC",
        (source_file,),
    ).fetchall()
    dirs = []
    seen = set()
    for row in rows:
        directory = format_dir_path(row["file_path"])
        if directory and directory not in seen:
            seen.add(directory)
            dirs.append(directory)
    return dirs


def open_folder_in_explorer(folder_path: str) -> bool:
    normalized = str(folder_path).strip()
    if not normalized:
        return False
    try:
        if os.path.exists(normalized):
            os.startfile(normalized)
            return True
        if os.path.exists(normalized.replace("/", "\\")):
            os.startfile(normalized.replace("/", "\\"))
            return True
    except OSError:
        return False
    return False


def main() -> None:
    st.set_page_config(page_title="Ses Kayıtları Filtreleme", layout="wide")
    st.title("Ses Kayıtları Önizleme ve Filtreleme")

    if "db_loaded" not in st.session_state:
        st.session_state.db_loaded = False

    with st.sidebar:
        st.header("Klasör yükleme")
        default_folder = r"C:\Users\egepa\OneDrive\Masaüstü\ses_kayıt"
        folder_input = st.text_area(
            "JSON klasör yolu (her satıra bir klasör)",
            value=default_folder,
            height=120,
            help="Birden fazla klasör eklemek için her satıra bir yol yazın."
        )
        uploaded_json_files = st.file_uploader(
            "JSON dosyalarını seç",
            type=["json"],
            accept_multiple_files=True,
            help="Açılan pencere ile klasör içindeki JSON dosyalarını doğrudan seçin."
        )

        if st.button("Klasörü yükle / yenile"):
            try:
                folder_paths = [line.strip() for line in str(folder_input).splitlines() if line.strip()]
                folder_payloads: list[dict[str, Any]] = []
                folder_source_names: list[str] = []
                if folder_paths:
                    folder_payloads, folder_source_names = load_json_from_folders(folder_paths)

                selected_payloads: list[dict[str, Any]] = []
                selected_source_names: list[str] = []
                for uploaded in uploaded_json_files or []:
                    try:
                        content = uploaded.read()
                        payload = json.loads(content.decode("utf-8-sig"))
                    except (ValueError, UnicodeDecodeError, TypeError):
                        continue
                    if isinstance(payload, dict):
                        selected_payloads.append(payload)
                        selected_source_names.append(getattr(uploaded, "name", "uploaded_file.json"))

                combined_payloads = folder_payloads + selected_payloads
                combined_sources = folder_source_names + selected_source_names

                if not combined_payloads:
                    raise FileNotFoundError("Yüklenecek JSON bulunamadı. Klasör yolu veya dosya seçimi kontrol ediniz.")

                record_count = load_payloads_to_db(combined_payloads, combined_sources)
                st.session_state.db_loaded = True
                st.session_state.last_loaded = folder_input
                st.session_state.loaded_sources = combined_sources
                st.success(f"{record_count} kayıt yüklendi. Toplam JSON: {len(combined_payloads)}")
            except FileNotFoundError as exc:
                st.error(str(exc))
                st.session_state.db_loaded = False

        st.caption("Not: Her satıra bir klasör yazılır. Aynı anda klasörler ve seçili JSON dosyaları birleştirilerek yüklenir.")

        st.header("Filtreler")
        conn = get_connection()
        init_db(conn)
        all_devices = fetch_dimension_values(conn, "device")
        primary_mic_values = fetch_dimension_values(conn, "primary_microphone_name")
        secondary_mic_values = fetch_dimension_values(conn, "secondary_microphone_name")
        anomaly_values = fetch_dimension_values(conn, "anomaly")
        conn.close()

        with st.form("filter_form"):
            filters = {
                "device": st.multiselect("Cihaz", options=all_devices),
                "recorded_by": st.text_input("Kayıt eden kişi"),
                "location": st.text_input("Konum"),
                "primary_microphone": st.selectbox("Birincil mikrofon", options=["", *primary_mic_values]),
                "secondary_microphone": st.selectbox("İkincil mikrofon", options=["", *secondary_mic_values]),
                "anomaly": st.selectbox("Anomali", options=["", *anomaly_values]),
                "search_text": st.text_input("Hızlı arama"),
                "start_after": st.text_input("Başlangıç sonrası (örn. 2026-08-18)", value=""),
                "start_before": st.text_input("Başlangıç öncesi (örn. 2026-08-18)", value=""),
            }
            submitted = st.form_submit_button("Filtreleri uygula")
            reset_clicked = st.form_submit_button("Filtreleri sıfırla")

        if reset_clicked:
            st.session_state.current_filters = {
                "device": [],
                "recorded_by": "",
                "location": "",
                "primary_microphone": "",
                "secondary_microphone": "",
                "anomaly": "",
                "search_text": "",
                "start_after": "",
                "start_before": "",
            }
            st.rerun()

        if submitted:
            st.session_state.current_filters = {
                "device": filters["device"],
                "recorded_by": filters["recorded_by"].strip(),
                "location": filters["location"].strip(),
                "primary_microphone": str(filters["primary_microphone"]).strip(),
                "secondary_microphone": str(filters["secondary_microphone"]).strip(),
                "anomaly": str(filters["anomaly"]).strip(),
                "search_text": filters["search_text"].strip(),
                "start_after": filters["start_after"].strip(),
                "start_before": filters["start_before"].strip(),
            }

    if not st.session_state.get("db_loaded", False):
        st.info("Sol taraftaki klasör yolunu girip 'Klasörü yükle / yenile' butonuna basın.")
        return

    if "loaded_sources" not in st.session_state:
        st.session_state.loaded_sources = []

    active_filters = st.session_state.get("current_filters", {
        "device": [],
        "recorded_by": "",
        "location": "",
        "primary_microphone": "",
        "secondary_microphone": "",
        "anomaly": "",
        "search_text": "",
        "start_after": "",
        "start_before": "",
    })

    conn = get_connection()
    init_db(conn)
    sql, params = build_filter_query(active_filters)
    rows = conn.execute(sql, params).fetchall()

    if not rows:
        st.warning("Filtrelere uygun kayıt bulunamadı.")
        conn.close()
        return

    record_rows = []
    for row in rows:
        record_rows.append(
            {
                "Cihaz": row["device"],
                "Kayıt Eden": row["recorded_by"],
                "Konum": row["location"],
                "Birincil Mikrofon": row["primary_microphone_name"],
                "İkincil Mikrofon": row["secondary_microphone_name"],
                "Etiketler": row["labels"],
                "Anomali": row["anomaly"],
                "Başlangıç": row["start_time"],
                "Bitiş": row["end_time"],
                "Toplam Süre": row["total_seconds"],
                "Kaynak Dosya": row["source_file"],
            }
        )

    st.subheader(f"Bulunan kayıt sayısı: {len(record_rows)}")

    cols = st.columns(4)
    unique_devices = {r["Cihaz"] for r in record_rows if r["Cihaz"]}
    unique_recorders = {r["Kayıt Eden"] for r in record_rows if r["Kayıt Eden"]}
    unique_locations = {r["Konum"] for r in record_rows if r["Konum"]}
    avg_duration = sum(float(r["Toplam Süre"]) for r in record_rows if r["Toplam Süre"]) / len(record_rows) if record_rows else 0
    cols[0].metric("Cihaz sayısı", len(unique_devices))
    cols[1].metric("Kayıt Eden", len(unique_recorders))
    cols[2].metric("Konum sayısı", len(unique_locations))
    cols[3].metric("Ortalama süre (sn)", round(avg_duration, 2))

    with st.expander("Yüklü kaynaklar", expanded=False):
        loaded_sources = st.session_state.get("loaded_sources", [])
        if loaded_sources:
            for source in loaded_sources:
                st.write(f"- {source}")
        else:
            st.info("Henüz yüklü kaynak yok.")

    st.dataframe(
        record_rows,
        use_container_width=True,
        hide_index=True,
        height=320,
        selection_mode="single-row",
        on_select="rerun",
        key="records_table",
    )

    selected_row_index = None
    selection = st.session_state.get("records_table", {}).get("selection", {}) if "records_table" in st.session_state else {}
    if selection:
        selected_rows = selection.get("rows", [])
        if selected_rows:
            selected_row_index = selected_rows[0]

    if selected_row_index is not None and selected_row_index < len(record_rows):
        selected_record = record_rows[selected_row_index]
        selected_source_file = selected_record["Kaynak Dosya"]
    else:
        selected_source_file = record_rows[0]["Kaynak Dosya"] if record_rows else None

    if selected_source_file:
        selected_row = conn.execute("SELECT * FROM records WHERE source_file = ?", (selected_source_file,)).fetchone()
        if selected_row:
            st.subheader("Seçili kayıt detayları")
            details = {
                "kayıt_eden": selected_row["recorded_by"],
                "konum": selected_row["location"],
                "cihaz": selected_row["device"],
                "arkaplan_cihazlar": json.loads(selected_row["background_devices"]) if selected_row["background_devices"] else [],
                "birincil_mikrofon": {
                    "name": selected_row["primary_microphone_name"],
                    "id": selected_row["primary_microphone_id"],
                    "sample_rate": selected_row["primary_microphone_sample_rate"],
                    "channels": selected_row["primary_microphone_channels"],
                },
                "ikincil_mikrofon": {
                    "name": selected_row["secondary_microphone_name"],
                    "id": selected_row["secondary_microphone_id"],
                    "sample_rate": selected_row["secondary_microphone_sample_rate"],
                    "channels": selected_row["secondary_microphone_channels"],
                },
                "anomali": selected_row["anomaly"],
                "etiketler": json.loads(selected_row["labels"]) if selected_row["labels"] else [],
                "total_seconds": selected_row["total_seconds"],
                "period_seconds": selected_row["period_seconds"],
                "start_time": selected_row["start_time"],
                "end_time": selected_row["end_time"],
                "source_file": selected_row["source_file"],
            }
            col1, col2 = st.columns([1.2, 0.8])
            with col1:
                st.markdown("### Genel bilgiler")
                st.json(details)
            with col2:
                directories = get_record_directory_list(conn, selected_source_file)
                if directories:
                    st.markdown("### .wav klasörleri")
                    for index, directory in enumerate(directories):
                        st.caption(directory + "/")
                        if st.button("Klasörü aç", key=f"open_folder_{selected_source_file}_{index}"):
                            opened = open_folder_in_explorer(directory)
                            if not opened:
                                st.warning(f"Klasör açılamadı: {directory}")
                else:
                    st.info("Bu kayda ait .wav klasörü bulunamadı.")

    conn.close()


if __name__ == "__main__":
    main()
