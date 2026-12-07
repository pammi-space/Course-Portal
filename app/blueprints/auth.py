# from flask import Blueprint, request, jsonify
# from flask_login import login_user, logout_user, current_user
# from app.extensions import bcrypt
# from app.models import Student

# auth_bp = Blueprint("auth", __name__)


# @auth_bp.route("/session", methods=["GET"])
# def get_session():
#     if not current_user.is_authenticated:
#         # Auto-login demo student on first visit for frictionless testing
#         student = Student.query.filter_by(roll_number="24F2001842").first()
#         if student:
#             login_user(student, remember=True)

#     if current_user.is_authenticated:
#         return jsonify({
#             "authenticated": True,
#             "student": {
#                 "id": current_user.id,
#                 "roll_number": current_user.roll_number,
#                 "name": current_user.name,
#                 "email": current_user.email,
#             },
#         }), 200

#     return jsonify({"authenticated": False}), 401


# @auth_bp.route("/login", methods=["POST"])
# def login():
#     data = request.get_json(silent=True) or {}
#     email = data.get("email", "").strip()
#     password = data.get("password", "")

#     student = Student.query.filter_by(email=email).first()
#     if not student or not bcrypt.check_password_hash(student.password_hash, password):
#         return jsonify({"error": "Invalid credentials"}), 401

#     login_user(student, remember=True)
#     return jsonify({
#         "status": "logged_in",
#         "student": {
#             "id": student.id,
#             "roll_number": student.roll_number,
#             "name": student.name,
#             "email": student.email,
#         },
#     }), 200


# @auth_bp.route("/logout", methods=["POST"])
# def logout():
#     logout_user()
#     return jsonify({"status": "logged_out"}), 200

import uuid
from flask import Blueprint, request, jsonify
from flask_login import login_user, logout_user, current_user
from app.extensions import db, bcrypt
from app.models import Student

auth_bp = Blueprint("auth", __name__)


def _serialize_student(student: Student) -> dict:
    return {
        "id": student.id,
        "roll_number": student.roll_number,
        "name": student.name,
        "email": student.email,
    }


@auth_bp.route("/session", methods=["GET"])
def get_session():
    if current_user.is_authenticated:
        return jsonify({
            "authenticated": True,
            "student": _serialize_student(current_user),
        }), 200

    return jsonify({"authenticated": False, "student": None}), 200


@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required."}), 400

    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters long."}), 400

    existing = Student.query.filter_by(email=email).first()
    if existing:
        return jsonify({"error": "An account with this email already exists. Please log in."}), 409

    # Generate unique roll number for each new student
    while True:
        roll_no = f"24F2{uuid.uuid4().int % 1000000:06d}"
        if not Student.query.filter_by(roll_number=roll_no).first():
            break

    new_student = Student(
        roll_number=roll_no,
        name=name,
        email=email,
        password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
        operational_state=Student.default_state(),
        state_version=1,
        last_active_device=request.headers.get("X-Device-ID", "Web-Register"),
    )

    db.session.add(new_student)
    db.session.commit()

    login_user(new_student, remember=True)

    return jsonify({
        "status": "registered",
        "authenticated": True,
        "student": _serialize_student(new_student),
    }), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    student = Student.query.filter_by(email=email).first()
    if not student or not bcrypt.check_password_hash(student.password_hash, password):
        return jsonify({"error": "Invalid email or password."}), 401

    login_user(student, remember=True)
    return jsonify({
        "status": "logged_in",
        "authenticated": True,
        "student": _serialize_student(student),
    }), 200


@auth_bp.route("/logout", methods=["POST"])
def logout():
    logout_user()
    return jsonify({"status": "logged_out", "authenticated": False}), 200