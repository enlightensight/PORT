from fastapi import FastAPI
from routes import container, truck, block

app = FastAPI()

app.include_router(container.router)
app.include_router(truck.router)
app.include_router(block.router)

@app.get("/")
def root():
    return {"status": "running"}
