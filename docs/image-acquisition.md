# Image acquisition and representation

## From a file to pixels

A digital image is a rectangular grid of pixels. Each pixel stores a brightness or color value at one location. Dimensions are written as width × height. Width counts columns and height counts rows. A 520 × 690 image contains 358,800 pixels. In this project, resolution means the amount of pixel detail in that grid. It is independent of the disk size of the file, which also depends on the encoding and compression.

JPEG and PNG files store encoded pixels. Streamlit receives the encoded bytes from the upload and camera widgets. The Scan Receipt page also reads the bundled samples from local files. The acquisition functions in [receiptiq/acquisition.py](../receiptiq/acquisition.py) provide the same validation and normalization for each source.

## Validation and safe decoding

`acquire_bytes` checks the byte count first, then asks Pillow to recognize JPEG or PNG content and read the dimensions. For example, a PNG saved with a JPG extension is still a PNG. The app shows the detected format and flags the mismatched name. Pillow verifies the file structure before the acquisition code reopens the image and decodes the pixel data. A detector can read dimensions from an image header before decompressing the whole image, which helps reject excessive dimensions early. Pillow's decompression-bomb warning or error also causes the app to reject the image safely.

## Orientation and metadata

Metadata describes the image or its source. ReceiptIQ records the original filename, detected encoding, byte size, width, height, Pillow mode, channel count, source, and orientation correction status. A phone can store pixels sideways and write an EXIF Orientation tag instructing viewers to rotate or mirror the image. Pillow applies that instruction to the working image. The Scan Receipt page displays the original orientation beside the corrected view when a transform occurs. The app reads the orientation tag for this operation and omits location and other private EXIF fields from its metadata summary.

## RGB, BGR, and NumPy

In RGB, each color pixel has red, green, and blue values. For example, `[255, 0, 0]` is red at full intensity. OpenCV's usual color channel order is BGR, so the same red is `[0, 0, 255]`. An algorithm that expects the other order can swap red and blue or apply the wrong grayscale weights. Use `rgb_to_bgr` and `bgr_to_rgb` when crossing that boundary.

A NumPy array describes pixels as a grid of numbers that image-processing operations can work on directly. ReceiptIQ's canonical image is a `uint8` RGB array with shape `(height, width, 3)`. In `rgb[row, column, channel]`, the row and column locate a pixel and the channel selects red, green, or blue. A `uint8` channel value ranges from 0 to 255.

`normalize_rgb` expands grayscale pixels to three equal channel values. For images with transparency, it composites the image on white to represent receipt paper. `rgb_to_pillow` converts the array to a Pillow image for display. Display sizing leaves the working array at its decoded resolution.

## Why preserve the original bytes

The pixels used for display or later algorithms may be rotated, converted to RGB, or reduced for preview. The exact byte sequence remains available inside the acquisition result for repeatable comparisons or future duplicate detection. ReceiptIQ hashes those bytes with SHA-256. The hash is presented as a 64-character hexadecimal string and represents an exact file identity. Re-encoding an otherwise identical-looking image can change its hash. The uploaded bytes are held in memory during the session.
