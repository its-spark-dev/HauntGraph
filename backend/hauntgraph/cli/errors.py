"""CLI error model: one exception type that carries the exit code and a stable error code."""

from __future__ import annotations

EXIT_OK = 0
EXIT_INTERNAL = 1
EXIT_USAGE = 2
EXIT_CONTRACT = 3
EXIT_ENVIRONMENT = 4
EXIT_ARTIFACT = 5
EXIT_DISABLED = 6


class CliError(Exception):
    """A handled failure. No verdict is ever emitted when this is raised."""

    def __init__(self, exit_code: int, code: str, message: str, **details: object) -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.code = code
        self.message = message
        self.details = details

    def to_json(self) -> dict[str, object]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "exit_code": self.exit_code,
                **self.details,
            }
        }


def unsupported_sample(sample: str, supported: list[str]) -> CliError:
    return CliError(
        EXIT_USAGE,
        "unsupported_sample",
        f"unsupported sample {sample!r}; supported samples: {', '.join(supported)}",
        sample=sample,
        supported=supported,
    )


def unknown_contract(spec: str, supported: list[str]) -> CliError:
    return CliError(
        EXIT_CONTRACT,
        "missing_contract",
        f"contract {spec!r} is not a supported contract; supported: {', '.join(supported)}",
        contract=spec,
        supported=supported,
    )


def environment_unavailable(message: str, **details: object) -> CliError:
    return CliError(EXIT_ENVIRONMENT, "environment_unavailable", message, **details)
