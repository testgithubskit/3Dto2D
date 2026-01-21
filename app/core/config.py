from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://postgres:1234@localhost:5432/step_converter"
    UPLOAD_DIR: str = "./uploads"
    OUTPUT_DIR: str = "./outputs"
    FREECAD_PATH: str = "C:/Program Files/FreeCAD 1.0/bin/FreeCAD.exe"
    MAX_FILE_SIZE: int = 52428800
    
    class Config:
        env_file = ".env"

settings = Settings()
