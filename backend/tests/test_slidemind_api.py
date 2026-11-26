# SlideMind AI backend regression tests (auth, documents, offline generation, presentations, exports, share, admin, research)
import io
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"Authorization": "Bearer test_session_main"}
NONADMIN = {"Authorization": "Bearer test_session_nonadmin"}

SAMPLE = """# Introduction to Machine Learning
Machine learning is a field of artificial intelligence that lets computers learn patterns from data. In 2012 deep learning changed computer vision forever. Researchers at many universities studied neural networks for decades before this breakthrough happened.

## Data Preparation
First, collect a representative dataset from reliable sources. Then, clean the records and remove duplicates. Finally, split the data into training and test sets. Good preparation usually takes more than half of the project time.

## Model Training
Training adjusts model weights to minimise a loss function. Gradient descent is the most common optimisation method. The learning rate controls how fast the weights change during each step. Regularisation prevents overfitting on small datasets.

## Results
Accuracy reached 92% on the test set in 2023. Precision improved by 15% compared to the baseline model. Recall stayed at 88% while inference latency dropped to 40 milliseconds. These numbers show the approach is practical for production.

## Conclusion
Machine learning delivers measurable value when data quality is high. Teams should monitor models after deployment and retrain them regularly. Future work will explore larger datasets and new architectures for better accuracy.
"""


@pytest.fixture(scope="module")
def s():
    x = requests.Session()
    x.headers.update(ADMIN)
    return x


@pytest.fixture(scope="module")
def doc_id(s):
    r = s.post(f"{API}/documents/text", json={"title": "TEST_ML doc", "text": SAMPLE})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "extracted"
    return d["document_id"]


@pytest.fixture(scope="module")
def offline_pres(s, doc_id):
    r = s.post(f"{API}/presentations", json={"document_ids": [doc_id], "settings": {"title": "TEST_offline deck", "audience": "general", "duration": 5, "density": "balanced", "theme": "modern_minimal", "offline_mode": True}})
    assert r.status_code == 200, r.text
    d = r.json()
    for _ in range(60):
        j = s.get(f"{API}/jobs/{d['job_id']}").json()
        if j["status"] in ("completed", "failed"):
            break
        time.sleep(2)
    assert j["status"] == "completed", j
    assert len(j["stages"]) == 16 and all(x["status"] == "done" for x in j["stages"])
    yield d["presentation_id"]


# Auth
class TestAuth:
    def test_me_admin(self, s):
        r = s.get(f"{API}/auth/me")
        assert r.status_code == 200
        assert r.json()["user_id"] == "user_test1" and r.json()["role"] == "admin"

    def test_me_no_auth(self):
        assert requests.get(f"{API}/auth/me").status_code == 401

    def test_nonadmin_forbidden(self):
        assert requests.get(f"{API}/auth/me", headers=NONADMIN).json()["role"] == "user"
        assert requests.get(f"{API}/admin/stats", headers=NONADMIN).status_code == 403
        assert requests.get(f"{API}/admin/users", headers=NONADMIN).status_code == 403


# Documents
class TestDocuments:
    def test_short_text_rejected(self, s):
        assert s.post(f"{API}/documents/text", json={"title": "x", "text": "too short"}).status_code == 400

    def test_upload_txt_docx_pdf_and_reject(self, s):
        import docx, fitz
        b = io.BytesIO(); d = docx.Document(); d.add_heading("TEST Heading", 1)
        for p in SAMPLE.split("\n\n"):
            d.add_paragraph(p.replace("#", ""))
        d.save(b)
        pdf = fitz.open(); pg = pdf.new_page(); pg.insert_text((50, 72), "TEST PDF document about solar energy. " * 3); pg.insert_text((50, 100), "Solar panels convert sunlight into electricity efficiently.")
        files = [("files", ("TEST_a.txt", SAMPLE.encode(), "text/plain")),
                 ("files", ("TEST_b.docx", b.getvalue(), "application/octet-stream")),
                 ("files", ("TEST_c.pdf", pdf.tobytes(), "application/pdf")),
                 ("files", ("TEST_d.exe", b"MZ....", "application/octet-stream")),
                 ("files", ("TEST_e.pdf", b"not a pdf", "application/pdf"))]
        r = s.post(f"{API}/documents/upload", files=files)
        assert r.status_code == 200, r.text
        docs = r.json()["documents"]
        assert docs[0]["status"] == "extracted" and docs[0]["stats"]
        assert docs[1]["status"] == "extracted"
        assert docs[2]["status"] in ("extracted",), docs[2]
        assert docs[3]["status"] == "rejected"
        assert docs[4]["status"] == "rejected"

    @pytest.mark.parametrize("url", ["http://127.0.0.1", "http://169.254.169.254/latest/meta-data", "http://localhost:8001/api", "http://10.0.0.1"])
    def test_url_ssrf_blocked(self, s, url):
        r = s.post(f"{API}/documents/url", json={"urls": [url]})
        assert r.status_code == 200
        d = r.json()["documents"][0]
        assert d["status"] == "failed" and d["error"]

    def test_list_docs(self, s, doc_id):
        r = s.get(f"{API}/documents")
        assert any(d["document_id"] == doc_id for d in r.json())


# Presentations (offline generation)
class TestPresentations:
    def test_offline_generation_slides(self, s, offline_pres):
        p = s.get(f"{API}/presentations/{offline_pres}").json()
        assert p["status"] == "completed" and len(p["slides"]) >= 3
        assert p["is_owner"] is True

    def test_list_search_sort(self, s, offline_pres):
        r = s.get(f"{API}/presentations", params={"q": "TEST_offline", "sort": "title"})
        assert any(x["presentation_id"] == offline_pres for x in r.json())

    def test_save_version_restore_compare(self, s, offline_pres):
        p = s.get(f"{API}/presentations/{offline_pres}").json()
        orig = p["slides"][1]["title"]
        assert s.put(f"{API}/presentations/{offline_pres}", json={"slides": p["slides"], "version_label": "TEST v1"}).status_code == 200
        sl = p["slides"]; sl[1]["title"] = "TEST changed"
        s.put(f"{API}/presentations/{offline_pres}", json={"slides": sl, "title": "TEST_offline deck renamed"})
        assert s.get(f"{API}/presentations/{offline_pres}").json()["title"] == "TEST_offline deck renamed"
        vs = s.get(f"{API}/presentations/{offline_pres}/versions").json()
        v = next(x for x in vs if x["label"] == "TEST v1")
        c = s.get(f"{API}/presentations/{offline_pres}/compare", params={"a": v["version_id"]})
        assert c.status_code == 200, c.text
        assert s.post(f"{API}/presentations/{offline_pres}/versions/{v['version_id']}/restore").status_code == 200
        assert s.get(f"{API}/presentations/{offline_pres}").json()["slides"][1]["title"] == orig

    def test_layout_theme_evaluate_analysis(self, s, offline_pres):
        p = s.get(f"{API}/presentations/{offline_pres}").json()
        sl = p["slides"][2]
        r = s.post(f"{API}/presentations/{offline_pres}/slides/{sl['id']}/layout", json={"slide": sl, "layout": "process"})
        assert r.status_code == 200 and r.json()["layout"] == "process"
        r = s.post(f"{API}/presentations/{offline_pres}/theme", json={"theme": "dark_professional"})
        assert r.status_code == 200, r.text
        r = s.post(f"{API}/presentations/{offline_pres}/evaluate", json={"label": "TEST"})
        assert r.status_code == 200 and "overall" in r.json()
        assert s.get(f"{API}/presentations/{offline_pres}/analysis").status_code == 200
        assert s.get(f"{API}/presentations/{offline_pres}/similarity").status_code == 200

    def test_study_offline(self, s, offline_pres):
        for k in ("quiz", "flashcards"):
            r = s.post(f"{API}/presentations/{offline_pres}/study/{k}", params={"offline": "true"})
            assert r.status_code == 200 and isinstance(r.json()["items"], list)

    @pytest.mark.parametrize("fmt", ["pptx", "pdf", "html"])
    def test_export(self, s, offline_pres, fmt):
        r = s.post(f"{API}/presentations/{offline_pres}/export/{fmt}")
        assert r.status_code == 200, r.text[:300]
        n = len(s.get(f"{API}/presentations/{offline_pres}").json()["slides"])
        if fmt == "pptx":
            from pptx import Presentation
            assert len(Presentation(io.BytesIO(r.content)).slides) == n
        elif fmt == "pdf":
            import fitz
            assert fitz.open(stream=r.content, filetype="pdf").page_count == n
        else:
            assert b"<html" in r.content.lower()

    def test_share_public_and_events(self, s, offline_pres):
        r = s.post(f"{API}/presentations/{offline_pres}/share", json={"public": True})
        tok = r.json()["share"]["token"]
        a = requests.get(f"{API}/shared/{tok}")
        assert a.status_code == 200 and a.json()["slides"]
        assert requests.post(f"{API}/shared/{tok}/events", json={"slide_index": 0, "seconds": 3.2, "session": "TEST"}).status_code == 200
        an = s.get(f"{API}/presentations/{offline_pres}/analytics").json()
        assert an["sessions"] >= 1
        s.post(f"{API}/presentations/{offline_pres}/share", json={"public": False})
        assert requests.get(f"{API}/shared/{tok}").status_code == 404

    def test_invite_email(self, s, offline_pres):
        r = s.post(f"{API}/presentations/{offline_pres}/share", json={"invite_email": "delivered@resend.dev", "role": "view"}, headers={"Origin": BASE_URL})
        assert r.status_code == 200, r.text
        assert any(p["email"] == "delivered@resend.dev" for p in r.json()["permissions"])
        print("email_id", r.json().get("email_id"))
        assert s.post(f"{API}/presentations/{offline_pres}/share", json={"invite_email": "bad"}).status_code == 400

    def test_nonadmin_no_access(self, offline_pres):
        assert requests.get(f"{API}/presentations/{offline_pres}", headers=NONADMIN).status_code == 403

    def test_comments(self, s, offline_pres):
        p = s.get(f"{API}/presentations/{offline_pres}").json()
        c = s.post(f"{API}/presentations/{offline_pres}/comments", json={"slide_id": p["slides"][0]["id"], "text": "TEST comment"}).json()
        assert s.patch(f"{API}/presentations/{offline_pres}/comments/{c['comment_id']}").status_code == 200
        assert any(x["comment_id"] == c["comment_id"] and x["resolved"] for x in s.get(f"{API}/presentations/{offline_pres}/comments").json())

    def test_duplicate_delete(self, s, offline_pres):
        d = s.post(f"{API}/presentations/{offline_pres}/duplicate").json()
        assert d["title"].endswith("(copy)")
        assert s.delete(f"{API}/presentations/{d['presentation_id']}").status_code == 200
        assert s.get(f"{API}/presentations/{d['presentation_id']}").status_code == 404


# Admin & research
class TestAdminResearch:
    def test_admin_endpoints(self, s):
        for ep in ("admin/stats", "admin/users", "admin/jobs", "admin/settings"):
            assert s.get(f"{API}/{ep}").status_code == 200, ep
        r = s.put(f"{API}/admin/themes", json={"disabled": []})
        assert r.status_code == 200

    def test_experiment_and_csv(self, s, doc_id):
        r = s.post(f"{API}/research/experiments", json={"document_ids": [doc_id], "n_slides": 4})
        assert r.status_code == 200, r.text
        d = r.json()
        assert len(d["results"]) == 3 and len(d["tuning"]) == 6
        c = s.get(f"{API}/research/report.csv")
        assert c.status_code == 200 and "experiment_id" in c.text
        assert s.get(f"{API}/research/summary").status_code == 200

    def test_profile_update(self, s):
        r = s.patch(f"{API}/auth/profile", json={"name": "Tester", "preferences": {"default_audience": "students"}})
        assert r.status_code == 200 and r.json()["preferences"]["default_audience"] == "students"
