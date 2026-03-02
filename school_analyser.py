import streamlit as st
import pandas as pd
import io

st.set_page_config(page_title="School Analyser", layout="wide")
st.title("📊 School Analyser")

# -------------------------
# Helpers
# -------------------------
def col_letter_to_idx(letter: str) -> int:
    """Excel column letter -> 0-based index. A=0, B=1 ... Z=25, AA=26..."""
    letter = letter.strip().upper()
    idx = 0
    for ch in letter:
        if not ("A" <= ch <= "Z"):
            raise ValueError(f"Invalid column letter: {letter}")
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1

def safe_colname(df: pd.DataFrame, letter: str) -> str:
    i = col_letter_to_idx(letter)
    if i < 0 or i >= df.shape[1]:
        raise IndexError(f"Missing column {letter} (index {i}) in this file.")
    return df.columns[i]

def load_report(uploaded_file) -> pd.DataFrame:
    """
    You said:
      Row 1-5 = general info
      Row 6 = header
      Row 7+ = data
    => pandas header = 5 (0-based)
    """
    name = uploaded_file.name.lower()
    if name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(uploaded_file, header=5)
    elif name.endswith(".csv"):
        df = pd.read_csv(uploaded_file, header=5)
    else:
        raise ValueError("Unsupported file type. Please upload xlsx/xls/csv.")
    df.columns = [str(c).strip() for c in df.columns]
    return df

def dedupe_by_ab(df: pd.DataFrame, col_a: str, col_b: str) -> pd.DataFrame:
    """Remove duplicate students using (A,B) as unique key."""
    tmp = df.copy()
    tmp["_student_key"] = (
        tmp[col_a].astype(str).str.strip().fillna("") + "||" +
        tmp[col_b].astype(str).str.strip().fillna("")
    )
    tmp = tmp.drop_duplicates(subset=["_student_key"], keep="first").drop(columns=["_student_key"])
    return tmp

def build_output_columns(df: pd.DataFrame) -> list[str]:
    """
    Output excludes:
      - G, H, I, J, K, N
      - all columns after S (T onward)
    Keep up to and including S.
    """
    drop_letters = list("GHIJK") + ["N"]
    drop_idxs = {col_letter_to_idx(l) for l in drop_letters}
    idx_S = col_letter_to_idx("S")

    cols = []
    for i, c in enumerate(df.columns):
        if i > idx_S:
            continue
        if i in drop_idxs:
            continue
        cols.append(c)
    return cols

def unique_clean_list(s: pd.Series) -> list[str]:
    vals = s.dropna().astype(str).str.strip()
    vals = vals[vals != ""]
    return sorted(vals.unique().tolist())

def searchable_checkbox_picker(
    title: str,
    options_all: list[str],
    state_key: str,
    search_placeholder: str = "輸入關鍵字搜尋…",
    height: int = 260,
):
    """
    Persistent, searchable multi-select using checkboxes (st.data_editor).
    - No dropdown close/open issue.
    - Stores selected items in st.session_state[state_key] as list[str].
    """
    if state_key not in st.session_state:
        st.session_state[state_key] = []

    st.subheader(title)

    search_key = f"{state_key}_search"
    query = st.text_input(
        "搜尋",
        value=st.session_state.get(search_key, ""),
        placeholder=search_placeholder,
        key=search_key
    )
    q = query.strip().lower()

    if q:
        options = [x for x in options_all if q in x.lower()]
    else:
        options = options_all

    b1, b2, b3 = st.columns([1, 1, 2])
    if b1.button("全選(目前列表)", key=f"{state_key}_select_all"):
        st.session_state[state_key] = sorted(set(st.session_state[state_key]) | set(options))
    if b2.button("清空", key=f"{state_key}_clear"):
        st.session_state[state_key] = []
    b3.caption(f"已選：{len(st.session_state[state_key])} / {len(options_all)}")

    selected_set = set(st.session_state[state_key])

    df_opt = pd.DataFrame({
        "選擇": [x in selected_set for x in options],
        "項目": options
    })

    edited = st.data_editor(
        df_opt,
        hide_index=True,
        disabled=["項目"],
        use_container_width=True,
        height=height,
        key=f"{state_key}_editor"
    )

    visible_selected = set(edited.loc[edited["選擇"], "項目"].tolist())
    prev_selected = set(st.session_state[state_key])

    # Keep selections not in current filtered view, plus what user selected in view
    invisible_prev = prev_selected - set(options)
    st.session_state[state_key] = sorted(invisible_prev | visible_selected)

    return st.session_state[state_key]


# -------------------------
# Upload
# -------------------------
uploaded_file = st.file_uploader("Upload customer report (xlsx/xls/csv)", type=["xlsx", "xls", "csv"])
if not uploaded_file:
    st.info("⬆️ Upload a file to start.")
    st.stop()

# -------------------------
# Load + Prepare
# -------------------------
try:
    df_raw = load_report(uploaded_file)
except Exception as e:
    st.error(f"Failed to read file: {e}")
    st.stop()

try:
    COL_A = safe_colname(df_raw, "A")
    COL_B = safe_colname(df_raw, "B")
    COL_GRADE = safe_colname(df_raw, "D")
    COL_SCHOOL = safe_colname(df_raw, "P")
except Exception as e:
    st.error(f"Column mapping error: {e}")
    st.stop()

df = dedupe_by_ab(df_raw, COL_A, COL_B)
OUTPUT_COLS = build_output_columns(df)

grade_options_all = unique_clean_list(df[COL_GRADE])
school_options_all = unique_clean_list(df[COL_SCHOOL])

# -------------------------
# Left/Right Panels
# -------------------------
left, right = st.columns([1, 2])

with left:
    selected_grades = searchable_checkbox_picker(
        title="年級",
        options_all=grade_options_all,
        state_key="selected_grades",
        search_placeholder="例如：P3 / K2",
        height=260
    )

with right:
    selected_schools = searchable_checkbox_picker(
        title="學校",
        options_all=school_options_all,
        state_key="selected_schools",
        search_placeholder="例如：喇沙 / 英華",
        height=520
    )

# If user selects nothing, treat it as "ALL"
grades_set = set(selected_grades) if selected_grades else set(grade_options_all)
schools_set = set(selected_schools) if selected_schools else set(school_options_all)

# -------------------------
# Filter
# -------------------------
filtered = df[
    df[COL_GRADE].astype(str).str.strip().isin(grades_set) &
    df[COL_SCHOOL].astype(str).str.strip().isin(schools_set)
].copy()

filtered_output = filtered[OUTPUT_COLS].copy()

# -------------------------
# Output
# -------------------------
st.divider()
st.subheader(f"✅ 去重後學生人數：{len(filtered_output):,}")

st.dataframe(filtered_output, use_container_width=True, height=520)

# -------------------------
# Download
# -------------------------
buffer = io.BytesIO()
with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
    filtered_output.to_excel(writer, index=False, sheet_name="Filtered")

st.download_button(
    label="📥 下載篩選結果 (Excel)",
    data=buffer.getvalue(),
    file_name="filtered_students.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)