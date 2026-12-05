"""RBAC authorization dependencies for administrative and evaluation endpoints."""

from fastapi import Header, HTTPException, status

from src.config import get_settings

ALLOWED_ROLES = {"admin", "auditor", "operator"}


def require_role(*allowed: str):
    """Dependency enforcing fail-closed role-based access control on sensitive endpoints."""

    def _checker(
        x_voxguard_role: str = Header(default="anonymous", alias="X-VoxGuard-Role"),
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    ) -> str:
        settings = get_settings()
        if not settings.enable_rbac:
            return x_voxguard_role
        role = x_voxguard_role.lower().strip()
        if role not in ALLOWED_ROLES or (allowed and role not in allowed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this operation.",
            )
        if x_api_key is not None and x_api_key != settings.admin_api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API credentials.",
            )
        if settings.app_env == "production" and x_api_key != settings.admin_api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API credentials required in production mode.",
            )
        return role

    return _checker
