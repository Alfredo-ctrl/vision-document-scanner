"""Document scanner: find a page in a photo, fix perspective, save a scan.

Usage:
    python scanner.py -i photo.jpg -o scan.png
    python scanner.py -i photo.jpg -o scan.png --canny-low 50 --canny-high 150
    python scanner.py -i photo.jpg -o gray.png --no-threshold
"""

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

DEFAULT_RESIZE_HEIGHT = 500.0
DEFAULT_CANNY_LOW = 75
DEFAULT_CANNY_HIGH = 200
DEFAULT_BLOCK_SIZE = 11
DEFAULT_C = 2


def order_points(pts):
    """Order 4 points as top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    sums = pts.sum(axis=1)
    rect[0] = pts[np.argmin(sums)]
    rect[2] = pts[np.argmax(sums)]
    diffs = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diffs)]
    rect[3] = pts[np.argmax(diffs)]
    return rect


def four_point_transform(image, pts):
    """Warp the quad in pts to a straight top-down view."""
    if cv2.contourArea(pts.astype(np.float32)) <= 0:
        raise ValueError("points are collinear, they do not form a page")
    rect = order_points(pts)
    (top_left, top_right, bottom_right, bottom_left) = rect
    width_top = np.sqrt(((top_right[0] - top_left[0]) ** 2) + ((top_right[1] - top_left[1]) ** 2))
    width_bottom = np.sqrt(((bottom_right[0] - bottom_left[0]) ** 2) + ((bottom_right[1] - bottom_left[1]) ** 2))
    max_width = max(2, int(width_top), int(width_bottom))
    height_right = np.sqrt(((top_right[0] - bottom_right[0]) ** 2) + ((top_right[1] - bottom_right[1]) ** 2))
    height_left = np.sqrt(((top_left[0] - bottom_left[0]) ** 2) + ((top_left[1] - bottom_left[1]) ** 2))
    max_height = max(2, int(height_right), int(height_left))
    dst = np.array([
        [0, 0],
        [max_width - 1, 0],
        [max_width - 1, max_height - 1],
        [0, max_height - 1]], dtype="float32")
    matrix = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(image, matrix, (max_width, max_height))


def find_page_corners(edged):
    """Largest 4-point contour, or the min-area rectangle as fallback.

    A contour only counts as a page when it covers a real part of the
    picture: a thin text line is not a page, even if it is the biggest
    contour left.
    """
    image_area = edged.shape[0] * edged.shape[1]
    contours, _ = cv2.findContours(edged.copy(), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]
    for contour in contours:
        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
        # Same 5% rule as the fallback: a tiny quad is not a page.
        if len(approx) == 4 and cv2.contourArea(contour) >= 0.05 * image_area:
            return approx.reshape(4, 2)
    if contours and cv2.contourArea(contours[0]) >= 0.05 * image_area:
        # No clean quad: use the bounding rectangle of the biggest contour.
        rect = cv2.minAreaRect(contours[0])
        return cv2.boxPoints(rect).astype(np.float32)
    return None


def process_image(image_path, output_path, canny_low=DEFAULT_CANNY_LOW,
                  canny_high=DEFAULT_CANNY_HIGH, block_size=DEFAULT_BLOCK_SIZE,
                  apply_threshold=True):
    """Read a photo, detect the page, and write the scanned image."""
    input_file = Path(image_path)
    output_file = Path(output_path)
    if not input_file.exists():
        raise FileNotFoundError(f"Input image not found: {input_file}")

    image = cv2.imread(str(input_file))
    if image is None:
        raise ValueError(f"Could not read image: {input_file}")
    if image.shape[0] <= 0 or image.shape[1] <= 0:
        raise ValueError(f"Image has no pixels: {input_file}")

    ratio = image.shape[0] / DEFAULT_RESIZE_HEIGHT
    orig = image.copy()
    new_width = max(1, int(round(image.shape[1] * (DEFAULT_RESIZE_HEIGHT / image.shape[0]))))
    resized = cv2.resize(image, (new_width, int(DEFAULT_RESIZE_HEIGHT)))
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(gray, canny_low, canny_high)

    corners = find_page_corners(edged)
    if corners is None:
        raise ValueError("No document contour found: try a photo with clearer edges and less blur")

    warped = four_point_transform(orig, corners.reshape(4, 2) * ratio)
    warped = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
    if apply_threshold:
        block = max(3, block_size)
        if block % 2 == 0:
            block += 1
        result = cv2.adaptiveThreshold(
            warped, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block, DEFAULT_C
        )
    else:
        result = warped

    output_file.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output_file), result):
        raise ValueError(f"Could not write output image: {output_file}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Turn a photo of a document into a clean scan.")
    parser.add_argument("-i", "--image", required=True, help="input photo")
    parser.add_argument("-o", "--output", required=True, help="output PNG path")
    parser.add_argument("--canny-low", type=int, default=DEFAULT_CANNY_LOW,
                        help=f"lower Canny threshold (default {DEFAULT_CANNY_LOW})")
    parser.add_argument("--canny-high", type=int, default=DEFAULT_CANNY_HIGH,
                        help=f"upper Canny threshold (default {DEFAULT_CANNY_HIGH})")
    parser.add_argument("--block-size", type=int, default=DEFAULT_BLOCK_SIZE,
                        help=f"adaptive threshold window, odd and >= 3 (default {DEFAULT_BLOCK_SIZE})")
    parser.add_argument("--no-threshold", action="store_true",
                        help="skip adaptive thresholding, save the grayscale warp")
    args = parser.parse_args(argv)

    if not 0 <= args.canny_low < args.canny_high <= 1000:
        parser.error("--canny-low must be >= 0, --canny-high must be <= 1000, and --canny-low must be smaller than --canny-high")
    if args.block_size < 3 or args.block_size % 2 == 0:
        parser.error("--block-size must be odd and >= 3")

    try:
        process_image(args.image, args.output, canny_low=args.canny_low,
                      canny_high=args.canny_high, block_size=args.block_size,
                      apply_threshold=not args.no_threshold)
    except (FileNotFoundError, ValueError, cv2.error) as exc:
        print(f"scanner: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
