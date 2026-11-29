"""Authentication, sessions and tenant isolation.

Modules in this package other than deps.py are dependency-free (stdlib only)
so the security logic can be tested without FastAPI, psycopg or cryptography.
"""
