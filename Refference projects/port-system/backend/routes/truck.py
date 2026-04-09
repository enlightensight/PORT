from fastapi import APIRouter

router = APIRouter(prefix="/truck")

trucks = []

@router.post("/update")
def update_location(data: dict):
    trucks.append(data)
    return {"status": "updated"}

@router.get("/all")
def get_trucks():
    return trucks
