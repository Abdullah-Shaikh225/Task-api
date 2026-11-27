# Task API

A Django REST Framework API for creating, managing, and organizing tasks. It supports standard CRUD operations, natural-language task creation, subtasks, automatic task breakdown, idempotent creation, validation, filtering, searching, ordering, and pagination.

## Tech Stack

- Python
- Django
- Django REST Framework
- PostgreSQL
- Docker
- django-filter

## Features

- Create, retrieve, update, and delete tasks
- Validation with a consistent error response format
- Create tasks from natural-language text using a rule-based parser
- Create and list subtasks
- Automatically break down a task into subtasks
- Prevent subtasks from having their own subtasks
- Cascade-delete subtasks when their parent is deleted
- Idempotency-Key support for task creation, natural-language creation, and breakdown
- Filtering, search, ordering, and pagination

## Task fields

- `id`: automatically generated
- `title`: task title
- `description`: task description
- `completed`: boolean
- `due_date`: optional date (`YYYY-MM-DD`)
- `priority`: `low`, `medium`, or `high`
- `created_at`: creation timestamp
- `updated_at`: update timestamp
- `parent`: optional parent task ID

## Setup (Windows PowerShell)

### 1. Clone the repository

```powershell
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd task_api
```

### 2. Create and activate virtual environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install requirements

```powershell
pip install -r requirements.txt
```

### 4. Start PostgreSQL with Docker

Example:

```powershell
docker run --name task_api_db -e POSTGRES_DB=task_api -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -p 5432:5432 -d postgres
```

If the container already exists, start it:

```powershell
docker start task_api_db
```

### 5. Configure database

Set the PostgreSQL database configuration in `config/settings.py` to match the Docker container credentials.

### 6. Apply migrations and run server

```powershell
python manage.py migrate
python manage.py runserver
```

API base URL: `http://127.0.0.1:8000/api/`

## Endpoints

### List tasks

`GET /api/tasks/`

Example:

```http
GET /api/tasks/
```

### Create task

`POST /api/tasks/`

```json
{
  "title": "Pay rent",
  "description": "Monthly rent payment",
  "completed": false,
  "due_date": "2026-12-01",
  "priority": "high"
}
```

### Retrieve task

`GET /api/tasks/{id}/`

### Update task

`PUT /api/tasks/{id}/` or `PATCH /api/tasks/{id}/`

### Delete task

`DELETE /api/tasks/{id}/`

Deleting a parent task also deletes its subtasks.

### Create task from natural language

`POST /api/tasks/from-text/`

```json
{
  "text": "Remind me to pay rent tomorrow"
}
```

The rule-based parser extracts a task title and recognizes phrases such as `today`, `tomorrow`, `every month`, and `every year`. The parser is isolated in `tasks/ai.py` behind `parse_task_text(text, today)` so it can later be replaced by an LLM implementation.

### Create subtask

`POST /api/tasks/{id}/subtasks/`

```json
{
  "title": "Prepare documents",
  "description": "Collect the required documents",
  "completed": false,
  "priority": "medium"
}
```

The parent ID is assigned automatically.

### List subtasks

`GET /api/tasks/{id}/subtasks/`

### Breakdown task

`POST /api/tasks/{id}/breakdown/`

The rule-based `break_down_task(task)` function splits a task title into smaller tasks. Generated subtasks are validated before saving; saving is atomic.

## Idempotency

Optional header:

```http
Idempotency-Key: unique-client-key
```

Supported endpoints:

- `POST /api/tasks/`
- `POST /api/tasks/from-text/`
- `POST /api/tasks/{id}/breakdown/`

The same key and same request returns the stored successful response. Reusing a key with a different request returns HTTP `422`. Only successful responses are stored. The implementation uses an in-memory dictionary, so keys are lost when the server restarts.

## Filtering, search, ordering, pagination

Filtering:

- `?completed=true`
- `?priority=high`
- `?parent=1`

Search:

- `?search=rent`

Search checks task title and description.

Ordering:

- `?ordering=title`
- `?ordering=-created_at`
- `?ordering=due_date`

Pagination:

- `?page=2`

Page size is configured to 5.

Combined example:

```http
GET /api/tasks/?priority=high&search=API&ordering=-created_at&page=1
```

## Error response format

All custom validation and not-found errors use this format:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation failed",
    "details": [
      {
        "field": "title",
        "issue": "must not be empty"
      }
    ]
  }
}
```

Common status codes:

- `201`: Created
- `200`: OK
- `204`: Deleted successfully
- `400`: Validation error
- `404`: Task not found
- `422`: Idempotency key reused with a different request
- `502`: Parser output invalid or parser failure

## Testing

Test endpoints using Django REST Framework's browsable API, Postman, or PowerShell.

Example PowerShell request:

```powershell
$body = @{
    title = "Test task"
    description = "Testing API"
    completed = $false
    priority = "high"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/tasks/" -Method POST -ContentType "application/json" -Body $body
```

## AI-generated test checklist reflection

The initial AI-generated checklist was expanded to include empty input, invalid priority, impossible dates, unknown task IDs, repeated idempotency keys, reuse of an idempotency key with a different body, invalid parser output, and attempts to create or break down a subtask of a subtask. These additional cases help verify validation, error handling, and duplicate prevention.

## OpenAPI

See `openapi.yaml` for the API specification.

## Security

Do not commit secrets, database passwords intended for production, `.env` files, or API keys. If an LLM integration is added, read its API key from an environment variable such as `LLM_API_KEY`.
