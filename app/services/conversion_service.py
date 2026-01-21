from sqlalchemy.orm import Session
from ..models.conversion import Conversion, ConversionStatus
from ..core.config import settings
from .freecad_converter import FreeCADConverter
import os
from datetime import datetime
from pathlib import Path

class ConversionService:
    def __init__(self):
        self.converter = FreeCADConverter(settings.FREECAD_PATH)
        
    async def create_conversion(self, db: Session, filename: str, file_path: str, file_size: float) -> Conversion:
        conversion = Conversion(
            filename=filename,
            original_path=file_path,
            file_size=file_size,
            status=ConversionStatus.PENDING
        )
        db.add(conversion)
        db.commit()
        db.refresh(conversion)
        return conversion
    
    async def process_conversion(self, db: Session, conversion_id: int) -> Conversion:
        conversion = db.query(Conversion).filter(Conversion.id == conversion_id).first()
        
        if not conversion:
            raise ValueError("Conversion not found")
        
        conversion.status = ConversionStatus.PROCESSING
        db.commit()
        
        try:
            output_filename = f"{Path(conversion.filename).stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            output_path = os.path.join(settings.OUTPUT_DIR, output_filename)
            
            success = self.converter.convert_step_to_pdf(
                conversion.original_path,
                output_path
            )
            
            if success:
                conversion.status = ConversionStatus.COMPLETED
                conversion.pdf_path = output_path
            else:
                conversion.status = ConversionStatus.FAILED
                conversion.error_message = "FreeCAD conversion failed"
                
        except Exception as e:
            conversion.status = ConversionStatus.FAILED
            conversion.error_message = str(e)
        
        db.commit()
        db.refresh(conversion)
        return conversion
    
    def get_conversion(self, db: Session, conversion_id: int) -> Conversion:
        return db.query(Conversion).filter(Conversion.id == conversion_id).first()
    
    def list_conversions(self, db: Session, skip: int = 0, limit: int = 100):
        return db.query(Conversion).order_by(Conversion.created_at.desc()).offset(skip).limit(limit).all()
