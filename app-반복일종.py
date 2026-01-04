import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st
from streamlit_autorefresh import st_autorefresh


APP_TZ = ZoneInfo("Asia/Seoul")
DB_PATH = "schedule.db"


# -------------------------
# DB
# -------------------------
def db_conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def db_init():
    with db_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_at_iso TEXT NOT NULL,
                url TEXT NOT NULL,
                title TEXT,
                memo TEXT,
                created_at_iso TEXT NOT NULL,
                played INTEGER NOT NULL DEFAULT 0,
                played_at_iso TEXT
            )
            """
        )
        conn.commit()


def db_add(run_at: datetime, url: str, title: str, memo: str):
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO schedules (run_at_iso, url, title, memo, created_at_iso, played)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (
                run_at.astimezone(APP_TZ).isoformat(),
                url,
                title.strip(),
                memo.strip(),
                datetime.now(APP_TZ).isoformat(),
            ),
        )
        conn.commit()


def db_list():
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT id, run_at_iso, url, title, memo, created_at_iso, played, played_at_iso
            FROM schedules
            ORDER BY run_at_iso ASC
            """
        )
        rows = cur.fetchall()
    return rows


def db_delete(schedule_id: int):
    with db_conn() as conn:
        conn.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
        conn.commit()


def db_mark_played(schedule_id: int):
    with db_conn() as conn:
        conn.execute(
            """
            UPDATE schedules
            SET played = 1, played_at_iso = ?
            WHERE id = ?
            """,
            (datetime.now(APP_TZ).isoformat(), schedule_id),
        )
        conn.commit()


def db_reset_played(schedule_id: int):
    with db_conn() as conn:
        conn.execute(
            """
            UPDATE schedules
            SET played = 0, played_at_iso = NULL
            WHERE id = ?
            """,
            (schedule_id,),
        )
        conn.commit()


# -------------------------
# YouTube helpers
# -------------------------
YOUTUBE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")


def extract_youtube_video_id(url: str) -> str | None:
    """
    Supports:
      - https://www.youtube.com/watch?v=VIDEOID
      - https://youtu.be/VIDEOID
      - https://www.youtube.com/shorts/VIDEOID
      - https://www.youtube.com/embed/VIDEOID
      - https://www.youtube.com/clip/...  (clip은 원본 video id 추출이 항상 보장되지 않음)
    """
    if not url:
        return None

    u = url.strip()

    # Direct 11-char id
    if YOUTUBE_ID_RE.match(u):
        return u

    # v=VIDEOID
    m = re.search(r"[?&]v=([a-zA-Z0-9_-]{11})", u)
    if m:
        return m.group(1)

    # youtu.be/VIDEOID
    m = re.search(r"youtu\.be/([a-zA-Z0-9_-]{11})", u)
    if m:
        return m.group(1)

    # /shorts/VIDEOID
    m = re.search(r"/shorts/([a-zA-Z0-9_-]{11})", u)
    if m:
        return m.group(1)

    # /embed/VIDEOID
    m = re.search(r"/embed/([a-zA-Z0-9_-]{11})", u)
    if m:
        return m.group(1)

    # /live/VIDEOID
    m = re.search(r"/live/([a-zA-Z0-9_-]{11})", u)
    if m:
        return m.group(1)

    return None


def build_youtube_embed_html(video_id: str, autoplay: bool = True, mute: bool = True) -> str:
    # autoplay는 브라우저 정책에 의해 막힐 수 있어 mute=1을 기본 권장
    ap = "1" if autoplay else "0"
    mu = "1" if mute else "0"
    # enablejsapi는 추후 확장(재생 제어) 대비
    src = (
        f"https://www.youtube.com/embed/{video_id}"
        f"?autoplay={ap}&mute={mu}&playsinline=1&rel=0&enablejsapi=1"
    )
    html = f"""
    <div style="position:relative;width:100%;padding-top:56.25%;">
      <iframe
        src="{src}"
        title="YouTube video player"
        style="position:absolute;top:0;left:0;width:100%;height:100%;border:0;"
        allow="autoplay; encrypted-media; picture-in-picture"
        allowfullscreen
      ></iframe>
    </div>
    """
    return html


# -------------------------
# Logic
# -------------------------
@dataclass
class Schedule:
    id: int
    run_at: datetime
    url: str
    title: str
    memo: str
    created_at: datetime
    played: bool
    played_at: datetime | None


def to_schedule(row) -> Schedule:
    (sid, run_at_iso, url, title, memo, created_iso, played, played_at_iso) = row
    run_at = datetime.fromisoformat(run_at_iso).astimezone(APP_TZ)
    created_at = datetime.fromisoformat(created_iso).astimezone(APP_TZ)
    played_at = datetime.fromisoformat(played_at_iso).astimezone(APP_TZ) if played_at_iso else None
    return Schedule(
        id=int(sid),
        run_at=run_at,
        url=url,
        title=title or "",
        memo=memo or "",
        created_at=created_at,
        played=bool(played),
        played_at=played_at,
    )


def find_due_schedules(schedules: list[Schedule], now: datetime, window_seconds: int = 60) -> list[Schedule]:
    due = []
    for s in schedules:
        if s.played:
            continue
        diff = abs((s.run_at - now).total_seconds())
        if diff <= window_seconds:
            due.append(s)
    # 여러 개가 동시에 걸리면 가장 이른 시간부터
    due.sort(key=lambda x: x.run_at)
    return due


# -------------------------
# UI
# -------------------------
st.set_page_config(page_title="예약 YouTube 자동 재생", layout="wide")
db_init()

st.title("⏰ 예약 시간에 YouTube 자동 재생 (Streamlit)")

now = datetime.now(APP_TZ)
with st.sidebar:
    st.subheader("⚙️ 옵션")
    auto_refresh = st.toggle("5초마다 자동 새로고침", value=True)
    autoplay = st.toggle("자동재생 시도(autoplay=1)", value=True)
    mute = st.toggle("음소거(mute=1)로 재생", value=True, help="브라우저 자동재생 제한 때문에 권장")
    window = st.slider("재생 허용 범위(±초)", min_value=10, max_value=120, value=60, step=5)

    auto_mark = st.checkbox("재생 시 자동으로 완료 표시", value=False, help="자동으로 DB의 played=1로 표시합니다 (한 번만 적용).")
    debug = st.checkbox("디버그 모드 (내부 정보 표시)", value=False, help="DB/스케줄 내부 정보를 화면에 노출합니다.")

    st.caption(f"현재 시간: **{now.strftime('%Y-%m-%d %H:%M:%S')} (KST)**")

if auto_refresh:
    st_autorefresh(interval=5000, key="autorefresh_5s")

# Load schedules
rows = db_list()
schedules = [to_schedule(r) for r in rows]

# Auto play section
due = find_due_schedules(schedules, now, window_seconds=window)

st.markdown("---")
st.subheader("▶️ 자동 재생 영역")

if due:
    # 첫 번째 스케줄을 재생 대상으로 선택
    target = due[0]
    vid = extract_youtube_video_id(target.url)

    cols = st.columns([2, 1])
    with cols[0]:
        st.success(
            f"예정 시간 도달!  "
            f"**{target.run_at.strftime('%Y-%m-%d %H:%M:%S')}**  |  "
            f"제목: **{target.title or '(제목 없음)'}**"
        )
        if target.memo:
            st.info(target.memo)

        if vid:
            st.components.v1.html(build_youtube_embed_html(vid, autoplay=autoplay, mute=mute), height=420)

            # 옵션: 재생 시 자동으로 'played' 상태로 마크하기 (한 번만 적용)
            if auto_mark and not target.played:
                last_marked = st.session_state.get("auto_marked_id")
                if last_marked != target.id:
                    db_mark_played(target.id)
                    st.session_state["auto_marked_id"] = target.id
                    st.success("자동으로 재생 완료 처리됨 (DB에 반영되었습니다).")
        else:
            st.error(
                "YouTube URL에서 video id를 추출하지 못했어요. "
                "지원 예: watch?v=, youtu.be/, shorts/ 형태"
            )
            st.write("입력 URL:", target.url)

    with cols[1]:
        st.write("### 제어")
        st.write(f"- 일정 ID: `{target.id}`")
        st.write(f"- URL: {target.url}")
        if st.button("✅ 이 일정 재생 완료 처리", width='stretch'):
            db_mark_played(target.id)
            st.rerun()
        if st.button("↩️ 재생 완료 해제(다시 재생)", width='stretch'):
            db_reset_played(target.id)
            st.rerun()

        st.caption("※ 여러 일정이 동시에 걸리면 가장 이른 시간 1개를 우선 재생합니다.")
else:
    st.info("지금은 예정 시간(±범위) 안에 들어온 일정이 없어요.")

# 디버그 정보: DB/스케줄 내부 상태 노출
if debug:
    with st.expander("🔍 Debug info"):
        st.write("현재 시간(now):", now.isoformat())
        st.write("재생 허용 범위(window, 초):", window)
        st.write("Raw DB rows (id, run_at_iso, played):")
        for r in rows:
            st.write(r)
        st.write("Parsed schedules:")
        st.write([{"id": s.id, "run_at": s.run_at.isoformat(), "played": s.played, "title": s.title} for s in schedules])
        st.write("Due list (id, run_at_iso, diff_seconds):", [(s.id, s.run_at.isoformat(), (s.run_at - now).total_seconds()) for s in due])

st.markdown("---")
st.subheader("🗓️ 일정 등록")

with st.form("add_schedule", clear_on_submit=True):
    c1, c2, c3 = st.columns([1, 1, 2])

    with c1:
        d = st.date_input("날짜", value=now.date())
    with c2:
        t = st.time_input("시간", value=now.time().replace(second=0, microsecond=0))
    with c3:
        url = st.text_input("동영상 URL (YouTube)", placeholder="https://www.youtube.com/watch?v=...")

    title = st.text_input("제목", placeholder="예: 영어 대사 반복 학습")
    memo = st.text_area("메모", placeholder="예: 1시간 단위로 반복 체크", height=80)

    submitted = st.form_submit_button("➕ 등록")

    if submitted:
        run_at = datetime.combine(d, t, tzinfo=APP_TZ)
        if not url.strip():
            st.error("URL을 입력해 주세요.")
        else:
            # YouTube 검증(느슨하게): id 추출 가능하면 OK, 아니어도 저장은 가능
            vid = extract_youtube_video_id(url)
            if vid is None:
                st.warning("YouTube ID 추출이 안 됐어요. 그래도 저장은 합니다(추후 재생 실패 가능).")
            db_add(run_at, url, title, memo)
            st.success("일정을 등록했어요!")
            st.rerun()

st.markdown("---")
st.subheader("📋 등록된 일정 테이블")

# Table view
table_data = []
for s in schedules:
    table_data.append(
        {
            "ID": s.id,
            "예정시간(KST)": s.run_at.strftime("%Y-%m-%d %H:%M:%S"),
            "제목": s.title,
            "URL": s.url,
            "메모": s.memo,
            "재생여부": "✅" if s.played else "⏳",
            "재생시각": s.played_at.strftime("%Y-%m-%d %H:%M:%S") if s.played_at else "",
        }
    )

st.dataframe(table_data, width='stretch', hide_index=True)

st.markdown("#### 🧹 일정 삭제 / 재생 상태 리셋")
c_del, c_reset = st.columns([1, 1])

with c_del:
    del_id = st.number_input("삭제할 ID", min_value=0, step=1, value=0)
    if st.button("🗑️ 삭제", width='stretch', disabled=(del_id == 0)):
        db_delete(int(del_id))
        st.success("삭제했어요.")
        st.rerun()

with c_reset:
    reset_id = st.number_input("리셋할 ID(played=0)", min_value=0, step=1, value=0, key="reset_id")
    if st.button("↩️ 재생 완료 해제", width='stretch', disabled=(reset_id == 0)):
        db_reset_played(int(reset_id))
        st.success("재생 상태를 리셋했어요.")
        st.rerun()

st.caption(
    "참고: 자동재생은 브라우저 정책(특히 소리 포함)에 따라 차단될 수 있어요. "
    "이 앱은 기본적으로 mute=1 옵션을 제공해 자동재생 성공률을 높입니다."
)
