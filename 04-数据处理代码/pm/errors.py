"""Shared exception types for the durable worker job pipeline."""
from __future__ import annotations


class JobInputError(ValueError):
    """A user-facing job failure whose message is safe to persist and return.

    Unlike unexpected exceptions, these carry only the caller's own input (for
    example a requested project code), never a source-system response, so the
    worker stores the message verbatim for task polling instead of the generic
    failure text. Subclassing ``ValueError`` keeps existing ``except ValueError``
    handlers and tests working unchanged.
    """
