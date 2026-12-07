"""Local dev runner: serves the Flask API + public/index.html at root."""
import os
import api.chat as chat
from flask import send_from_directory

PUBLIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")

@chat.app.route("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")

if __name__ == "__main__":
    chat.app.run(host="127.0.0.1", port=5000, debug=True)
