"""The one-line Success/Failure messages every script prints."""


def report_success(operation: str, message: str) -> None:
    print(f"{operation} Success: {message}")


def report_failure(operation: str, error: object) -> None:
    message = " ".join(str(error).splitlines()).strip()
    print(f"{operation} Failure: {message}")


def report_steps(operation: str, failures, success_message: str) -> int:
    """Report a multi-step run and return its exit code."""
    if failures:
        report_failure(operation, f"{len(failures)} step(s) failed: {'; '.join(failures)}.")
        return 1
    report_success(operation, success_message)
    return 0


def describe_status(path, status) -> str:
    if status == "skipped":
        return f"{path.name} is already available."
    return f"{path.name} was {status} successfully."
