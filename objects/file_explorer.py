from imports import json, ui
from config import FILEX_TOKEN, FILEX_URL


class FileExplorer:
    def __init__(self):
        pass

    def render(self):
        config = {
            "apiBase": FILEX_URL,
            "auth": {
                "kind": "bearer",
                "token": FILEX_TOKEN
            },
            "theme": "dark",
            "locale": "en",
            "multiStorageRoot": True,
            "fill": True,
            "sideNav": True,
            "trashVisible": True,
            "openTrigger": "double",
            "openInHost": False,
        }

        with ui.element("div").classes(
            "w-full min-w-0"
        ).style(
            "height: 75vh;"
        ) as container:
            ui.label("Loading files…").classes("p-4 text-slate-300")

        # Mount from the page itself so FileX can load before NiceGUI connects.
        config_json = json.dumps(config).replace("<", "\\u003c")
        ui.add_body_html(f"""
            <script>
            document.addEventListener("DOMContentLoaded", async () => {{
                const host = document.getElementById({json.dumps(container.html_id)});
                const config = {config_json};
                if (!host) return;

                try {{
                    if (!customElements.get("filex-explorer")) {{
                        window.filexLoadPromise ??= new Promise((resolve, reject) => {{
                            const script = document.createElement("script");
                            script.src = (window.path_prefix || "") + "/filex-assets/filex.umd.js";
                            script.onload = resolve;
                            script.onerror = () => reject(new Error("Could not load the FileX bundle"));
                            document.head.appendChild(script);
                        }});
                        await window.filexLoadPromise;
                    }}

                    const explorer = document.createElement("filex-explorer");
                    explorer.setAttribute("api-base", config.apiBase);
                    explorer.config = config;
                    explorer.style.cssText = "display: block; width: 100%; height: 100%;";
                    explorer.addEventListener("error", (event) => {{
                        console.error("FileX error:", event.detail);
                    }});
                    host.replaceChildren(explorer);
                }} catch (error) {{
                    console.error("FileX mount failed:", error);
                    host.textContent = "Could not load the file manager.";
                }}
            }}, {{once: true}});
            </script>
        """)

        return container
