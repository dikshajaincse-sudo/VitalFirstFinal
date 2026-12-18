class ApiError(Exception):
    def __init__(self, status, code, message, *, fields=None, headers=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields
        self.headers = headers


def missing(message="Visit unavailable."):
    return ApiError(404, "NOT_FOUND", message)


def invalid(message="Check the highlighted fields."):
    return ApiError(422, "VALIDATION_ERROR", message)


def conflict(message="This action is unavailable in the current state.", code="INVALID_STATE"):
    return ApiError(409, code, message)


def unavailable(message="Core service unavailable."):
    return ApiError(503, "UNAVAILABLE", message)
