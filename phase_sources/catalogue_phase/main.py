from contextlib import asynccontextmanager
from fastapi import FastAPI
if __package__:
    from .database import init_db
    from .image_catalogue import query_images, fetch_images
else:
    from database import init_db
    from image_catalogue import query_images, fetch_images

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    await fetch_images()
    yield

app = FastAPI(lifespan=lifespan)

@app.get("/catalogue")
async def catalogue():
    images = query_images()
    return {"images": images}

@app.get("/search")
async def search(format: str):
    results = query_images(format) 
    return {"results": results}