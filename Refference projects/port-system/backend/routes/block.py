from fastapi import APIRouter

router = APIRouter(prefix="/block")

@router.get("/{block_id}")
def get_block(block_id: str):
    return {
        "block": block_id,
        "rows": 10,
        "bays": 10,
        "slots": [
            {"row": 1, "bay": 2, "occupied": True},
            {"row": 2, "bay": 5, "occupied": False}
        ]
    }
