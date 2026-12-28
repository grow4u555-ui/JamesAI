"""Launch the local JamesAI web interface without Docker."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import webbrowser

ROOT = Path(__file__).resolve().parent / "ui"
HOST = "127.0.0.1"
PORT = 8765


class JamesAIHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, fmt, *args):
        return


def main():
    if not (ROOT / "index.html").is_file():
        raise SystemExit(f"JamesAI UI was not found: {ROOT}")
    server = ThreadingHTTPServer((HOST, PORT), JamesAIHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"JamesAI UI running at http://{HOST}:{PORT}")
    webbrowser.open(f"http://{HOST}:{PORT}")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
