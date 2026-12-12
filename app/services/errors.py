"""
@brief Domain errors raised by services and translated to HTTP responses in app.main.
"""


class ProjectNotFoundError(Exception):
    """@brief The requested project does not exist."""


class CommitAlreadyEvaluatedError(Exception):
    """@brief The commit was already scored for this project; scoring it again would double-count it."""


class CommitEvaluationUnavailableError(Exception):
    """@brief The language model could not produce a usable review (refusal, API failure, invalid output)."""
