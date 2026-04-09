from fastapi import APIRouter

router = APIRouter(prefix="/container")

containers = []

@router.post("/create")
def create_container(data: dict):
    containers.append(data)
    return {"status": "created"}

@router.get("/search")
def search_container(number: str):
    for c in containers:
        if c["number"] == number:
            return c
    return {"error": "not found"}
