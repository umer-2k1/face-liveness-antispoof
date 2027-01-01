"""Face matching, passive anti-spoof and the active challenge check. No web or DB code."""
import base64
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
import onnxruntime as ort
from insightface.app import FaceAnalysis

MODELS = Path(__file__).parent / "models"

# Tune these after a test on the real phone. Every response returns the measured values.
MATCH_MIN = 0.50  # cosine similarity, frontal frames
MATCH_MIN_TURNED = 0.25  # cosine similarity, frames with the head turned
REAL_MIN = 0.70  # mean "real person" probability, frontal frames
FRONTAL_YAW = 15  # degrees
TURN_YAW = 20  # degrees
BLINK_RATIO = 0.65  # closed eye opening / open eye opening
MIN_FACE_PX = 110

ACTIONS = {
    "blink": "Close your eyes and hold",
    "turn_left": "Turn your head to YOUR LEFT and hold",
    "turn_right": "Turn your head to YOUR RIGHT and hold",
}


class Rejected(Exception):
    def __init__(self, code: str, message: str, metrics: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.metrics = code, message, metrics or {}


_analyzer = FaceAnalysis(
    name=str(MODELS / "buffalo_l"),
    allowed_modules=["detection", "recognition", "landmark_2d_106", "landmark_3d_68"],
    providers=["CPUExecutionProvider"],
)
_analyzer.prepare(ctx_id=-1, det_size=(640, 640))
# (session, crop scale) pairs, as in the Silent-Face-Anti-Spoofing repo
_pad = [
    (ort.InferenceSession(str(MODELS / f), providers=["CPUExecutionProvider"]), scale)
    for f, scale in (("MiniFASNetV2.onnx", 2.7), ("MiniFASNetV1SE.onnx", 4.0))
]
_lock = Lock()  # shortcut: one check at a time, use a worker pool when many phones check in together


def decode(b64: str) -> np.ndarray:
    try:
        raw = base64.b64decode(b64.split(",")[-1], validate=True)
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    except (ValueError, cv2.error):
        img = None
    if img is None:
        raise Rejected("bad_image", "A photo could not be read. Try again.")
    scale = 1280 / max(img.shape[:2])
    return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else img


def real_probability(img: np.ndarray, bbox) -> float:
    """Mean probability of class 1 ("real") over both MiniFASNet models."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = bbox
    bw, bh, cx, cy = x2 - x1, y2 - y1, (x1 + x2) / 2, (y1 + y2) / 2
    probs = []
    for session, want in _pad:
        s = min((h - 1) / bh, (w - 1) / bw, want)
        nw, nh = bw * s, bh * s
        # Shift the crop back inside the image, as upstream does, so the face is not stretched.
        left = int(np.clip(cx - nw / 2, 0, w - 1 - nw))
        top = int(np.clip(cy - nh / 2, 0, h - 1 - nh))
        crop = cv2.resize(img[top : int(top + nh) + 1, left : int(left + nw) + 1], (80, 80))
        # The models expect BGR, 0-255, not normalised.
        x = crop.astype(np.float32).transpose(2, 0, 1)[None]
        logits = session.run(None, {session.get_inputs()[0].name: x})[0][0]
        e = np.exp(logits - logits.max())
        probs.append(e[1] / e.sum())
    return float(np.mean(probs))


def eye_opening(lmk: np.ndarray) -> float:
    """Eye height / eye width from the 106 landmarks, mean of both eyes, tolerant of head roll."""
    a, b = lmk[33:43], lmk[87:97]
    axis = b.mean(0) - a.mean(0)
    axis /= np.linalg.norm(axis)
    normal = np.array([-axis[1], axis[0]])
    return float(np.mean([np.ptp(e @ normal) / np.ptp(e @ axis) for e in (a, b)]))


def measure(img: np.ndarray) -> dict:
    with _lock:
        faces = _analyzer.get(img)
        if not faces:
            raise Rejected("no_face", "No face found in a photo. Keep your face in the oval.")
        faces.sort(key=lambda f: f.bbox[2] - f.bbox[0], reverse=True)
        face = faces[0]
        width = face.bbox[2] - face.bbox[0]
        if len(faces) > 1 and faces[1].bbox[2] - faces[1].bbox[0] > 0.4 * width:
            raise Rejected("many_faces", "More than one face found. Only one person can be in the photo.")
        if width < MIN_FACE_PX:
            raise Rejected("face_small", "Your face is too far away. Move closer.")
        return {
            "yaw": float(face.pose[1]),
            "eyes": eye_opening(face.landmark_2d_106),
            "real": real_probability(img, face.bbox),
            "embedding": face.normed_embedding,
        }


def check_live(frames: list[dict], action: str) -> tuple[list[dict], dict]:
    """Return (frontal frames, metrics), or raise Rejected when the burst is not a live person."""
    frontal = [f for f in frames if abs(f["yaw"]) < FRONTAL_YAW]
    eyes = [f["eyes"] for f in frontal]
    yaws = [f["yaw"] for f in frames]
    metrics = {
        "action": action,
        "real_score": round(float(np.mean([f["real"] for f in frontal])), 3) if frontal else None,
        "yaw_min": round(min(yaws), 1),
        "yaw_max": round(max(yaws), 1),
        "eye_ratio": round(min(eyes) / float(np.percentile(eyes, 75)), 3) if eyes else None,
    }
    if len(frontal) < 2:
        raise Rejected("not_frontal", "Look straight at the phone at the start and at the end.", metrics)
    if metrics["real_score"] < REAL_MIN:
        raise Rejected("spoof", "Spoof detected. This looks like a photo or a screen.", metrics)
    done = {
        "blink": metrics["eye_ratio"] <= BLINK_RATIO,
        # Photos are not mirrored, so a turn to the person's left gives a negative yaw.
        "turn_left": min(yaws) <= -TURN_YAW,
        "turn_right": max(yaws) >= TURN_YAW,
    }[action]
    if not done:
        raise Rejected("challenge_failed", f"Liveness failed. The app did not see this action: {ACTIONS[action]}.", metrics)
    return frontal, metrics


def check_same_person(frames: list[dict], reference: np.ndarray, metrics: dict) -> None:
    """Every frame must match, so nobody can swap faces in the middle of the burst."""
    sims = [(float(f["embedding"] @ reference), abs(f["yaw"]) < FRONTAL_YAW) for f in frames]
    metrics["match_score"] = round(min(s for s, front in sims if front), 3)
    if any(s < (MATCH_MIN if front else MATCH_MIN_TURNED) for s, front in sims):
        raise Rejected("face_mismatch", "Face does not match this employee.", metrics)


def average_embedding(frames: list[dict]) -> np.ndarray:
    mean = np.mean([f["embedding"] for f in frames], axis=0)
    return (mean / np.linalg.norm(mean)).astype(np.float32)
