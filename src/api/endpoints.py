"""API endpoint paths for msapi.top-academy.ru/api/v2."""

# Authentication
AUTH_LOGIN = "/auth/login"

# Student profile & schedule
USER_INFO = "/settings/user-info"
SCHEDULE_BY_DATE = "/schedule/operations/get-by-date"

# Progress, metrics, ratings, reviews
STUDENT_VISITS = "/progress/operations/student-visits"
METRIC_GRADE = "/dashboard/chart/average-progress"
METRIC_ATTENDANCE = "/dashboard/chart/attendance"
RATING_GROUP = "/dashboard/progress/leader-group"
RATING_STREAM = "/dashboard/progress/leader-stream"
FEEDBACK_LIST = "/reviews/index/list"

# Lesson evaluation
EVALUATION_LESSONS_LIST = "/feedback/students/evaluate-lesson-list"
EVALUATION_LESSONS_SUBMIT = "/feedback/students/evaluate-lesson"

# Homework operations
HOMEWORK_LIST = "/homework/operations/list"
HOMEWORK_CREATE = "/homework/operations/create"
HOMEWORK_DELETE = "/homework/operations/delete"
