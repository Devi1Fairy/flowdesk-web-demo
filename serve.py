"""Run the built app on the local machine."""
import os
from waitress import serve

from app import create_app

if __name__ == "__main__":
    port = int(os.getenv("FLOWDESK_PORT", "5087"))
    print(f"FlowDesk: http://127.0.0.1:{port}", flush=True)
    serve(create_app(), host="127.0.0.1", port=port)
