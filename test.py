import os
import json

from nicegui import ui
from dotenv import load_dotenv

load_dotenv()

url = os.environ["FILEX_URL"]
token = os.environ["FILEX_TOKEN"]

config = {
    "apiBase": url,
    "auth": {
        "kind": "bearer",
        "token": token
    },
    "theme": "dark"
}

@ui.page("/")
def test_page():

    ui.add_body_html(f"""
        <filex-explorer
            id="filex-test"
            style="display:block;width:100%;height:90vh;">
        </filex-explorer>

        <script type="module">
            const el = document.getElementById('filex-test');

            el.config = {json.dumps(config)};

            el.addEventListener('error', (e) => {{
                console.error('Filex error:', e.detail);
            }});

            el.addEventListener('file-opened', (e) => {{
                console.log('File opened:', e.detail);
            }});

            await import({json.dumps(url + "/embed.js")});
        </script>
    """)

ui.run(host="0.0.0.0", port=8080)

