from fastapi import APIRouter, Depends

from src.business.profile import PROFILE
from src.controllers import workspace
from src.routes.dependencies import analyst, current_account, reviewer
from src.schemas.requests import BookingRequest, Import, ReviewRequest, RunRequest, ShiftPlanRequest
from src.services import audit, bookings, datasets, exports, reviews, runs

router = APIRouter(dependencies=[Depends(current_account)])


@router.get("/profile")
def profile():
    return PROFILE


@router.get("/datasets")
def list_datasets():
    return datasets.list_datasets()


@router.post("/datasets")
def import_dataset(body: Import, account=Depends(analyst)):
    return datasets.ingest(body.name, body.csv, account.email)


router.add_api_route("/datasets/{dataset_id}", workspace.dataset_details, methods=["GET"])
router.add_api_route("/datasets/{dataset_id}/csv", workspace.dataset_csv, methods=["GET"])


@router.get("/runs")
def list_runs():
    return runs.list_runs()


@router.post("/runs", status_code=202)
def queue_run(body: RunRequest, account=Depends(analyst)):
    return runs.submit(body, account.email)


router.add_api_route("/runs/{run_id}", workspace.run_details, methods=["GET"])
router.add_api_route("/runs/{run_id}/csv", exports.download, methods=["GET"])
router.add_api_route("/runs/{run_id}/handoff.csv", exports.signed_download, methods=["GET"])


@router.post("/runs/{run_id}/review", status_code=201)
def review_run(run_id: str, body: ReviewRequest, account=Depends(reviewer)):
    return reviews.sign(run_id, body, account.email)


@router.get("/shift-plans")
def list_shift_plans():
    return bookings.list_plans()


@router.post("/shift-plans", status_code=201)
def create_shift_plan(body: ShiftPlanRequest, account=Depends(analyst)):
    return bookings.create_plan(body.name, body.stations.model_dump(), account.email)


@router.post("/runs/{run_id}/bookings", status_code=201)
def book_run(run_id: str, body: BookingRequest, account=Depends(analyst)):
    return bookings.book(run_id, body.plan_id, account.email)


@router.post("/runs/{run_id}/bookings/accept", status_code=201)
def accept_bookings(run_id: str, account=Depends(current_account)):
    return bookings.accept(run_id, account.email)


@router.get("/runs/{run_id}/bookings")
def run_bookings(run_id: str, plan_id: str):
    return bookings.handoff(run_id, plan_id)


router.add_api_route("/reviews", reviews.list_reviews, methods=["GET"])
router.add_api_route("/audit", audit.recent, methods=["GET"])
