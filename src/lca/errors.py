"""Exceptions raised to users. The CLI turns every LcaError into a one-line message."""


class LcaError(Exception):
    """Base class for every error that is reported to the user."""


class DataError(LcaError):
    """Input data is missing, malformed or inconsistent."""


class UnknownProcessError(DataError):
    """An inventory line refers to a process that is not in the library."""
