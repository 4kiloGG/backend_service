from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any
from datetime import date, datetime
import uuid

FAMILY_CODE_PREFIX = "F"

class FamilyMember(BaseModel):
    id: str
    family_id: str
    student_id: str
    student_full_name: Optional[str] = None
    role: str
    joined_at: datetime
    left_at: Optional[datetime] = None
    assignment_source: str

class Family(BaseModel):
    id: str
    code: str
    name: Optional[str] = None
    created_at: datetime
    active: bool
    apostle_id: Optional[str] = None

class Apostle(BaseModel):
    id: str
    student_id: Optional[str] = None
    label: str
    created_at: datetime
    shuffle_run_id: Optional[str] = None

class ApostlesListResponse(BaseModel):
    items: List[Apostle]

class FamilyShuffleRun(BaseModel):
    id: str
    executed_by: str
    executed_at: datetime
    seed: str
    total_families: int
    total_students_assigned: int
    config: Dict[str, Any]
    notes: Optional[str] = None

class ShuffleFamilyPreview(BaseModel):
    temp_code: str
    father_id: Optional[str] = None
    mother_id: Optional[str] = None
    member_ids: List[str] = Field(default_factory=list, description="Assigned member student IDs (excluding leaders)")
    projected_size: int
    dept_mix: Dict[str, int]
    academic_year_mix: Dict[str, int]

class ShufflePreviewResponse(BaseModel):
    families_preview: List[ShuffleFamilyPreview]
    warnings: List[str] = []
    seed: str
    hash: str = Field(description="Digest of input parameters for commit confirmation")

class ShufflePreviewRequest(BaseModel):
    mother_ids: List[str] = Field(default_factory=list)
    father_ids: List[str] = Field(default_factory=list)
    apostle_ids: List[str] = Field(default_factory=list)
    seed: Optional[str] = None
    constraints: Optional[Dict[str, Any]] = None

    @field_validator("mother_ids", "father_ids", "apostle_ids")
    @classmethod
    def ensure_unique(cls, v: List[str]):
        if len(v) != len(set(v)):
            raise ValueError("duplicate ids in leader/apostle list")
        return v

class ShuffleCommitRequest(ShufflePreviewRequest):
    accepted_preview_hash: str
    notes: Optional[str] = None

# Allocation Phase 3
class AllocationPreviewRequest(BaseModel):
    freshmen_ids: List[str] = Field(default_factory=list)
    mother_ids: List[str] = Field(default_factory=list)
    father_ids: List[str] = Field(default_factory=list)
    apostle_ids: List[str] = Field(default_factory=list)
    allow_new_families: bool = True
    seed: Optional[str] = None
    replace_apostles: bool = True

    @field_validator("freshmen_ids", "mother_ids", "father_ids", "apostle_ids")
    @classmethod
    def ensure_unique(cls, v: List[str]):
        if len(v) != len(set(v)):
            raise ValueError("duplicate ids in list")
        return v

class AllocationFamilyPreview(BaseModel):
    code: str
    existing_family_id: Optional[str] = None
    new_family: bool
    current_size_before: int
    projected_size_after: int
    added_freshmen_ids: List[str]
    mother_id: Optional[str] = None
    father_id: Optional[str] = None
    apostle_id: Optional[str] = None

class AllocationPreviewResponse(BaseModel):
    seed: str
    hash: str
    families_preview: List[AllocationFamilyPreview]
    warnings: List[str] = []

class AllocationCommitRequest(AllocationPreviewRequest):
    accepted_preview_hash: str

class FamilyResponse(BaseModel):
    family: Family

class FamiliesListResponse(BaseModel):
    items: List[Family]

class FamilyMembersResponse(BaseModel):
    items: List[FamilyMember]

class AssignNewStudentRequest(BaseModel):
    student_id: str

class AssignNewStudentResponse(BaseModel):
    family_id: str
    family_code: str

class LeaderCandidatesUpsertRequest(BaseModel):
    mother_ids: List[str] = Field(default_factory=list)
    father_ids: List[str] = Field(default_factory=list)
    apostle_ids: List[str] = Field(default_factory=list)

class LeaderCandidatesResponse(BaseModel):
    mothers: List[str]
    fathers: List[str]
    apostles: List[str]

class StudentSummary(BaseModel):
    id: str
    member_id: Optional[str] = None
    full_name: Optional[str] = None
    department: Optional[str] = None
    academic_year: Optional[str] = None
    batch_year: Optional[int] = None
    joined_on: Optional[date] = None
    year_of_study: Optional[int] = None
    account_status: Optional[str] = None
    graduated_ec_year: Optional[int] = None
    role: Optional[str] = None

class StudentsListResponse(BaseModel):
    items: List[StudentSummary]
    next_cursor: Optional[str] = None
