"""Interactive API docs, for signed-in admins only (and never in production).

Swagger UI is loaded from a pinned CDN version with Subresource Integrity, so a
tampered file is refused by the browser. The page sends the CSRF header on
"Try it out" requests, and its Content-Security-Policy only allows our own
nonce-tagged script plus the two pinned CDN files.
"""
import html as html_lib
import secrets

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import get_session
from .deps import get_current_user, require_admin
from .models import User

SWAGGER_VERSION = "5.36.0"
CDN_ORIGIN = "https://cdn.jsdelivr.net"
CDN = f"{CDN_ORIGIN}/npm/swagger-ui-dist@{SWAGGER_VERSION}"
JS_SRI = "sha384-fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+"
CSS_SRI = "sha384-z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc"

def docs_router(app: FastAPI) -> APIRouter:
    router = APIRouter(include_in_schema=False)
    # Fixed, configured URL (never taken from the request), so no open redirect
    app_url = html_lib.escape(get_settings().app_url.rstrip('/'))
    login_redirect = f"{get_settings().app_url.rstrip('/')}/login?next=/api/docs"

    @router.get("/api/openapi.json")
    async def openapi_json(_: User = Depends(require_admin)):
        return JSONResponse(app.openapi())

    @router.get("/api/docs")
    async def swagger_ui(request: Request, db: AsyncSession = Depends(get_session)):
        try:
            user = await get_current_user(request, db)
        except HTTPException:
            # Not signed in (or session expired): go to the app's login page
            return RedirectResponse(login_redirect, status_code=303)
        if user.role != "admin":
            return HTMLResponse("<h1>403 - Admins only</h1>", status_code=403)

        nonce = secrets.token_urlsafe(16)
        html = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>MotionCam API docs</title>
<link rel="stylesheet" href="{CDN}/swagger-ui.css" integrity="{CSS_SRI}" crossorigin="anonymous">
<style>
  body {{ margin: 0; }}
  .mc-bar {{ display: flex; align-items: center; gap: 12px; padding: 10px 20px;
    background: #0f172a; color: #cbd5e1; font: 14px system-ui, sans-serif; }}
  .mc-bar strong {{ color: #fff; margin-right: auto; }}
  .mc-bar a, .mc-bar button {{ color: #cbd5e1; background: none; font: inherit; cursor: pointer;
    border: 1px solid #334155; border-radius: 6px; padding: 5px 12px; text-decoration: none; }}
  .mc-bar a:hover, .mc-bar button:hover {{ color: #fff; border-color: #64748b; }}
</style>
</head><body>
<div class="mc-bar">
  <strong>MotionCam API docs</strong>
  <span>{html_lib.escape(user.username)} (admin)</span>
  <a href="{app_url}/">Back to app</a>
  <button type="button" id="mc-logout">Sign out</button>
</div>
<div id="swagger-ui"></div>
<script nonce="{nonce}" src="{CDN}/swagger-ui-bundle.js" integrity="{JS_SRI}" crossorigin="anonymous"></script>
<script nonce="{nonce}">
  function csrfToken() {{
    const c = document.cookie.split('; ').find((x) => x.startsWith('mc_csrf='));
    return c ? decodeURIComponent(c.slice(8)) : '';
  }}
  // Sign out: revoke the session on the server, then go to the app's login page
  document.getElementById('mc-logout').addEventListener('click', async (e) => {{
    e.target.disabled = true;
    try {{
      await fetch('/api/auth/logout', {{
        method: 'POST', credentials: 'same-origin', headers: {{ 'X-CSRF-Token': csrfToken() }},
      }});
    }} finally {{
      window.location.replace('{app_url}/login');
    }}
  }});
  SwaggerUIBundle({{
    url: '/api/openapi.json',
    dom_id: '#swagger-ui',
    // Add the CSRF header to every state-changing "Try it out" request
    requestInterceptor: (req) => {{
      if (!['GET', 'HEAD'].includes((req.method || 'GET').toUpperCase())) {{
        req.headers['X-CSRF-Token'] = csrfToken();
      }}
      return req;
    }},
  }});
</script>
</body></html>"""
        csp = (
            "default-src 'none'; "
            f"script-src 'nonce-{nonce}' {CDN_ORIGIN}; "
            f"style-src {CDN_ORIGIN} 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
        return HTMLResponse(html, headers={"Content-Security-Policy": csp})

    return router
