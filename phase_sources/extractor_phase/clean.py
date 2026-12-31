import os

import cv2

if __package__:
    from scanner_phase.app import (
        apply_adaptive_threshold, contour_approximation, detect_skew,
        perspective_transform, skew_correction,
    )
else:
    from DocScanner_Deskew import (
        apply_adaptive_threshold, contour_approximation, detect_skew,
        perspective_transform, skew_correction,
    )


def grayscale(image):
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image


def detectwarp_image(image_path):
    image = (
        cv2.imread(os.fspath(image_path), cv2.IMREAD_GRAYSCALE)
        if isinstance(image_path, (str, os.PathLike)) else image_path
    )
    if image is None or image.size == 0:
        return None
    image = grayscale(image)
    contour = contour_approximation(image)
    if contour is None:
        return None
    warped = perspective_transform(image, contour)
    return cv2.resize(warped, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)


def clean_image(image):
    image = grayscale(image)
    angle = detect_skew(image)
    return apply_adaptive_threshold(skew_correction(image, angle))
