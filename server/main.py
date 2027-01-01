"""Attendance POC API. Run: .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000"""
import hashlib
import hmac
import os
import random
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

import jwt
import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, StringConstraints

import face
from face import Rejected

HERE = Path(__file__).parent
DB = Path(os.environ.get("ATTENDANCE_DB", HERE / "attendance.db"))
SECRET_FILE = HERE / ".jwt-secret"
if not SECRET_FILE.exists():
    SECRET_FILE.touch(mode=0o600)
    SECRET_FILE.write_text(secrets.token_hex(32))
SECRET = SECRET_FILE.read_text()
CHALLENGE_SECONDS = 60


@contextmanager
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


with db() as con:
    con.executescript("""
    CREATE TABLE IF NOT EXISTS employees (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL, embedding BLOB);
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id),
        kind TEXT NOT NULL CHECK (kind IN ('in', 'out')), at TEXT NOT NULL,
        match_score REAL NOT NULL, real_score REAL NOT NULL);
    """)

app = FastAPI(title="Attendance POC")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Rejected)
def rejected(_: Request, e: Rejected):
    print(f"REJECTED {e.code} {e.metrics}", flush=True)
    return JSONResponse({"code": e.code, "detail": e.message, "metrics": e.metrics}, status_code=422)


def hash_password(password: str, salt: bytes) -> str:
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def current_employee(cred: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]) -> sqlite3.Row:
    try:
        employee_id = int(jwt.decode(cred.credentials, SECRET, algorithms=["HS256"])["sub"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Log in again.")
    with db() as con:
        row = con.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()
    if row is None:
        raise HTTPException(401, "Log in again.")
    return row


Employee = Annotated[sqlite3.Row, Depends(current_employee)]


class Login(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^\S+@\S+$", max_length=200)]
    password: str = Field(min_length=6, max_length=200)


class Signup(Login):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Burst(BaseModel):
    challenge_id: str
    frames: list[Annotated[str, StringConstraints(max_length=6_000_000)]] = Field(min_length=5, max_length=12)


def session(employee_id: int, name: str) -> dict:
    token = jwt.encode({"sub": str(employee_id), "exp": int(time.time()) + 12 * 3600}, SECRET, algorithm="HS256")
    return {"token": token, "name": name}


@app.post("/signup")
def signup(body: Signup):
    with db() as con:
        try:
            cur = con.execute(
                "INSERT INTO employees (name, email, password) VALUES (?, ?, ?)",
                (body.name, body.email, hash_password(body.password, os.urandom(16))),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "This email already has an account.")
    return session(cur.lastrowid, body.name)


@app.post("/login")
def login(body: Login):
    with db() as con:
        row = con.execute("SELECT * FROM employees WHERE email = ?", (body.email,)).fetchone()
    if not row or not hmac.compare_digest(
        row["password"], hash_password(body.password, bytes.fromhex(row["password"].split(":")[0]))
    ):
        raise HTTPException(401, "Wrong email or password.")
    return session(row["id"], row["name"])


def last_log(con: sqlite3.Connection, employee_id: int):
    return con.execute(
        "SELECT kind, at FROM attendance WHERE employee_id = ? ORDER BY id DESC LIMIT 1", (employee_id,)
    ).fetchone()


@app.get("/me")
def me(employee: Employee):
    with db() as con:
        logs = con.execute(
            "SELECT kind, at FROM attendance WHERE employee_id = ? ORDER BY id DESC LIMIT 10", (employee["id"],)
        ).fetchall()
    return {
        "name": employee["name"],
        "enrolled": employee["embedding"] is not None,
        "checked_in": bool(logs) and logs[0]["kind"] == "in",
        "logs": [dict(r) for r in logs],
    }


# shortcut: challenges live in memory, move them to the DB when the API runs more than one process
challenges: dict[str, tuple[int, str, float]] = {}


@app.post("/challenge")
def challenge(employee: Employee):
    now = time.time()
    for key in [k for k, (who, _, until) in list(challenges.items()) if until < now or who == employee["id"]]:
        challenges.pop(key, None)
    key, action = secrets.token_urlsafe(16), random.SystemRandom().choice(list(face.ACTIONS))
    challenges[key] = (employee["id"], action, now + CHALLENGE_SECONDS)
    return {"id": key, "action": action, "instruction": face.ACTIONS[action]}


def verify_burst(employee: sqlite3.Row, burst: Burst):
    """Run liveness on the burst. Each challenge works one time only, so old photos cannot be sent again."""
    who, action, until = challenges.pop(burst.challenge_id, (None, None, 0))
    if who != employee["id"] or until < time.time():
        raise Rejected("challenge_expired", "The time limit ended. Start again.")
    frames = [face.measure(face.decode(f)) for f in burst.frames]
    print("FRAMES " + " ".join(f"{f['yaw']:.0f}/{f['eyes']:.2f}/{f['real']:.2f}" for f in frames), "(yaw/eyes/real)", flush=True)
    frontal, metrics = face.check_live(frames, action)
    return frames, frontal, metrics


@app.post("/enroll")
def enroll(burst: Burst, employee: Employee):
    if employee["embedding"] is not None:
        raise HTTPException(409, "Your face is already registered.")
    frames, frontal, metrics = verify_burst(employee, burst)
    embedding = face.average_embedding(frontal)
    face.check_same_person(frames, embedding, metrics)
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        for row in con.execute("SELECT embedding FROM employees WHERE embedding IS NOT NULL"):
            if float(np.frombuffer(row["embedding"], np.float32) @ embedding) >= face.MATCH_MIN:
                raise Rejected("face_taken", "This face is already registered to another employee.", metrics)
        done = con.execute(
            "UPDATE employees SET embedding = ? WHERE id = ? AND embedding IS NULL",
            (embedding.tobytes(), employee["id"]),
        )
        if done.rowcount == 0:
            raise HTTPException(409, "Your face is already registered.")
    print(f"ENROLLED employee={employee['id']} {metrics}", flush=True)
    return {"message": "Face registered.", "metrics": metrics}


def mark(kind: str, employee: sqlite3.Row, burst: Burst):
    if employee["embedding"] is None:
        raise HTTPException(409, "Register your face first.")
    frames, _, metrics = verify_burst(employee, burst)
    face.check_same_person(frames, np.frombuffer(employee["embedding"], np.float32), metrics)
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        last = last_log(con, employee["id"])
        if (last["kind"] if last else "out") == kind:
            raise HTTPException(409, f"You are already checked {kind}.")
        con.execute(
            "INSERT INTO attendance (employee_id, kind, at, match_score, real_score) VALUES (?, ?, ?, ?, ?)",
            (employee["id"], kind, at, metrics["match_score"], metrics["real_score"]),
        )
    print(f"CHECKED {kind} employee={employee['id']} {metrics}", flush=True)
    return {"message": f"Checked {kind}.", "at": at, "metrics": metrics}


@app.post("/check-in")
def check_in(burst: Burst, employee: Employee):
    return mark("in", employee, burst)


@app.post("/check-out")
def check_out(burst: Burst, employee: Employee):
    return mark("out", employee, burst)


@app.get("/health")
def health():
    return {"ok": True}
