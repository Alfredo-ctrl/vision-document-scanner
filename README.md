# Vision Document Scanner

![interface: cli](https://img.shields.io/badge/interface-cli-101010?style=flat-square)

Vision Document Scanner is a small computer vision utility that turns a photo of a document into a clean scanned image. It detects the document edges, corrects perspective, converts the result to grayscale, and applies adaptive thresholding for a high contrast output.

## What It Does

- Detects the largest document-like contour in a photo.
- Applies a four-point perspective transform.
- Produces a clean black and white scan.
- Works from the terminal with one command.
- Uses only Python, OpenCV, and NumPy.

## Requirements

```bash
pip install -r requirements.txt
```

## Usage

```bash
python scanner.py -i input_image.jpg -o output_image.png
```

Tune the edge detection and thresholding when the default misses the page:

```bash
python scanner.py -i input_image.jpg -o output_image.png --canny-low 50 --canny-high 150 --block-size 21
```

Save the grayscale warp without thresholding:

```bash
python scanner.py -i input_image.jpg -o gray.png --no-threshold
```

## Example Workflow

1. Take a photo of a document on a contrasting background.
2. Run the scanner with the image path.
3. Open the generated PNG.
4. If the document is not detected, try a photo with clearer edges and less blur.

## Limitations

- The page needs a contrasting background and fairly straight edges; a photo taken at a steep angle or with heavy blur may fail.
- When no four-point contour is found, the scanner falls back to the minimum-area rectangle of the largest contour, which can crop the page loosely.
- Adaptive thresholding assumes dark text on a light page.

## Development

```bash
python -m pytest
```

## Author

Alfredo Ramos Olivan
