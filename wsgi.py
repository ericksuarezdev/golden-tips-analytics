"""Serve Flask and preserve the standalone beta at /beta/."""
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from app import create_app
from run import app as beta

app = DispatcherMiddleware(create_app(), {"/beta": beta})
