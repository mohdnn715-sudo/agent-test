import streamlit as st

st.set_page_config(
    page_title="وكيل الفرص",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    /* تثبيت لون العمود الجانبي ومنع تداخل النصوص عند التصغير */
    [data-testid="stSidebar"] {
        background-color: #2b0d1d !important;
        min-width: 260px !important;
        max-width: 480px !important;
        overflow-x: hidden !important;
    }

    [data-testid="stSidebar"] * {
        color: #f8e8ef !important;
        box-sizing: border-box !important;
        word-break: break-word !important;
        overflow-wrap: anywhere !important;
    }

    /* تحسين مظهر عناصر الراديو والاختيار مع Hover حديث */
    [data-testid="stSidebar"] .stRadio > div > label,
    [data-testid="stSidebar"] .stCheckbox > label,
    [data-testid="stSidebar"] label {
        border-radius: 8px !important;
        padding: 4px 8px !important;
        transition: background-color 0.2s ease, color 0.2s ease !important;
    }

    [data-testid="stSidebar"] .stRadio > div > label:hover,
    [data-testid="stSidebar"] .stCheckbox > label:hover,
    [data-testid="stSidebar"] label:hover {
        background-color: rgba(255, 255, 255, 0.10) !important;
    }

    [data-testid="stSidebar"] .stRadio > div > label:hover *,
    [data-testid="stSidebar"] .stCheckbox > label:hover *,
    [data-testid="stSidebar"] label:hover * {
        color: #ff9ec4 !important;
    }

    /* إخفاء شريط الأدوات العلوي وأيقونات GitHub وShare */
    [data-testid="stToolbar"],
    .stDeployButton,
    #MainMenu {
        display: none !important;
        visibility: hidden !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)
