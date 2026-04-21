from flask import Flask, jsonify
import os
import socket

app = Flask(__name__)


@app.route("/")
def index():
    return jsonify({
        "service": "demo-app",
        "version": os.getenv("APP_VERSION", "1.0.0"),
        "pod": socket.gethostname(),
        "status": "healthy",
    })


@app.route("/health")
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/ready")
def ready():
    return jsonify({"status": "ready"}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
