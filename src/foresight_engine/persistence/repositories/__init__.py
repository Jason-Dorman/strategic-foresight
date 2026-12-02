"""SQLAlchemy implementations of the repository ports (evidence layer and audit log).

Every repository works inside the session it is given and never commits: the caller owns the
transaction. Rows never leave this package; they are mapped to domain records.
"""
