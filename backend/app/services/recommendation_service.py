"""Personalized learning recommendations.

Rule: for every topic in a course where the student's CURRENT score is below 50%, create a recommendation.
Current score = answers from the student's most recent graded attempt of each assessment in that course,
so retaking and improving clears the recommendation. Each recommendation contains topic-specific study
points, links to matching course materials, and a prompt to attempt another practice assessment.
Recommendations are recalculated after every grading; older ones are kept but marked inactive.
"""
from sqlalchemy import or_, select, text, update
from sqlalchemy.orm import Session

from app.models import Material, Recommendation
from app.utils.helpers import keyword_match, round2

THRESHOLD = 50.0

# keyword group → study points. The first group whose keyword appears in the topic name wins.
STUDY_POINTS: list[tuple[tuple[str, ...], list[str]]] = [
    (("oop", "object"), ["Revise inheritance (extends, super, constructor chaining).",
                         "Study polymorphism: method overloading vs. overriding and dynamic dispatch.",
                         "Review encapsulation with private fields and getters/setters.",
                         "Compare abstract classes and interfaces with small examples."]),
    (("inherit",), ["Revise how subclasses extend a parent class and call super().",
                    "Practise drawing class hierarchies for real-world examples."]),
    (("polymorph",), ["Study overloading (compile time) vs. overriding (runtime).",
                      "Trace which method runs when called through a superclass reference."]),
    (("sql", "query", "queries", "join"), ["Practise INNER, LEFT and RIGHT joins on two small tables.",
                                "Revise GROUP BY with aggregate functions and HAVING.",
                                "Write queries by hand before running them to check your reasoning."]),
    (("normaliz", "database", "dbms"), ["Revise 1NF, 2NF and 3NF with worked examples.",
                                        "Identify primary keys, foreign keys and functional dependencies."]),
    (("recurs",), ["Identify the base case and the recursive step for each problem.",
                   "Trace small inputs on paper to see the call stack."]),
    (("sort", "search", "algorithm", "complexity"), ["Revise Big-O for common sorting and searching algorithms.",
                                                     "Implement binary search and merge sort from memory."]),
    (("array", "list", "stack", "queue", "tree", "graph", "data structure"), [
        "Revise the operations and time complexity of each data structure.",
        "Choose the right structure for sample problems and justify the choice."]),
    (("python",), ["Revise built-in types (list, tuple, dict, set) and mutability.",
                   "Practise comprehensions and generator functions."]),
    (("java",), ["Revise the JVM, bytecode and the compile/run cycle.",
                 "Practise checked vs. unchecked exceptions with try/catch/finally."]),
]

KEYWORD_SYNONYMS: list[tuple[str, ...]] = [
    ("oop", "object-oriented", "object oriented", "inheritance", "polymorphism", "encapsulation"),
    ("sql", "query", "queries", "join"),
    ("normalization", "normalisation", "normal form"),
    ("data structure", "array", "linked list", "stack", "queue", "tree"),
    ("algorithm", "sorting", "searching", "complexity"),
]


def study_points_for(topic: str) -> list[str]:
    for keys, points in STUDY_POINTS:
        if any(keyword_match(topic, k) for k in keys):
            return list(points)
    return [f"Re-read your notes on {topic} and summarise the key ideas in your own words.",
            f"Work through the examples on {topic} in the course materials."]


def matching_materials(db: Session, course_id: int, topic: str) -> list[Material]:
    terms = {topic.lower()}
    for group in KEYWORD_SYNONYMS:
        if any(keyword_match(topic, k) for k in group):
            terms.update(group)
    conds = []
    for term in terms:
        like = f"%{term}%"
        conds += [Material.topic.ilike(like), Material.title.ilike(like), Material.description.ilike(like)]
    return list(db.execute(select(Material).where(Material.course_id == course_id, or_(*conds))
                           .order_by(Material.title).limit(5)).scalars())


def refresh_for_student_course(db: Session, student_id: int, course_id: int, result_id: int | None) -> list[Recommendation]:
    from app.services.analytics_service import topic_performance

    # Serialise refreshes for the same student+course (two assessments graded at once would otherwise each
    # deactivate-then-insert and leave duplicate active rows). Released automatically at commit/rollback.
    db.execute(text("SELECT pg_advisory_xact_lock(:s, :c)"), {"s": student_id, "c": course_id})
    db.execute(update(Recommendation).where(Recommendation.student_id == student_id,
                                            Recommendation.course_id == course_id,
                                            Recommendation.is_active).values(is_active=False))
    created = []
    for row in topic_performance(db, student_id=student_id, course_id=course_id, latest_only=True):
        if row["percentage"] >= THRESHOLD:
            continue
        mats = matching_materials(db, course_id, row["topic"])
        points = study_points_for(row["topic"])
        points += [f"Review the course material: {m.title}." for m in mats]
        points.append(f"Attempt another practice assessment on {row['topic']}.")
        rec = Recommendation(
            student_id=student_id, course_id=course_id, source_result_id=result_id, topic=row["topic"],
            score_percentage=round2(row["percentage"]),
            message=(f"You scored {round2(row['percentage']):g}% in {row['topic']} "
                     f"({row['marks']}/{row['max_marks']} marks), which is below {THRESHOLD:g}%. "
                     f"Focus on the points below before your next attempt."),
            study_points=points, materials=mats, is_active=True,
        )
        db.add(rec)
        created.append(rec)
    db.flush()
    return created
