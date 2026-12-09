# -*- coding: utf-8 -*-
"""用本机已存凭据创建 GitHub 公开仓库（不打印 token）"""
import json
import subprocess
import urllib.request

NAME = "ai-native-kangyang-calculator"
DESC = "AI-native 康养城市测算器：输入城市名，自动查人口/老龄化/长护险/护理员成本，算市场盘子、单客户经济、区域 P&L、老公司转型账"


def cred():
    p = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
    )
    user = token = None
    for line in p.stdout.splitlines():
        if line.startswith("username="):
            user = line.split("=", 1)[1]
        if line.startswith("password="):
            token = line.split("=", 1)[1]
    return user, token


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
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


user, token = cred()
print("cred user:", user, "token len:", len(token) if token else 0)
if not token:
    raise SystemExit("no token")

st, repo = api("GET", f"/repos/{user}/{NAME}", token)
if st == 404:
    st, repo = api("POST", "/user/repos", token, {
        "name": NAME,
        "description": DESC,
        "private": False,
        "has_issues": True,
        "license_template": "mit",
    })
    print("create:", st)
else:
    print("exists:", st)

print("repo:", repo.get("full_name"), repo.get("html_url"))
if st not in (200, 201):
    print(json.dumps(repo, ensure_ascii=False)[:500])
