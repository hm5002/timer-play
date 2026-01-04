#1안
import webbrowser
youtube_url = "https://www.youtube.com/shorts/5PTSkNNV7_Q" # 원하는 유튜브 영상 주소
webbrowser.open(youtube_url)
print(f"{youtube_url} 주소를 웹 브라우저에서 엽니다.")

# 2안
# pip install streamlit
# pip install pytube # 스트림릿에서 pytube 사용 시 필요
import streamlit as st
from pytube import YouTube

st.title("파이썬 유튜브 플레이어")

url = st.text_input("유튜브 URL을 입력하세요:")

if url:
    try:
        yt = YouTube(url)
        st.title(yt.title)
        # 스트림릿에서 유튜브 영상 임베드 (스트리밍 방식)
        st.video(url)
        
        # 또는 pytube로 영상 다운로드 후 재생 (선택 사항)
        # st.video(yt.streams.get_highest_resolution().url) 
        
    except Exception as e:
        st.error(f"오류 발생: {e}")
