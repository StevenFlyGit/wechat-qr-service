from fastapi.responses import JSONResponse

NO_STORE = {"Cache-Control": "no-store"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, fields=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields

    def response(self):
        headers = dict(NO_STORE)
        if self.status == 401:
            headers["WWW-Authenticate"] = 'ApiKey realm="management"'
        error = {"code": self.code, "message": self.message}
        if self.fields:
            error["fields"] = self.fields
        return JSONResponse({"error": error}, status_code=self.status, headers=headers)


def not_found():
    return ApiError(404, "NOT_FOUND", "资源不存在或不可访问")


def invalid_request(fields):
    return ApiError(422, "VALIDATION_ERROR", "请求参数校验失败", fields)


def storage_error():
    return ApiError(500, "STORAGE_ERROR", "数据或图片存储操作失败，请稍后重试")
