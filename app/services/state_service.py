import copy
from datetime import datetime, timezone
from app.extensions import db
from app.models import Student


class StateSyncService:
    @staticmethod
    def build_reconstruction_summary(state: dict, last_device: str, current_device: str) -> dict:
        nav = state.get("navigation", {})
        ui = state.get("ui_position", {})
        wf = state.get("workflow_stage", {})
        unsaved = state.get("unsaved_work", {})

        course_code = nav.get("active_course_code", "CS2001")
        week = nav.get("active_week", 1)
        tab = nav.get("active_tab", "lecture")
        video_sec = ui.get("video_timestamp", 0)
        mins, secs = divmod(int(video_sec), 60)

        quiz_drafts = unsaved.get("quiz_drafts", {})
        draft_count = sum(len(ans) for ans in quiz_drafts.values())
        has_scratchpad = bool(unsaved.get("scratchpad_text", "").strip())
        has_calc = bool(unsaved.get("calculator_expression", "").strip())

        details = []
        if tab == "lecture":
            details.append(f"watching Week {week} lecture at {mins:02d}:{secs:02d}")
        elif tab == "assignment":
            details.append(f"attempting Week {week} graded assignment ({draft_count} unsaved answers)")
        elif tab == "scratchpad":
            details.append(f"working in Week {week} rough scratchpad")

        if has_scratchpad:
            details.append("unsaved rough notes")
        if has_calc:
            details.append(f"calculator expression '{unsaved.get('calculator_expression')}'")

        cross_device = bool(last_device and current_device and last_device != current_device)
        origin_text = f" on device {last_device}" if cross_device else ""

        message = (
            f"Resumed {course_code} (Week {week}){origin_text}: "
            f"You were {', '.join(details)}."
        )

        return {
            "cross_device_handoff": cross_device,
            "previous_device": last_device,
            "workflow_step": wf.get("step", "watching_lecture"),
            "has_unfinished_work": bool(draft_count or has_scratchpad or has_calc or video_sec > 0),
            "message": message,
        }

    @staticmethod
    def detect_conflicts(server_state: dict, client_state: dict) -> list:
        conflicts = []

        # 1. Check Quiz Drafts per course/week
        s_drafts = server_state.get("unsaved_work", {}).get("quiz_drafts", {})
        c_drafts = client_state.get("unsaved_work", {}).get("quiz_drafts", {})
        all_keys = set(s_drafts.keys()) | set(c_drafts.keys())
        for key in all_keys:
            if s_drafts.get(key) != c_drafts.get(key):
                conflicts.append({
                    "field": f"quiz_drafts.{key}",
                    "label": f"Quiz Answers ({key})",
                    "server_value": s_drafts.get(key, {}),
                    "client_value": c_drafts.get(key, {}),
                })

        # 2. Check Scratchpad Notes
        s_notes = server_state.get("unsaved_work", {}).get("scratchpad_text", "")
        c_notes = client_state.get("unsaved_work", {}).get("scratchpad_text", "")
        if s_notes != c_notes and (s_notes.strip() or c_notes.strip()):
            conflicts.append({
                "field": "scratchpad_text",
                "label": "Rough Work Scratchpad",
                "server_value": s_notes,
                "client_value": c_notes,
            })

        # 3. Check Navigation / Video Progress
        s_nav = server_state.get("navigation", {})
        c_nav = client_state.get("navigation", {})
        if s_nav != c_nav:
            conflicts.append({
                "field": "navigation",
                "label": "Active Course / Week / Tab",
                "server_value": s_nav,
                "client_value": c_nav,
            })

        return conflicts

    @classmethod
    def sync_student_state(
        cls,
        student: Student,
        incoming_state: dict,
        base_version: int,
        device_id: str,
        resolution_strategy: str = None,
    ) -> tuple[dict, int]:
        current_server_state = copy.deepcopy(student.operational_state or Student.default_state())

        # Version mismatch check -> another device synced while this client was offline
        if base_version < student.state_version and not resolution_strategy:
            conflicts = cls.detect_conflicts(current_server_state, incoming_state)
            if conflicts:
                return {
                    "status": "conflict",
                    "server_version": student.state_version,
                    "server_device": student.last_active_device,
                    "server_state": current_server_state,
                    "client_state": incoming_state,
                    "conflicts": conflicts,
                }, 409

        # Apply resolution if conflict existed
        if resolution_strategy == "keep_server":
            final_state = current_server_state
        elif resolution_strategy == "merge":
            final_state = copy.deepcopy(current_server_state)
            # Merge quiz drafts non-destructively (client overrides matching keys)
            s_drafts = final_state.setdefault("unsaved_work", {}).setdefault("quiz_drafts", {})
            c_drafts = incoming_state.get("unsaved_work", {}).get("quiz_drafts", {})
            for k, v in c_drafts.items():
                s_drafts.setdefault(k, {}).update(v)

            # Combine scratchpad text if both devices wrote different notes
            s_text = final_state["unsaved_work"].get("scratchpad_text", "").strip()
            c_text = incoming_state.get("unsaved_work", {}).get("scratchpad_text", "").strip()
            if c_text and c_text not in s_text:
                combined = f"{s_text}\n--- Merged from {device_id} ---\n{c_text}".strip()
                final_state["unsaved_work"]["scratchpad_text"] = combined

            # Keep latest navigation & UI position from client
            final_state["navigation"] = incoming_state.get("navigation", final_state["navigation"])
            final_state["ui_position"] = incoming_state.get("ui_position", final_state["ui_position"])
            final_state["workflow_stage"] = incoming_state.get("workflow_stage", final_state["workflow_stage"])
        else:
            # Default: no conflict or 'keep_client'
            final_state = incoming_state

        student.operational_state = final_state
        student.state_version += 1
        student.last_active_device = device_id
        student.last_synced_at = datetime.now(timezone.utc)
        db.session.commit()

        return {
            "status": "synced",
            "payload": student.to_sync_payload(),
        }, 200 