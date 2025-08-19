from fastapi import APIRouter, HTTPException
from schemas.registration.student import StudentRegistrationRequest, StudentRegistrationResponse
from services.registration.registration_service import RegistrationService

router = APIRouter(prefix="/registration", tags=["Registration"])
service = RegistrationService()

@router.post("/student", response_model=StudentRegistrationResponse)
def register_student(student: StudentRegistrationRequest):
    try:
        result = service.register_student(student)
        return StudentRegistrationResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
