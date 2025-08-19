from pydantic import BaseModel, EmailStr, Field
from typing import Optional

class StudentRegistrationRequest(BaseModel):
    first_name: str = Field(..., examples=["John"])
    last_name: str = Field(..., examples=["Doe"])
    email: EmailStr
    password: str
    phone: Optional[str] = Field(None, examples=["+251912345678"])
    department: Optional[str] = Field(None, examples=["Computer Science"])
    year: Optional[int] = Field(None, examples=[2])
    # Add more fields as needed

class StudentRegistrationResponse(BaseModel):
    id: str
    message: str
