"""Streamlit Web UI for YouTube Shorts Pipeline."""

import io
import json
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

import streamlit as st

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline.config import CONFIG_FILE, DRAFTS_DIR, MEDIA_DIR, save_config, load_config

st.set_page_config(
    page_title="YouTube Shorts Pipeline",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for a polished look
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Space+Grotesk:wght@400;600;700&display=swap');
    
    .stApp {
        background: linear-gradient(135deg, #0f0f23 0%, #1a1a2e 50%, #16213e 100%);
    }
    
    h1, h2, h3 {
        font-family: 'Space Grotesk', sans-serif !important;
        color: #e8e8e8 !important;
    }
    
    .pipeline-card {
        background: rgba(255,255,255,0.05);
        border: 1px solid rgba(255,255,255,0.1);
        border-radius: 12px;
        padding: 1.5rem;
        margin: 1rem 0;
    }
    
    .stButton > button {
        font-family: 'Space Grotesk', sans-serif !important;
        font-weight: 600 !important;
        border-radius: 8px !important;
        transition: all 0.2s ease !important;
    }
    
    .stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 12px rgba(99, 102, 241, 0.3);
    }
    
    div[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0f0f23 0%, #1a1a2e 100%);
    }
    
    .success-box {
        padding: 1rem;
        background: rgba(34, 197, 94, 0.15);
        border: 1px solid rgba(34, 197, 94, 0.4);
        border-radius: 8px;
        margin: 1rem 0;
    }
    
    .output-box {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.85rem;
        background: #0d1117;
        border-radius: 8px;
        padding: 1rem;
        overflow-x: auto;
        border: 1px solid rgba(255,255,255,0.08);
    }
</style>
""", unsafe_allow_html=True)


def run_with_output(fn, *args, **kwargs):
    """Run a function and capture its stdout."""
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            result = fn(*args, **kwargs)
        return result, buf.getvalue(), None
    except Exception as e:
        return None, buf.getvalue(), str(e)


def setup_page():
    """Show API key setup form when config doesn't exist."""
    st.markdown("## ⚙️ First-Time Setup")
    st.markdown("Configure your API keys to get started. Keys are saved locally with restricted permissions.")

    with st.form("setup_form"):
        st.subheader("API Keys")
        anthropic = st.text_input(
            "Anthropic API Key (required)",
            type="password",
            help="Get yours at https://console.anthropic.com/settings/keys",
        )
        gemini = st.text_input(
            "Google Gemini API Key (required)",
            type="password",
            help="Get yours at https://aistudio.google.com/apikey",
        )
        elevenlabs = st.text_input(
            "ElevenLabs API Key (optional)",
            type="password",
            help="Fallback to macOS 'say' if omitted. https://elevenlabs.io/settings/api-keys",
        )
        submitted = st.form_submit_button("Save Configuration")

    if submitted:
        if not anthropic or not gemini:
            st.error("Anthropic and Gemini keys are required.")
        else:
            config = {
                "ANTHROPIC_API_KEY": anthropic.strip(),
                "GEMINI_API_KEY": gemini.strip(),
            }
            if elevenlabs.strip():
                config["ELEVENLABS_API_KEY"] = elevenlabs.strip()
            save_config(config)
            st.success("Configuration saved! Refresh the page to continue.")
            st.info("For YouTube uploads, run `python3 scripts/setup_youtube_oauth.py` in your terminal.")


def main_pipeline():
    """Main pipeline UI."""
    st.markdown("# 🎬 YouTube Shorts Pipeline")
    st.markdown("*Turn a topic into a published YouTube Short — research → script → AI visuals → voiceover → upload*")

    sidebar = st.sidebar
    sidebar.markdown("## Navigation")
    page = sidebar.radio(
        "Go to",
        ["Create Short", "Discover Topics", "Produce & Upload", "Settings"],
        label_visibility="collapsed",
    )

    if page == "Create Short":
        render_draft_page()
    elif page == "Discover Topics":
        render_topics_page()
    elif page == "Produce & Upload":
        render_produce_page()
    else:
        render_settings_page()


def render_draft_page():
    st.markdown("## 📝 Create Draft")
    st.markdown("Enter a topic or news headline. The pipeline will research it and generate a script with b-roll prompts.")

    col1, col2 = st.columns([2, 1])
    with col1:
        topic = st.text_input(
            "Topic / News Headline",
            placeholder="e.g., Apple announces new AI features for iPhone",
            key="draft_topic",
        )
    with col2:
        use_discover = st.checkbox("Discover trending topics", value=False)

    context = st.text_area(
        "Channel context (optional)",
        placeholder="e.g., Tech news channel focused on AI and gadgets",
        height=60,
    )

    if st.button("Generate Draft", type="primary", use_container_width=True):
        if not topic and not use_discover:
            st.warning("Enter a topic or enable 'Discover trending topics'.")
        else:
            with st.spinner("Researching and generating script..."):
                from pipeline import __main__ as cli

                if use_discover:
                    from pipeline.topics import TopicEngine
                    engine = TopicEngine()
                    candidates = engine.discover(limit=15)
                    if not candidates:
                        st.error("No trending topics found. Try entering a topic manually.")
                    else:
                        topic = engine.auto_pick(candidates) if candidates else candidates[0].title
                        st.info(f"Auto-picked: **{topic}**")

                if topic:
                    class Args:
                        news = topic
                        context = context or ""

                    result, output, err = run_with_output(cli.cmd_draft, Args())
                    if err:
                        st.error(f"Error: {err}")
                    else:
                        st.success("Draft created successfully!")
                        with st.expander("Output", expanded=True):
                            st.code(output, language=None)
                        if result and result.exists():
                            st.session_state["last_draft"] = str(result)
                            st.info(f"Draft saved: `{result}`")


def render_topics_page():
    st.markdown("## 🔥 Discover Trending Topics")
    st.markdown("Find trending topics from Reddit, RSS, Google Trends, and more.")

    limit = st.slider("Number of topics", 5, 30, 15)

    if st.button("Discover Topics", type="primary", use_container_width=True):
        with st.spinner("Fetching trending topics..."):
            from pipeline import __main__ as cli

            class Args:
                limit = limit

            result, output, err = run_with_output(cli.cmd_topics, Args())
            if err:
                st.error(f"Error: {err}")
            else:
                with st.expander("Topics", expanded=True):
                    st.code(output, language=None)


def render_produce_page():
    st.markdown("## 🎥 Produce & Upload")
    st.markdown("Generate video from a draft, then upload to YouTube.")

    drafts = list(DRAFTS_DIR.glob("*.json")) if DRAFTS_DIR.exists() else []
    drafts.sort(key=lambda p: p.stat().st_mtime, reverse=True)

    if not drafts:
        st.warning("No drafts found. Create a draft first.")
        return

    draft_options = {f"{p.stem} ({p.name})": str(p) for p in drafts}
    selected = st.selectbox(
        "Select draft",
        options=list(draft_options.keys()),
        key="draft_select",
    )
    draft_path = draft_options[selected] if selected else None

    lang = st.radio("Language", ["en", "hi"], horizontal=True)
    force = st.checkbox("Force re-run (redo all stages)", value=False)

    col1, col2 = st.columns(2)

    with col1:
        if st.button("Produce Video", type="primary", use_container_width=True) and draft_path:
            with st.spinner("Producing video (b-roll, voiceover, captions, music)..."):
                from pipeline import __main__ as cli

                class Args:
                    draft = draft_path
                    lang = lang
                    script = None
                    force = force

                result, output, err = run_with_output(cli.cmd_produce, Args())
                if err:
                    st.error(f"Error: {err}")
                else:
                    st.success("Video produced!")
                    with st.expander("Output", expanded=True):
                        st.code(output, language=None)
                    if result and Path(result).exists():
                        st.video(str(result))

    with col2:
        if st.button("Upload to YouTube", use_container_width=True) and draft_path:
            with st.spinner("Uploading to YouTube..."):
                from pipeline import __main__ as cli

                class Args:
                    draft = draft_path
                    lang = lang
                    force = force

                result, output, err = run_with_output(cli.cmd_upload, Args())
                if err:
                    st.error(f"Error: {err}")
                else:
                    st.success("Uploaded!")
                    with st.expander("Output", expanded=True):
                        st.code(output, language=None)
                    if result:
                        st.markdown(f"**Live:** {result}")


def render_settings_page():
    st.markdown("## ⚙️ Settings")
    config = load_config()
    if config:
        st.json({k: "***" if "KEY" in k or "TOKEN" in k else v for k, v in config.items()})
        st.caption("Sensitive values are masked. Edit ~/.youtube-shorts-pipeline/config.json directly.")
    else:
        st.info("No config found. Run setup from the main flow.")
    st.markdown("---")
    st.markdown("**Paths**")
    st.code(f"Drafts: {DRAFTS_DIR}\nMedia: {MEDIA_DIR}\nConfig: {CONFIG_FILE}", language=None)


def main():
    if not CONFIG_FILE.exists():
        setup_page()
        return

    main_pipeline()


if __name__ == "__main__":
    main()
