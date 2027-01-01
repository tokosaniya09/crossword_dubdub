"""Persistence repositories.

Repositories contain query/write helpers only; they never commit. Callers must
wrap related writes in a transaction (see src/db/services and
src.db.config.get_session).
"""
