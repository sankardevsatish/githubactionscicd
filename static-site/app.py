import os

from flask import Flask, jsonify, render_template

from attractions import ATTRACTIONS

app = Flask(__name__)


@app.get("/")
def home():
    return render_template("index.html", attractions=ATTRACTIONS)


@app.get("/health")
def health():
    return jsonify(status="ok")


if __name__ == "__main__":
    # Local development only; the container runs gunicorn instead.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
