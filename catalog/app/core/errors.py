class AppError(Exception):
    status_code = 500


class ProductNotFoundError(AppError):
    status_code = 404


class SupplierError(AppError):
    status_code = 502


class NotAuthenticatedError(AppError):
    status_code = 401


class ForbiddenError(AppError):
    status_code = 403


class AuthServiceError(AppError):
    status_code = 503


class TooManySearchesError(AppError):
    status_code = 429

    def __init__(self, seconds: int):
        super().__init__(f"Too many searches. Try again in {seconds} seconds.")
        self.seconds = seconds


class OutOfStockError(AppError):
    status_code = 409


class OrderNotFoundError(AppError):
    status_code = 404


class PaymentServiceError(AppError):
    status_code = 503
