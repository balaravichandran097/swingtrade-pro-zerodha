"""Security and single-process scheduler for Render deployment."""
import os
import secrets
from flask import request, Response, session, abort
from apscheduler.schedulers.background import BackgroundScheduler
from zoneinfo import ZoneInfo


def configure_production(app, scan):
    app.secret_key = os.getenv('SESSION_SECRET') or secrets.token_hex(32)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=bool(os.getenv('RENDER')))

    @app.before_request
    def protect_terminal():
        if request.path == '/health':
            return None
        username = os.getenv('TERMINAL_USER', '')
        password = os.getenv('TERMINAL_PASSWORD', '')
        provided = request.authorization
        if not username or not password or not provided or not (secrets.compare_digest(provided.username or '', username) and secrets.compare_digest(provided.password or '', password)):
            return Response('Private terminal — authentication required', 401, {'WWW-Authenticate': 'Basic realm="SwingTrade Pro"'})
        if request.path == '/scan' and request.method == 'POST':
            token = session.get('csrf')
            if not token or not secrets.compare_digest(request.headers.get('X-CSRF-Token', ''), token):
                abort(403)
        return None

    @app.get('/health')
    def health():
        return {'status': 'ok'}

    scheduler = BackgroundScheduler(timezone=ZoneInfo('Asia/Kolkata'))
    scheduler.add_job(scan, 'cron', day_of_week='mon-fri', hour=16, minute=0,
                      max_instances=1, coalesce=True, id='nse_daily_scan')
    scheduler.start()
    return scheduler
