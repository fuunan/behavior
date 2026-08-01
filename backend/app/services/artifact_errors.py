"""Stable internal errors for the R4.2 artifact registry."""


class ArtifactError(RuntimeError):
    def __init__(self, code: str, message: str = ""):
        self.code = code
        super().__init__(message or code)


class ArtifactPublishError(ArtifactError):
    def __init__(self, message: str = ""):
        super().__init__("publish_failed", message)
