"""FastAPI application for Performance OS analysis endpoints."""

from __future__ import annotations

from typing import Annotated, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.api.service import AnalyzeService

app = FastAPI(title="Performance OS API")
service = AnalyzeService()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/analyze")
def analyze(
    file: Annotated[UploadFile, File(...)],
    previous_file: Optional[UploadFile] = File(default=None),
    athlete_id: str = "user-default",
) -> dict:
    if not file.filename:
        raise HTTPException(status_code=400, detail="FIT file is required")

    contents = file.file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="FIT file is empty")

    previous_contents = None
    previous_filename = None
    if previous_file is not None:
        previous_filename = previous_file.filename
        previous_contents = previous_file.file.read()
        if previous_contents is not None and not previous_contents:
            raise HTTPException(status_code=400, detail="Previous FIT file is empty")

    try:
        return service.analyze_upload(
            file.filename,
            contents,
            previous_filename=previous_filename,
            previous_contents=previous_contents,
            athlete_id=athlete_id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive API error handling
        raise HTTPException(status_code=500, detail="Analysis failed") from exc


@app.post("/import-activities")
def import_activities(files: Annotated[list[UploadFile], File(...)], athlete_id: str = "user-default") -> dict:
    """Bulk import multiple FIT files for athlete context and baseline building.
    
    This endpoint accepts multiple FIT files and stores them for context without
    returning full analysis. After importing, subsequent analyze requests will use
    the accumulated history to personalize insights.
    """
    if not files:
        raise HTTPException(status_code=400, detail="At least one FIT file is required")
    
    file_list = []
    for file in files:
        if not file.filename:
            raise HTTPException(status_code=400, detail="All files must have names")
        
        contents = file.file.read()
        if not contents:
            raise HTTPException(status_code=400, detail=f"File '{file.filename}' is empty")
        
        file_list.append((file.filename, contents))
    
    try:
        return service.bulk_import_activities(file_list, athlete_id=athlete_id)
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=500, detail=f"Import failed: {str(exc)}") from exc


@app.post("/athlete/profile")
def save_athlete_profile(profile_data: dict, athlete_id: str = "user-default") -> dict:
    """Save athlete identity and physiology profile."""
    try:
        return service.save_athlete_profile(profile_data, athlete_id=athlete_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Profile save failed: {str(exc)}") from exc


@app.get("/athlete/profile")
def get_athlete_profile(athlete_id: str = "user-default") -> dict:
    """Retrieve athlete profile."""
    try:
        return service.get_athlete_profile(athlete_id=athlete_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Profile retrieval failed: {str(exc)}") from exc


@app.get("/athlete/history")
def get_athlete_history(athlete_id: str = "user-default") -> dict:
    """Return a summary of all stored workouts."""
    try:
        return service.get_athlete_history(athlete_id=athlete_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"History fetch failed: {str(exc)}") from exc


@app.delete("/athlete/history/duplicates")
def delete_duplicate_history(athlete_id: str = "user-default") -> dict:
    """Delete duplicate sessions/workouts from athlete history."""
    try:
        return service.delete_duplicate_history(athlete_id=athlete_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Duplicate cleanup failed: {str(exc)}") from exc


@app.post("/workout/{workout_id}/investigate")
def save_workout_investigation(workout_id: str, investigation_data: dict, athlete_id: str = "user-default") -> dict:
    """Save post-workout investigation responses."""
    try:
        return service.save_investigation(workout_id, investigation_data, athlete_id=athlete_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Investigation save failed: {str(exc)}") from exc


@app.get("/athlete/performance-lab")
def get_performance_lab(athlete_id: str = "user-default") -> dict:
    """Get performance correlations and patterns."""
    try:
        return service.get_performance_lab(athlete_id=athlete_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lab analysis failed: {str(exc)}") from exc
