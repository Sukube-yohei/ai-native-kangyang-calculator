# -*- coding: utf-8 -*-
"""用 GitHub Git Data API 推送仓库内容（github.com git 协议被重置时用）"""
import base64
import json
import subprocess
import urllib.request
from pathlib import Path

USER = "Sukube-yohei"
NAME = "ai-native-kangyang-calculator"
ROOT = Path(r"C:/dshwork_s2e8/kangyang_skill")
SKIP_PARTS = {".git", "__pycache__", ".venv"}


def cred():
    p = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
    )
    token = None
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            token = line.split("=", 1)[1]
    return token


def api(method, path, token, body=None):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        data=json.dumps(body).encode() if body else None,
        method=method,
        headers={
            "Authorization": "token " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "dsh-agent",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        return e.code, json.loads(raw or "{}")


token = cred()
files = [
    p for p in ROOT.rglob("*")
    if p.is_file() and not (set(p.parts) & SKIP_PARTS)
]
print("files", len(files))

entries = []
for p in files:
    rel = p.relative_to(ROOT).as_posix()
    content = base64.b64encode(p.read_bytes()).decode()
    st, blob = api("POST", f"/repos/{USER}/{NAME}/git/blobs", token, {"content": content, "encoding": "base64"})
    if st not in (200, 201):
        print("blob fail", rel, st, blob)
        raise SystemExit(1)
    entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
print("blobs ok")

st, tree = api("POST", f"/repos/{USER}/{NAME}/git/trees", token, {"tree": entries})
print("tree", st)
st, commit = api("POST", f"/repos/{USER}/{NAME}/git/commits", token, {
    "message": "feat: AI-native 康养城市测算器 Skill\n\n输入城市名，自动查人口/老龄化/长护险/护理员成本，算市场、单客户经济、区域 P&L、老公司转型账。含南通/如皋/菏泽三地试跑。",
    "tree": tree["sha"],
})
print("commit", st)
st, ref = api("POST", f"/repos/{USER}/{NAME}/git/refs", token, {"ref": "refs/heads/main", "sha": commit["sha"]})
print("ref", st)
print("done", commit.get("html_url"))
