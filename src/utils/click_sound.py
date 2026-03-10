"""
NEST 2.0 — Global Click Sound Injection
Plays a short click sound on every mouse click anywhere in the app.

Uses st.components.v1.html() because Streamlit strips <script> tags
from st.markdown even with unsafe_allow_html=True.  The component
renders a zero-height hidden iframe whose JS reaches into the parent
document to attach the listener.
"""

import base64
import os
import streamlit as st
import streamlit.components.v1 as components


_AUDIO_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "assets", "click.wav")
)

# Cache the base64-encoded audio so we only read the file once per process
_audio_b64: str = ""


def _load_audio_b64() -> str:
    global _audio_b64
    if not _audio_b64 and os.path.exists(_AUDIO_PATH):
        with open(_AUDIO_PATH, "rb") as f:
            _audio_b64 = base64.b64encode(f.read()).decode()
    return _audio_b64


def inject_click_sound(volume: float = 0.3):
    """Inject a global click-sound listener into the current Streamlit page.

    Call this once at the top of every page (after st.set_page_config).
    The sound is base64-embedded so no extra network requests are made.

    Args:
        volume: Float 0.0 – 1.0 controlling playback loudness.
    """
    audio_data = _load_audio_b64()
    if not audio_data:
        return  # asset file missing — silently skip

    # Use components.html so the <script> actually executes.
    # The audio element and click listener live on the PARENT document
    # so they survive iframe destruction during page navigation.
    components.html(
        f"""
        <script>
            (function() {{
                const parentDoc = window.parent.document;

                // --- Tear down previous listener + audio (from prior page) ---
                if (parentDoc._nestClickHandler) {{
                    parentDoc.removeEventListener('click', parentDoc._nestClickHandler);
                }}
                let oldAudio = parentDoc.getElementById('nestClickSoundGlobal');
                if (oldAudio) oldAudio.remove();

                // --- Create <audio> in the parent document (persists across iframes) ---
                const snd = parentDoc.createElement('audio');
                snd.id = 'nestClickSoundGlobal';
                snd.preload = 'auto';
                snd.volume = {volume};
                snd.src = 'data:audio/wav;base64,{audio_data}';
                parentDoc.body.appendChild(snd);

                // --- Attach fresh click listener ---
                parentDoc._nestClickHandler = function() {{
                    snd.currentTime = 0;
                    snd.play().catch(function(){{}});
                }};
                parentDoc.addEventListener('click', parentDoc._nestClickHandler);
            }})();
        </script>
        """,
        height=0,
        width=0,
    )
