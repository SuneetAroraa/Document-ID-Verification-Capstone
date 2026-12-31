from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
import io
import cv2
import numpy as np
if __package__:
    from .app import scan_image
else:
    from app import scan_image

app = FastAPI()

@app.post("/scan")
async def scan(file: UploadFile = File(...)):
    contents = await file.read()
    np_arr = np.frombuffer(contents, np.uint8)
    image = cv2.imdecode(np_arr, cv2.IMREAD_GRAYSCALE)

    if image is None:
        raise HTTPException(400, "File could not be decoded as an image")
    result = scan_image(image)
    if result is None:
        raise HTTPException(422, "Document not detected")

    _, encoded = cv2.imencode(".png", result)
    return StreamingResponse(io.BytesIO(encoded.tobytes()), media_type="image/png")