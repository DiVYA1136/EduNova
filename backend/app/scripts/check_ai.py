
"""Live check of the OpenAI integration.

Run from backend/ using:
python -m app.scripts.check_ai

Makes one real generation request and reports whether OpenAI returned
valid questions. The API key is never printed.
"""

import sys

from app.config import settings
from app.services.ai_service import generate_questions


def main() -> int:
    if not settings.OPENAI_API_KEY:
        print("OPENAI_API_KEY is empty in backend/.env.")
        print("Configure your OpenAI API key and run this test again.")
        return 1

    print(f"Calling OpenAI model '{settings.OPENAI_MODEL}'...")

    res = generate_questions(
        course_title="Java Programming",
        topic="Object-Oriented Programming",
        difficulty="MEDIUM",
        count=2,
        material_titles=[]
    )

    if res.questions:
        print(f"SUCCESS: OpenAI returned {len(res.questions)} valid question(s).")
        print("Example question:")

        q = res.questions[0]
        print(f"Q: {q.text}")

        for i, option in enumerate(q.options):
            marker = "*" if i == q.correct_option else " "
            print(f" {marker} {'ABCD'[i]}. {option}")

        if res.notice:
            print(f"Note: {res.notice}")

        return 0

    print("FAILED: no usable questions were generated.")

    for error in res.errors:
        print(f"Reason: {error}")

    return 2


if __name__ == "__main__":
    sys.exit(main())
