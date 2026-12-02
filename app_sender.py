from flask import Flask, render_template, request, redirect, url_for
import requests
import time
import hashlib
import re
import base64
import random
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes

app = Flask(__name__)

RECEIVER_URL = "http://127.0.0.1:5001/receive"

# ================= REGEX =================
email_pattern = re.compile(r"\S+@\S+\.\S+")
number_pattern = re.compile(r"\b\d{8,15}\b")

# ================= SENSITIVE =================
def is_sensitive(text):
    text_lower = text.lower()
    keywords = ["password", "otp", "pin", "bank", "account", "secret"]

    if any(k in text_lower for k in keywords):
        return True

    if email_pattern.search(text):
        return True

    if number_pattern.search(text):
        return True

    return False


# ================= FIXED ADAPTIVE LOGIC =================
def choose_algorithm(text):

    # 🔥 PRIORITY 1 → SENSITIVE
    if is_sensitive(text):
        return "AES", True

    # 🔥 PRIORITY 2 → SHORT
    if len(text) <= 50:
        return "XOR", False

    # 🔥 LONG
    return "AES", False


# ================= CHAOTIC KEY =================
def logistic_key(seed_text, salt, length=16):
    combined = seed_text + salt
    h = hashlib.sha256(combined.encode()).hexdigest()
    seed_int = int(h[:8], 16)

    x = (seed_int % 1000) / 1000
    r = 3.99

    seq = []
    for _ in range(length * 2):
        x = r * x * (1 - x)
        seq.append(x)

    return bytes([int(s * 255) % 256 for s in seq[:length]])


# ================= XOR =================
def xor_encrypt(text):
    key = random.randint(1, 255)
    encrypted_bytes = bytes([ord(ch) ^ key for ch in text])
    encoded = base64.b64encode(encrypted_bytes).decode()
    return encoded, str(key)


# ================= AES =================
def aes_encrypt(text, use_chaotic):
    salt = ""

    if use_chaotic:
        salt = str(time.time())
        key = logistic_key(text, salt, 16)
    else:
        key = get_random_bytes(16)

    cipher = AES.new(key, AES.MODE_EAX)
    ciphertext, tag = cipher.encrypt_and_digest(text.encode())

    packed = cipher.nonce + ciphertext + tag

    return (
        base64.b64encode(packed).decode(),
        base64.b64encode(key).decode(),
        salt
    )


# ================= ROUTE =================
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":

        message = request.form.get("message", "").strip()
        algorithm = request.form.get("algorithm")
        file = request.files.get("file")

        file_data = ""
        file_name = ""

        # 🔥 FILE HANDLE
        if file and file.filename != "":
            file_name = file.filename
            file_bytes = file.read()
            file_data = base64.b64encode(file_bytes).decode()

        # 👉 DATA SELECT
        data_to_encrypt = file_data if file_data else message

        use_chaotic = False
        aes_key = ""
        xor_key = ""
        salt = ""

        # ===== ADAPTIVE =====
        if algorithm == "Adaptive":
            chosen_algo, use_chaotic = choose_algorithm(message)

            if chosen_algo == "AES" and use_chaotic:
                algo_used = "Adaptive AES"
            else:
                algo_used = f"Adaptive {chosen_algo}"

        else:
            chosen_algo = algorithm
            algo_used = algorithm

        # 🔥 FILE হলে AES force
        if file_data:
            chosen_algo = "AES"
            use_chaotic = True
            algo_used = "File AES + Chaotic"

        start = time.perf_counter()

        if chosen_algo == "XOR":
            encrypted_text, xor_key = xor_encrypt(data_to_encrypt)

        elif chosen_algo == "AES":
            encrypted_text, aes_key, salt = aes_encrypt(data_to_encrypt, use_chaotic)

        else:
            encrypted_text = data_to_encrypt

        end = time.perf_counter()
        avg_time = round(end - start, 6)

        # 🔐 HASH (Integrity)
        hash_val = hashlib.sha256(data_to_encrypt.encode()).hexdigest()

        payload = {
            "encrypted_text": encrypted_text,
            "algorithm": algo_used,
            "time": avg_time,
            "seed": message,
            "chaotic": use_chaotic,
            "key": aes_key,
            "xor_key": xor_key,
            "salt": salt,
            "hash": hash_val,
            "file_name": file_name,
            "is_file": bool(file_data)
        }

        try:
            requests.post(RECEIVER_URL, json=payload, timeout=5)
        except Exception as e:
            print("Receiver error:", e)

        return redirect(url_for("index"))

    return render_template("index.html")


# ================= RUN =================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002, debug=True)