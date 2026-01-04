import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import time

st.title("🕐 스케줄 동영상 PLAY 앱")

# 세션 상태 초기화
if 'schedule_df' not in st.session_state:
    st.session_state.schedule_df = pd.DataFrame(columns=['일시', '동영상 URL', '상태'])

# 테이블 입력 (편집 가능)
new_rows = st.data_editor(
    st.session_state.schedule_df,
    num_rows="dynamic",
    column_config={
        "일시": st.column_config.DatetimeColumn("일시", format="YYYY-MM-DD HH:mm", default=datetime.now() + timedelta(minutes=1)),
        "동영상 URL": st.column_config.TextColumn("동영상 URL", help="https://www.youtube.com/embed/VIDEO_ID 입력하세요"),
        "상태": st.column_config.TextColumn("상태", disabled=True)
    },
    width='stretch',
    hide_index=False
)

st.session_state.schedule_df = new_rows

# 현재 시간 표시
current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
st.metric("현재 시간", current_time)

# 스케줄 확인 및 PLAY
for idx, row in st.session_state.schedule_df.iterrows():
    if pd.isna(row['일시']): continue
    scheduled_time = pd.to_datetime(row['일시'])
    if abs((datetime.now() - scheduled_time).total_seconds()) < 30:  # 30초 이내
        st.session_state.schedule_df.at[idx, '상태'] = "재생 중"
        st.video(row['동영상 URL'])  # 또는 st.components.v1.iframe(row['URL'], height=400)
        st.rerun()
    elif datetime.now() > scheduled_time:
        st.session_state.schedule_df.at[idx, '상태'] = "완료"

st.dataframe(st.session_state.schedule_df, width='stretch')
