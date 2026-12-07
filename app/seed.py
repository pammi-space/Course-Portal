from app.extensions import db, bcrypt
from app.models import Course, Student


def seed_initial_data():
    if Course.query.count() == 0:
        courses = [
            Course(
                code="CS2001",
                title="Modern Application Development II",
                instructor="Prof. Narendra Babu",
                credits=4,
                curriculum={
                    "weeks": [
                        {
                            "week": 1,
                            "title": "Asynchronous JavaScript & State Persistence",
                            "lessons": [
                                {"id": "w1_l1", "title": "Event Loop & Promises", "duration": 920},
                                {"id": "w1_l2", "title": "IndexedDB & Dexie Architecture", "duration": 1140},
                            ],
                            "quiz": [
                                {
                                    "id": "q1",
                                    "question": "Which storage API supports structured indexing and large offline datasets in browsers?",
                                    "options": ["localStorage", "sessionStorage", "IndexedDB", "Cookies"],
                                    "answer": "IndexedDB",
                                },
                                {
                                    "id": "q2",
                                    "question": "What happens to a Promise when an async function throws an uncaught error?",
                                    "options": ["Remains Pending", "Resolves to null", "Rejects with the error", "Retries automatically"],
                                    "answer": "Rejects with the error",
                                },
                            ],
                        },
                        {
                            "week": 2,
                            "title": "Vue 2 Reactivity & Component Lifecycle",
                            "lessons": [
                                {"id": "w2_l1", "title": "Getters, Setters & Virtual DOM", "duration": 860},
                            ],
                            "quiz": [],
                        },
                    ]
                },
            ),
            Course(
                code="CS2002",
                title="Programming, Data Structures & Algorithms using Python",
                instructor="Prof. Madhavan Mukund",
                credits=4,
                curriculum={
                    "weeks": [
                        {
                            "week": 1,
                            "title": "Asymptotic Complexity & Divide and Conquer",
                            "lessons": [
                                {"id": "w1_l1", "title": "Master Theorem & Recurrences", "duration": 1050},
                            ],
                            "quiz": [
                                {
                                    "id": "q1",
                                    "question": "Time complexity of Merge Sort in the worst case is:",
                                    "options": ["O(n)", "O(n log n)", "O(n^2)", "O(log n)"],
                                    "answer": "O(n log n)",
                                }
                            ],
                        }
                    ]
                },
            ),
            Course(
                code="MA2001",
                title="Mathematics for Data Science II",
                instructor="Prof. Andrew Thangaraj",
                credits=4,
                curriculum={
                    "weeks": [
                        {
                            "week": 1,
                            "title": "Vector Spaces & Linear Transformations",
                            "lessons": [
                                {"id": "w1_l1", "title": "Basis, Dimension & Rank-Nullity", "duration": 980},
                            ],
                            "quiz": [
                                {
                                    "id": "q1",
                                    "question": "For a 3x5 matrix of rank 3, what is the dimension of its null space?",
                                    "options": ["0", "2", "3", "5"],
                                    "answer": "2",
                                }
                            ],
                        }
                    ]
                },
            ),
        ]
        db.session.add_all(courses)

    if Student.query.count() == 0:
        demo_student = Student(
            roll_number="24F2001842",
            name="Pammi Kumari",
            email="pammi@ds.study.iitm.ac.in",
            password_hash=bcrypt.generate_password_hash("student123").decode("utf-8"),
            operational_state=Student.default_state(),
            state_version=1,
            last_active_device="Initial-Seed",
        )
        db.session.add(demo_student)

    db.session.commit()