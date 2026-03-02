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

from pipeline.config import (
    CONFIG_FILE,
    DRAFTS_DIR,
    MEDIA_DIR,
    SKILL_DIR,
    check_ffmpeg,
    save_config,
    load_config,
)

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
    st.markdown("Configure your API keys. Keys are saved locally with restricted permissions.")

    with st.form("setup_form"):
        st.subheader("Option A: Traditional (Anthropic + Gemini + ElevenLabs)")
        anthropic = st.text_input(
            "Anthropic API Key (script)",
            type="password",
            help="https://console.anthropic.com/settings/keys",
        )
        gemini = st.text_input(
            "Google Gemini API Key (images)",
            type="password",
            help="https://aistudio.google.com/apikey",
        )
        elevenlabs = st.text_input(
            "ElevenLabs API Key (voice)",
            type="password",
            help="Optional. Fallback: macOS 'say'. https://elevenlabs.io/settings/api-keys",
        )

        st.subheader("Option B: deAPI (one key for images + voice)")
        st.caption("Use [deAPI.ai](https://deapi.ai) — affordable open-source models. Free $5 credits.")
        deapi = st.text_input(
            "deAPI API Key",
            type="password",
            help="Get at https://deapi.ai — replaces Gemini (images) + ElevenLabs (voice)",
        )
        groq = st.text_input(
            "Groq API Key (script)",
            type="password",
            help="Free at https://console.groq.com — replaces Anthropic for script generation",
        )

        submitted = st.form_submit_button("Save Configuration")

    if submitted:
        config = {}
        if anthropic.strip():
            config["ANTHROPIC_API_KEY"] = anthropic.strip()
        if gemini.strip():
            config["GEMINI_API_KEY"] = gemini.strip()
        if elevenlabs.strip():
            config["ELEVENLABS_API_KEY"] = elevenlabs.strip()
        if deapi.strip():
            config["DEAPI_API_KEY"] = deapi.strip()
        if groq.strip():
            config["GROQ_API_KEY"] = groq.strip()

        has_script = bool(anthropic or groq)
        has_image = bool(gemini or deapi)
        if not has_script:
            st.error("Need at least one script backend: Anthropic or Groq.")
        elif not has_image:
            st.error("Need at least one image backend: Gemini or deAPI.")
        else:
            save_config(config)
            st.success("Configuration saved! Refresh the page to continue.")
            st.info("For YouTube uploads, go to **YouTube Setup** in the sidebar after refreshing.")


def main_pipeline():
    """Main pipeline UI."""
    st.markdown("# 🎬 YouTube Shorts Pipeline")
    st.markdown("*Turn a topic into a published YouTube Short — research → script → AI visuals → voiceover → upload*")

    sidebar = st.sidebar
    sidebar.markdown("## Navigation")
    page = sidebar.radio(
        "Go to",
        ["Create Short", "Discover Topics", "Produce & Upload", "YouTube Setup", "Settings"],
        label_visibility="collapsed",
    )

    if page == "Create Short":
        render_draft_page()
    elif page == "Discover Topics":
        render_topics_page()
    elif page == "Produce & Upload":
        render_produce_page()
    elif page == "YouTube Setup":
        render_youtube_setup_page()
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

    draft_lang = st.radio("Script language", ["en", "hi"], format_func=lambda x: "English" if x == "en" else "Hindi (हिंदी)", horizontal=True)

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
                    channel_context = context or ""
                    class Args:
                        news = topic
                        context = channel_context
                        lang = draft_lang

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
    st.markdown("Latest trends from **Google Trends RSS**, **Reddit** (hot + rising), **RSS** (BBC, Reuters, TechCrunch, NYT, CBS, Hacker News), and **Google Trends**.")

    limit = st.slider("Number of topics", 5, 30, 20)

    if st.button("Discover Topics", type="primary", use_container_width=True):
        with st.spinner("Fetching latest trends from Reddit, RSS, Google Trends..."):
            from pipeline.topics import TopicEngine

            engine = TopicEngine()
            topics = engine.discover(limit=limit)

            if not topics:
                st.warning("No topics found. Check your connection or config.")
            else:
                st.success(f"Found **{len(topics)}** trending topics")
                for i, t in enumerate(topics, 1):
                    score = f" `{t.trending_score:.2f}`" if t.trending_score else ""
                    with st.container():
                        st.markdown(f"**{i}. [{t.source}]{score}** {t.title}")
                        if t.summary:
                            st.caption(t.summary[:150] + ("..." if len(t.summary) > 150 else ""))
                        if t.url:
                            st.markdown(f"[🔗 Source]({t.url})")
                        st.divider()


def render_produce_page():
    st.markdown("## 🎥 Produce & Upload")
    st.markdown("Generate video from a draft, then upload to YouTube.")
    st.info("⏱️ **Typical time:** 4–8 minutes (b-roll ~2 min, voiceover ~1 min, Whisper ~1 min, assembly ~1–2 min). Don't close the tab.")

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
    draft_path = draft_options.get(selected) if selected else None

    lang = st.radio("Language", ["en", "hi"], horizontal=True)
    force = st.checkbox("Force re-run (redo all stages)", value=False)

    col1, col2 = st.columns(2)

    ok_ffmpeg, ffmpeg_err = check_ffmpeg()
    if not ok_ffmpeg:
        st.error(f"**ffmpeg not found** — required for video production.\n\n{ffmpeg_err}")
        st.code("brew install ffmpeg", language="bash")

    with col1:
        if st.button("Produce Video", type="primary", use_container_width=True, disabled=not ok_ffmpeg) and draft_path and isinstance(draft_path, str):
            with st.spinner("Producing video… (4–8 min) B-roll → Voiceover → Captions → Music → Assembly"):
                from pipeline import __main__ as cli

                _lang, _force = lang, force
                class Args:
                    draft = draft_path
                    lang = _lang
                    script = None
                    force = _force

                result, output, err = run_with_output(cli.cmd_produce, Args())
                if err:
                    st.error(f"**Error:** {err}")
                    if output:
                        with st.expander("Pipeline output", expanded=False):
                            st.code(output, language=None)
                else:
                    st.success("Video produced!")
                    with st.expander("Output", expanded=True):
                        st.code(output, language=None)
                    if result and Path(result).exists():
                        st.video(str(result))

    token_path = SKILL_DIR / "youtube_token.json"
    if not token_path.exists():
        st.warning("YouTube OAuth not configured. Go to **YouTube Setup** in the sidebar first.")

    with col2:
        if st.button("Upload to YouTube", use_container_width=True, disabled=not token_path.exists()) and draft_path and isinstance(draft_path, str):
            with st.spinner("Uploading to YouTube..."):
                from pipeline import __main__ as cli

                _lang, _force = lang, force
                class Args:
                    draft = draft_path
                    lang = _lang
                    force = _force

                result, output, err = run_with_output(cli.cmd_upload, Args())
                if err:
                    st.error(f"Error: {err}")
                else:
                    st.success("Uploaded!")
                    with st.expander("Output", expanded=True):
                        st.code(output, language=None)
                    if result:
                        st.markdown(f"**Live:** {result}")


def render_youtube_setup_page():
    """YouTube OAuth setup — upload client_secret.json and complete sign-in."""
    st.markdown("## 📺 YouTube OAuth Setup")
    st.markdown("Authorize the pipeline to upload videos to your YouTube channel.")

    TOKEN_PATH = SKILL_DIR / "youtube_token.json"
    if TOKEN_PATH.exists():
        st.success("✅ YouTube OAuth is configured. You can upload videos.")
        st.caption(f"Token: `{TOKEN_PATH}`")
        if st.button("Re-authorize (use if token expired)"):
            TOKEN_PATH.unlink()
            st.rerun()
        return

    st.markdown("""
    **Prerequisites:**
    1. Go to [Google Cloud Console](https://console.cloud.google.com)
    2. Create a project (or use existing) → **APIs & Services** → **Library**
    3. Enable **YouTube Data API v3**
    4. **APIs & Services** → **Credentials** → **Create Credentials** → **OAuth 2.0 Client ID**
    5. Application type: **Desktop app** → Create → **Download JSON**
    6. Save the file as `client_secret.json`
    """)

    uploaded = st.file_uploader(
        "Upload client_secret.json",
        type=["json"],
        help="The OAuth client secrets file from Google Cloud Console",
    )

    if uploaded and st.button("Authorize YouTube", type="primary", use_container_width=True):
        import tempfile
        import os as os_module

        try:
            from google_auth_oauthlib.flow import InstalledAppFlow
        except ImportError:
            st.error("Missing dependency. Run: `pip install google-auth-oauthlib`")
            return

        with tempfile.NamedTemporaryFile(mode="wb", suffix=".json", delete=False) as f:
            f.write(uploaded.getvalue())
            client_secrets_path = f.name

        try:
            SCOPES = [
                "https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/youtube.force-ssl",
            ]
            with st.spinner("Opening browser for Google sign-in… Complete the flow in the new tab, then return here."):
                flow = InstalledAppFlow.from_client_secrets_file(client_secrets_path, SCOPES)
                creds = flow.run_local_server(port=0)
            SKILL_DIR.mkdir(parents=True, exist_ok=True)
            fd = os_module.open(str(TOKEN_PATH), os_module.O_WRONLY | os_module.O_CREAT | os_module.O_TRUNC, 0o600)
            with os_module.fdopen(fd, "w") as f:
                f.write(creds.to_json())
            st.success("✅ YouTube OAuth configured! Token saved.")
            st.balloons()
        except Exception as e:
            st.error(f"Setup failed: {e}")
        finally:
            Path(client_secrets_path).unlink(missing_ok=True)


def render_settings_page():
    st.markdown("## ⚙️ Settings")
    token_path = SKILL_DIR / "youtube_token.json"
    if not token_path.exists():
        st.info("📺 **YouTube upload:** Configure OAuth in **YouTube Setup** (sidebar).")

    config = load_config() or {}

    st.markdown("### API Keys")
    st.caption("Leave blank to keep existing. Script: Anthropic or Groq. Images: Gemini or deAPI. Voice: ElevenLabs or deAPI.")

    with st.form("api_keys_form"):
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Option A: Traditional**")
            anthropic = st.text_input(
                "Anthropic (script)",
                type="password",
                placeholder="••••••••" if config.get("ANTHROPIC_API_KEY") else "sk-ant-...",
                help="https://console.anthropic.com/settings/keys",
            )
            gemini = st.text_input(
                "Gemini (images)",
                type="password",
                placeholder="••••••••" if config.get("GEMINI_API_KEY") else "AIza...",
                help="https://aistudio.google.com/apikey",
            )
            elevenlabs = st.text_input(
                "ElevenLabs (voice)",
                type="password",
                placeholder="••••••••" if config.get("ELEVENLABS_API_KEY") else "Optional",
                help="https://elevenlabs.io/settings/api-keys",
            )
        with col2:
            st.markdown("**Option B: deAPI**")
            deapi = st.text_input(
                "deAPI (images + voice)",
                type="password",
                placeholder="••••••••" if config.get("DEAPI_API_KEY") else "Get at deapi.ai",
                help="https://deapi.ai — one key for images and voice",
            )
            groq = st.text_input(
                "Groq (script)",
                type="password",
                placeholder="••••••••" if config.get("GROQ_API_KEY") else "Free at groq.com",
                help="https://console.groq.com — free tier",
            )
        submitted = st.form_submit_button("Save API Keys")

    if submitted:
        updated = dict(config)
        if anthropic.strip():
            updated["ANTHROPIC_API_KEY"] = anthropic.strip()
        if gemini.strip():
            updated["GEMINI_API_KEY"] = gemini.strip()
        if elevenlabs.strip():
            updated["ELEVENLABS_API_KEY"] = elevenlabs.strip()
        if deapi.strip():
            updated["DEAPI_API_KEY"] = deapi.strip()
        if groq.strip():
            updated["GROQ_API_KEY"] = groq.strip()
        has_script_new = bool(updated.get("ANTHROPIC_API_KEY") or updated.get("GROQ_API_KEY"))
        has_image_new = bool(updated.get("GEMINI_API_KEY") or updated.get("DEAPI_API_KEY"))
        if not has_script_new:
            st.error("Need at least one script backend: Anthropic or Groq.")
        elif not has_image_new:
            st.error("Need at least one image backend: Gemini or deAPI.")
        else:
            save_config(updated)
            st.success("API keys saved.")
            st.rerun()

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
