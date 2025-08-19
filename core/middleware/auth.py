
from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import requests
from core.config import get_settings

# Middleware/Dependency for JWT validation and role-based access
class JWTBearer(HTTPBearer):
	def __init__(self, auto_error: bool = True, allowed_roles=None):
		super(JWTBearer, self).__init__(auto_error=auto_error)
		self.allowed_roles = allowed_roles

	async def __call__(self, request: Request) -> dict:
		credentials: HTTPAuthorizationCredentials = await super(JWTBearer, self).__call__(request)
		if credentials:
			token = credentials.credentials
			user_info = self.verify_jwt(token)
			if self.allowed_roles and user_info.get("role") not in self.allowed_roles:
				raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions.")
			return user_info
		else:
			raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid authorization code.")

	def verify_jwt(self, token: str) -> dict:
		# Use Supabase get_user endpoint to validate JWT and fetch user info
		settings = get_settings()
		supabase_url = str(settings.supabase_url)
		supabase_key = settings.supabase_anon_key
		headers = {
			"apikey": supabase_key,
			"Authorization": f"Bearer {token}"
		}
		resp = requests.get(f"{supabase_url}/auth/v1/user", headers=headers)
		if resp.status_code != 200:
			raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")
		user = resp.json()
		# Fetch role from your DB if needed, here we use user_metadata as example
		role = user.get("user_metadata", {}).get("role", "student")
		user["role"] = role
		return user
