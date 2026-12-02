from flask import Flask, render_template, request, jsonify, redirect, send_file
from datetime import datetime
import re
import base64
import hashlib
from Crypto.Cipher import AES

# ================= FIREBASE IMPORT =================
import firebase_admin
from firebase_admin import credentials, firestore

app = Flask(__name__)

# ================= FIREBASE SETUP =================
cred = credentials.Certificate(r"C:\Users\R.J COMPUTER\Desktop\DNSproject\Recevier\firebase-key.json")  # এখানে তোমার JSON file name দাও
firebase_admin.initialize_app(cred)
db = firestore.client()

latest_data = {}
history = []

# ================= REGEX =================
email_pattern = re.compile(r"\S+@\S+\.\S+")
number_pattern = re.compile(r"\b\d{8,15}\b")

# ================= TYPE =================
def detect_type(text):
    if not text:
        return "Unknown"

    text_lower = text.lower()

    if any(k in text_lower for k in ["password","otp","pin","bank","account","secret"]):
        return "Sensitive 🔐"

    if email_pattern.search(text) or number_pattern.search(text):
        return "Sensitive 🔐"

    if len(text) > 50:
        return "Complex 🔥"

    return "Simple ⚡"

# ================= XOR =================
def xor_decrypt(text, key):
    try:
        if not key:
            return "[Missing XOR Key]"

        key = int(key)
        decoded = base64.b64decode(text)
        return ''.join(chr(b ^ key) for b in decoded)

    except:
        return "[XOR Error]"

# ================= AES =================
def aes_decrypt(encrypted_text, key):
    try:
        if not key:
            return "[Missing Key]"

        raw = base64.b64decode(encrypted_text)

        nonce = raw[:16]
        tag = raw[-16:]
        ciphertext = raw[16:-16]

        key = base64.b64decode(key)

        cipher = AES.new(key, AES.MODE_EAX, nonce=nonce)
        decrypted = cipher.decrypt_and_verify(ciphertext, tag)

        return decrypted.decode()

    except:
        return "[Tampered or Invalid Data]"

# ================= HOME =================
@app.route("/")
def index():
    return render_template("index.html", data=latest_data, history=history)

# ================= DOWNLOAD =================
@app.route("/download/<filename>")
def download_file(filename):
    try:
        return send_file(filename, as_attachment=True)
    except:
        return "File not found"

# ================= RECEIVE =================
@app.route("/receive", methods=["POST"])
def receive():
    global latest_data, history

    data = request.json

    encrypted_text = data.get("encrypted_text", "")
    algorithm = data.get("algorithm", "")
    key = data.get("key", "")
    xor_key = data.get("xor_key", "")
    chaotic = data.get("chaotic", False)
    file_name = data.get("file_name", "")
    is_file = data.get("is_file", False)
    received_hash = data.get("hash", "")

    # ===== TIME =====
    try:
        t = float(data.get("time", 0))
        time_taken = f"{t:.6f}"
    except:
        time_taken = "0.000000"
        t = 0

    # ===== DECRYPT =====
    if "XOR" in algorithm:
        plain = xor_decrypt(encrypted_text, xor_key)
    elif "AES" in algorithm:
        plain = aes_decrypt(encrypted_text, key)
    else:
        plain = encrypted_text

    # ===== INTEGRITY =====
    tampered = False
    if received_hash:
        new_hash = hashlib.sha256(plain.encode()).hexdigest()
        if new_hash != received_hash:
            plain = "⚠️ DATA TAMPERED"
            tampered = True

    if tampered:
        integrity = "❌ Integrity Compromised"
    else:
        integrity = "✔ Integrity Verified"

    # ===== FILE HANDLE =====
    file_path = ""
    if is_file and not tampered:
        try:
            file_bytes = base64.b64decode(plain.encode())
            file_path = "received_" + file_name

            with open(file_path, "wb") as f:
                f.write(file_bytes)

            plain = f"[FILE SAVED: {file_path}]"
        except:
            plain = "[File Error]"

    # ===== TYPE =====
    data_type = detect_type(plain)

    # ===== SECURITY =====
    if "Adaptive" in algorithm and "AES" in algorithm and chaotic:
        sec = "Very High 🔥"
    elif "Adaptive" in algorithm and "AES" in algorithm:
        sec = "High 🔐"
    elif "Adaptive" in algorithm and "XOR" in algorithm:
        sec = "Medium ⚠️"
    elif "AES" in algorithm:
        sec = "High 🔐"
    elif "XOR" in algorithm:
        sec = "Low ❌"
    else:
        sec = "Unknown"

    # ===== EFFICIENCY =====
    speed = 100 if t == 0 else min(100, 1/t)
    sec_score = 3 if "AES" in algorithm else 2 if "XOR" in algorithm else 1
    eff = round(speed*0.4 + sec_score*0.6, 2)

    bar = max(5, min(100, int(speed)))

    size = "Small" if len(plain) < 50 else "Medium" if len(plain) <= 100 else "Large"

    # ===== REASON =====
    if "Adaptive" in algorithm:
        if "AES" in algorithm and chaotic:
            reason = "Sensitive → AES + Chaotic"
        elif "AES" in algorithm:
            reason = "Long → AES"
        else:
            reason = "Short → XOR"
    else:
        reason = "Manual selection"

    # ===== STORAGE =====
    space_kb = round(len(encrypted_text.encode()) / 1024, 4)

    # ===== SAVE LATEST DATA =====
    latest_data = {
        "encrypted_text": encrypted_text,
        "plain_text": plain,
        "algorithm": algorithm,
        "time": datetime.now().strftime("%H:%M:%S"),
        "time_taken": time_taken,
        "security": sec,
        "efficiency": eff,
        "size": size,
        "reason": reason,
        "type": data_type,
        "bar_width": bar,
        "file": file_path,
        "is_file": is_file,
        "space": f"{space_kb} KB",
        "space_label": "O(n)",
        "chaotic": chaotic,
        "tampered": tampered,
        "integrity": integrity
    }

    # ================= SAVE TO FIREBASE =================
    try:
        firebase_data = latest_data.copy()
        firebase_data["created_at"] = firestore.SERVER_TIMESTAMP

        db.collection("received_encrypted_data").add(firebase_data)
        print("Data saved to Firebase")
    except Exception as e:
        print("Firebase error:", e)

    history.insert(0, latest_data)
    history[:] = history[:5]

    return jsonify({"status": "ok"})

# ================= CLEAR =================
@app.route("/clear_history", methods=["POST"])
def clear_history():
    history.clear()
    return redirect("/")

# ================= RUN =================
if __name__ == "__main__":
    app.run(port=5001, debug=True)