from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app.models import Course, Student
from app.services.state_service import StateSyncService

sync_bp = Blueprint("sync_api", __name__)


@sync_bp.route("/bootstrap", methods=["GET"])
@login_required
def bootstrap_state():
    device_id = request.headers.get("X-Device-ID", "Unknown-Device")
    courses = [c.to_dict() for c in Course.query.order_by(Course.id.asc()).all()]
    payload = current_user.to_sync_payload()

    reconstruction = StateSyncService.build_reconstruction_summary(
        state=payload["operational_state"],
        last_device=payload["last_active_device"],
        current_device=device_id,
    )

    return jsonify({
        "courses": courses,
        "sync_data": payload,
        "reconstruction": reconstruction,
    }), 200


@sync_bp.route("/push", methods=["POST"])
@login_required
def push_state():
    data = request.get_json(silent=True) or {}
    device_id = request.headers.get("X-Device-ID") or data.get("device_id", "Unknown-Device")
    incoming_state = data.get("operational_state")
    base_version = data.get("base_version", 1)
    resolution_strategy = data.get("resolution_strategy")  # None | keep_client | keep_server | merge

    if not isinstance(incoming_state, dict):
        return jsonify({"error": "operational_state must be a valid JSON object"}), 400

    result, status_code = StateSyncService.sync_student_state(
        student=current_user,
        incoming_state=incoming_state,
        base_version=base_version,
        device_id=device_id,
        resolution_strategy=resolution_strategy,
    )
    return jsonify(result), status_code


@sync_bp.route("/reset", methods=["POST"])
@login_required
def reset_state():
    device_id = request.headers.get("X-Device-ID", "Unknown-Device")
    default_state = Student.default_state()
    result, status_code = StateSyncService.sync_student_state(
        student=current_user,
        incoming_state=default_state,
        base_version=current_user.state_version,
        device_id=device_id,
        resolution_strategy="keep_client",
    )
    return jsonify(result), status_code