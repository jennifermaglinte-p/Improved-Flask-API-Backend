from flask import Flask, request, jsonify, session, send_from_directory
from flask_mysqldb import MySQL
from flask_cors import CORS
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
import uuid

app = Flask(__name__)
CORS(app, supports_credentials=True)

# =========================
# BASIC APP CONFIG
# =========================
app.secret_key = 'mysecretkey123'

# =========================
# DATABASE CONFIG
# =========================
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = ''
app.config['MYSQL_DB'] = 'dictionary_system'
app.config['MYSQL_PORT'] = 3306

# =========================
# UPLOAD FOLDERS
# =========================
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
PROFILE_FOLDER = os.path.join(UPLOAD_FOLDER, 'profile_pics')
WORD_FOLDER = os.path.join(UPLOAD_FOLDER, 'word_images')

os.makedirs(PROFILE_FOLDER, exist_ok=True)
os.makedirs(WORD_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# =========================
# MAIL CONFIG
# =========================
# If you don't want real email yet, leave these as is.
# The verification/reset links will still show in Postman response.

app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = ''   # example: yourgmail@gmail.com
app.config['MAIL_PASSWORD'] = ''   # Gmail App Password
app.config['MAIL_DEFAULT_SENDER'] = ''  # same Gmail

mail = Mail(app)
mysql = MySQL(app)

# =========================
# HELPER FUNCTIONS
# =========================
def allowed_file(filename):
    allowed_extensions = {'png', 'jpg', 'jpeg', 'gif'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_extensions


def save_uploaded_file(file, folder):
    if file and file.filename != '' and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        filepath = os.path.join(folder, unique_filename)
        file.save(filepath)
        return unique_filename
    return None


def send_email_if_configured(subject, recipient, body):
    """
    Sends email only if MAIL_USERNAME and MAIL_PASSWORD are filled.
    Otherwise, it safely skips real sending.
    """
    if app.config['MAIL_USERNAME'] and app.config['MAIL_PASSWORD'] and app.config['MAIL_DEFAULT_SENDER']:
        try:
            msg = Message(subject, recipients=[recipient])
            msg.body = body
            mail.send(msg)
            return True
        except Exception as e:
            print("Email sending failed:", e)
            return False
    return False


# =========================
# HOME TEST
# =========================
@app.route('/')
def home():
    return jsonify({"message": "Dictionary Backend API is running"})


# =========================
# SERVE IMAGES
# =========================
@app.route('/uploads/profile_pics/<filename>')
def get_profile_pic(filename):
    return send_from_directory(PROFILE_FOLDER, filename)


@app.route('/uploads/word_images/<filename>')
def get_word_image(filename):
    return send_from_directory(WORD_FOLDER, filename)


# =========================
# REGISTER
# =========================
@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()

    if not data:
        return jsonify({"message": "No JSON data received"}), 400

    username = data.get('username')
    email = data.get('email')
    password = data.get('password')

    if not username or not email or not password:
        return jsonify({"message": "Username, email, and password are required"}), 400

    hashed_password = generate_password_hash(password)
    verify_token = str(uuid.uuid4())

    cur = mysql.connection.cursor()

    # Check if email already exists
    cur.execute("SELECT id FROM users WHERE email = %s", (email,))
    existing_email = cur.fetchone()

    if existing_email:
        cur.close()
        return jsonify({"message": "Email already exists"}), 400

    # Check if username already exists
    cur.execute("SELECT id FROM users WHERE username = %s", (username,))
    existing_username = cur.fetchone()

    if existing_username:
        cur.close()
        return jsonify({"message": "Username already exists"}), 400

    cur.execute("""
        INSERT INTO users (username, email, password, verify_token, is_verified)
        VALUES (%s, %s, %s, %s, %s)
    """, (username, email, hashed_password, verify_token, 0))
    mysql.connection.commit()
    cur.close()

    verify_link = f"http://localhost:5100/api/verify/{verify_token}"

    email_body = f"""
Hello {username},

Please verify your account by clicking this link:

{verify_link}

Thank you.
"""

    email_sent = send_email_if_configured(
        subject="Verify Your Dictionary Account",
        recipient=email,
        body=email_body
    )

    return jsonify({
        "message": "Registered successfully. Please verify your email.",
        "verify_link": verify_link,
        "email_sent": email_sent
    }), 201


# =========================
# VERIFY EMAIL
# =========================
@app.route('/api/verify/<token>', methods=['GET'])
def verify_email(token):
    cur = mysql.connection.cursor()
    cur.execute("SELECT id FROM users WHERE verify_token = %s", (token,))
    user = cur.fetchone()

    if not user:
        cur.close()
        return jsonify({"message": "Invalid or expired verification token"}), 400

    cur.execute("""
        UPDATE users
        SET is_verified = 1, verify_token = NULL
        WHERE verify_token = %s
    """, (token,))
    mysql.connection.commit()
    cur.close()

    return jsonify({"message": "Email verified successfully"}), 200


# =========================
# LOGIN
# =========================
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()

    if not data:
        return jsonify({"message": "No JSON data received"}), 400

    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({"message": "Email and password are required"}), 400

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT id, username, email, password, is_verified, profile_pic
        FROM users
        WHERE email = %s
    """, (email,))
    user = cur.fetchone()
    cur.close()

    if not user:
        return jsonify({"message": "Invalid email or password"}), 401

    user_id, username, user_email, db_password, is_verified, profile_pic = user

    if not check_password_hash(db_password, password):
        return jsonify({"message": "Invalid email or password"}), 401

    if is_verified == 0:
        return jsonify({"message": "Please verify your email first"}), 403

    session['user_id'] = user_id
    session['username'] = username
    session['email'] = user_email

    return jsonify({
        "message": "Login successful",
        "user": {
            "id": user_id,
            "username": username,
            "email": user_email,
            "profile_pic": profile_pic
        }
    }), 200


# =========================
# LOGOUT
# =========================
@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({"message": "Logout successful"}), 200


# =========================
# FORGOT PASSWORD
# =========================
@app.route('/api/forgot-password', methods=['POST'])
def forgot_password():
    data = request.get_json()

    if not data:
        return jsonify({"message": "No JSON data received"}), 400

    email = data.get('email')

    if not email:
        return jsonify({"message": "Email is required"}), 400

    cur = mysql.connection.cursor()
    cur.execute("SELECT id, username FROM users WHERE email = %s", (email,))
    user = cur.fetchone()

    if not user:
        cur.close()
        return jsonify({"message": "Email not found"}), 404

    user_id, username = user
    reset_token = str(uuid.uuid4())

    cur.execute("UPDATE users SET reset_token = %s WHERE id = %s", (reset_token, user_id))
    mysql.connection.commit()
    cur.close()

    reset_link = f"http://localhost:5500/reset-password.html?token={reset_token}"

    email_body = f"""
Hello {username},

Click this link to reset your password:

{reset_link}

If you did not request this, ignore this email.
"""

    email_sent = send_email_if_configured(
        subject="Reset Your Password",
        recipient=email,
        body=email_body
    )

    return jsonify({
        "message": "Password reset link generated",
        "reset_link": reset_link,
        "email_sent": email_sent
    }), 200


# =========================
# RESET PASSWORD
# =========================
@app.route('/api/reset-password/<token>', methods=['POST'])
def reset_password(token):
    data = request.get_json()

    if not data:
        return jsonify({"message": "No JSON data received"}), 400

    new_password = data.get('password')

    if not new_password:
        return jsonify({"message": "New password is required"}), 400

    hashed_password = generate_password_hash(new_password)

    cur = mysql.connection.cursor()
    cur.execute("SELECT id FROM users WHERE reset_token = %s", (token,))
    user = cur.fetchone()

    if not user:
        cur.close()
        return jsonify({"message": "Invalid or expired reset token"}), 400

    cur.execute("""
        UPDATE users
        SET password = %s, reset_token = NULL
        WHERE reset_token = %s
    """, (hashed_password, token))
    mysql.connection.commit()
    cur.close()

    return jsonify({"message": "Password reset successful"}), 200


# =========================
# GET PROFILE
# =========================
@app.route('/api/profile', methods=['GET'])
def get_profile():
    user_id = session.get('user_id')

    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT id, username, email, profile_pic, is_verified, created_at
        FROM users
        WHERE id = %s
    """, (user_id,))
    user = cur.fetchone()
    cur.close()

    if not user:
        return jsonify({"message": "User not found"}), 404

    return jsonify({
        "id": user[0],
        "username": user[1],
        "email": user[2],
        "profile_pic": user[3],
        "is_verified": user[4],
        "created_at": str(user[5])
    }), 200


# =========================
# UPDATE PROFILE
# =========================
@app.route('/api/profile', methods=['PUT'])
def update_profile():
    user_id = session.get('user_id')

    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    username = request.form.get('username')
    email = request.form.get('email')
    profile_pic = request.files.get('profile_pic')

    cur = mysql.connection.cursor()

    # Get current profile picture
    cur.execute("SELECT profile_pic FROM users WHERE id = %s", (user_id,))
    current_user = cur.fetchone()
    current_profile_pic = current_user[0] if current_user else None

    new_profile_pic = current_profile_pic

    if profile_pic:
        uploaded_filename = save_uploaded_file(profile_pic, PROFILE_FOLDER)
        if uploaded_filename:
            new_profile_pic = uploaded_filename

    cur.execute("""
        UPDATE users
        SET username = %s, email = %s, profile_pic = %s
        WHERE id = %s
    """, (username, email, new_profile_pic, user_id))
    mysql.connection.commit()
    cur.close()

    return jsonify({
        "message": "Profile updated successfully",
        "profile_pic": new_profile_pic
    }), 200


# =========================
# CREATE WORD (WITH IMAGE)
# =========================
@app.route('/api/words', methods=['POST'])
def add_word():
    user_id = session.get('user_id')

    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    word = request.form.get('word')
    meaning = request.form.get('meaning')
    image = request.files.get('image')

    if not word or not meaning:
        return jsonify({"message": "Word and meaning are required"}), 400

    image_filename = None
    if image:
        image_filename = save_uploaded_file(image, WORD_FOLDER)

    cur = mysql.connection.cursor()
    cur.execute("""
        INSERT INTO words (word, meaning, image, user_id)
        VALUES (%s, %s, %s, %s)
    """, (word, meaning, image_filename, user_id))
    mysql.connection.commit()
    cur.close()

    return jsonify({
        "message": "Word added successfully",
        "image": image_filename
    }), 201


# =========================
# GET ALL WORDS
# =========================
@app.route('/api/words', methods=['GET'])
def get_words():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT w.id, w.word, w.meaning, w.image, w.user_id, u.username
        FROM words w
        LEFT JOIN users u ON w.user_id = u.id
        ORDER BY w.id DESC
    """)
    rows = cur.fetchall()
    cur.close()

    words = []
    for row in rows:
        words.append({
            "id": row[0],
            "word": row[1],
            "meaning": row[2],
            "image": row[3],
            "user_id": row[4],
            "created_by": row[5]
        })

    return jsonify(words), 200


# =========================
# GET ONE WORD
# =========================
@app.route('/api/words/<int:id>', methods=['GET'])
def get_word(id):
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT w.id, w.word, w.meaning, w.image, w.user_id, u.username
        FROM words w
        LEFT JOIN users u ON w.user_id = u.id
        WHERE w.id = %s
    """, (id,))
    row = cur.fetchone()
    cur.close()

    if not row:
        return jsonify({"message": "Word not found"}), 404

    return jsonify({
        "id": row[0],
        "word": row[1],
        "meaning": row[2],
        "image": row[3],
        "user_id": row[4],
        "created_by": row[5]
    }), 200


# =========================
# UPDATE WORD
# =========================
@app.route('/api/words/<int:id>', methods=['PUT'])
def update_word(id):
    user_id = session.get('user_id')

    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    word = request.form.get('word')
    meaning = request.form.get('meaning')
    image = request.files.get('image')

    if not word or not meaning:
        return jsonify({"message": "Word and meaning are required"}), 400

    cur = mysql.connection.cursor()

    # Check current word
    cur.execute("SELECT image FROM words WHERE id = %s", (id,))
    existing = cur.fetchone()

    if not existing:
        cur.close()
        return jsonify({"message": "Word not found"}), 404

    current_image = existing[0]
    new_image = current_image

    if image:
        uploaded_filename = save_uploaded_file(image, WORD_FOLDER)
        if uploaded_filename:
            new_image = uploaded_filename

    cur.execute("""
        UPDATE words
        SET word = %s, meaning = %s, image = %s
        WHERE id = %s
    """, (word, meaning, new_image, id))
    mysql.connection.commit()
    cur.close()

    return jsonify({
        "message": "Word updated successfully",
        "image": new_image
    }), 200


# =========================
# DELETE WORD
# =========================
@app.route('/api/words/<int:id>', methods=['DELETE'])
def delete_word(id):
    user_id = session.get('user_id')

    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    cur = mysql.connection.cursor()
    cur.execute("SELECT id FROM words WHERE id = %s", (id,))
    word = cur.fetchone()

    if not word:
        cur.close()
        return jsonify({"message": "Word not found"}), 404

    cur.execute("DELETE FROM words WHERE id = %s", (id,))
    mysql.connection.commit()
    cur.close()

    return jsonify({"message": "Word deleted successfully"}), 200


# =========================
# RUN APP
# =========================
if __name__ == '__main__':
    app.run(debug=True, port=5100)