from flask import Flask, request, jsonify
from pyngrok import ngrok
import os
import tempfile
import subprocess
import requests
import json
import time
import shutil
from github import Github
import base64
import re

app = Flask(__name__)

# ---------- CONFIG ----------
GITHUB_USER = os.getenv("GITHUB_USER", "your-github-username")
GH_TOKEN = os.getenv("GH_TOKEN", "your-personal-access-token")  # 🔒 paste your GitHub token here
DEFAULT_SECRET = os.getenv("DEFAULT_SECRET", "test-secret-123")
PORT = 8000
# ----------------------------

DATA_URI_RE = re.compile(r"data:(?P<mime>[^;]+);base64,(?P<data>.+)")

def parse_data_uri(uri, outdir):
    m = DATA_URI_RE.match(uri)
    if not m:
        return None
    ext = m.group("mime").split("/")[-1]
    data = base64.b64decode(m.group("data"))
    path = os.path.join(outdir, f"sample.{ext}")
    with open(path, "wb") as f:
        f.write(data)
    return path

@app.route("/api-endpoint", methods=["POST"])
def handle_request():
    data = request.get_json(force=True)
    secret = data.get("secret")
    if secret != DEFAULT_SECRET:
        return jsonify({"error": "Invalid secret"}), 403

    email = data.get("email")
    task = data.get("task")
    nonce = data.get("nonce")
    evaluation_url = data.get("evaluation_url")
    round_idx = data.get("round", 1)

    repo_name = f"{task}-{int(time.time())}".replace(" ", "-")
    tmpdir = tempfile.mkdtemp()

    os.makedirs(os.path.join(tmpdir, "static"), exist_ok=True)
    with open(os.path.join(tmpdir, "index.html"), "w") as f:
        f.write("<h1>Captcha Solver</h1><p>Auto-generated LLM Builder demo.</p>")
    with open(os.path.join(tmpdir, "README.md"), "w") as f:
        f.write("# Captcha Solver\nGenerated automatically.")

    for att in data.get("attachments", []):
        parse_data_uri(att["url"], os.path.join(tmpdir, "static"))

    g = Github(GH_TOKEN)
    user = g.get_user()
    repo = user.create_repo(repo_name, private=False)
    subprocess.run(["git", "init"], cwd=tmpdir)
    subprocess.run(["git", "add", "."], cwd=tmpdir)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=tmpdir)
    subprocess.run(["git", "branch", "-M", "main"], cwd=tmpdir)
    subprocess.run(
        ["git", "remote", "add", "origin", f"https://{GH_TOKEN}@github.com/{GITHUB_USER}/{repo_name}.git"],
        cwd=tmpdir,
    )
    subprocess.run(["git", "push", "-u", "origin", "main"], cwd=tmpdir)

    pages_url = f"https://{GITHUB_USER}.github.io/{repo_name}/"

    payload = {
        "email": email,
        "task": task,
        "round": round_idx,
        "nonce": nonce,
        "repo_url": f"https://github.com/{GITHUB_USER}/{repo_name}",
        "pages_url": pages_url,
    }
    try:
        requests.post(evaluation_url, json=payload, timeout=10)
    except Exception as e:
        print(f"⚠️ Eval post failed: {e}")

    shutil.rmtree(tmpdir, ignore_errors=True)
    return jsonify({"status": "ok", "repo": payload["repo_url"], "pages": pages_url})


if __name__ == "__main__":
    public_url = ngrok.connect(PORT).public_url
    print(f"🚀 Public URL: {public_url}/api-endpoint")
    app.run(host="0.0.0.0", port=PORT)
