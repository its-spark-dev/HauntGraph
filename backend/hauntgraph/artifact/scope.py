"""Filesystem confinement for user-provided local files (Task 14.2).

Every local file the ``verify-artifact`` command touches (the artifact and the
contract file) goes through this module. It is a LOCAL operator capability; no
path ever arrives from a remote caller.

Rules (all enforced BEFORE any byte of content is read):

* the path string must be non-empty, contain no NUL byte and no ``scheme://``
  form (no URL is ever opened) and is not expanded in any way (no ``~``, no
  environment variables, no globs; whatever the shell did is final);
* the path is resolved with :func:`os.path.realpath` (symlinks followed) and the
  RESULT must lie inside the resolved ``--allow-root``; a symlink that escapes
  the root therefore resolves outside it and is rejected;
* the target must be a REGULAR file (directories, FIFOs, sockets, devices are
  rejected from ``stat`` alone, without opening them);
* the size comes from ``stat`` and must not exceed the effective byte limit;
  oversized files are rejected without ever being opened.

After every stat-level check passes, :func:`confine` opens the resolved path once with
``O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC``, ``fstat``s the descriptor (regular
file, same device/inode as the ``stat``, size within limit) and HOLDS it in the
:class:`ConfinedFile`. A held descriptor keeps the checked inode allocated, so no other
file can reuse its (device, inode) number.

:meth:`ConfinedFile.read` is repeatable (the checker polls): it ``fstat``s the held
descriptor (regular, link count > 0, size within limit), requires ``lstat(real_path)`` to
still be a regular file with the same (device, inode) (a renamed, replaced, unlinked or
symlinked path is rejected),
then ``pread``s at most ``limit + 1`` bytes from offset 0 and re-checks the length. The
descriptor is closed on any rejection, by :meth:`ConfinedFile.close`, or by garbage
collection; a read after that raises :class:`InputRejectedError`. Residual risk: renaming
DIRECTORIES inside the allowed root between check and read is outside the threat model
(the local operator controls the root); in-place rewrites of the same inode that stay
within the limit are read as written.
"""

from __future__ import annotations

import os
import stat
import weakref
from dataclasses import dataclass, field

#: Default per-file byte limit and the hard maximum that no flag can exceed.
DEFAULT_MAX_BYTES = 262_144
HARD_MAX_BYTES = 1_048_576
_MAX_PATH_CHARS = 4096


class InputRejectedError(Exception):
    """A local input was rejected before use. Carries a stable ``reason`` code."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


def effective_max_bytes(requested: int | None) -> int:
    """The byte limit actually applied: the flag, clamped to the hard maximum."""
    if requested is None:
        return DEFAULT_MAX_BYTES
    return max(1, min(requested, HARD_MAX_BYTES))


def resolve_root(allow_root: str | None) -> str:
    """Resolve the allowed root (default: the current working directory)."""
    raw = allow_root if allow_root is not None else os.getcwd()
    _check_path_string(raw, "allow-root")
    root = os.path.realpath(raw)
    if not os.path.isdir(root):
        raise InputRejectedError("invalid_root", f"allow-root is not a directory: {raw!r}")
    return root


def _check_path_string(raw: str, label: str) -> None:
    if not raw or not raw.strip():
        raise InputRejectedError("invalid_path", f"{label} path is empty")
    if "\x00" in raw:
        raise InputRejectedError("invalid_path", f"{label} path contains a NUL byte")
    if "://" in raw:
        raise InputRejectedError(
            "invalid_path", f"{label} must be a local file path, not a URL: {raw!r}"
        )
    if len(raw) > _MAX_PATH_CHARS:
        raise InputRejectedError("invalid_path", f"{label} path is too long")


class _FdHolder:
    """Owns the single descriptor held by a :class:`ConfinedFile` (closed exactly once)."""

    __slots__ = ("fd",)

    def __init__(self, fd: int) -> None:
        self.fd: int | None = fd

    def take(self) -> int | None:
        fd, self.fd = self.fd, None
        return fd

    def close(self) -> None:
        fd = self.take()
        if fd is not None:
            try:
                os.close(fd)
            except OSError:  # pragma: no cover - already closed elsewhere
                pass


def _close_holder(holder: _FdHolder) -> None:
    holder.close()


_OPEN_FLAGS = (
    os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
)


@dataclass(frozen=True)
class ConfinedFile:
    """A path that passed every check, with the checked inode held open.

    The descriptor is opened by :func:`confine` and kept until :meth:`read` (one-shot) or
    garbage collection, so the checked inode cannot be freed and its number reused.
    """

    real_path: str
    limit: int
    device: int
    inode: int
    size: int
    _holder: _FdHolder = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        weakref.finalize(self, _close_holder, self._holder)

    def close(self) -> None:
        """Release the held descriptor without reading."""
        self._holder.close()

    def read(self) -> bytes:
        """Bounded read of the exact file that was checked (repeatable while valid).

        The checker polls an artifact inside its observation window, so ``read`` may be
        called repeatedly. Any rejection closes the descriptor; later reads then fail.
        """
        fd = self._holder.fd
        if fd is None:
            raise InputRejectedError("changed", "file handle was closed")
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != (self.device, self.inode):
                raise InputRejectedError("not_regular_file", "file changed after it was checked")
            if st.st_nlink == 0:
                raise InputRejectedError("changed", "file was removed after it was checked")
            try:
                path_st = os.lstat(self.real_path)
            except FileNotFoundError as exc:
                raise InputRejectedError(
                    "changed", "file was removed after it was checked"
                ) from exc
            if (path_st.st_dev, path_st.st_ino) != (st.st_dev, st.st_ino) or not stat.S_ISREG(
                path_st.st_mode
            ):
                raise InputRejectedError("changed", "path was replaced after it was checked")
            if st.st_size > self.limit:
                raise InputRejectedError("oversized", "file grew beyond the size limit")
            chunks: list[bytes] = []
            total = 0
            while total <= self.limit:
                chunk = os.pread(fd, self.limit + 1 - total, total)
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > self.limit:
                raise InputRejectedError("oversized", "file grew beyond the size limit")
            return b"".join(chunks)
        except InputRejectedError:
            self._holder.close()
            raise
        except OSError as exc:
            self._holder.close()
            raise InputRejectedError(
                "unreadable", f"file cannot be read ({type(exc).__name__})"
            ) from exc


def confine(raw_path: str, root: str, limit: int, label: str) -> ConfinedFile:
    """Check ``raw_path`` against ``root`` using only path resolution and ``stat``.

    ``root`` must already be a resolved directory (see :func:`resolve_root`).
    Raises :class:`InputRejectedError`; never opens or reads the target.
    """
    _check_path_string(raw_path, label)
    real = os.path.realpath(os.path.abspath(raw_path))
    try:
        inside = os.path.commonpath([real, root]) == root
    except ValueError:  # different drives / mixed absolute+relative
        inside = False
    if not inside or real == root:
        raise InputRejectedError(
            "out_of_scope", f"{label} resolves outside the allowed root: {raw_path!r}"
        )
    try:
        st = os.stat(real)
    except FileNotFoundError as exc:
        raise InputRejectedError("missing", f"{label} does not exist: {raw_path!r}") from exc
    except OSError as exc:
        raise InputRejectedError(
            "unreadable", f"{label} cannot be inspected ({type(exc).__name__})"
        ) from exc
    if not stat.S_ISREG(st.st_mode):
        raise InputRejectedError("not_regular_file", f"{label} is not a regular file: {raw_path!r}")
    if st.st_size > limit:
        raise InputRejectedError(
            "oversized", f"{label} is {st.st_size} bytes; the limit is {limit} bytes"
        )
    if not os.access(real, os.R_OK):
        raise InputRejectedError("unreadable", f"{label} is not readable: {raw_path!r}")
    # Close the stat -> open race: open the same path, verify the descriptor is the very
    # inode that was checked, and keep it open so that inode cannot be reused.
    try:
        fd = os.open(real, _OPEN_FLAGS)
    except FileNotFoundError as exc:
        raise InputRejectedError("missing", f"{label} disappeared during the check") from exc
    except OSError as exc:
        raise InputRejectedError(
            "unreadable", f"{label} cannot be opened ({type(exc).__name__})"
        ) from exc
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or (fst.st_dev, fst.st_ino) != (st.st_dev, st.st_ino):
            raise InputRejectedError("not_regular_file", f"{label} changed during the check")
        if fst.st_size > limit:
            raise InputRejectedError(
                "oversized", f"{label} is {fst.st_size} bytes; the limit is {limit} bytes"
            )
    except BaseException:
        os.close(fd)
        raise
    return ConfinedFile(
        real_path=real,
        limit=limit,
        device=st.st_dev,
        inode=st.st_ino,
        size=st.st_size,
        _holder=_FdHolder(fd),
    )


__all__ = [
    "DEFAULT_MAX_BYTES",
    "HARD_MAX_BYTES",
    "ConfinedFile",
    "InputRejectedError",
    "confine",
    "effective_max_bytes",
    "resolve_root",
]
