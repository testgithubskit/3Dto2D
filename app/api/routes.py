from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from ..core.database import get_db
from ..core.config import settings
from ..services.conversion_service import ConversionService
from ..models.conversion import Conversion
from typing import List
import os
import shutil
from pathlib import Path
import uuid

router = APIRouter()
conversion_service = ConversionService()

@router.post("/upload")
async def upload_step_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    # Validate file extension
    if not file.filename.lower().endswith(('.step', '.stp')):
        raise HTTPException(status_code=400, detail="Only STEP files (.step, .stp) are allowed")
    
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
    
    # Generate unique filename to avoid conflicts
    file_ext = Path(file.filename).suffix
    unique_filename = f"{uuid.uuid4()}{file_ext}"
    file_path = os.path.join(settings.UPLOAD_DIR, unique_filename)
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        file_size = os.path.getsize(file_path)
        
        if file_size > settings.MAX_FILE_SIZE:
            os.unlink(file_path)
            raise HTTPException(status_code=413, detail="File too large")
        
        conversion = await conversion_service.create_conversion(
            db, file.filename, file_path, file_size
        )
        
        background_tasks.add_task(
            conversion_service.process_conversion,
            db, conversion.id
        )
        
        return {
            "message": "File uploaded successfully",
            "conversion_id": conversion.id,
            "status": conversion.status
        }
        
    except Exception as e:
        if os.path.exists(file_path):
            os.unlink(file_path)
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/conversion/{conversion_id}")
async def get_conversion_status(conversion_id: int, db: Session = Depends(get_db)):
    conversion = conversion_service.get_conversion(db, conversion_id)
    
    if not conversion:
        raise HTTPException(status_code=404, detail="Conversion not found")
    
    return {
        "id": conversion.id,
        "filename": conversion.filename,
        "status": conversion.status,
        "created_at": conversion.created_at,
        "updated_at": conversion.updated_at,
        "error_message": conversion.error_message
    }

@router.get("/conversion/{conversion_id}/download")
async def download_pdf(conversion_id: int, db: Session = Depends(get_db)):
    conversion = conversion_service.get_conversion(db, conversion_id)
    
    if not conversion:
        raise HTTPException(status_code=404, detail="Conversion not found")
    
    if conversion.status != "completed":
        raise HTTPException(status_code=400, detail="Conversion not completed yet")
    
    if not os.path.exists(conversion.pdf_path):
        raise HTTPException(status_code=404, detail="PDF file not found")
    
    return FileResponse(
        conversion.pdf_path,
        media_type="application/pdf",
        filename=f"{Path(conversion.filename).stem}.pdf"
    )

@router.get("/conversions")
async def list_conversions(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    conversions = conversion_service.list_conversions(db, skip, limit)
    return [
        {
            "id": c.id,
            "filename": c.filename,
            "status": c.status,
            "created_at": c.created_at,
            "file_size": c.file_size,
            "error_message": c.error_message
        }
        for c in conversions
    ]
