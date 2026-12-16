"""Custom exception classes and DRF exception handler."""

import logging
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class InvalidFileError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "The uploaded file is invalid or unsupported."
    default_code = "invalid_file"


class DatasetProcessingError(APIException):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_detail = "Unable to process dataset."
    default_code = "dataset_processing_error"


def _extract_first_message(detail) -> str:
    if isinstance(detail, dict):
        if "detail" in detail:
            return _extract_first_message(detail["detail"])
        if "non_field_errors" in detail:
            return _extract_first_message(detail["non_field_errors"])
        for key, val in detail.items():
            inner = _extract_first_message(val)
            return f"{key}: {inner}" if inner else str(key)
    if isinstance(detail, list) and detail:
        return _extract_first_message(detail[0])
    return str(detail) if detail else "Request failed."


def custom_exception_handler(exc, context):
    """Wrap DRF errors in a consistent structure while logging unexpected 500s."""
    response = exception_handler(exc, context)
    if response is not None:
        detail = response.data
        message = _extract_first_message(detail)
        response.data = {
            "error": True,
            "message": message,
            "details": detail,
            "status_code": response.status_code,
        }
        return response

    logger.exception("Unhandled server exception", exc_info=exc)
    return Response(
        {
            "error": True,
            "message": "An unexpected internal server error occurred.",
            "details": str(exc),
            "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
