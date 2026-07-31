"""A minimal server-side session store, keyed by an opaque token stored in a
cookie. In-memory only -- fine for a coursework prototype; a real deployment
would use a persistent/shared session backend instead."""

from security import new_session_token

SESSION_STORE = {}


def get_session(token):
    if token and token in SESSION_STORE:
        return SESSION_STORE[token]
    return None


def create_session():
    token = new_session_token()
    SESSION_STORE[token] = {}
    return token, SESSION_STORE[token]


def destroy_session(token):
    SESSION_STORE.pop(token, None)

# In-memory server-side session store
