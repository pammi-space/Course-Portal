from datetime import datetime, timezone
from flask_login import UserMixin
from sqlalchemy.dialects.postgresql import JSONB
from app.extensions import db


class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)        # e.g., CS2001
    title = db.Column(db.String(150), nullable=False)
    instructor = db.Column(db.String(100), nullable=False)
    credits = db.Column(db.Integer, default=4, nullable=False)
    # Syllabus weeks, video timestamps, and quiz questions stored cleanly as JSONB
    curriculum = db.Column(JSONB, nullable=False, default=dict)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "title": self.title,
            "instructor": self.instructor,
            "credits": self.credits,
            "curriculum": self.curriculum,
        }


class Student(UserMixin, db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    roll_number = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    # Complete Operational State for StateSync Reconstruction
    operational_state = db.Column(JSONB, nullable=False, default=dict)
    state_version = db.Column(db.Integer, default=1, nullable=False)
    last_active_device = db.Column(db.String(100), nullable=True)
    last_synced_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    @staticmethod
    def default_state():
        return {
            "navigation": {
                "active_course_code": "CS2001",
                "active_week": 1,
                "active_tab": "lecture",      # lecture | assignment | scratchpad
                "active_lesson_id": "w1_l1",
            },
            "ui_position": {
                "scroll_y": 0,
                "sidebar_collapsed": False,
                "video_timestamp": 0,
            },
            "workflow_stage": {
                "step": "watching_lecture",   # watching_lecture | solving_quiz | reviewing
                "partially_completed": False,
            },
            "unsaved_work": {
                "quiz_drafts": {},            # { "CS2001_w1": { "q1": "B" } }
                "scratchpad_text": "",
                "calculator_expression": "",
                "calculator_result": "",
            },
            "permissions": {
                "offline_sync_enabled": True,
                "notifications_allowed": False,
            },
        }

    def to_sync_payload(self):
        return {
            "student": {
                "id": self.id,
                "roll_number": self.roll_number,
                "name": self.name,
                "email": self.email,
            },
            "operational_state": self.operational_state or self.default_state(),
            "state_version": self.state_version,
            "last_active_device": self.last_active_device,
            "last_synced_at": self.last_synced_at.isoformat() if self.last_synced_at else None,
        }