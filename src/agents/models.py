from pydantic import BaseModel
from typing import Dict, List, Optional

class User(BaseModel):
    id: int
    username: str
    level: str
    # Structure : { "Maths": { "Algèbre": ["Erreur de signe", "Confusion rang/dimension"] } }
    weaknesses: Dict[str, Dict[str, List[str]]] = {}