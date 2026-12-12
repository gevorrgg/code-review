from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_commit_review_service, get_project_repository
from app.repositories.project_repository import ProjectRepository
from app.schemas.commit_evaluation import CommitEvaluation, CommitSubmission
from app.schemas.project import Project, ProjectCreate
from app.services.commit_review_service import CommitReviewService

router = APIRouter()


@router.post("/", response_model=Project, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_data: ProjectCreate,
    project_repository: ProjectRepository = Depends(get_project_repository),
):
    """Registers a project; its cumulative score starts at 0."""
    return await project_repository.create(project_data)


@router.get("/{project_id}", response_model=Project)
async def get_project(
    project_id: str,
    review_service: CommitReviewService = Depends(get_commit_review_service),
):
    """Returns the project with its cumulative score."""
    return await review_service.get_project(project_id)


@router.post(
    "/{project_id}/commits",
    response_model=CommitEvaluation,
    status_code=status.HTTP_201_CREATED,
)
async def evaluate_commit(
    project_id: str,
    commit: CommitSubmission,
    review_service: CommitReviewService = Depends(get_commit_review_service),
):
    """Evaluates a commit with AI and adds its score to the project. Each commit is scored once."""
    return await review_service.evaluate_commit(project_id, commit)


@router.get("/{project_id}/commits", response_model=list[CommitEvaluation])
async def list_commit_evaluations(
    project_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    review_service: CommitReviewService = Depends(get_commit_review_service),
):
    """Returns the project's score history, newest evaluation first."""
    return await review_service.list_evaluations(project_id, limit=limit)
