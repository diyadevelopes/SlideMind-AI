# SlideMind AI LLM-backed endpoint tests (slow; uses real Claude calls) on the seeded presentation
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
H = {"Authorization": "Bearer test_session_main"}
PID = "pres_88e7eb0628d0"


@pytest.fixture(scope="module")
def pres():
    r = requests.get(f"{API}/presentations/{PID}", headers=H)
    if r.status_code != 200:
        pytest.skip("seed presentation missing")
    return r.json()


class TestLLM:
    def test_regenerate_slide(self, pres):
        sl = pres["slides"][1]
        r = requests.post(f"{API}/presentations/{PID}/slides/{sl['id']}/regenerate", json={"slide": sl}, headers=H, timeout=90)
        assert r.status_code == 200, r.text
        assert r.json()["ai"]["rewritten"] and r.json()["bullets"]

    def test_assistant(self, pres):
        r = requests.post(f"{API}/presentations/{PID}/assistant", json={"slide_index": 1, "command": "Make the language simpler"}, headers=H, timeout=90)
        assert r.status_code == 200, r.text
        assert r.json()["action"] and "slide" in r.json()

    def test_study_quiz_llm(self, pres):
        r = requests.post(f"{API}/presentations/{PID}/study/quiz", headers=H, timeout=120)
        assert r.status_code == 200, r.text
        assert r.json()["items"] and r.json()["method"].startswith("LLM")

    def test_ai_status(self):
        r = requests.get(f"{API}/ai/status", headers=H)
        assert r.status_code == 200
        print(r.json())
