# Attendance POC

Local test of face check-in with anti-spoof. This is a throwaway test. It is not for production.

The model files are not in this repository. Run `server/get_models.sh` one time to download them.

**License note:** the InsightFace `buffalo_l` models are licensed for non-commercial research only.
A commercial or government deployment needs a license from InsightFace, or a different model. The
application code in this repository is separate from the model license.

- `server/`: FastAPI, InsightFace (face match), MiniFASNet (passive anti-spoof), SQLite.
- `app/`: Expo SDK 58. Runs in Expo Go. The phone only takes photos. The server does all checks.

## Before you start

1. Install **Expo Go** from the Google Play Store. You need version 58.
2. Connect the phone and the Mac to the same Wi-Fi.

The Mac already has Python 3.12, Node 22, pnpm, the packages and the models.

## Run

Terminal 1, the server:

```bash
cd ~/Developer/attendance-poc/server && .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Terminal 2, the app:

```bash
cd ~/Developer/attendance-poc/app && pnpm exec expo start --lan
```

Open Expo Go, tap **Scan QR code**, and scan the code in Terminal 2.

## Server address

The app finds the Mac address automatically. You can change it at the bottom of the login screen.
To find the address yourself:

```bash
ipconfig getifaddr en0
```

Then type `http://<address>:8000`. To check the connection, open `http://<address>:8000/health` in the
phone browser. It must show `{"ok":true}`.

## Test

Use good light. Hold the phone at eye level. The phone vibrates at each new step.
The phone also vibrates when you can open your eyes again.

| # | Do this | Correct result |
|---|---|---|
| 1 | Create an account. Tap **Register face**. Follow the prompts. | PASS |
| 2 | Tap **Check in**, then **Check out**. | PASS, PASS |
| 3 | Check in with your passport photo in front of the camera. | SPOOF DETECTED or FAIL |
| 4 | Check in with your photo on a laptop or a second phone. | SPOOF DETECTED or FAIL |
| 5 | Check in with a **video** of you on a second screen, with the same action as the prompt. | SPOOF DETECTED |
| 6 | Ask another person to check in on your account. | FAIL, face does not match |

For tests 3 to 5, tap **Use back camera** and point the phone at the photo or screen. This is easier.
Test with the front camera too, because real check-ins use it.

Do tests 3 to 5 five times or more each. Test 5 is the hardest attack, because a video can do the action.
Only the passive check can stop it.

## Result values

| Value | Meaning | Limit in `server/face.py` |
|---|---|---|
| `real_score` | 1 is a real person, 0 is a photo or screen | `REAL_MIN` 0.70 |
| `match_score` | How much the face is like the registered face | `MATCH_MIN` 0.50 |
| `eye_ratio` | Closed eyes compared with open eyes | `BLINK_RATIO` 0.65 |
| `yaw_min`, `yaw_max` | Head turn in degrees. One of them must be 20 or more from zero for a turn. | `TURN_YAW` 20 |

The limits come from sample clips, not from your phone. If you fail as a real person, read the values,
then change the limit. Restart the server after a change.

## Register a face again

A face can be registered one time only. If not, a friend could replace it. This command clears one face:

```bash
sqlite3 ~/Developer/attendance-poc/server/attendance.db "UPDATE employees SET embedding = NULL WHERE email = 'you@example.com'"
```

## Tests

```bash
cd ~/Developer/attendance-poc/server && .venv/bin/python -m pytest -q
```

## Setup on a different computer

```bash
cd server && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt && ./get_models.sh
```

```bash
cd app && pnpm install
```

## Limits

- **License:** the InsightFace code is MIT, but the `buffalo_l` models are for non-commercial research only.
  A real attendance system needs a license from InsightFace, or a different model.
- A normal phone camera cannot measure depth. A good video on a good screen can sometimes pass.
- Anyone on the Wi-Fi can reach the server. The connection is HTTP, not HTTPS.
- The server checks one burst at a time. One check takes some seconds on this Mac.
- The MiniFASNet files are ONNX copies of the Silent-Face weights, from `yakhyo/face-anti-spoofing`.

## License

The code in this repository is a proof of concept with no warranty.
The models it downloads have their own licenses:

- InsightFace `buffalo_l` (ArcFace, detection, landmarks): non-commercial research only.
- MiniFASNet anti-spoof (from `yakhyo/face-anti-spoofing`, based on minivision-ai Silent-Face): Apache-2.0.

Check and follow each model's license before any real deployment.
