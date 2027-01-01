"""Persistence services (application layer).

Services own transaction boundaries via src.db.config.get_session() and enforce
business rules (snapshot immutability, puzzle validation, atomic multi-write
operations). Repositories contain queries only.
"""
