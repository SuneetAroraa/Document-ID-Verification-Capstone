import cv2
import easyocr

if __package__:
    from .parse import extract
    from .trace_logging import log
else:
    from parse import extract
    from trace_logging import log


def get_reader(*, gpu=False, download_enabled=True):
    return easyocr.Reader(["en"], gpu=gpu, download_enabled=download_enabled)


def read_boxes(image, reader, trace_path=None, *, threshold=0.4, canvas_size=960):
    results = reader.readtext(
        image, detail=1, paragraph=False, contrast_ths=0.1, adjust_contrast=0.7,
        mag_ratio=1.0, canvas_size=canvas_size, text_threshold=0.6, low_text=0.3,
    )
    accepted = [box for box in results if box[2] >= threshold]
    scores = [float(box[2]) for box in results]
    log(trace_path, "ocr", {
        "num_text_blocks": len(results),
        "filtered_below_threshold": len(results) - len(accepted),
        "confidence_avg": sum(scores) / len(scores) if scores else 0.0,
    })
    return accepted


def ocr(image, reader, trace_path="trace.jsonl"):
    return extract(read_boxes(image, reader, trace_path), image.shape[0], trace_path)


if __name__ == "__main__":
    reader = get_reader()
    image_path = input("Enter image path: ")
    image = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if image is None:
        print("Could not load image")
    else:
        print(ocr(image, reader))
