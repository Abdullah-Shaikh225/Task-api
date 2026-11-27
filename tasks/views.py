from datetime import date

from django.db import transaction

from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.exceptions import NotFound
from rest_framework.decorators import action

from .models import Task
from .serializers import TaskSerializer
from .ai import parse_task_text, break_down_task


# ==================================================
# IDEMPOTENCY STORE (IN-MEMORY)
# ==================================================

idempotency_store = {}


def check_idempotency(request):
    key = request.headers.get("Idempotency-Key")

    if not key:
        return None, None, None

    body = request.data.copy()

    # Include path so a key cannot accidentally be reused
    # for a different endpoint or task
    request_signature = {
        "path": request.path,
        "body": dict(body)
    }

    if key in idempotency_store:

        stored = idempotency_store[key]

        if stored["request"] != request_signature:

            return key, request_signature, error_response(
                "IDEMPOTENCY_KEY_REUSED",
                "Idempotency key was already used with a different request",
                [],
                422
            )

        # Return the previous successful response
        return key, request_signature, Response(
            stored["response"],
            status=stored["status"]
        )

    return key, request_signature, None


def save_idempotency(key, request_signature, response_data, response_status):

    if key and 200 <= response_status < 300:

        idempotency_store[key] = {
            "request": request_signature,
            "response": response_data,
            "status": response_status
        }


# ==================================================
# CONSISTENT ERROR RESPONSE
# ==================================================

def error_response(code, message, details, status_code):

    return Response(
        {
            "error": {
                "code": str(code),
                "message": str(message),
                "details": details
            }
        },
        status=status_code
    )


# ==================================================
# SERIALIZER ERROR CONVERSION
# ==================================================

def serializer_error_details(errors):

    details = []

    for field, issues in errors.items():

        for issue in issues:

            message = str(issue)

            if "may not be blank" in message.lower():
                message = "must not be empty"

            details.append({
                "field": str(field),
                "issue": message
            })

    return details


# ==================================================
# TASK VIEWSET
# ==================================================

class TaskViewSet(viewsets.ModelViewSet):

    queryset = Task.objects.all()
    serializer_class = TaskSerializer

    filterset_fields = ['completed', 'priority', 'parent']
    search_fields = ['title', 'description']
    ordering_fields = ['created_at', 'due_date', 'priority', 'title']
    ordering = ['-created_at']

    # --------------------------------------------------
    # CREATE TASK
    # POST /api/tasks/
    # --------------------------------------------------

    def create(self, request, *args, **kwargs):

        key, signature, cached_response = check_idempotency(request)

        if cached_response is not None:
            return cached_response

        serializer = self.get_serializer(data=request.data)

        if not serializer.is_valid():

            return error_response(
                "VALIDATION_ERROR",
                "Validation failed",
                serializer_error_details(serializer.errors),
                status.HTTP_400_BAD_REQUEST
            )

        task = serializer.save()

        response_data = self.get_serializer(task).data

        save_idempotency(
            key,
            signature,
            response_data,
            status.HTTP_201_CREATED
        )

        return Response(
            response_data,
            status=status.HTTP_201_CREATED
        )

    # --------------------------------------------------
    # GET SINGLE TASK
    # GET /api/tasks/{id}/
    # --------------------------------------------------

    def retrieve(self, request, *args, **kwargs):

        try:
            task = self.get_object()

        except NotFound:

            return error_response(
                "NOT_FOUND",
                "Task not found",
                [],
                status.HTTP_404_NOT_FOUND
            )

        serializer = self.get_serializer(task)

        return Response(serializer.data)

    # --------------------------------------------------
    # UPDATE TASK
    # PUT /api/tasks/{id}/
    # PATCH /api/tasks/{id}/
    # --------------------------------------------------

    def update(self, request, *args, **kwargs):

        partial = kwargs.pop('partial', False)

        try:
            task = self.get_object()

        except NotFound:

            return error_response(
                "NOT_FOUND",
                "Task not found",
                [],
                status.HTTP_404_NOT_FOUND
            )

        serializer = self.get_serializer(
            task,
            data=request.data,
            partial=partial
        )

        if not serializer.is_valid():

            return error_response(
                "VALIDATION_ERROR",
                "Validation failed",
                serializer_error_details(serializer.errors),
                status.HTTP_400_BAD_REQUEST
            )

        task = serializer.save()

        return Response(
            self.get_serializer(task).data
        )

    # --------------------------------------------------
    # DELETE TASK
    # DELETE /api/tasks/{id}/
    # --------------------------------------------------

    def destroy(self, request, *args, **kwargs):

        try:
            task = self.get_object()

        except NotFound:

            return error_response(
                "NOT_FOUND",
                "Task not found",
                [],
                status.HTTP_404_NOT_FOUND
            )

        task.delete()

        return Response(
            status=status.HTTP_204_NO_CONTENT
        )

    # --------------------------------------------------
    # CREATE TASK FROM TEXT
    # POST /api/tasks/from-text/
    # --------------------------------------------------

    @action(
        detail=False,
        methods=['post'],
        url_path='from-text'
    )
    def from_text(self, request):

        key, signature, cached_response = check_idempotency(request)

        if cached_response is not None:
            return cached_response

        text = request.data.get('text')

        if not text or not isinstance(text, str):

            return error_response(
                "VALIDATION_ERROR",
                "Validation failed",
                [{
                    "field": "text",
                    "issue": "must not be empty"
                }],
                status.HTTP_400_BAD_REQUEST
            )

        try:

            parsed_data = parse_task_text(
                text,
                date.today()
            )

            parsed_data.pop("recurrence", None)

            serializer = TaskSerializer(
                data=parsed_data
            )

            if not serializer.is_valid():

                return error_response(
                    "AI_VALIDATION_ERROR",
                    "Generated task is invalid",
                    serializer_error_details(serializer.errors),
                    502
                )

            task = serializer.save()

            response_data = TaskSerializer(task).data

            save_idempotency(
                key,
                signature,
                response_data,
                status.HTTP_201_CREATED
            )

            return Response(
                response_data,
                status=status.HTTP_201_CREATED
            )

        except Exception:

            return error_response(
                "AI_PARSING_ERROR",
                "Unable to parse task text",
                [],
                502
            )

    # --------------------------------------------------
    # CREATE SUBTASK
    # POST /api/tasks/{id}/subtasks/
    # --------------------------------------------------

    @action(
        detail=True,
        methods=['post'],
        url_path='subtasks'
    )
    def create_subtask(self, request, pk=None):

        try:
            parent_task = self.get_object()

        except NotFound:

            return error_response(
                "NOT_FOUND",
                "Task not found",
                [],
                status.HTTP_404_NOT_FOUND
            )

        if parent_task.parent is not None:

            return error_response(
                "VALIDATION_ERROR",
                "Validation failed",
                [{
                    "field": "parent",
                    "issue": "subtasks cannot have their own subtasks"
                }],
                status.HTTP_400_BAD_REQUEST
            )

        data = request.data.copy()
        data['parent'] = parent_task.id

        serializer = TaskSerializer(data=data)

        if not serializer.is_valid():

            return error_response(
                "VALIDATION_ERROR",
                "Validation failed",
                serializer_error_details(serializer.errors),
                status.HTTP_400_BAD_REQUEST
            )

        subtask = serializer.save()

        return Response(
            TaskSerializer(subtask).data,
            status=status.HTTP_201_CREATED
        )

    # --------------------------------------------------
    # LIST SUBTASKS
    # GET /api/tasks/{id}/subtasks/
    # --------------------------------------------------

    @action(
        detail=True,
        methods=['get'],
        url_path='subtasks'
    )
    def list_subtasks(self, request, pk=None):

        try:
            task = self.get_object()

        except NotFound:

            return error_response(
                "NOT_FOUND",
                "Task not found",
                [],
                status.HTTP_404_NOT_FOUND
            )

        subtasks = task.subtasks.all()

        serializer = TaskSerializer(
            subtasks,
            many=True
        )

        return Response(serializer.data)

    # --------------------------------------------------
    # AUTOMATIC TASK BREAKDOWN
    # POST /api/tasks/{id}/breakdown/
    # --------------------------------------------------

    @action(
        detail=True,
        methods=['post'],
        url_path='breakdown'
    )
    def breakdown(self, request, pk=None):

        key, signature, cached_response = check_idempotency(request)

        if cached_response is not None:
            return cached_response

        try:
            task = self.get_object()

        except NotFound:

            return error_response(
                "NOT_FOUND",
                "Task not found",
                [],
                status.HTTP_404_NOT_FOUND
            )

        if task.parent is not None:

            return error_response(
                "VALIDATION_ERROR",
                "Validation failed",
                [{
                    "field": "parent",
                    "issue": "subtasks cannot be broken down"
                }],
                status.HTTP_400_BAD_REQUEST
            )

        try:

            subtask_data = break_down_task(task)

            serializers = []

            # Validate all generated subtasks first
            for item in subtask_data:

                item['parent'] = task.id

                serializer = TaskSerializer(data=item)

                if not serializer.is_valid():

                    return error_response(
                        "AI_VALIDATION_ERROR",
                        "Generated subtasks are invalid",
                        serializer_error_details(serializer.errors),
                        502
                    )

                serializers.append(serializer)

            # Save all or none
            with transaction.atomic():

                saved_subtasks = [
                    serializer.save()
                    for serializer in serializers
                ]

            response_data = TaskSerializer(
                saved_subtasks,
                many=True
            ).data

            save_idempotency(
                key,
                signature,
                response_data,
                status.HTTP_201_CREATED
            )

            return Response(
                response_data,
                status=status.HTTP_201_CREATED
            )

        except Exception:

            return error_response(
                "AI_PARSING_ERROR",
                "Unable to break down task",
                [],
                502
            )