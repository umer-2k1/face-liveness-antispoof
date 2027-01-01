"""End-to-end API tests with real face clips. Run: .venv/bin/python -m pytest -q"""
import base64
import os
import tempfile
from pathlib import Path

os.environ["ATTENDANCE_DB"] = tempfile.mkdtemp() + "/test.db"

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import face
import main

MEDIA = Path(__file__).parent / "media"
client = TestClient(main.app)


def clip(name, *indexes):
    cap = cv2.VideoCapture(str(MEDIA / f"head-pose-face-detection-{name}.mp4"))
    frames = {}
    for i in range(max(indexes) + 1):
        ok, img = cap.read()
        assert ok
        if i in indexes:
            frames[i] = img
    return [frames[i] for i in indexes]


def b64(img):
    return base64.b64encode(cv2.imencode(".jpg", img)[1]).decode()


@pytest.fixture(scope="module")
def man():
    f = clip("male", 0, 24, 48, 312, 348, 384, 492, 504)
    return {"blink": f, "still": f[:3] + f[6:] + f[:1]}


@pytest.fixture(scope="module")
def woman():
    f = clip("female", 228, 240, 252, 84, 96, 108)
    return {"turn_left": f, "turn_right": [cv2.flip(x, 1) for x in f]}


def signup(name):
    r = client.post("/signup", json={"name": name, "email": f"{name}@test.local", "password": "secret123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def send(path, auth, frames, action):
    c = client.post("/challenge", headers=auth).json()
    main.challenges[c["id"]] = (main.challenges[c["id"]][0], action, main.challenges[c["id"]][2])
    body = {"challenge_id": c["id"], "frames": [b64(f) for f in frames]}
    return client.post(path, headers=auth, json=body), body


def test_full_flow(man, woman):
    a = signup("man")
    assert client.post("/check-in", headers=a, json={"challenge_id": "x", "frames": ["a"] * 5}).status_code == 409
    r, _ = send("/enroll", a, man["still"], "blink")
    assert r.json()["code"] == "challenge_failed"
    r, _ = send("/enroll", a, man["blink"], "blink")
    assert r.status_code == 200, r.text
    assert send("/enroll", a, man["blink"], "blink")[0].status_code == 409
    assert send("/check-out", a, man["blink"], "blink")[0].status_code == 409

    r, body = send("/check-in", a, man["blink"], "blink")
    assert r.status_code == 200, r.text
    print(r.json())
    assert client.post("/check-in", headers=a, json=body).json()["code"] == "challenge_expired"  # replay
    assert client.get("/me", headers=a).json()["checked_in"]

    # Another live person, and a face swap in the middle of the burst
    r, _ = send("/check-out", a, woman["turn_right"], "turn_right")
    assert r.json()["code"] == "face_mismatch", r.text
    r, _ = send("/check-out", a, man["blink"][:3] + woman["turn_right"][3:], "turn_right")
    assert r.json()["code"] == "face_mismatch", r.text
    r, _ = send("/check-out", a, man["blink"], "blink")
    assert r.status_code == 200, r.text
    assert [x["kind"] for x in client.get("/me", headers=a).json()["logs"]] == ["out", "in"]

    # The same face cannot be registered on a second account
    assert send("/enroll", signup("friend"), man["blink"], "blink")[0].json()["code"] == "face_taken"


def test_turn_direction(woman):
    w = signup("woman")
    assert send("/enroll", w, woman["turn_right"], "turn_left")[0].json()["code"] == "challenge_failed"
    r, _ = send("/enroll", w, woman["turn_right"], "turn_right")
    assert r.status_code == 200, r.text
    r, _ = send("/check-in", w, woman["turn_left"], "turn_left")
    assert r.status_code == 200, r.text
    # Direction is the person's own: in a picture that is not mirrored, their left is the image right.
    f = face._analyzer.get(woman["turn_left"][-1])[0]
    assert f.kps[2][0] > f.kps[:2, 0].mean()


def test_passive_antispoof_samples():
    score = lambda n: face.measure(cv2.imread(str(MEDIA / n)))["real"]
    assert score("image_T1.jpg") > face.REAL_MIN
    assert score("image_F1.jpg") < face.REAL_MIN and score("image_F2.jpg") < face.REAL_MIN


def test_static_spoof_is_rejected():
    img = cv2.imread(str(MEDIA / "image_F2.jpg"))
    r, _ = send("/enroll", signup("spoofer"), [img] * 6, "blink")
    assert r.json()["code"] == "spoof"


def test_auth_and_bad_input():
    assert client.get("/me").status_code in (401, 403)
    assert client.get("/me", headers={"Authorization": "Bearer bad"}).status_code == 401
    a = signup("bob")
    assert client.post("/login", json={"email": "BOB@test.local", "password": "secret123"}).status_code == 200
    assert client.post("/login", json={"email": "bob@test.local", "password": "wrong-one"}).status_code == 401
    assert client.post("/signup", json={"name": "b", "email": "bob@test.local", "password": "secret123"}).status_code == 409
    c = client.post("/challenge", headers=a).json()
    r = client.post("/enroll", headers=a, json={"challenge_id": c["id"], "frames": ["%%%"] * 5})
    assert r.json()["code"] == "bad_image"
    c = client.post("/challenge", headers=a).json()
    r = client.post("/enroll", headers=a, json={"challenge_id": c["id"], "frames": [b64(np.zeros((500, 500, 3), np.uint8))] * 5})
    assert r.json()["code"] == "no_face"
