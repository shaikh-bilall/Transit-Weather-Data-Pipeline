"""The one-line messages every script prints: Success, Failure, and input that can't be used.

A script that runs other scripts prints one line per thing it produces (a month,
an academic year, a dataset): either that every step succeeded, or the first
step that failed and why.
"""

from utils.terminal import BOLD, GREEN, RED, paint

FAILURE_MARKER = " Failure: "


def report_success(operation: str, message: str) -> None:
    print(f"{operation} {paint('Success', GREEN)}: {message}", flush=True)


def report_failure(operation: str, error: object) -> None:
    message = " ".join(str(error).splitlines()).strip()
    print(f"{operation} {paint('Failure', BOLD, RED)}: {message}", flush=True)


def report_mistake(label: str, message: str) -> None:
    """Input that can't be used, indented under the prompt that asks for it again."""
    print(f"  {paint(label, RED)}: {message}", flush=True)


def report_cancelled() -> None:
    print(paint("Nothing was changed.", RED), flush=True)


def report_outcome(operation: str, subject: str, failure) -> bool:
    """Report one subject's steps: all passed, or ``failure`` ("<step>: <why>") was the first to fail."""
    if failure is None:
        report_success(operation, f"{subject} processed successfully.")
        return True
    report_failure(operation, f"{subject} failed at {failure}")
    return False


def report_validation(operation: str, subject: str, errors) -> int:
    """Report a validation in one line: it passed, or its first problem; return the exit code."""
    if not errors:
        report_success(operation, f"{subject} passed validation successfully.")
        return 0
    more = f" (and {len(errors) - 1} more problem(s))" if len(errors) > 1 else ""
    report_failure(operation, f"{subject} failed validation: {str(errors[0]).rstrip('.')}{more}.")
    return 1


def exit_code(succeeded) -> int:
    return 0 if all(succeeded) else 1


def failure_reason(stdout: str, stderr: str, returncode: int) -> str:
    """The one-line reason a script gave for failing, from its captured output."""
    for line in reversed(stdout.splitlines()):
        if FAILURE_MARKER in line:
            return line.split(FAILURE_MARKER, 1)[1].strip()
    errors = [line.strip() for line in stderr.splitlines() if line.strip()]
    if errors:
        return errors[-1]
    return f"exited with code {returncode}."


def describe_status(path, status) -> str:
    if status == "skipped":
        return f"{path.name} is already available."
    return f"{path.name} was {status} successfully."


def describe_size(size) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024
