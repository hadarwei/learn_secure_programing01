"""Builds a throwaway git repo that mimics the leak in the story:

  1. initial skeleton
  2. "add notification integration"  <- the key is committed here
  3. "move API key to env var"       <- the key is 'removed' here

Nothing is sent anywhere. The repo lives in data/ (git-ignored).
"""
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
REPO = os.path.join(ROOT, "data", "mock_repo")

GIT = ["git", "-c", "user.name=Demo Dev",
       "-c", "user.email=dev@acme.example",
       "-c", "commit.gpgsign=false"]

STEPS = [
    ("Initial service desk skeleton",
     {"app.py": "print('service desk')\n"}),
    ("Add notification integration",
     {"config.py": 'API_KEY = "svcdesk_live_9f2c41aa7e0b4d13"\n'}),
    ("Move API key to environment variable",
     {"config.py": 'import os\nAPI_KEY = os.environ["SVCDESK_API_KEY"]\n'}),
]


def build():
    shutil.rmtree(REPO, ignore_errors=True)
    os.makedirs(REPO)
    subprocess.run(["git", "init", "-q", REPO], check=True)
    for message, files in STEPS:
        for name, text in files.items():
            with open(os.path.join(REPO, name), "w") as f:
                f.write(text)
        subprocess.run(GIT + ["-C", REPO, "add", "-A"], check=True)
        subprocess.run(GIT + ["-C", REPO, "commit", "-q", "-m", message],
                       check=True)
    return REPO


if __name__ == "__main__":
    print(build())
