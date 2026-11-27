import re
from datetime import date, timedelta


def parse_task_text(text, today):
    text_lower = text.lower()

    due_date = None
    recurrence = None

    # Detect tomorrow
    if "tomorrow" in text_lower:
        due_date = today + timedelta(days=1)

    # Detect today
    elif "today" in text_lower:
        due_date = today

    # Detect monthly recurrence
    if "every month" in text_lower:
        recurrence = "monthly"

    # Detect yearly recurrence
    elif "every year" in text_lower:
        recurrence = "yearly"

    # Extract task title
    title = text

    title = re.sub(
        r"remind me to",
        "",
        title,
        flags=re.IGNORECASE
    )

    title = re.sub(
        r"tomorrow|today",
        "",
        title,
        flags=re.IGNORECASE
    )

    title = re.sub(
        r"every month|every year",
        "",
        title,
        flags=re.IGNORECASE
    )

    title = title.strip()

    # Remove trailing punctuation
    title = title.rstrip(" .,!")

    # Capitalize title
    title = title.capitalize()

    return {
        "title": title,
        "description": text,
        "due_date": due_date,
        "recurrence": recurrence
    }
def break_down_task(task):
    text = task.title

    # Split by "and" or comma
    parts = re.split(r'\band\b|,', text, flags=re.IGNORECASE)

    subtasks = []

    for part in parts:
        part = part.strip()

        if part:
            subtasks.append({
                "title": part.capitalize(),
                "description": f"Complete: {part}",
                "completed": False,
                "priority": task.priority
            })

    return subtasks